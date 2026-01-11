import asyncio
import sys
import os
import logging
import json
import aiohttp
import argparse

# Path setup
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.inputs.microphone import MicrophoneListener
from src.outputs.tts_engine import TTSEngine
from src.interface.server import app, push_card
from src.outputs.router import OutputRouter
from src.tools.scheduler import AsyncScheduler 
from src.tools.email_interface import EmailInterface
from src.tools.web_search import WebSearch
from src.memory.memory_manager import AsyncMemoryManager # <--- NEW IMPORT

# === CONFIG ===
WAKE_WORD = "amina"
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "amina"
USER_ID = "Ian" # Default user profile

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Amina.Main")

# Global Container
deps = {}
# Runtime Flags
FLAGS = {
    "audio": True,
    "services": True,
    "text_loop": False
}

class AsyncOllamaClient:
    async def chat(self, messages, json_mode=False):
        prompt = ""
        for m in messages:
            prompt += f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n"
        prompt += "<|im_start|>assistant\n"
        
        payload = {
            "model": MODEL_NAME,
            "prompt": prompt,
            "stream": False,
            "options": {"num_ctx": 8192, "temperature": 0.3 if json_mode else 0.7}
        }
        if json_mode: payload["format"] = "json"

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(OLLAMA_URL, json=payload) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data['response']
                    return "{}"
        except Exception as e:
            logger.error(f"Client Error: {e}")
            return "{}"

# === PROMPTS ===
BASE_SYSTEM_PROMPT = """You are Amina. Authoritative, feminine, concise.
Analyze the input. Output JSON ONLY.
Fields: "tool" (schedule|search|email|none), "args" {}, "reply" (string).
"""

async def execute_brain_cycle(input_text: str, source: str = "voice", metadata: dict = None):
    """Core Logic Pipeline with Memory Injection."""
    logger.info(f"🧠 Processing ({source}): {input_text}")
    
    # 1. RETRIEVE MEMORY
    # We fetch the user's profile and recent history
    context_str = await deps['memory'].get_context(USER_ID, current_input=input_text)
    
    # 2. CONSTRUCT SYSTEM PROMPT
    # We inject the memory context into the prompt
    system_prompt = f"""{BASE_SYSTEM_PROMPT}

CONTEXT:
{context_str}
"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": input_text}
    ]
    
    # 3. FAST PASS DECISION
    raw_response = await deps['brain'].chat(messages, json_mode=True)
    
    try:
        plan = json.loads(raw_response)
    except json.JSONDecodeError:
        plan = {"tool": "none", "reply": "Processing error."}

    tool_name = plan.get("tool", "none")
    tool_args = plan.get("args", {})
    reply_text = plan.get("reply", "")

    # 4. IMMEDIATE OUTPUT
    if reply_text:
        await deps['router'].dispatch(reply_text, mode=source, metadata=metadata)
        # SAVE MEMORY (Fast Pass)
        await deps['memory'].add_turn(USER_ID, input_text, reply_text)

    # 5. TOOL EXECUTION
    if tool_name == "none": return

    elif tool_name == "schedule":
        if FLAGS["services"]:
            res = await deps['scheduler'].add_task(tool_args.get('subject'), tool_args.get('time'), task_type=tool_args.get('type', 'reminder'))
            if res.lower().startswith("error"):
                await deps['router'].dispatch(f"Correction: {res}", mode=source, metadata=metadata)
        else:
            await deps['router'].dispatch("Scheduler is disabled.", mode=source, metadata=metadata)

    elif tool_name in ["search", "email"]:
        tool_result = ""
        if tool_name == "search":
             if not reply_text:
                await deps['router'].dispatch("One moment...", mode=source, metadata=metadata)
             tool_result = await deps['web'].search(tool_args.get('query')) # Only say filler if we haven't spoken yet
        elif tool_name == "email":
             if FLAGS["services"]:
                 tool_result = deps['email'].fetch_unread()
             else:
                 tool_result = "Email service is disabled."

        # 6. SUMMARY PASS (If tool was used)
        summary_prompt = f"Input: {input_text}\nResult: {tool_result}\nSummarize."
        
        # We append the tool result to the message history so the Brain sees the flow
        messages.append({"role": "assistant", "content": raw_response})
        messages.append({"role": "system", "content": summary_prompt})
        
        final_answer = await deps['brain'].chat(messages)
        
        await deps['router'].dispatch(final_answer, mode=source, metadata=metadata)
        
        # SAVE MEMORY (Summary Pass)
        # We only save the final summary, not the intermediate tool steps, to keep memory clean
        await deps['memory'].add_turn(USER_ID, f"Action: {tool_name}", final_answer)

# === BACKGROUND TASKS ===

async def scheduler_heartbeat():
    logger.info("💓 Scheduler Heartbeat started.")
    while True:
        try:
            due_tasks = await deps['scheduler'].poll()
            for task in due_tasks:
                await execute_brain_cycle(f"[SYSTEM] Task Due: {task['subject']}", source="scheduler")
        except Exception:
            pass
        await asyncio.sleep(5)

async def email_heartbeat():
    logger.info("📧 Email Heartbeat started.")
    loop = asyncio.get_running_loop()
    while True:
        try:
            # We check if email service is enabled in flags before running
            if FLAGS["services"]:
                emails = await loop.run_in_executor(None, deps['email'].fetch_unread)
                for e in emails:
                    meta = {"sender_email": e['from'], "subject": f"Re: {e['subject']}"}
                    trigger = f"[EMAIL] From: {e['from']}\nBody: {e['body']}\nDraft reply."
                    await execute_brain_cycle(trigger, source="email", metadata=meta)
        except Exception:
            pass
        await asyncio.sleep(60)

# === INPUT LOOPS ===

def mic_loop_sync():
    """Blocking Mic Listener."""
    logger.info("👂 Microphone listening...")
    loop = asyncio.get_event_loop()
    mic = deps['mic']
    for user_text in mic.listen_utterances():
        if user_text and WAKE_WORD in user_text.lower():
            asyncio.run_coroutine_threadsafe(execute_brain_cycle(user_text, source="voice"), loop)

async def console_input_loop():
    """Async Console Listener for Text Mode."""
    logger.info("⌨️ Console Chat ready. Type message and hit Enter.")
    loop = asyncio.get_running_loop()
    while True:
        text = await loop.run_in_executor(None, input, "You: ")
        if text.lower() in ["exit", "quit"]:
            break
        await execute_brain_cycle(text, source="text")

async def run_amina():
    print(f"🚀 Starting Amina | Audio: {FLAGS['audio']} | Services: {FLAGS['services']} | Text: {FLAGS['text_loop']}")

    # 1. Core Deps
    deps['brain'] = AsyncOllamaClient()
    deps['web'] = WebSearch()
    deps['email'] = EmailInterface() 
    deps['scheduler'] = AsyncScheduler()
    
    # 2. Init Memory (Inject Brain)
    deps['memory'] = AsyncMemoryManager(deps['brain']) # <--- Initialize Memory

    # 3. Output Router Setup
    if FLAGS['audio']:
        tts = TTSEngine() 
    else:
        class DummyTTS: 
            def speak(self, text): pass
        tts = DummyTTS()

    deps['router'] = OutputRouter(tts, deps['email'])

    # 4. Start Tasks
    tasks = []
    
    if FLAGS['services']:
        tasks.append(asyncio.create_task(scheduler_heartbeat()))
        tasks.append(asyncio.create_task(email_heartbeat()))

    if FLAGS['audio']:
        deps['mic'] = MicrophoneListener()
        loop = asyncio.get_running_loop()
        tasks.append(loop.run_in_executor(None, mic_loop_sync))
    
    if FLAGS['text_loop']:
        tasks.append(asyncio.create_task(console_input_loop()))

    if tasks:
        await asyncio.gather(*tasks)

if __name__ == "__main__":
    import uvicorn
    
    parser = argparse.ArgumentParser(description="Amina Core Service")
    parser.add_argument("--text", action="store_true", help="Enable console text chat")
    parser.add_argument("--no-audio", action="store_true", help="Disable Microphone and TTS")
    parser.add_argument("--no-services", action="store_true", help="Disable Scheduler and Email polling")
    
    args = parser.parse_args()
    
    if args.text: FLAGS['text_loop'] = True
    if args.no_audio: FLAGS['audio'] = False
    if args.no_services: FLAGS['services'] = False

    @app.on_event("startup")
    async def start_services():
        asyncio.create_task(run_amina())

    uvicorn.run(app, host="0.0.0.0", port=8000)