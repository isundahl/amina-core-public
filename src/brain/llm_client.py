import os
import copy
import re
import asyncio
import logging
import threading
from llama_cpp import Llama, LlamaGrammar
from llama_cpp import llama_chat_format as _lcf
from llama_cpp import llama_types as _lt
from typing import List, Any

logger = logging.getLogger("Amina.Brain")


def strip_llm_thinking(text):
    """Strip thinking blocks from LLM output — both XML-tagged and plain-text forms.

    Handles:
    - <think>...</think> and <thinking>...</thinking> XML blocks
    - Orphan <think>/<thinking> tags
    - Plain-text "Thinking Process:" / "Thinking:" preambles (Qwen 3.5 untagged)
    - Harmony format tokens (<|start|>...<|end|>)
    """
    # 1. XML think blocks
    text = re.sub(r'<think(?:ing)?>.*?</think(?:ing)?>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'</?think(?:ing)?>', '', text, flags=re.IGNORECASE)
    # 2. Harmony format tokens (GPT-OSS models)
    text = re.sub(r'<\|start\|>.*?<\|end\|>', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|(start|end|message|channel)\|>', '', text)
    # 2a. Non-standard channel token variants (leaked by non-harmony models like Gemma)
    text = re.sub(r'<\|channel>.*?<channel\|>', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|channel>', '', text)
    text = re.sub(r'<channel\|>', '', text)
    # 2b. ChatML format tokens (leaked by models using wrong chat format)
    text = re.sub(r'<\|im_start\|>.*?(?:<\|im_end\|>|(?=<\|im_start\|>))', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|im_(start|end)\|>', '', text)
    # 3. Plain-text thinking preambles (Qwen 3.5 sometimes outputs untagged)
    # lstrip so ^ anchor works when model outputs a leading newline before the thinking block
    text = text.lstrip('\n\r ')
    # Also stop at { (JSON object start) so JSON following the thinking block is preserved
    text = re.sub(r'^Thinking(?:\s+Process)?:.*?(?=\n[A-Z][A-Za-z\s]{1,30}:|\{|\Z)', '', text, flags=re.DOTALL | re.IGNORECASE)
    # 4. Gemma 4 untagged thinking — "thought" prefix before actual content
    # Gemma leaks internal analysis as plain text starting with "thought" keyword
    text = re.sub(r'^(?:thought\s*)+', '', text, flags=re.IGNORECASE | re.MULTILINE)
    # 5. Gemma turn tokens leaked as literal text
    # Truncate at <start_of_turn>user — model generating a fake next user message
    text = re.sub(r'<start_of_turn>\s*user.*', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<start_of_turn>', '', text, flags=re.IGNORECASE)
    text = re.sub(r'<end_of_turn>', '', text, flags=re.IGNORECASE)
    text = re.sub(r'<end_turn>', '', text, flags=re.IGNORECASE)
    return text


# --- HARMONY CHAT FORMAT (GPT-OSS-20B) ---
# Registers once at module load so Llama(chat_format="harmony") works globally.
@_lcf.register_chat_format("harmony")
def _format_harmony(
    messages: List[_lt.ChatCompletionRequestMessage],
    **kwargs: Any,
) -> _lcf.ChatFormatterResponse:
    """Harmony format used by OpenAI-20B-NEO / gpt-oss-20b family.

    Template:
      <|start|>system<|message|>{content}<|end|>
      <|start|>user<|message|>{content}<|end|>
      <|start|>assistant<|channel|>final<|message|>

    Supports analysis channel pre-fill: messages with name="analysis_prefill"
    are formatted as a completed analysis channel response, placed before
    the final channel generation prompt. This pre-fills the model's internal
    reasoning with a compliance thought, bypassing safety over-triggering.
    """
    prompt = ""
    for msg in messages:
        role = msg["role"]
        content = msg.get("content", "")
        if role == "system":
            prompt += f"<|start|>system<|message|>{content}<|end|>\n"
        elif role == "user":
            prompt += f"<|start|>user<|message|>{content}<|end|>\n"
        elif role == "assistant":
            if msg.get("name") == "analysis_prefill":
                # Pre-filled analysis channel — model sees this as already-completed reasoning
                prompt += f"<|start|>assistant<|channel|>analysis<|message|>{content}<|end|>\n"
            else:
                prompt += f"<|start|>assistant<|channel|>final<|message|>{content}<|end|>\n"
    # Generation prompt — model completes after this
    prompt += "<|start|>assistant<|channel|>final<|message|>"
    return _lcf.ChatFormatterResponse(prompt=prompt, stop=["<|end|>", "<|start|>"])

# Define Grammar String (Global)
AMINA_GRAMMAR_STR = r"""
root ::= object
object ::= "{" ws "\"tool\"" ws ":" ws tool ws "," ws "\"args\"" ws ":" ws args ws "," ws "\"mood\"" ws ":" ws mood ws "}"
tool ::= "\"schedule\"" | "\"email\"" | "\"search\"" | "\"music\"" | "\"vision\"" | "\"atmosphere\"" | "\"none\""
args ::= "{" ws (string ws ":" ws value ("," ws string ws ":" ws value)*)? "}"
mood ::= "\"neutral\"" | "\"happy\"" | "\"sad\"" | "\"angry\"" | "\"annoyed\"" | "\"curious\"" | "\"smug\"" | "\"thinking\"" | "\"affectionate\"" | "\"excited\""
value ::= string | number | "true" | "false" | "null"
string ::= "\"" ([^"\\] | "\\" (["\\/bfnrt] | "u" [0-9a-fA-F] [0-9a-fA-F] [0-9a-fA-F] [0-9a-fA-F]))* "\""
number ::= "-"? ([0-9] | [1-9] [0-9]*) ("." [0-9]+)? ([eE] [-+]? [0-9]+)?
ws ::= [ \t\n]*
"""

def load_grammar_safely():
    try:
        return LlamaGrammar.from_string(AMINA_GRAMMAR_STR)
    except Exception as e:
        logger.error(f"❌ GRAMMAR COMPILATION FAILED: {e}")
        return None

# Initialize Grammar Once
GRAMMAR = load_grammar_safely()

class AsyncLlamaCPP:
    def __init__(self, model_path, n_ctx=32768, n_gpu_layers=-1, chat_format="chatml", temperature=1.0, repeat_penalty=1.05, frequency_penalty=0.0, system_prompt=None, verbose=False, flash_attn=True, n_batch=2048, type_k=None, type_v=None):
        self.lock = asyncio.Lock()
        self.system_prompt = system_prompt

        logger.info(f"🧠 Initializing Llama Engine...")
        logger.info(f"   ► Path: {model_path}")
        logger.info(f"   ► Context: {n_ctx}")
        logger.info(f"   ► Flash Attention: {flash_attn}")
        logger.info(f"   ► Batch Size: {n_batch}")
        if type_k is not None or type_v is not None:
            logger.info(f"   ► KV Cache: type_k={type_k}, type_v={type_v}")

        kv_kwargs = {}
        if type_k is not None:
            kv_kwargs["type_k"] = type_k
        if type_v is not None:
            kv_kwargs["type_v"] = type_v

        try:
            self.model = Llama(
                model_path=model_path,
                n_gpu_layers=n_gpu_layers,
                n_ctx=n_ctx,
                n_batch=n_batch,
                chat_format=chat_format,
                flash_attn=flash_attn,
                verbose=verbose,
                **kv_kwargs
            )
            self.model_path = model_path
            self.model_name = os.path.basename(model_path)
            self.temperature = temperature
            self.repeat_penalty = repeat_penalty
            self.frequency_penalty = frequency_penalty
            self.chat_format = chat_format
            logger.info(f"Brain Loaded Successfully: {self.model_name} (format={chat_format})")
        except Exception as e:
            logger.critical(f"❌ FATAL: Could not load model: {e}")
            raise e

    def _check_model_health(self):
        """Verify the underlying model is usable (not corrupted by CUDA errors)."""
        if self.model is None:
            raise RuntimeError("Brain model is not loaded")
        if getattr(self.model, 'tokenizer_', 'MISSING') is None:
            raise RuntimeError("Brain model tokenizer is corrupted (likely CUDA error) — restart required")

    # --- HELPER: ENSURE SYSTEM PROMPT ---
    def _inject_system_prompt(self, messages):
        """Ensures the persona is always the first message without mutating global state."""
        if not self.system_prompt:
            return messages

        # 🚨 Deep copy prevents polluting the orchestrator's shared history
        msgs = copy.deepcopy(messages)

        if not msgs:
            msgs = [{"role": "system", "content": self.system_prompt}]
        elif msgs[0]['role'] != 'system':
            msgs.insert(0, {"role": "system", "content": self.system_prompt})
        else:
            if self.system_prompt not in msgs[0]['content']:
                msgs[0]['content'] = self.system_prompt + "\n\n" + msgs[0]['content']

        # Gemma models don't support role='system' — fold into first user message
        if self.chat_format == "gemma":
            msgs = self._fold_system_into_user(msgs)

        return msgs

    def _fold_system_into_user(self, messages):
        """Convert system messages to user message prefixes for models that don't support system role."""
        result = []
        pending_system = []
        for msg in messages:
            if msg["role"] == "system":
                pending_system.append(msg["content"])
            else:
                if pending_system and msg["role"] == "user":
                    # Prepend accumulated system content to the user message
                    msg = dict(msg)
                    msg["content"] = "\n\n".join(pending_system) + "\n\n" + msg["content"]
                    pending_system = []
                elif pending_system:
                    # Insert as a synthetic user message before non-user messages
                    result.append({"role": "user", "content": "\n\n".join(pending_system)})
                    pending_system = []
                result.append(msg)
        # If only system messages remain (no user message follows), add as user message
        if pending_system:
            result.append({"role": "user", "content": "\n\n".join(pending_system)})
        return result

    # --- PATH 1: STREAMING CHAT ---
    async def stream_chat(self, messages, inject_persona=True, max_tokens=None, temperature=None):
        if inject_persona:
            messages = self._inject_system_prompt(messages)
        elif self.chat_format == "gemma":
            messages = self._fold_system_into_user(copy.deepcopy(messages))

        async with self.lock:
            self._check_model_health()
            loop = asyncio.get_running_loop()
            token_queue = asyncio.Queue()
            stop_event = threading.Event()
            temp = temperature if temperature is not None else self.temperature

            def _run_stream():
                try:
                    kwargs = {
                        "messages": messages,
                        "stream": True,
                        "temperature": temp,
                        "top_p": 0.9,
                        "min_p": 0.1,
                        "repeat_penalty": self.repeat_penalty,
                        "frequency_penalty": self.frequency_penalty,
                    }
                    if max_tokens is not None:
                        kwargs["max_tokens"] = max_tokens
                    stream = self.model.create_chat_completion(**kwargs)
                    for chunk in stream:
                        if stop_event.is_set(): break
                        delta = chunk['choices'][0]['delta']
                        if 'content' in delta:
                            loop.call_soon_threadsafe(token_queue.put_nowait, delta['content'])
                    loop.call_soon_threadsafe(token_queue.put_nowait, None) 
                except Exception as e:
                    logger.error(f"Stream Error: {e}")
                    loop.call_soon_threadsafe(token_queue.put_nowait, None)

            t = threading.Thread(target=_run_stream, daemon=True)
            t.start()

            try:
                while True:
                    token = await token_queue.get()
                    if token is None: break
                    yield token
            except asyncio.CancelledError:
                stop_event.set()
                raise

    # --- PATH 2: JSON TOOL PATH ---
    async def chat_json(self, messages):
        # ✅ UPDATED: Ensure persona is present even for JSON calls so she knows to use tools
        messages = self._inject_system_prompt(messages)

        async with self.lock:
            self._check_model_health()
            def _run():
                kwargs = {
                    "messages": messages,
                    "temperature": 0.2,
                    "repeat_penalty": self.repeat_penalty,
                    "frequency_penalty": self.frequency_penalty,
                    "max_tokens": 1024,
                }
                # Use grammar if available; fall back to response_format hint
                if GRAMMAR is not None:
                    kwargs["grammar"] = GRAMMAR
                else:
                    kwargs["response_format"] = {"type": "json_object"}

                return self.model.create_chat_completion(**kwargs)
            
            response = await asyncio.to_thread(_run)
            return response['choices'][0]['message']['content']

    # --- PATH 3: TEXT SUMMARY PATH ---
    async def chat_text(self, messages, inject_persona=True, max_tokens=1024):
        if inject_persona:
            messages = self._inject_system_prompt(messages)
        elif self.chat_format == "gemma":
            messages = self._fold_system_into_user(copy.deepcopy(messages))
        async with self.lock:
            self._check_model_health()
            def _run():
                return self.model.create_chat_completion(
                    messages=messages,
                    temperature=0.6,
                    repeat_penalty=self.repeat_penalty,
                    frequency_penalty=self.frequency_penalty,
                    top_p=0.9,
                    min_p=0.1,
                    max_tokens=max_tokens
                )
            response = await asyncio.to_thread(_run)
            content = response['choices'][0]['message']['content']
            content = strip_llm_thinking(content)
            return content.strip()