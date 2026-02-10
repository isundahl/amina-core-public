# Review - 2026-02-10 (First Review)

## Changes Made
- `src/main_service.py`: Removed unused imports (`requests`, `importlib`, `AsyncOpenAI`), dead `DummyTTS` class, unused `MODEL_NAME` variable, duplicate `set_input_queue()` call. Changed stream error `print()` to `logger.error()`.
- `src/outputs/router.py`: Removed unused `EmailInterface` import, fixed constructor type hint (`tts: None` -> `tts=None`), replaced bare `except:` with `except Exception:` + debug logging on duck/unduck, removed stale `pass` statement.
- `src/outputs/tts_engine.py`: Added logging to silent `except Exception: pass` in playback worker. (Also committed Ian's pre-existing TTS refactor to qwen_tts.Qwen3TTSModel.)
- `src/brain/hardware_monitor.py`: Replaced 2 bare `except:` with `except Exception:` + logging.
- `src/tools/atmosphere.py`: Replaced 3 bare `except:` with `except Exception:`.
- `src/tools/music_player.py`: Replaced ~10 bare `except:` with `except Exception:`, added logging to `_save_index` failure.
- `active_tasks.md`: Marked Vision tasks as complete (src/tools/vision.py exists), removed stale webrtcvad known issue, added TTS speaker name mismatch note.

## Issues Found (Not Fixed)
- **TTS speaker mismatch**: CLAUDE.md says speaker is "vivian" but `tts_engine.py:18` uses "serena". Needs Ian to confirm which is correct.
- **Hardcoded paths throughout**: CUDA path, music library path, Hue Bridge IP, OpenRGB path, model path, email servers - all hardcoded. Suggest centralizing to a `config.py` or `.env` in a future pass.
- **Default credentials in source** (`main_service.py:319-324`): Fallback user registry with passwords is in code. Should be removed or at minimum not committed (use registry file only).
- **Blocking file I/O in async context**: `server.py` WebSocket handler writes files synchronously. `memory_manager.py` has sync file reads. Should use `aiofiles` (already installed).
- **Race conditions in music_player.py**: `is_downloading`, `play_start_time` accessed from multiple threads without locks.
- **`requests` library used synchronously** in `atmosphere.py` Hue commands - OK for fire-and-forget with 0.1s timeout, but could block event loop if called from async context.

## Dependency Status
**Safe to upgrade (minor/patch):**
- aiofiles 24.1.0 -> 25.1.0
- babel 2.17.0 -> 2.18.0
- ctranslate2 4.6.3 -> 4.7.1
- grpcio 1.76.0 -> 1.78.0
- huggingface_hub 0.36.2 -> 1.4.1 (major - review changelog first)
- jiter 0.12.0 -> 0.13.0
- Markdown 3.10.1 -> 3.10.2
- MarkupSafe 3.0.2 -> 3.0.3
- opencv-python 4.13.0.90 -> 4.13.0.92
- setuptools 78.1.0 -> 82.0.0
- tomlkit 0.13.3 -> 0.14.0
- yt-dlp 2026.1.29 -> 2026.2.4

**DO NOT upgrade (per CLAUDE.md):**
- transformers 4.57.3 (pinned for qwen-tts)
- numpy 2.3.5 (must stay < 2.4 for numba)
- torch/torchvision/torchaudio (nightly cu130 pinned)

**Review before upgrading:**
- huggingface_hub 0.36.2 -> 1.4.1 (major version bump, check breaking changes)
- rfc3986 1.5.0 -> 2.0.0 (major bump)
- openai 2.16.0 -> 2.18.0 (unused import removed, but may be used elsewhere)

## Watch Items
- Qwen3-TTS 2-4s latency: Still an inherent autoregressive limitation. Monitor vLLM-Omni for potential online serving speedup.
- flash-attn sm_120 Windows wheels: Still unavailable. Would improve TTS inference speed.
- `requirements.txt` is flagged as outdated in CLAUDE.md - needs regeneration.
- git repo has "too many unreachable loose objects" - run `git gc --prune=now` when convenient.

## Suggested Next Steps
1. **Confirm TTS speaker**: "vivian" vs "serena" - update CLAUDE.md or tts_engine.py to match.
2. **Centralize config**: Move hardcoded paths/IPs to `.env` or a `config.py`.
3. **Upgrade yt-dlp**: Safe patch update (2026.1.29 -> 2026.2.4), fixes YouTube extraction bugs.
4. **Regenerate requirements.txt**: It's flagged as outdated. Run `pip freeze > requirements.txt`.
5. **Use aiofiles in server.py**: Replace sync file write in WebSocket handler with `async with aiofiles.open(...)`.
