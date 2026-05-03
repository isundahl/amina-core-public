# Amina Core — Main Service Dockerfile
#
# Builds the FastAPI + brain + memory service.
# The CosyVoice TTS microservice uses Dockerfile.tts (Python 3.11, port 8999).
#
# Build args:
#   CUDA_ARCH  — CUDA compute capability target (default: 89 for Ada/RTX 4090)
#                Use 120 for RTX 5090 (Blackwell). The build will use PyTorch
#                nightly cu130 and compile llama-cpp-python for sm_120.
#
# NOTE: llama-cpp-python must be built from the JamePeng fork for full vision
# handler support (Gemma3, Qwen3-VL, etc.). The standard PyPI build is used
# here as a functional baseline — replace with the fork for production.

ARG CUDA_ARCH=89
# Use CUDA 12.8 base; RTX 5090 users should override with a CUDA 13.x image
# when official NVIDIA images become available for sm_120.
FROM nvidia/cuda:12.8.1-cudnn-devel-ubuntu22.04 AS base

ARG CUDA_ARCH
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUTF8=1
ENV KMP_DUPLICATE_LIB_OK=TRUE

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    software-properties-common \
    curl wget git \
    build-essential cmake ninja-build \
    ffmpeg \
    # portaudio for PyAudio (STT)
    libportaudio2 portaudio19-dev \
    # 7-zip for user data encryption (py7zr is the fallback but native is faster)
    p7zip-full \
    && add-apt-repository ppa:deadsnakes/ppa \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
    python3.13 python3.13-dev python3.13-venv \
    && rm -rf /var/lib/apt/lists/*

# Bootstrap pip for Python 3.13
RUN python3.13 -m ensurepip --upgrade && python3.13 -m pip install --upgrade pip

WORKDIR /app

# --- Python dependencies stage ---
FROM base AS deps

ARG CUDA_ARCH

# PyTorch: use nightly cu130 for sm_120 (Blackwell/RTX 5090), stable cu128 otherwise.
# The nightly build is required because sm_120 support is not in stable PyTorch as of 2026-05.
RUN if [ "${CUDA_ARCH}" = "120" ]; then \
        python3.13 -m pip install --pre torch torchvision torchaudio \
            --index-url https://download.pytorch.org/whl/nightly/cu130 \
            --no-cache-dir; \
    else \
        python3.13 -m pip install torch torchvision torchaudio \
            --index-url https://download.pytorch.org/whl/cu128 \
            --no-cache-dir; \
    fi

# Core service requirements (FastAPI, uvicorn, pydantic, sentence-transformers, etc.)
COPY requirements/core.txt requirements/core.txt
RUN python3.13 -m pip install -r requirements/core.txt --no-cache-dir

# Service-specific requirements (optional features — comment out to slim the image)
COPY requirements/scheduler.txt requirements/scheduler.txt
RUN python3.13 -m pip install -r requirements/scheduler.txt --no-cache-dir

COPY requirements/search.txt requirements/search.txt
RUN python3.13 -m pip install -r requirements/search.txt --no-cache-dir

COPY requirements/music.txt requirements/music.txt
RUN python3.13 -m pip install -r requirements/music.txt --no-cache-dir

COPY requirements/vision.txt requirements/vision.txt
RUN python3.13 -m pip install -r requirements/vision.txt --no-cache-dir

COPY requirements/stt.txt requirements/stt.txt
RUN python3.13 -m pip install -r requirements/stt.txt --no-cache-dir

COPY requirements/encryption.txt requirements/encryption.txt
RUN python3.13 -m pip install -r requirements/encryption.txt --no-cache-dir

COPY requirements/atmosphere.txt requirements/atmosphere.txt
RUN python3.13 -m pip install -r requirements/atmosphere.txt --no-cache-dir

COPY requirements/comfyui.txt requirements/comfyui.txt
RUN python3.13 -m pip install -r requirements/comfyui.txt --no-cache-dir

# TTS client only — the server runs in amina-tts container
COPY requirements/tts.txt requirements/tts.txt
RUN python3.13 -m pip install -r requirements/tts.txt --no-cache-dir

# llama-cpp-python: compile with CUDA support for the target architecture.
# IMPORTANT: For full vision handler support (Gemma3, Qwen3-VL, Qwen3.5, etc.)
# replace this with the JamePeng fork: https://github.com/JamePeng/llama-cpp-python
# The standard fork below is a functional baseline for text-only inference.
RUN CMAKE_ARGS="-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES=${CUDA_ARCH}" \
    python3.13 -m pip install llama-cpp-python --no-cache-dir

# --- Application stage ---
FROM deps AS app

# Copy source (exclude models/, data/, .env via .dockerignore)
COPY src/ src/
COPY scripts/cosyvoice_server.py scripts/cosyvoice_server.py

# Default port
EXPOSE 8000

# models/ and data/ are expected as bind mounts (see docker-compose.yml)
# The .env file is also mounted at runtime — never bake secrets into the image.

CMD ["python3.13", "src/main_service.py"]
