import os
import asyncio
import logging
import threading
from llama_cpp import Llama, LlamaGrammar

logger = logging.getLogger("Amina.Brain")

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
    def __init__(self, model_path, n_ctx=2048, n_gpu_layers=-1, chat_format="chatml", temperature=0.7, system_prompt=None, verbose=False):
        self.lock = asyncio.Lock()
        self.system_prompt = system_prompt
        
        logger.info(f"🧠 Initializing Llama Engine...")
        logger.info(f"   ► Path: {model_path}")
        logger.info(f"   ► Context: {n_ctx}")
        
        try:
            self.model = Llama(
                model_path=model_path,
                n_gpu_layers=n_gpu_layers,
                n_ctx=n_ctx,
                chat_format=chat_format,
                verbose=verbose
            )
            self.temperature = temperature
            logger.info("✅ Brain Loaded Successfully.")
        except Exception as e:
            logger.critical(f"❌ FATAL: Could not load model: {e}")
            raise e

    # --- PATH 1: STREAMING CHAT ---
    async def stream_chat(self, messages):
        # Inject System Prompt Override if set
        if self.system_prompt and messages and messages[0]['role'] == 'system':
            messages[0]['content'] = self.system_prompt + "\n\n" + messages[0]['content']

        async with self.lock: 
            loop = asyncio.get_running_loop()
            token_queue = asyncio.Queue()
            stop_event = threading.Event()

            def _run_stream():
                try:
                    stream = self.model.create_chat_completion(
                        messages=messages,
                        stream=True,
                        temperature=self.temperature
                    )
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
                await asyncio.to_thread(t.join)
                raise

    # --- PATH 2: JSON TOOL PATH ---
    async def chat_json(self, messages):
        async with self.lock: 
            def _run():
                kwargs = {
                    "messages": messages,
                    "temperature": 0.2, 
                    "max_tokens": 512
                }
                if GRAMMAR is not None:
                    kwargs["grammar"] = GRAMMAR

                return self.model.create_chat_completion(**kwargs)
            
            response = await asyncio.to_thread(_run)
            return response['choices'][0]['message']['content']

    # --- PATH 3: TEXT SUMMARY PATH ---
    async def chat_text(self, messages):
        async with self.lock: 
            def _run():
                return self.model.create_chat_completion(
                    messages=messages,
                    temperature=0.3,
                    max_tokens=512
                )
            response = await asyncio.to_thread(_run)
            return response['choices'][0]['message']['content']