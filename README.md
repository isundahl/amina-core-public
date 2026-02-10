# Amina Core

> **Local, Multi-Modal, Asynchronous AI Assistant**

Amina is a "Jarvis-class" voice assistant designed for low-latency interaction on local hardware. Unlike standard chatbots, Amina operates on a hybrid asynchronous event loop, allowing her to listen, think, and manage tasks in parallel without blocking.

She features a "Tri-Store" memory architecture for long-term recall and a "Fast Pass" decision engine to minimize voice latency.

---

## 🧠 Core Architecture

Amina moves away from the standard Request-Response cycle to a continuous **Event Loop**:

* **The Brain (Ollama/llama.cpp):** Runs purely as an inference engine. It outputs structured JSON plans, not just text.
* **The Ears (Microphone thread):** A non-blocking listener using `faster-whisper` and WebRTC VAD.
* **The Heartbeats:** Background async tasks that poll the **Scheduler** (5s) and **Email** (60s) continuously.
* **The Output Router:** Intelligently dispatches responses to TTS (Voice), WebSocket (UI Cards), or SMTP (Email Reply) based on context.

### 🧩 Memory System (Tri-Store)
1.  **Short-Term:** Ring buffer of the last 15 turns for immediate context.
2.  **Episodic (The Journal):** Infinite append-only log. Older conversations are summarized into narrative "diary entries" and retrieved via keyword search.
3.  **Semantic (The Profile):** Key-Value store for permanent facts ("User prefers Red over Blue"). Updates are self-correcting via conflict resolution prompts.

---

## ⚡ Features

* **Fast Pass Latency:** The LLM generates a spoken reply *simultaneously* with tool execution logic. She speaks "I'm on it" instantly while the heavy tool runs in the background.
* **Asynchronous Tools:**
    * **Scheduler:** Natural language task management ("Remind me to check the render in 10 mins").
    * **Email:** IMAP/SMTP integration that drafts replies based on your tone.
    * **Web Search:** DuckDuckGo integration for real-time information.
* **Self-Correction:** If a tool fails (e.g., invalid date format), Amina catches the error and verbally corrects herself.
* **Privacy First:** 100% Local. No data leaves the machine except for specific Email/Web requests.

---

# Qwen3 TTS Engine - Implementation Details

**Status:** Operational
**Hardware:** RTX 5090

## Critical Configuration
If you need to reinstall or move this project, adhere to these rules:

1. **Flash Attention is OFF:** Windows cannot load the `flash_attn_2_cuda.dll` correctly with current Nightly PyTorch. 
   **Solution:** Always initialize the model with `attn_implementation="eager"`.

2. **Import Strategy:**
   The `qwen_tts` folder behaves like a package but has relative import issues if treated as a top-level script.
   **Solution:** Always append `os.path.join(ROOT, 'src')` to `sys.path` before importing.

3. **Voice Consistency:**
   Voices are defined by a specific `seed` + `instruct` string. 
   These are saved in `amina-core/voices/*.json`.
   To generate a new voice, run `python voice_lab.py`.

## 🛠️ Installation

### Prerequisites
* Python 3.10+
* [Ollama](https://ollama.ai/) running locally (Port 11434).
* **System Dependencies:** `ffmpeg` (for audio processing).

### Setup
1.  Clone the repository:
    ```bash
    git clone [https://github.com/yourusername/amina-core.git](https://github.com/yourusername/amina-core.git)
    cd amina-core
    ```

2.  Create a virtual environment:
    ```bash
    python -m venv venv
    source venv/bin/activate  # or venv\Scripts\activate on Windows
    ```

3.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```

4.  Configure Environment:
    Create a `.env` file in the root directory:
    ```ini
    EMAIL_ACCOUNT=your_email@gmail.com
    EMAIL_PASSWORD=your_app_password
    ALLOWED_SENDERS=your_email@gmail.com
    ```

---

## 🚀 Usage

Start the core service with the desired flags:

**1. Full Voice Mode (Default)**
Activates Microphone, TTS, and all background services.
```bash
python src/main_service.py