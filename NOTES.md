# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

- **Test pruning**: Ian wants fewer tests, better organized. Currently at 1049. Could consolidate HTML feature tests into parameterized tests, but need to be careful not to lose coverage.

- **Public fork**: Ian wants to create a public version. Would need a separate repo with modular service structure. (DONE — recurring ticket pub00001 created with 8-step plan)

Let's make this another reoccuring ticket. We would need like 5-10 steps of this. First I'd like to optimize our branch, because we wanted a microservice / containerized model. Any code duplication that is found can be cleaned up too. The only think we wouldn't fork over to the public repo is any personal stuff.


(DONE) I was unable to load the microphone: — Fixed: added CUDA 13.1 toolkit to os.add_dll_directory() in cuda_compat.py. Python 3.13 ignores PATH for DLL lookup, needs explicit registration.

INFO:     127.0.0.1:62004 - "POST /api/service/stt HTTP/1.1" 500 Internal Server Error
ERROR:    Exception in ASGI application
Traceback (most recent call last):
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torch\_ops.py", line 1503, in load_library
    ctypes.CDLL(path)
    ~~~~~~~~~~~^^^^^^
  File "C:\Users\Ian\AppData\Local\Programs\Python\Python313\Lib\ctypes\__init__.py", line 361, in __init__
    self._handle = self._load_library(name, mode, handle, winmode)
                   ~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\Ian\AppData\Local\Programs\Python\Python313\Lib\ctypes\__init__.py", line 379, in _load_library
    return _LoadLibrary(self._name, winmode)
FileNotFoundError: Could not find module 'C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torchaudio\lib\libtorchaudio.pyd' (or one of its dependencies). Try using the full path with constructor syntax.

The above exception was the direct cause of the following exception:

Traceback (most recent call last):
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\uvicorn\protocols\http\httptools_impl.py", line 416, in run_asgi
    result = await app(  # type: ignore[func-returns-value]
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        self.scope, self.receive, self.send
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    )
    ^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\uvicorn\middleware\proxy_headers.py", line 60, in __call__
    return await self.app(scope, receive, send)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\fastapi\applications.py", line 1160, in __call__
    await super().__call__(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\applications.py", line 107, in __call__
    await self.middleware_stack(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\middleware\errors.py", line 186, in __call__
    raise exc
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\middleware\errors.py", line 164, in __call__
    await self.app(scope, receive, _send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\middleware\cors.py", line 95, in __call__
    await self.simple_response(scope, receive, send, request_headers=headers)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\middleware\cors.py", line 153, in simple_response
    await self.app(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\middleware\exceptions.py", line 63, in __call__
    await wrap_app_handling_exceptions(self.app, conn)(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\_exception_handler.py", line 53, in wrapped_app
    raise exc
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\_exception_handler.py", line 42, in wrapped_app
    await app(scope, receive, sender)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\fastapi\middleware\asyncexitstack.py", line 18, in __call__
    await self.app(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\routing.py", line 716, in __call__
    await self.middleware_stack(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\routing.py", line 736, in app
    await route.handle(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\routing.py", line 290, in handle
    await self.app(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\fastapi\routing.py", line 130, in app
    await wrap_app_handling_exceptions(app, request)(scope, receive, send)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\_exception_handler.py", line 53, in wrapped_app
    raise exc
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\starlette\_exception_handler.py", line 42, in wrapped_app
    await app(scope, receive, sender)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\fastapi\routing.py", line 116, in app
    response = await f(request)
               ^^^^^^^^^^^^^^^^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\fastapi\routing.py", line 670, in app
    raw_response = await run_endpoint_function(
                   ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    ...<3 lines>...
    )
    ^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\fastapi\routing.py", line 324, in run_endpoint_function
    return await dependant.call(**values)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\Ian\Desktop\amina-core\src\interface\server.py", line 577, in api_stt_toggle
    _deps['mic'] = MicrophoneListener()
                   ~~~~~~~~~~~~~~~~~~^^
  File "C:\Users\Ian\Desktop\amina-core\src\inputs\microphone.py", line 26, in __init__
    self.vad_model, _ = torch.hub.load(
                        ~~~~~~~~~~~~~~^
        repo_or_dir='snakers4/silero-vad',
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    ...<2 lines>...
        onnx=False # Use PyTorch native for simplicity
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    )
    ^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torch\hub.py", line 669, in load
    model = _load_local(repo_or_dir, model, *args, **kwargs)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torch\hub.py", line 699, in _load_local
    hub_module = _import_module(MODULE_HUBCONF, hubconf_path)
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torch\hub.py", line 118, in _import_module
    spec.loader.exec_module(module)
    ~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^
  File "<frozen importlib._bootstrap_external>", line 1023, in exec_module
  File "<frozen importlib._bootstrap>", line 488, in _call_with_frames_removed
  File "C:\Users\Ian/.cache\torch\hub\snakers4_silero-vad_master\hubconf.py", line 6, in <module>
    from silero_vad.utils_vad import (init_jit_model,
    ...<5 lines>...
                                      OnnxWrapper)
  File "C:\Users\Ian/.cache\torch\hub\snakers4_silero-vad_master\src\silero_vad\__init__.py", line 7, in <module>
    from silero_vad.model import load_silero_vad
  File "C:\Users\Ian/.cache\torch\hub\snakers4_silero-vad_master\src\silero_vad\model.py", line 1, in <module>
    from .utils_vad import init_jit_model, OnnxWrapper
  File "C:\Users\Ian/.cache\torch\hub\snakers4_silero-vad_master\src\silero_vad\utils_vad.py", line 2, in <module>
    import torchaudio
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torchaudio\__init__.py", line 7, in <module>
    from . import _extension  # noqa  # usort: skip
    ^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torchaudio\_extension\__init__.py", line 33, in <module>
    if not _load_lib("libtorchaudio"):
           ~~~~~~~~~^^^^^^^^^^^^^^^^^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torchaudio\_extension\utils.py", line 56, in _load_lib
    torch.ops.load_library(paths[0])
    ~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^
  File "C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torch\_ops.py", line 1505, in load_library
    raise OSError(f"Could not load this library: {path}") from e
OSError: Could not load this library: C:\Users\Ian\Desktop\amina-core\venv\Lib\site-packages\torchaudio\lib\libtorchaudio.pyd

(DONE) When you leave live, I'd like it to revert to your settings. — Fixed: vision.html now tracks which services it started. On page exit (pagehide), sends stop with persist:false to revert without changing saved settings.

(DONE) Also, make sure you can enable vision, STT, TTS, etc. from the chat. — Fixed: added "stt"/"speech to text" and "tts"/"text to speech"/"voice" keywords to handle_activation_request() and stop commands. "launch tts" or "start voice" starts CosyVoice; "stop tts"/"stop stt" stops them. For Amina auto-deciding: this works via the existing free_use_tools setting + tag-based dispatch. The chat system prompt already includes [WATCH] for vision. STT/TTS are infrastructure (not LLM tools) so they don't have tags — Amina can't auto-toggle them, which is correct since they're user-preference services.

(DONE) There is still a race condition on transition from background back to active: — Fixed: main loop now re-queues dropped input instead of discarding it. When idle_timeout transitions to BACKGROUND while INPUT_QUEUE.get() is blocking, the login passphrase was being dropped. Now it's put back in the queue for the AUTH GATE to process.

INFO:     127.0.0.1:50733 - "POST /api/auth/login HTTP/1.1" 200 OK
WARNING:Amina.Main:State changed to background while waiting on queue, dropping input
INFO:     127.0.0.1:61932 - "WebSocket /ws?session_token=5f74eb5d20fe45968b994c12df3a3426" [accepted]
INFO:     connection open

(DONE) The brain cannot load and I assume that warning is related, but either way the brain did not load. — Yes, the warning was the root cause. The login passphrase was being dropped, so auth never completed and brain never loaded.