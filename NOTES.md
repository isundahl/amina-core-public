# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

INFO:Amina.Main:🌙 Amina started in BACKGROUND mode. Web UI accessible. Awaiting authorization...
INFO:Amina.Main:Mic producer not started (STT disabled). Login via web UI only.
🔒 SYSTEM LOCKED: Awaiting Authorization...
INFO:Amina.ServiceManager:Scheduler Heartbeat started.
INFO:Amina.ServiceManager:Telegram receive loop started.
ERROR:Amina.Telegram:Telegram poll error: Timed out

What happened here? Should Telegram being timing out like that? (DONE)

ANSWER: Completely normal. The poll uses timeout=0 (non-blocking), but Telegram's API
server occasionally responds slowly, causing the underlying HTTP client to time out.
The loop catches it, logs, and immediately retries — no messages are lost and Amina
keeps running. The only issue was that it logged at ERROR level (alarming but harmless).
Fixed: now logs at WARNING with message "Telegram poll: temporary error, retrying (...)".
You'll see fewer red lines in the log.

I upgraded all those packages you asked to upgrade:

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade fastapi
Requirement already satisfied: fastapi in .\venv\Lib\site-packages (0.135.3)
Collecting fastapi
  Downloading fastapi-0.136.3-py3-none-any.whl.metadata (27 kB)
Requirement already satisfied: starlette>=0.46.0 in .\venv\Lib\site-packages (from fastapi) (0.52.1)
Requirement already satisfied: pydantic>=2.9.0 in .\venv\Lib\site-packages (from fastapi) (2.12.5)
Requirement already satisfied: typing-extensions>=4.8.0 in .\venv\Lib\site-packages (from fastapi) (4.15.0)
Requirement already satisfied: typing-inspection>=0.4.2 in .\venv\Lib\site-packages (from fastapi) (0.4.2)
Requirement already satisfied: annotated-doc>=0.0.2 in .\venv\Lib\site-packages (from fastapi) (0.0.4)
Requirement already satisfied: annotated-types>=0.6.0 in .\venv\Lib\site-packages (from pydantic>=2.9.0->fastapi) (0.7.0)
Requirement already satisfied: pydantic-core==2.41.5 in .\venv\Lib\site-packages (from pydantic>=2.9.0->fastapi) (2.41.5)
Requirement already satisfied: anyio<5,>=3.6.2 in .\venv\Lib\site-packages (from starlette>=0.46.0->fastapi) (4.13.0)
Requirement already satisfied: idna>=2.8 in .\venv\Lib\site-packages (from anyio<5,>=3.6.2->starlette>=0.46.0->fastapi) (3.11)
Downloading fastapi-0.136.3-py3-none-any.whl (117 kB)
Installing collected packages: fastapi
  Attempting uninstall: fastapi
    Found existing installation: fastapi 0.135.3
    Uninstalling fastapi-0.135.3:
      Successfully uninstalled fastapi-0.135.3
Successfully installed fastapi-0.136.3

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade aiohttp
Requirement already satisfied: aiohttp in .\venv\Lib\site-packages (3.13.3)
Collecting aiohttp
  Downloading aiohttp-3.13.5-cp313-cp313-win_amd64.whl.metadata (8.4 kB)
Requirement already satisfied: aiohappyeyeballs>=2.5.0 in .\venv\Lib\site-packages (from aiohttp) (2.6.1)
Requirement already satisfied: aiosignal>=1.4.0 in .\venv\Lib\site-packages (from aiohttp) (1.4.0)
Requirement already satisfied: attrs>=17.3.0 in .\venv\Lib\site-packages (from aiohttp) (25.4.0)
Requirement already satisfied: frozenlist>=1.1.1 in .\venv\Lib\site-packages (from aiohttp) (1.8.0)
Requirement already satisfied: multidict<7.0,>=4.5 in .\venv\Lib\site-packages (from aiohttp) (6.7.1)
Requirement already satisfied: propcache>=0.2.0 in .\venv\Lib\site-packages (from aiohttp) (0.4.1)
Requirement already satisfied: yarl<2.0,>=1.17.0 in .\venv\Lib\site-packages (from aiohttp) (1.22.0)
Requirement already satisfied: idna>=2.0 in .\venv\Lib\site-packages (from yarl<2.0,>=1.17.0->aiohttp) (3.11)
Downloading aiohttp-3.13.5-cp313-cp313-win_amd64.whl (458 kB)
Installing collected packages: aiohttp
  Attempting uninstall: aiohttp
    Found existing installation: aiohttp 3.13.3
    Uninstalling aiohttp-3.13.3:
      Successfully uninstalled aiohttp-3.13.3
Successfully installed aiohttp-3.13.5

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade accelerate
Requirement already satisfied: accelerate in .\venv\Lib\site-packages (1.12.0)
Collecting accelerate
  Using cached accelerate-1.13.0-py3-none-any.whl.metadata (19 kB)
Requirement already satisfied: numpy>=1.17 in .\venv\Lib\site-packages (from accelerate) (2.3.2)
Requirement already satisfied: packaging>=20.0 in .\venv\Lib\site-packages (from accelerate) (26.1)
Requirement already satisfied: psutil in .\venv\Lib\site-packages (from accelerate) (7.2.2)
Requirement already satisfied: pyyaml in .\venv\Lib\site-packages (from accelerate) (6.0.3)
Requirement already satisfied: torch>=2.0.0 in .\venv\Lib\site-packages (from accelerate) (2.12.0.dev20260411+cu130)
Requirement already satisfied: huggingface_hub>=0.21.0 in .\venv\Lib\site-packages (from accelerate) (0.36.2)
Requirement already satisfied: safetensors>=0.4.3 in .\venv\Lib\site-packages (from accelerate) (0.7.0)
Requirement already satisfied: filelock in .\venv\Lib\site-packages (from huggingface_hub>=0.21.0->accelerate) (3.28.0)
Requirement already satisfied: fsspec>=2023.5.0 in .\venv\Lib\site-packages (from huggingface_hub>=0.21.0->accelerate) (2026.3.0)
Requirement already satisfied: requests in .\venv\Lib\site-packages (from huggingface_hub>=0.21.0->accelerate) (2.33.1)
Requirement already satisfied: tqdm>=4.42.1 in .\venv\Lib\site-packages (from huggingface_hub>=0.21.0->accelerate) (4.67.3)
Requirement already satisfied: typing-extensions>=3.7.4.3 in .\venv\Lib\site-packages (from huggingface_hub>=0.21.0->accelerate) (4.15.0)
Requirement already satisfied: setuptools<82 in .\venv\Lib\site-packages (from torch>=2.0.0->accelerate) (78.1.0)
Requirement already satisfied: sympy>=1.13.3 in .\venv\Lib\site-packages (from torch>=2.0.0->accelerate) (1.14.0)
Requirement already satisfied: networkx>=2.5.1 in .\venv\Lib\site-packages (from torch>=2.0.0->accelerate) (3.6.1)
Requirement already satisfied: jinja2 in .\venv\Lib\site-packages (from torch>=2.0.0->accelerate) (3.1.6)
Requirement already satisfied: mpmath<1.4,>=1.1.0 in .\venv\Lib\site-packages (from sympy>=1.13.3->torch>=2.0.0->accelerate) (1.3.0)
Requirement already satisfied: colorama in .\venv\Lib\site-packages (from tqdm>=4.42.1->huggingface_hub>=0.21.0->accelerate) (0.4.6)
Requirement already satisfied: MarkupSafe>=2.0 in .\venv\Lib\site-packages (from jinja2->torch>=2.0.0->accelerate) (3.0.3)
Requirement already satisfied: charset_normalizer<4,>=2 in .\venv\Lib\site-packages (from requests->huggingface_hub>=0.21.0->accelerate) (3.4.7)
Requirement already satisfied: idna<4,>=2.5 in .\venv\Lib\site-packages (from requests->huggingface_hub>=0.21.0->accelerate) (3.11)
Requirement already satisfied: urllib3<3,>=1.26 in .\venv\Lib\site-packages (from requests->huggingface_hub>=0.21.0->accelerate) (2.6.3)
Requirement already satisfied: certifi>=2023.5.7 in .\venv\Lib\site-packages (from requests->huggingface_hub>=0.21.0->accelerate) (2026.5.20)
Using cached accelerate-1.13.0-py3-none-any.whl (383 kB)
Installing collected packages: accelerate
  Attempting uninstall: accelerate
    Found existing installation: accelerate 1.12.0
    Uninstalling accelerate-1.12.0:
      Successfully uninstalled accelerate-1.12.0
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed. This behaviour is the source of the following dependency conflicts.
unsloth 2026.4.4 requires torch<2.11.0,>=2.4.0, but you have torch 2.12.0.dev20260411+cu130 which is incompatible.
unsloth-zoo 2026.4.6 requires torch<2.11.0,>=2.4.0, but you have torch 2.12.0.dev20260411+cu130 which is incompatible.
Successfully installed accelerate-1.13.0

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade cryptography
Requirement already satisfied: cryptography in .\venv\Lib\site-packages (46.0.6)
Collecting cryptography
  Downloading cryptography-48.0.0-cp311-abi3-win_amd64.whl.metadata (4.3 kB)
Requirement already satisfied: cffi>=2.0.0 in .\venv\Lib\site-packages (from cryptography) (2.0.0)
Requirement already satisfied: pycparser in .\venv\Lib\site-packages (from cffi>=2.0.0->cryptography) (3.0)
Downloading cryptography-48.0.0-cp311-abi3-win_amd64.whl (3.8 MB)
   ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 3.8/3.8 MB 26.5 MB/s  0:00:00
Installing collected packages: cryptography
  Attempting uninstall: cryptography
    Found existing installation: cryptography 46.0.6
    Uninstalling cryptography-46.0.6:
      Successfully uninstalled cryptography-46.0.6
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed. This behaviour is the source of the following dependency conflicts.
azure-identity 1.25.3 requires msal>=1.35.1, which is not installed.
azure-identity 1.25.3 requires msal-extensions>=1.2.0, which is not installed.
Successfully installed cryptography-48.0.0

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade pydantic
Requirement already satisfied: pydantic in .\venv\Lib\site-packages (2.12.5)
Collecting pydantic
  Downloading pydantic-2.13.4-py3-none-any.whl.metadata (109 kB)
Requirement already satisfied: annotated-types>=0.6.0 in .\venv\Lib\site-packages (from pydantic) (0.7.0)
Collecting pydantic-core==2.46.4 (from pydantic)
  Downloading pydantic_core-2.46.4-cp313-cp313-win_amd64.whl.metadata (6.7 kB)
Requirement already satisfied: typing-extensions>=4.14.1 in .\venv\Lib\site-packages (from pydantic) (4.15.0)
Requirement already satisfied: typing-inspection>=0.4.2 in .\venv\Lib\site-packages (from pydantic) (0.4.2)
Downloading pydantic-2.13.4-py3-none-any.whl (472 kB)
Downloading pydantic_core-2.46.4-cp313-cp313-win_amd64.whl (2.1 MB)
   ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 2.1/2.1 MB 31.5 MB/s  0:00:00
Installing collected packages: pydantic-core, pydantic
  Attempting uninstall: pydantic-core
    Found existing installation: pydantic_core 2.41.5
    Uninstalling pydantic_core-2.41.5:
      Successfully uninstalled pydantic_core-2.41.5
  Attempting uninstall: pydantic
    Found existing installation: pydantic 2.12.5
    Uninstalling pydantic-2.12.5:
      Successfully uninstalled pydantic-2.12.5
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed. This behaviour is the source of the following dependency conflicts.
paddlex 3.4.3 requires aistudio-sdk>=0.3.5, which is not installed.
nv-one-logger-pytorch-lightning-integration 2.3.1 requires setuptools>=79.0.0, but you have setuptools 78.1.0 which is incompatible.
openai 1.3.5 requires anyio<4,>=3.5.0, but you have anyio 4.13.0 which is incompatible.
paddlex 3.4.3 requires PyYAML==6.0.2, but you have pyyaml 6.0.3 which is incompatible.
unsloth 2026.4.4 requires torch<2.11.0,>=2.4.0, but you have torch 2.12.0.dev20260411+cu130 which is incompatible.
Successfully installed pydantic-2.13.4 pydantic-core-2.46.4

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade uvicorn
Requirement already satisfied: uvicorn in .\venv\Lib\site-packages (0.44.0)
Collecting uvicorn
  Downloading uvicorn-0.48.0-py3-none-any.whl.metadata (6.7 kB)
Requirement already satisfied: click>=7.0 in .\venv\Lib\site-packages (from uvicorn) (8.3.2)
Requirement already satisfied: h11>=0.8 in .\venv\Lib\site-packages (from uvicorn) (0.16.0)
Requirement already satisfied: colorama in .\venv\Lib\site-packages (from click>=7.0->uvicorn) (0.4.6)
Downloading uvicorn-0.48.0-py3-none-any.whl (71 kB)
Installing collected packages: uvicorn
  Attempting uninstall: uvicorn
    Found existing installation: uvicorn 0.44.0
    Uninstalling uvicorn-0.44.0:
      Successfully uninstalled uvicorn-0.44.0
Successfully installed uvicorn-0.48.0

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade requests
Requirement already satisfied: requests in .\venv\Lib\site-packages (2.33.1)
WARNING: Cache entry deserialization failed, entry ignored
Collecting requests
  Using cached requests-2.34.2-py3-none-any.whl.metadata (4.8 kB)
Requirement already satisfied: charset_normalizer<4,>=2 in .\venv\Lib\site-packages (from requests) (3.4.7)
Requirement already satisfied: idna<4,>=2.5 in .\venv\Lib\site-packages (from requests) (3.11)
Requirement already satisfied: urllib3<3,>=1.26 in .\venv\Lib\site-packages (from requests) (2.6.3)
Requirement already satisfied: certifi>=2023.5.7 in .\venv\Lib\site-packages (from requests) (2026.5.20)
Using cached requests-2.34.2-py3-none-any.whl (73 kB)
Installing collected packages: requests
  Attempting uninstall: requests
    Found existing installation: requests 2.33.1
    Uninstalling requests-2.33.1:
      Successfully uninstalled requests-2.33.1
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed. This behaviour is the source of the following dependency conflicts.
azure-identity 1.25.3 requires msal>=1.35.1, which is not installed.
azure-identity 1.25.3 requires msal-extensions>=1.2.0, which is not installed.
csvw 3.7.0 requires rdflib, which is not installed.
csvw 3.7.0 requires uritemplate>=3.0.0, which is not installed.
paddlex 3.4.3 requires aistudio-sdk>=0.3.5, which is not installed.
datasets 4.3.0 requires fsspec[http]<=2025.9.0,>=2023.1.0, but you have fsspec 2026.3.0 which is incompatible.
llama-cpp-scripts 0.0.0 requires numpy<2.0.0,>=1.25.0, but you have numpy 2.3.2 which is incompatible.
nemo-toolkit 2.6.2 requires fsspec==2024.12.0, but you have fsspec 2026.3.0 which is incompatible.
nemo-toolkit 2.6.2 requires protobuf~=5.29.5, but you have protobuf 4.25.9 which is incompatible.
paddlex 3.4.3 requires PyYAML==6.0.2, but you have pyyaml 6.0.3 which is incompatible.
unsloth 2026.4.4 requires torch<2.11.0,>=2.4.0, but you have torch 2.12.0.dev20260411+cu130 which is incompatible.
unsloth-zoo 2026.4.6 requires torch<2.11.0,>=2.4.0, but you have torch 2.12.0.dev20260411+cu130 which is incompatible.
Successfully installed requests-2.34.2

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade ddgs
Requirement already satisfied: ddgs in .\venv\Lib\site-packages (9.14.2)
Collecting ddgs
  Downloading ddgs-9.14.4-py3-none-any.whl.metadata (20 kB)
Requirement already satisfied: click>=8.1.8 in .\venv\Lib\site-packages (from ddgs) (8.3.2)
Requirement already satisfied: primp>=1.2.3 in .\venv\Lib\site-packages (from ddgs) (1.2.3)
Requirement already satisfied: lxml>=4.9.4 in .\venv\Lib\site-packages (from ddgs) (6.0.2)
Requirement already satisfied: httpx>=0.28.1 in .\venv\Lib\site-packages (from httpx[brotli,http2,socks]>=0.28.1->ddgs) (0.28.1)
WARNING: Cache entry deserialization failed, entry ignored
Collecting fake-useragent>=2.2.0 (from ddgs)
  Using cached fake_useragent-2.2.0-py3-none-any.whl.metadata (17 kB)
Requirement already satisfied: colorama in .\venv\Lib\site-packages (from click>=8.1.8->ddgs) (0.4.6)
Requirement already satisfied: anyio in .\venv\Lib\site-packages (from httpx>=0.28.1->httpx[brotli,http2,socks]>=0.28.1->ddgs) (4.13.0)
Requirement already satisfied: certifi in .\venv\Lib\site-packages (from httpx>=0.28.1->httpx[brotli,http2,socks]>=0.28.1->ddgs) (2026.5.20)
Requirement already satisfied: httpcore==1.* in .\venv\Lib\site-packages (from httpx>=0.28.1->httpx[brotli,http2,socks]>=0.28.1->ddgs) (1.0.9)
Requirement already satisfied: idna in .\venv\Lib\site-packages (from httpx>=0.28.1->httpx[brotli,http2,socks]>=0.28.1->ddgs) (3.11)
Requirement already satisfied: h11>=0.16 in .\venv\Lib\site-packages (from httpcore==1.*->httpx>=0.28.1->httpx[brotli,http2,socks]>=0.28.1->ddgs) (0.16.0)
Requirement already satisfied: brotli in .\venv\Lib\site-packages (from httpx[brotli,http2,socks]>=0.28.1->ddgs) (1.2.0)
WARNING: Cache entry deserialization failed, entry ignored
Collecting h2<5,>=3 (from httpx[brotli,http2,socks]>=0.28.1->ddgs)
  Using cached h2-4.3.0-py3-none-any.whl.metadata (5.1 kB)
WARNING: Cache entry deserialization failed, entry ignored
Collecting socksio==1.* (from httpx[brotli,http2,socks]>=0.28.1->ddgs)
  Using cached socksio-1.0.0-py3-none-any.whl.metadata (6.1 kB)
WARNING: Cache entry deserialization failed, entry ignored
Collecting hyperframe<7,>=6.1 (from h2<5,>=3->httpx[brotli,http2,socks]>=0.28.1->ddgs)
  Using cached hyperframe-6.1.0-py3-none-any.whl.metadata (4.3 kB)
WARNING: Cache entry deserialization failed, entry ignored
Collecting hpack<5,>=4.1 (from h2<5,>=3->httpx[brotli,http2,socks]>=0.28.1->ddgs)
  Using cached hpack-4.1.0-py3-none-any.whl.metadata (4.6 kB)
Downloading ddgs-9.14.4-py3-none-any.whl (70 kB)
Using cached fake_useragent-2.2.0-py3-none-any.whl (161 kB)
Using cached h2-4.3.0-py3-none-any.whl (61 kB)
Using cached hpack-4.1.0-py3-none-any.whl (34 kB)
Using cached hyperframe-6.1.0-py3-none-any.whl (13 kB)
Using cached socksio-1.0.0-py3-none-any.whl (12 kB)
Installing collected packages: socksio, hyperframe, hpack, fake-useragent, h2, ddgs
  Attempting uninstall: ddgs
    Found existing installation: ddgs 9.14.2
    Uninstalling ddgs-9.14.2:
      Successfully uninstalled ddgs-9.14.2
Successfully installed ddgs-9.14.4 fake-useragent-2.2.0 h2-4.3.0 hpack-4.1.0 hyperframe-6.1.0 socksio-1.0.0

I created the public repo, but there are a lot of files I don't want shared between the public and private repos. For example, the omni voices_config.json. Perhaps we need to make an example file with like 5 of the voices from the ear dataset along with it. We can commit those as like a starter for the voice module.

Our notes shouldn't be committed into a public branch. Any Claude files. Like our Claude md, NOTES, DAILY_REVIEW, claude-review-daily.bat.

We have to audit more to ensure we aren't pushing private files to the public branch. How do we make sure those aren't committed? Like a gitignore for the public branch only? (DONE)

SOLUTION IMPLEMENTED (pub00001 Phase 17):
1. models/OmniVoice/voices_config.example.json — sanitized starter with 5 ears speakers
   (amina placeholder voice, no private WAVs or transcripts)
2. .gitignore.public — lists all private files that must be excluded from public branch
   (NOTES.md, DAILY_REVIEW.md, CLAUDE.md, .claude/, claude-daily-review.bat, ian/amina WAVs,
   voices_config.json itself)
3. scripts/sync_public.bat — Windows batch script to sync main → public branch.
   It: creates a fresh public branch from main, removes tracked private files,
   replaces voices_config.json with the example, merges .gitignore.public into .gitignore,
   commits, and pushes to the "public" git remote.

SETUP: One-time remote setup before running sync_public.bat:
   git remote add public <your-public-github-repo-url>
Then run: scripts\sync_public.bat (from project root, on main branch)

Private files identified and excluded: NOTES.md, DAILY_REVIEW.md, CLAUDE.md, .claude/*,
scripts/claude-daily-review.bat, models/OmniVoice/amina_trimmed_reference.wav,
models/OmniVoice/ian_reference.wav, models/OmniVoice/voices_config.json