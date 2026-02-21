import asyncio
import sys
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import logging
import json
import aiohttp
import argparse
import time
import psutil
import random
import signal
import threading
import re
from enum import Enum

# Path setup
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.brain.llm_client import AsyncLlamaCPP
from src.brain.orchestrator import background_tool_processor
from src.brain.service_manager import ServiceManager
from src.inputs.microphone import MicrophoneListener
from src.inputs.microphone import USER_IS_SPEAKING
from src.inputs.speaker_id import SpeakerVerifier
from src.interface.server import app, push_card
from src.outputs.router import OutputRouter
from src.tools.email_interface import EmailInterface
from src.tools.scheduler import AsyncScheduler
from src.tools.atmosphere import manager as atmosphere
from src.tools.music_player import MusicPlayer
from src.tools.playlist_manager import PlaylistManager
from src.tools.vision import VisionSystem
from src.tools.vision_watcher import VisionWatcher
from src.tools.web_search import WebSearch
from src.tools.cloudflare import ensure_tunnel_running
from src.memory.memory_manager import AsyncMemoryManager
from src.outputs.tts_engine import TTSEngine

INPUT_QUEUE = asyncio.Queue()

# Update to v13.1
CUDA_PATH = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin"
if os.path.exists(CUDA_PATH):
    os.environ["PATH"] += os.pathsep + CUDA_PATH
    print(f"✅ Injected CUDA Path: {CUDA_PATH}")
# -------------------

# === SERVICE STATE ===
class ServiceState(Enum):
    BACKGROUND = "background"  # Server alive, brain NOT loaded, mic sleeping
    ACTIVE = "active"          # Fully operational — brain loaded, mic listening
    IDLE = "idle"              # Transitioning to background (timeout reached)

IDLE_TIMEOUT = 3600  # 1 hour of no interaction → transition to background

# === CONFIG ===
WAKE_WORDS = ["amina", "i mean"]
USER_ID = "Ian"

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
LAST_INTERACTION = 0
CONVERSATION_TIMEOUT = 10
_service_state = ServiceState.BACKGROUND

INPUT_INTERCEPTOR = None

def get_service_state() -> str:
    return _service_state.value
    
# === PROMPTS (Restored Full Version) ===
CHAT_SYSTEM_PROMPT = """
You are Amina. You are an advanced AI helper. Speak in the first person (1-2 sentences).

CRITICAL RULE FOR TOOL USAGE:
You only have access to 7 external tools: Music, Web Search, Email, Lighting, Composer, Image Generation, and Playlist.
- If the user asks you to use one of these external tools, AGREE to do it and append the exact string [TOOL] to the very end of your response.
- For ALL other inputs (general conversation, answering questions, or system checks like "can you hear me"), just chat normally. Do NOT use the tag.
- If you ask the user a clarifying question (e.g., asking for BPM, Key, or Style), you MUST NOT output a [TOOL] call in the same response. You must wait for the user's answer before triggering the tool.

PLAYLIST MODES:
When the user asks for a playlist, there are two modes:
1. "Library playlist" — picks songs from the user's existing music collection.
2. "Generated playlist" — composes brand new AI-generated songs (requires Composer to be running).
If the user's intent is clear (e.g., "generate original songs", "make new beats"), proceed with [TOOL].
If ambiguous (e.g., "make me a playlist"), briefly ask: would they like songs from their library or brand new AI-composed tracks? Do NOT use [TOOL] until they answer.

Example 1 (External Action):
User: "Play some Armin van Buuren."
Amina: "I'd love to. Let me queue that up for you. [TOOL]"

Example 2 (Internal Chat):
User: "Amina, can you hear me?"
Amina: "Loud and clear, Ian."
"""

def is_vpn_active():
    """Checks if Surfshark is running."""
    for proc in psutil.process_iter(['name']):
        if 'surfshark' in proc.info['name'].lower():
            return True
    return False

async def execute_brain_cycle(input_text: str, source: str = "voice", metadata: dict = None):
    global LAST_INTERACTION
    LAST_INTERACTION = time.time() 
    logger.info(f"🧠 MASTER CYCLE ({source}): {input_text}")
    
    if 'router' in deps:
        deps['router'].set_mode(source)
    
    # 1. LOCAL COMMAND INTERCEPTS
    text_lower = input_text.lower()
    if "stop listening" in text_lower or "go to sleep" in text_lower:
        await deps['router'].dispatch("Deactivating microphone.", mode=source)
        if 'mic' in deps: deps['mic'].stop()
        return

    if "go to background" in text_lower or "enter background" in text_lower:
        await deps['router'].dispatch("Transitioning to background mode. I'll be here when you need me.", mode=source)
        await transition_to_background()
        return

    if "enable vision" in text_lower:
        await deps['service_manager'].manage_service("vision", "enable", source)
        return

    # 2. RETRIEVE MEMORY CONTEXT
    try:
        # Timeout after 2 seconds. If memory hangs, we skip it and keep talking.
        context_str = await asyncio.wait_for(
            deps['memory'].get_context(USER_ID, current_input=input_text), 
            timeout=2.0
        )
    except asyncio.TimeoutError:
        logger.warning("⚠️ Memory retrieval timed out. Proceeding without context.")
        context_str = ""
    except Exception as e:
        logger.error(f"⚠️ Memory Error: {e}")
        context_str = ""
    
    # --- DYNAMIC SYSTEM STATUS ---
    active_systems = []
    if 'vision' in deps: active_systems.append("Vision (Camera Active)")
    if 'tasks' in deps and 'scheduler' in deps['tasks']: active_systems.append("Scheduler (Background Monitoring)")
    if 'tasks' in deps and 'email' in deps['tasks']: active_systems.append("Email (Fetch Active)")
    if 'music' in deps: active_systems.append("Music Player (Ready)")
    if deps.get('tunnel_active'): active_systems.append("Cloudflare Tunnel (External Access)")
    if deps.get('image_gen'): active_systems.append("Image Generator (Ready)")
    watcher = deps.get('vision_watcher')
    if watcher and watcher.running: active_systems.append(f"Vision Watcher ({watcher.mode.capitalize()}, {watcher.source})")

    system_status_block = f"ACTIVE SYSTEMS: {', '.join(active_systems) if active_systems else 'None (Minimal Mode)'}"
    # -----------------------------

    # --- DEV CONTEXT (tickets + recent review) ---
    dev_context = ""
    try:
        tickets_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'tickets.json')
        if os.path.exists(tickets_path):
            with open(tickets_path, 'r') as f:
                tickets = json.load(f)
            open_tickets = [t for t in tickets if t.get('status') in ('open', 'in-progress')]
            if open_tickets:
                dev_context = "Dev Tickets: " + "; ".join(
                    f"{t['title']} ({t['status']})" for t in open_tickets[:3]
                )
    except Exception:
        pass
    # -----------------------------

    # Update context string to include status
    user_block = f"System Status: [{system_status_block}]"
    if dev_context:
        user_block += f"\n{dev_context}"
    user_block += f"\nContext:\n{context_str}\n\nUser Input: {input_text}"

    chat_messages = [
        {"role": "system", "content": CHAT_SYSTEM_PROMPT}, 
        {"role": "user", "content": user_block}
    ]

    # 3. STREAM THE RESPONSE (The "Fast Lane" Logic)
    start_time = time.time()
    chunk_start_time = time.time()
    first_token_time = None 
    full_buffer = "" # Holds the complete response for memory/tools
    sentence_buffer = "" # Holds chunks for Kokoro TTS

    print("\n[GLM] ", end="", flush=True)    

    try:
        # Stream directly using our new universal method
        async for token in deps['brain'].stream_chat(chat_messages):
            if not first_token_time:
                first_token_time = time.time()
                logger.info(f"⏱️ TTFT: {first_token_time - start_time:.3f}s")

            print(token, end="", flush=True)
            full_buffer += token
            sentence_buffer += token

            # Send completed sentences to TTS instantly
            if any(p in token for p in ".!?"):
                clean_chunk = sentence_buffer.replace("[TOOL]", "").strip()
                if len(clean_chunk) > 10:
                    sentence_time = time.time() - chunk_start_time
                    logger.info(f"⏱️ Sentence processed: {sentence_time:.3f}s")
                    
                    if source == "voice":
                        # Local PC Speakers
                        if 'mic' in deps: 
                            deps['mic'].last_amina_speech = (deps['mic'].last_amina_speech or "") + " " + clean_chunk
                        deps['router'].tts.speak_stream(clean_chunk)
                
                    elif source == "web_voice":
                        wav_data = await asyncio.to_thread(deps['router'].tts.generate_audio_bytes, clean_chunk)
                            
                        # 2. Push to the Web Client (Using the existing function in server.py)
                        from src.interface.server import push_audio_chunk
                        if wav_data:
                            await push_audio_chunk(wav_data)

                    elif source == "text":
                        pass
                    
                    sentence_buffer = "" 
                    chunk_start_time = time.time()

    except Exception as e: logger.error(f"❌ STREAM ERROR: {e}")

    # === LOGIC FIX: Force Intent BEFORE Normalization ===
    
    # 1. Explicit Intent Check (The Override)
    intent_keywords = ["make me a song", "tool", "generate", "create a", "look at", "lights", "look up", "watch me", "watch my", "draw", "make me an image", "make me a picture", "generate a playlist", "make me a playlist"]
    input_lower = input_text.lower()
    if any(k in input_lower for k in intent_keywords):
        if "[tool]" not in full_buffer.lower():
            # Check if it's a tool-triggering intent (not just general conversation)
            is_tool_intent = (
                "composer" in input_lower or "song" in input_lower
                or "playlist" in input_lower
                or "image" in input_lower or "picture" in input_lower or "draw" in input_lower
                or "lights" in input_lower or "look up" in input_lower or "look at" in input_lower
                or "watch me" in input_lower or "watch my" in input_lower
            )
            if is_tool_intent:
                logger.info("🔧 Explicit Intent Detected: Forcing [TOOL] tag.")
                full_buffer += " [TOOL]"
    
    # 2. Capture and Normalize (Now it sees the forced tag!)
    raw_content = full_buffer.strip()
    norm = "".join(raw_content.lower().split())
    
    # 3. Trigger List
    valid_tags = ["[music]", "[tool]", "[atmosphere]", "[search]", "[schedule]", "[vision]", "[lighting]", "[watch]"]
    
    # 4. The Execution Logic
    try:
        # Check if any valid tag exists in the normalized string
        trigger_tag = next((t for t in valid_tags if t in norm), None)
        
        if trigger_tag:
            logger.info(f"🎯 TRIGGER MATCHED: {trigger_tag}")
            asyncio.ensure_future(
                asyncio.shield(
                    background_tool_processor(input_text, full_buffer, source, deps)
                )
            )
            logger.info("🚀 Orchestrator task dispatched to background.")
        else:
            logger.info(f"ℹ️ No match found. Norm: '{norm[-15:]}'")

    except Exception as e:
        logger.error(f"❌ CRITICAL ERROR in Trigger Logic: {e}")
    
    # 4. Clean Reply & Archive
    tag_pattern = r"(?i)\[\s*(music|tool|atmosphere|search|schedule|vision|lighting)\s*\]"
    clean_reply = re.sub(tag_pattern, "", full_buffer).strip()
    # Strip fenced JSON code blocks that the LLM emits after [TOOL] tags
    clean_reply = re.sub(r'```(?:json)?\s*\{.*?\}\s*```', '', clean_reply, flags=re.DOTALL).strip()
    clean_reply = re.sub(r'```(?:json)?\s*.*?```', '', clean_reply, flags=re.DOTALL).strip()

    # 5. Output to Chat UI (Double Speak Fix)
    # We already spoke via streaming. Do NOT dispatch as 'voice' again.
    if source == "voice":
        # Manually update the visual card (Connects to 'Amina Cards')
        await push_card("Amina", [f"🗣️ {clean_reply}"])
        # Manually update the chat log (Connects to 'Chat Window')
        await deps['router'].dispatch(clean_reply, mode="text")
    else:
        # For non-voice inputs (text/silent), we DO want dispatch to handle it
        await deps['router'].dispatch(clean_reply, mode=source)

    # 6. Archive to Memory
    asyncio.create_task(deps['memory'].add_turn(USER_ID, input_text, clean_reply))

    # 5. CLEANUP
    while not deps['router'].tts.audio_queue.empty() or getattr(deps['router'].tts, 'is_playing', False):
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.5)

def get_welcome_message(user_name):
    """
    Returns a custom system prompt to guide Amina's first greeting.
    You can randomize this or add time-of-day logic later.
    """
    # Dynamic time of day check
    hour = time.localtime().tm_hour
    time_greeting = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    
    return (
        f"System: The user {user_name} has just logged in. "
        f"The time is {time_greeting}. "
        f"Greet {user_name} warmly but very briefly (max 1 sentence). "
    )

async def transition_to_background():
    """Unload brain and heavy resources, keep server alive."""
    global _service_state
    if _service_state == ServiceState.BACKGROUND:
        return

    logger.info("🌙 Transitioning to BACKGROUND state...")
    _service_state = ServiceState.BACKGROUND

    # Unload brain (frees ~4GB VRAM)
    if 'brain' in deps:
        del deps['brain']
        # Force garbage collection + CUDA cache clear to actually free VRAM
        import gc
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
                logger.info("🧠 Brain unloaded, CUDA cache cleared.")
            else:
                logger.info("🧠 Brain unloaded.")
        except ImportError:
            logger.info("🧠 Brain unloaded.")

    # Stop mic listener
    if 'mic' in deps:
        try:
            deps['mic'].stop()
        except Exception:
            pass
        logger.info("🎤 Microphone stopped.")

    # Stop vision watcher if running
    watcher = deps.get('vision_watcher')
    if watcher and watcher.running:
        await watcher.stop()
        logger.info("👁️ Vision watcher stopped.")

    # Clear current user — requires re-auth to go active
    from src.interface.server import set_current_user, set_service_state_hook
    set_current_user(None)
    deps['current_user_id'] = None
    set_service_state_hook(_service_state.value)

    # Create fresh mic for auth listening in background
    deps['mic'] = MicrophoneListener()
    deps['mic'].last_amina_speech = ""
    loop = asyncio.get_running_loop()
    threading.Thread(target=mic_producer_thread, args=(loop,), daemon=True).start()

    logger.info("🌙 BACKGROUND state active. Server and web UI remain accessible.")


async def transition_to_active(user: str, source: str = "voice"):
    """Load brain, start mic, fully activate."""
    global _service_state, LAST_INTERACTION
    if _service_state == ServiceState.ACTIVE:
        return

    logger.info(f"☀️ Transitioning to ACTIVE state for {user}...")
    _service_state = ServiceState.ACTIVE
    LAST_INTERACTION = time.time()

    from src.interface.server import set_current_user, set_memory_manager, set_service_state_hook
    deps['current_user_id'] = user
    set_current_user(user)
    set_service_state_hook(_service_state.value)

    # Activate speaker gate
    verifier = deps.get('speaker_verifier')
    if verifier and verifier.enrolled:
        verifier.set_active_user(user)
        deps['mic'].speaker_verifier = verifier

    # Load personality (custom or default) from data/personality_{user}.txt
    from src.interface.server import _load_personality
    personality_text = _load_personality(user)
    # Inject the current user's name if not already present
    if user.lower() not in personality_text.lower():
        amina_system_prompt = f"Your current user is {user}.\n\n{personality_text}"
    else:
        amina_system_prompt = personality_text

    model_path = r"C:\Users\Ian\Desktop\amina-core\models\maginum-cydoms-24b.gguf"

    for attempt in range(3):
        try:
            deps['brain'] = AsyncLlamaCPP(
                model_path=model_path,
                chat_format="chatml",
                n_ctx=32768,
                n_gpu_layers=99,
                system_prompt=amina_system_prompt,
                verbose=False,
                temperature=1.0
            )
            break
        except (ValueError, RuntimeError) as e:
            if attempt < 2:
                logger.warning(f"⚠️ Brain load attempt {attempt + 1} failed: {e}. Retrying after VRAM cleanup...")
                import gc
                gc.collect()
                try:
                    import torch
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                        torch.cuda.synchronize()
                except ImportError:
                    pass
                await asyncio.sleep(2)
            else:
                raise

    # Load/switch memory
    deps['memory'] = AsyncMemoryManager(deps['brain'])
    await deps['memory'].switch_user(user)
    set_memory_manager(deps['memory'])
    deps['web'] = WebSearch()
    deps['vision_watcher'] = VisionWatcher(deps['memory'])

    # Mic is already running from background state (feeds INPUT_QUEUE for auth)
    if 'mic' in deps:
        deps['mic'].last_amina_speech = ""

    logger.info("☀️ ACTIVE state ready.")


async def idle_timeout_watcher():
    """Background task: checks if system has been idle for IDLE_TIMEOUT seconds."""
    global _service_state
    while True:
        await asyncio.sleep(60)  # Check every minute
        if _service_state != ServiceState.ACTIVE:
            continue
        idle_seconds = time.time() - LAST_INTERACTION
        if idle_seconds >= IDLE_TIMEOUT:
            logger.info(f"⏰ Idle timeout reached ({idle_seconds:.0f}s). Transitioning to background.")
            # Notify user before going to background (if router available)
            if 'router' in deps:
                try:
                    await deps['router'].dispatch(
                        "No activity detected for an hour. Going to background mode.", mode="text"
                    )
                except Exception:
                    pass
            await transition_to_background()


async def console_input_loop():
    logger.info("⌨️ Console Chat ready.")
    loop = asyncio.get_running_loop()
    while True:
        text = await loop.run_in_executor(None, input, "You: ")
        if text.lower() in ["exit", "quit"]: break
        await execute_brain_cycle(text, source="text")
        
def mic_producer_thread(loop):
    """Reads from blocking mic, pushes to the async INPUT_QUEUE."""
    mic = deps['mic']
    for text_chunk in mic.listen_utterances():
        if not text_chunk: continue
        
        # --- RESTORED LOGIC ---
        # No "Hard Cut". We rely on this filter to ignore her own voice.
        if hasattr(mic, 'last_amina_speech') and mic.last_amina_speech:
             # Normalize both to prevent casing mismatches
             if text_chunk.lower() in mic.last_amina_speech.lower(): 
                 continue
        
        # Push to main loop
        asyncio.run_coroutine_threadsafe(INPUT_QUEUE.put((text_chunk, "voice")), loop)
        
async def run_amina():
    global _service_state

    # 1. Hardware Initialization (lightweight — no brain yet)
    deps['mic'] = MicrophoneListener()
    deps['music'] = MusicPlayer()
    deps['playlist'] = PlaylistManager(deps['music'])
    deps['mic'].last_amina_speech = ""
    deps['speaker_verifier'] = SpeakerVerifier()

    deps['input_interceptor'] = None
    def set_interceptor(func):
        deps['input_interceptor'] = func
        logger.info(f"🔗 Interceptor Hook Registered: {func.__name__}")
    deps['set_interceptor'] = set_interceptor

    tts = TTSEngine()
    deps['router'] = OutputRouter(tts, None, music_player=deps['music'])

    # 2. Security Registry (JSON Persistence)
    REGISTRY_FILE = "user_registry.json"

    if os.path.exists(REGISTRY_FILE):
        try:
            with open(REGISTRY_FILE, "r") as f:
                deps['user_registry'] = json.load(f)
            logger.info(f"🔑 Loaded User Registry from {REGISTRY_FILE}")
        except Exception as e:
            logger.error(f"❌ Failed to load registry: {e}")
            deps['user_registry'] = {}
    else:
        logger.warning("⚠️ No registry file found. Creating default.")
        deps['user_registry'] = {}

    if not deps.get('user_registry'):
        deps['user_registry'] = {
            "Ian": ["code", "821"],
            "Maia": ["silly", "bunny"],
            "Admin": ["override", "alpha", "admin", "midnight"],
            "Default": ["default", "1"]
        }
        with open(REGISTRY_FILE, "w") as f:
            json.dump(deps['user_registry'], f, indent=4)

    # 3. Initialize Service Manager
    service_mgr = ServiceManager(deps, deps['router'], FLAGS)
    deps['service_manager'] = service_mgr

    # 4. Link web server hooks
    from src.interface.server import set_input_queue, set_transcriber, set_memory_manager, set_current_user, set_service_state_hook
    set_input_queue(INPUT_QUEUE)

    async def bridge_web_audio(filename):
        text = await asyncio.to_thread(deps['mic'].transcribe_file, filename)
        if text:
            print(f"🌍 Web Input: {text}")
        return text

    set_transcriber(bridge_web_audio)

    # --- CLOUDFLARE TUNNEL CHECK ---
    tunnel_ok = await ensure_tunnel_running()
    deps['tunnel_active'] = tunnel_ok
    if tunnel_ok:
        logger.info("☁️ External access via Cloudflare tunnel is active.")
    else:
        logger.warning("☁️ Cloudflare tunnel not available. Local access only.")

    # 5. Start idle timeout watcher
    asyncio.create_task(idle_timeout_watcher())

    # === MAIN STATE LOOP ===
    # Amina starts in BACKGROUND. Auth transitions to ACTIVE. Idle timeout returns to BACKGROUND.
    _service_state = ServiceState.BACKGROUND
    set_service_state_hook(_service_state.value)
    logger.info("🌙 Amina started in BACKGROUND mode. Web UI accessible. Awaiting authorization...")

    # Start mic producer (needed for auth via voice)
    loop = asyncio.get_running_loop()
    threading.Thread(target=mic_producer_thread, args=(loop,), daemon=True).start()

    print(f"🔒 SYSTEM LOCKED: Awaiting Authorization...")

    while True:
        # --- AUTH GATE (Background → Active) ---
        if _service_state == ServiceState.BACKGROUND:
            text_input, source = await INPUT_QUEUE.get()
            clean = text_input.lower()

            # Check auth keywords
            authenticated_user = None
            for user, keywords in deps['user_registry'].items():
                if all(k in clean for k in keywords):
                    authenticated_user = user
                    break

            if not authenticated_user:
                continue  # Not authorized, keep waiting

            # Transition to active
            msg = f"Access Granted. Welcome, {authenticated_user}."
            if source == "voice" and 'mic' in deps:
                deps['mic'].last_amina_speech = msg
            await deps['router'].dispatch(msg, mode=source)

            await transition_to_active(authenticated_user, source)

            # Welcome message
            welcome_prompt = get_welcome_message(authenticated_user)
            await execute_brain_cycle(welcome_prompt, source=source)
            logger.info("🟢 Main Loop Active (Voice + Text)")
            continue

        # --- ACTIVE MODE: Normal operation ---
        if _service_state != ServiceState.ACTIVE:
            await asyncio.sleep(0.5)
            continue

        text_input, source = await INPUT_QUEUE.get()
        clean_lower = text_input.lower()

        # --- A. INTERCEPTOR CHECK ---
        if deps.get('input_interceptor'):
            interceptor = deps['input_interceptor']
            try:
                if asyncio.iscoroutinefunction(interceptor):
                    response = await interceptor(text_input)
                else:
                    response = interceptor(text_input)

                deps['input_interceptor'] = None
                if response: await deps['router'].dispatch(response, mode=source)
            except Exception as e:
                logger.error(f"Interceptor Error: {e}")
                deps['input_interceptor'] = None
            continue

        # --- B. SERVICE COMMANDS ---
        if "launch " in clean_lower or "start " in clean_lower:
             active = await service_mgr.handle_activation_request(clean_lower)
             if active:
                 await deps['router'].dispatch(f"Initializing {', '.join(active)}.", mode=source)
                 continue

        if "stop " in clean_lower or "disable " in clean_lower:
             if "watch" in clean_lower:
                 watcher = deps.get('vision_watcher')
                 if watcher:
                     await watcher.stop()
                     await deps['router'].dispatch("Vision watcher stopped.", mode=source)
                     continue
             target = next((s for s in ["vision", "email", "scheduler"] if s in clean_lower), None)
             if target:
                 await service_mgr.manage_service(target, "disable")
                 await deps['router'].dispatch(f"Stopping {target}.", mode=source)
                 continue

        # --- C. WAKE WORD & EXECUTION ---
        should_process = (source == "text")  # Always process text

        if source == "voice":
            is_active_context = (time.time() - LAST_INTERACTION) < CONVERSATION_TIMEOUT
            has_wake_word = any(alias in clean_lower for alias in WAKE_WORDS)
            if is_active_context or has_wake_word:
                should_process = True

        if should_process:
            if deps['router'].tts.is_playing: deps['router'].tts.flush()

            # Clear the old speech buffer now that we have confirmed new user input
            if 'mic' in deps: deps['mic'].last_amina_speech = ""

            await execute_brain_cycle(text_input, source=source)

if __name__ == "__main__":
    import uvicorn
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", action="store_true")
    parser.add_argument("--no-audio", action="store_true")
    parser.add_argument("--no-services", action="store_true")
    args = parser.parse_args()
    
    if args.text: FLAGS['text_loop'] = True
    if args.no_audio: FLAGS['audio'] = False
    if args.no_services: FLAGS['services'] = False
    
    # 1. OS-Level Intercept: Bypasses Python's GIL and Audio Drivers
    def nuclear_exit(signum, frame):
        print("\n🛑 FATAL INTERRUPT DETECTED. SEVERING PROCESS...")
        os._exit(0)
        
    signal.signal(signal.SIGINT, nuclear_exit)

    @app.on_event("startup")
    async def start(): asyncio.create_task(run_amina())

    uvicorn.run(app, host="0.0.0.0", port=8000)