# tests/test_workspace_v2.py
"""
Tests for Workspace V2 API endpoints and DJ intro creativity features.
"""
import pytest
import json
import sys
from unittest.mock import patch, MagicMock, AsyncMock

# Mock modules that server.py imports transitively
sys.modules.setdefault("llama_cpp", MagicMock())
sys.modules.setdefault("llama_cpp.llama_chat_format", MagicMock())


def _h(token):
    return {"x-session-token": token}


@pytest.fixture
def ws_client(tmp_path):
    """Create a test client with mocked deps for workspace endpoints."""
    import src.interface.server as server_mod
    from src.interface.server import app

    original_deps = server_mod._deps
    original_sessions = server_mod._workspace_sessions.copy()

    # Create session token
    token = server_mod.create_session("TestUser")

    # Mock brain
    mock_brain = MagicMock()
    mock_brain.chat_text = AsyncMock(return_value="1. Create HTML layout\n2. Add CSS styling\n3. Test the result")

    # Mock service manager
    mock_svc_mgr = MagicMock()
    mock_svc_mgr.manage_service = AsyncMock()

    server_mod._deps = {
        "brain": mock_brain,
        "service_manager": mock_svc_mgr,
        "composer": True,
        "image_gen": True,
    }

    from fastapi.testclient import TestClient
    client = TestClient(app)

    yield client, server_mod, token, mock_brain

    server_mod._deps = original_deps
    # Restore sessions in-place (dict is shared with routes.workspace module)
    server_mod._workspace_sessions.clear()
    server_mod._workspace_sessions.update(original_sessions)


# --- WORKSPACE PREFLIGHT ---

def test_workspace_preflight_returns_data(ws_client):
    client, server_mod, token, _ = ws_client
    res = client.get("/api/workspace/preflight", headers=_h(token))
    assert res.status_code == 200
    data = res.json()
    assert "current_model" in data
    assert "current_is_agentic" in data
    assert "agentic_models" in data
    assert "active_services" in data


def test_workspace_preflight_lists_active_services(ws_client):
    client, server_mod, token, _ = ws_client
    res = client.get("/api/workspace/preflight", headers=_h(token))
    data = res.json()
    # composer and image_gen are set in deps
    assert "composer" in data["active_services"]
    assert "image_gen" in data["active_services"]


def test_workspace_preflight_requires_auth(ws_client):
    client, _, _, _ = ws_client
    res = client.get("/api/workspace/preflight", headers=_h("bad-token"))
    data = res.json()
    assert "error" in data


# --- WORKSPACE DELOAD ---

def test_workspace_deload_services(ws_client):
    client, server_mod, token, _ = ws_client
    res = client.post(
        "/api/workspace/deload",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"services": ["composer", "image_gen"]})
    )
    assert res.status_code == 200
    data = res.json()
    assert "deloaded" in data


# --- WORKSPACE PLAN ---

def test_workspace_plan_generates_steps(ws_client):
    client, server_mod, token, _ = ws_client
    res = client.post(
        "/api/workspace/plan",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"task": "Build a landing page"})
    )
    assert res.status_code == 200
    data = res.json()
    assert "plan" in data
    assert len(data["plan"]) == 3
    assert data["plan"][0]["step"] == 1
    assert data["plan"][0]["status"] == "pending"
    assert "HTML" in data["plan"][0]["description"]


def test_workspace_plan_requires_task(ws_client):
    client, _, token, _ = ws_client
    res = client.post(
        "/api/workspace/plan",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"task": ""})
    )
    data = res.json()
    assert "error" in data


def test_workspace_plan_stores_session(ws_client):
    client, server_mod, token, _ = ws_client
    res = client.post(
        "/api/workspace/plan",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"task": "Build a todo app"})
    )
    data = res.json()
    assert "plan" in data
    # Session should be stored
    assert "TestUser" in server_mod._workspace_sessions
    assert server_mod._workspace_sessions["TestUser"]["state"] == "planned"


# --- WORKSPACE STOP ---

def test_workspace_stop_no_session(ws_client):
    client, server_mod, token, _ = ws_client
    # No session exists yet
    server_mod._workspace_sessions.pop("TestUser", None)
    res = client.post(
        "/api/workspace/stop",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({})
    )
    data = res.json()
    assert "error" in data


# --- BRAIN MODEL AGENTIC FLAG ---

def test_brain_models_include_agentic_flag(ws_client):
    client, server_mod, token, _ = ws_client
    from src.interface.server import list_brain_models
    models = list_brain_models()
    # All models should have the 'agentic' key
    for m in models:
        assert "agentic" in m


def test_agentic_models_set_exists():
    from src.interface.server import _AGENTIC_MODELS
    assert isinstance(_AGENTIC_MODELS, set)
    assert len(_AGENTIC_MODELS) > 0


# --- DJ INTRO CREATIVITY ---

def test_intro_creativity_guidance_faithful():
    from src.tools.playlist_manager import _get_intro_creativity_guidance
    guidance = _get_intro_creativity_guidance(1)
    assert "SIMPLE" in guidance or "straightforward" in guidance
    assert "Next up" in guidance


def test_intro_creativity_guidance_medium():
    from src.tools.playlist_manager import _get_intro_creativity_guidance
    guidance = _get_intro_creativity_guidance(2)
    assert "personality" in guidance.lower() or "flair" in guidance.lower()


def test_intro_creativity_guidance_creative():
    from src.tools.playlist_manager import _get_intro_creativity_guidance
    guidance = _get_intro_creativity_guidance(3)
    assert "BIG personality" in guidance or "poetic" in guidance.lower()


@pytest.mark.asyncio
async def test_generate_intro_for_track():
    from src.tools.playlist_manager import generate_intro_for_track
    mock_brain = MagicMock()
    mock_brain.chat_text = AsyncMock(return_value='"Let\'s vibe with this one."')
    result = await generate_intro_for_track(mock_brain, "Test Song", "Test Artist", 2)
    assert isinstance(result, str)
    assert len(result) > 0
    # Should strip surrounding quotes
    assert not result.startswith('"')


@pytest.mark.asyncio
async def test_generate_intro_fallback_on_error():
    from src.tools.playlist_manager import generate_intro_for_track
    mock_brain = MagicMock()
    mock_brain.chat_text = AsyncMock(side_effect=Exception("LLM down"))
    result = await generate_intro_for_track(mock_brain, "My Song", "My Artist", 1)
    assert "My Song" in result
    assert "My Artist" in result


def test_plan_tracklist_accepts_intro_creativity(ws_client):
    """Verify _plan_tracklist signature accepts intro_creativity parameter."""
    import inspect
    from src.tools.playlist_manager import PlaylistManager
    sig = inspect.signature(PlaylistManager._plan_tracklist)
    assert "intro_creativity" in sig.parameters


# --- REGENERATE INTRO ENDPOINT ---

def test_regenerate_intro_endpoint(ws_client):
    client, server_mod, token, mock_brain = ws_client
    mock_brain.chat_text = AsyncMock(return_value="This track hits different.")
    res = client.post(
        "/api/playlist/workshop/regenerate-intro",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({
            "track": {"title": "Night Drive", "artist": "Neon"},
            "intro_creativity": 3,
            "playlist_context": "synthwave vibes"
        })
    )
    assert res.status_code == 200
    data = res.json()
    assert "dj_intro" in data
    assert len(data["dj_intro"]) > 0


def test_regenerate_intro_requires_auth(ws_client):
    client, _, _, _ = ws_client
    res = client.post(
        "/api/playlist/workshop/regenerate-intro",
        headers={**_h("bad-token"), "Content-Type": "application/json"},
        content=json.dumps({"track": {"title": "X", "artist": "Y"}})
    )
    data = res.json()
    assert "error" in data


# --- WORKSPACE HTML ELEMENTS ---

def test_workspace_html_has_preflight(ws_client):
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    assert res.status_code == 200
    html = res.text
    assert "preflightPanel" in html
    assert "Pre-flight Check" in html
    assert "pfAgentic" in html


def test_workspace_html_has_plan_approval(ws_client):
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "approvalSection" in html
    assert "Approve" in html
    assert "Replan" in html


def test_workspace_html_has_rework(ws_client):
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "reworkSection" in html
    assert "submitRework" in html


def test_workspace_html_has_stop_button(ws_client):
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "stopBtn" in html
    assert "stopAgent" in html


# --- V2.1 FIXES ---

def test_workspace_html_has_editable_plan(ws_client):
    """Workspace should have editable plan steps UI."""
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "planStepsList" in html
    assert "addPlanStep" in html
    assert "removeStep" in html
    assert "moveStep" in html


def test_workspace_html_has_expanded_panel(ws_client):
    """Workspace should expand command panel during planning."""
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "expandCommandPanel" in html
    assert "collapseCommandPanel" in html
    assert "expanded" in html


def test_user_default_brain_override():
    """Default user should get Qwen 3.5 as default brain, not maginum."""
    from src.interface.server import _USER_DEFAULT_BRAIN
    assert "Default" in _USER_DEFAULT_BRAIN
    assert "Qwen3.5" in _USER_DEFAULT_BRAIN["Default"]


def test_idle_timeout_not_immediate_after_login():
    """LAST_INTERACTION after login should be recent enough to not trigger idle timeout."""
    import time
    from src.main_service import IDLE_TIMEOUT, CONVERSATION_TIMEOUT
    # Simulate the post-login value
    last_interaction = time.time() - CONVERSATION_TIMEOUT - 1
    idle_seconds = time.time() - last_interaction
    # Should NOT trigger idle timeout (1 hour)
    assert idle_seconds < IDLE_TIMEOUT
    # SHOULD be outside conversation timeout (10s) so wake word is required
    assert idle_seconds > CONVERSATION_TIMEOUT


def test_sandbox_render_is_async():
    """render_and_screenshot must be an async method."""
    import asyncio
    from src.tools.sandbox_manager import SandboxManager
    assert asyncio.iscoroutinefunction(SandboxManager.render_and_screenshot)


def test_sandbox_run_python_is_async():
    """run_python_script must be an async method."""
    import asyncio
    from src.tools.sandbox_manager import SandboxManager
    assert asyncio.iscoroutinefunction(SandboxManager.run_python_script)


# --- V2.2 FIXES ---

def test_chat_text_accepts_max_tokens():
    """chat_text should accept max_tokens parameter for workspace agent."""
    import inspect
    from src.brain.llm_client import AsyncLlamaCPP
    sig = inspect.signature(AsyncLlamaCPP.chat_text)
    assert "max_tokens" in sig.parameters
    # Default should be 1024
    assert sig.parameters["max_tokens"].default == 1024


def test_workspace_plan_prompt_has_fewer_steps():
    """Plan prompt should guide toward 3-7 steps, not 3-10."""
    # Verify the plan prompt text in server.py source contains the guidance
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod.api_workspace_plan)
    assert "3-7" in source


def test_workspace_step_textarea_rows(ws_client):
    """Step textareas should have rows=2 for readability."""
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert 'rows="2"' in html


def test_workspace_step_text_min_height(ws_client):
    """Step text CSS should have min-height to prevent collapse."""
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "min-height" in html


# --- V2.3 FIXES ---

def test_plan_filters_meta_steps(ws_client):
    """Plan parser should filter out LLM meta-steps like 'Analyze the Request'."""
    client, server_mod, token, mock_brain = ws_client
    # Simulate LLM outputting meta-steps before the real plan
    mock_brain.chat_text = AsyncMock(
        return_value="1. Analyze the request\n2. Determine the steps\n1. Setup canvas\n2. Add physics\n3. Add UI"
    )
    res = client.post(
        "/api/workspace/plan",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"task": "Build a game"})
    )
    data = res.json()
    assert "plan" in data
    # Meta-steps should be filtered, only 3 real steps remain
    assert len(data["plan"]) == 3
    assert data["plan"][0]["step"] == 1
    assert "canvas" in data["plan"][0]["description"].lower()


def test_plan_sequential_numbering(ws_client):
    """Plan steps should be sequentially numbered regardless of LLM output."""
    client, server_mod, token, mock_brain = ws_client
    # Simulate LLM outputting non-sequential numbers
    mock_brain.chat_text = AsyncMock(
        return_value="1. First step\n5. Second step\n10. Third step"
    )
    res = client.post(
        "/api/workspace/plan",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"task": "Do something"})
    )
    data = res.json()
    assert data["plan"][0]["step"] == 1
    assert data["plan"][1]["step"] == 2
    assert data["plan"][2]["step"] == 3


def test_plan_prompt_filters_meta_steps():
    """Plan prompt in server.py should contain meta-step filter keywords."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod.api_workspace_plan)
    assert "analyze the request" in source.lower()
    assert "determine the steps" in source.lower()


def test_workspace_html_has_thinking_tab(ws_client):
    """Workspace should have an Agent Thinking tab."""
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "Agent Thinking" in html
    assert "thinkingStream" in html
    assert "tab-thinking" in html


def test_workspace_html_has_vision_cycling(ws_client):
    """Workspace should have prev/next buttons for vision screenshots."""
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "visionPrev" in html
    assert "visionNext" in html
    assert "cycleScreenshot" in html
    assert "visionCounter" in html


def test_workspace_html_has_screenshot_array(ws_client):
    """Workspace JS should maintain a screenshots array."""
    client, _, _, _ = ws_client
    res = client.get("/workspace")
    html = res.text
    assert "let screenshots = []" in html
    assert "screenshotIndex" in html


def test_stream_chat_accepts_max_tokens():
    """stream_chat should accept max_tokens and inject_persona parameters."""
    import inspect
    from src.brain.llm_client import AsyncLlamaCPP
    sig = inspect.signature(AsyncLlamaCPP.stream_chat)
    assert "max_tokens" in sig.parameters
    assert "inject_persona" in sig.parameters
    assert "temperature" in sig.parameters


def test_workspace_exec_prompt_includes_project_context():
    """Execution prompt should include PROJECT.md context and current step."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "PROJECT CONTEXT" in source
    assert "PROJECT.md" in source
    assert "CURRENT STEP" in source


def test_plan_filters_bold_meta_steps(ws_client):
    """Plan parser should filter bold-wrapped meta-steps like '**Adopt the Persona:**'."""
    client, server_mod, token, mock_brain = ws_client
    mock_brain.chat_text = AsyncMock(
        return_value="1. **Adopt the Persona:**\n2. Create the game engine with canvas and physics\n3. Add controls and scoring\n4. **Drafting the Steps:**"
    )
    res = client.post(
        "/api/workspace/plan",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"task": "Build a ski resort game"})
    )
    data = res.json()
    assert "plan" in data
    # Only the 2 real steps should remain
    assert len(data["plan"]) == 2
    assert data["plan"][0]["step"] == 1
    assert "game engine" in data["plan"][0]["description"].lower()
    assert data["plan"][1]["step"] == 2
    assert "controls" in data["plan"][1]["description"].lower()


def test_plan_strips_bold_markdown(ws_client):
    """Plan parser should strip **bold** from step descriptions."""
    client, server_mod, token, mock_brain = ws_client
    mock_brain.chat_text = AsyncMock(
        return_value="1. **Create** the game engine\n2. **Add** player controls"
    )
    res = client.post(
        "/api/workspace/plan",
        headers={**_h(token), "Content-Type": "application/json"},
        content=json.dumps({"task": "Build a game"})
    )
    data = res.json()
    assert len(data["plan"]) == 2
    # Bold markers should be stripped
    assert "**" not in data["plan"][0]["description"]
    assert "**" not in data["plan"][1]["description"]


def test_plan_prompt_has_wrong_example():
    """Plan prompt should include WRONG example to show LLM what NOT to do."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod.api_workspace_plan)
    assert "WRONG" in source
    assert "Adopt the Persona" in source


def test_vision_model_pattern_excludes_mmproj_prefix():
    """Vision model patterns should exclude files starting with 'mmproj-'."""
    from src.interface.server import _VISION_MODEL_PATTERNS
    test_name = "mmproj-Qwen3.5-35B-A3B-Uncensored-f16.gguf"
    assert any(pat in test_name for pat in _VISION_MODEL_PATTERNS)


def test_agentic_models_include_q5km():
    """Agentic models set should include Q5_K_M variants."""
    from src.interface.server import _AGENTIC_MODELS
    assert "Qwen3.5-35B-A3B-HauhauCS-Aggressive-Q5_K_M.gguf" in _AGENTIC_MODELS
    assert "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf" in _AGENTIC_MODELS


def test_agentic_patterns_detect_qwen36():
    """_is_agentic should detect Qwen 3.6 models via pattern matching."""
    from src.interface.server import _is_agentic
    assert _is_agentic("Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf")
    assert _is_agentic("Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf")
    assert _is_agentic("OpenAI-20B-NEO-Uncensored2-Q5_1.gguf")
    assert _is_agentic("Magidonia-24B-v4.3-Q5_K_M.gguf")
    # Should not match small models
    assert not _is_agentic("Huihui-Qwen3-4B-Instruct.gguf")


def test_workspace_preflight_uses_is_agentic():
    """Workspace preflight check should use _is_agentic (pattern-based), not just _AGENTIC_MODELS set."""
    import inspect
    from src.interface.server import api_workspace_preflight
    source = inspect.getsource(api_workspace_preflight)
    assert "_is_agentic" in source


def test_workspace_run_tool_supports_inline_python():
    """Workspace run tool should support inline python -c commands."""
    import inspect
    import src.interface.server as srv
    source = inspect.getsource(srv._run_workspace_agent)
    assert 'python' in source.lower()
    assert '_inline_exec.py' in source


def test_model_chat_formats_include_q5km():
    """Chat format registry should include Q5_K_M Qwen3.5 model."""
    from src.interface.server import _MODEL_CHAT_FORMATS
    assert "Qwen3.5-35B-A3B-HauhauCS-Aggressive-Q5_K_M.gguf" in _MODEL_CHAT_FORMATS


def test_workspace_creates_project_folder():
    """Workspace agent should create a project folder with PROJECT.md."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "project_slug" in source
    assert "PROJECT.md" in source
    assert "sandbox.write_file" in source


def test_workspace_project_md_updated_after_step():
    """Workspace agent should update PROJECT.md after each completed step."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    # Should have the update block
    assert "updated_md" in source
    assert "completed_steps_md" in source


def test_workspace_exec_prompt_anti_planning():
    """Execution prompt should explicitly tell the LLM not to plan."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "do NOT re-plan" in source.lower() or "Do NOT re-plan" in source


def test_mic_none_safe_in_main_loop():
    """Main service should use deps.get('mic') not deps['mic'] for None safety."""
    import inspect
    import src.main_service as ms
    source = inspect.getsource(ms)
    # The old pattern "if 'mic' in deps: deps['mic']." should be replaced
    # with "mic = deps.get('mic')" pattern
    assert "mic = deps.get('mic')" in source
    # Should NOT have the crash-prone pattern
    assert "if 'mic' in deps: deps['mic'].last_amina_speech" not in source


def test_mic_start_handler_in_service_manager():
    """Service manager should have a mic start handler for re-enabling."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._start_service)
    assert 'elif name == "mic"' in source
    assert "MicrophoneListener" in source


# --- V2.5 IMPROVEMENTS ---

def test_docker_removed_from_service_manager():
    """Docker import and client should be removed — dead code."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager)
    assert "docker" not in source.lower()


def test_service_manager_no_docker_import():
    """service_manager.py should not import docker."""
    import inspect
    import src.brain.service_manager as sm
    source_file = inspect.getsource(sm)
    # The 'import docker' line should be gone
    assert "import docker" not in source_file


def test_vision_system_accepts_model_path():
    """VisionSystem should accept optional model_path and mmproj_path."""
    import inspect
    from src.tools.vision import VisionSystem
    sig = inspect.signature(VisionSystem.__init__)
    assert "model_path" in sig.parameters
    assert "mmproj_path" in sig.parameters


def test_find_brain_mmproj_exists():
    """server.py should export find_brain_mmproj function."""
    from src.interface.server import find_brain_mmproj
    assert callable(find_brain_mmproj)


def test_find_brain_mmproj_returns_tuple():
    """find_brain_mmproj should return a 2-tuple (model_path, mmproj_path)."""
    from src.interface.server import find_brain_mmproj
    result = find_brain_mmproj("nonexistent_user_xyz")
    assert isinstance(result, tuple)
    assert len(result) == 2


def test_sandbox_manager_has_read_file():
    """SandboxManager should have a read_file method."""
    from src.tools.sandbox_manager import SandboxManager
    assert hasattr(SandboxManager, "read_file")


def test_sandbox_manager_has_list_files():
    """SandboxManager should have a list_files method."""
    from src.tools.sandbox_manager import SandboxManager
    assert hasattr(SandboxManager, "list_files")


def test_sandbox_read_file(tmp_path):
    """SandboxManager.read_file should return file contents."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    sm.write_file("test.txt", "hello world")
    content = sm.read_file("test.txt")
    assert content == "hello world"


def test_sandbox_read_file_missing(tmp_path):
    """SandboxManager.read_file should return None for missing files."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    assert sm.read_file("nonexistent.txt") is None


def test_sandbox_list_files(tmp_path):
    """SandboxManager.list_files should list all files recursively."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    sm.write_file("index.html", "<html></html>")
    sm.write_file("styles/main.css", "body { }")
    sm.write_file("js/app.js", "console.log('hi')")
    files = sm.list_files()
    assert len(files) == 3
    # Path separators vary by OS — check filename substrings
    file_str = " ".join(files)
    assert "index.html" in file_str
    assert "main.css" in file_str
    assert "app.js" in file_str


def test_workspace_exec_prompt_has_multi_file_support():
    """Execution prompt should include multi-file output instructions."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "--- FILE:" in source
    assert "multi-file" in source.lower()


def test_workspace_exec_prompt_includes_file_listing():
    """Execution prompt should include current project file listing."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "FILES IN PROJECT" in source
    assert "file_listing" in source


def test_workspace_multi_file_context_tracking():
    """Workspace agent should track ALL project files (not just HTML) for context."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    # project_files dict must exist for tracking all files
    assert "project_files" in source
    # Must update project_files in multi-file path
    assert "project_files[fname]" in source
    # Context builder should iterate project_files
    assert "project_files.values()" in source


def test_workspace_context_includes_all_file_types():
    """Workspace context should pass CSS/JS content, not just HTML."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    # Context should show all files, not just project_html
    assert "CURRENT PROJECT FILES" in source
    # Should include file extension for syntax highlighting
    assert "ext" in source


def test_workspace_incremental_modification_prompt():
    """Workspace prompt should tell agent to use edit_file for existing files."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    # V6: edit_file for targeted changes, delete_file for full rewrites
    assert "edit_file" in source


def test_cosyvoice_offline_env_vars():
    """CosyVoice manager should set HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE."""
    import inspect
    from src.tools.cosyvoice_manager import CosyVoiceManager
    source = inspect.getsource(CosyVoiceManager.start)
    assert "HF_HUB_OFFLINE" in source
    assert "TRANSFORMERS_OFFLINE" in source


def test_vision_service_checks_brain_mmproj():
    """Vision service start should check for brain model mmproj."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._start_service)
    assert "find_brain_mmproj" in source


def test_vision_mode_in_default_settings():
    """vision_mode should be in _DEFAULT_SETTINGS."""
    from src.interface.server import _DEFAULT_SETTINGS
    assert "vision_mode" in _DEFAULT_SETTINGS
    assert _DEFAULT_SETTINGS["vision_mode"] == "brain"


def test_vision_service_respects_vision_mode_setting():
    """Vision service start should read vision_mode from user settings."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._start_service)
    assert "vision_mode" in source
    assert "_load_user_settings" in source


def test_find_brain_mmproj_fuzzy_match(tmp_path):
    """find_brain_mmproj should fuzzy-match mmproj files that share a base name prefix."""
    from src.interface.server import find_brain_mmproj, _save_user_settings, _DEFAULT_SETTINGS
    import shutil

    # Create a model file and a non-standard mmproj file
    model_file = tmp_path / "TestModel-24B-v4.3-Q5_K_M.gguf"
    mmproj_file = tmp_path / "TestModel-mmproj-BF16.gguf"
    model_file.write_bytes(b"fake model data")
    mmproj_file.write_bytes(b"fake mmproj data")

    # Patch get_brain_model_path to return our temp model
    from unittest.mock import patch
    with patch("src.interface.server.get_brain_model_path", return_value=(str(model_file), "chatml")):
        result_model, result_mmproj = find_brain_mmproj("test_user")

    assert result_model == str(model_file)
    assert result_mmproj == str(mmproj_file)


def test_find_brain_mmproj_quant_stripped(tmp_path):
    """find_brain_mmproj should match mmproj files that use model name without quant suffix."""
    from src.interface.server import find_brain_mmproj
    from unittest.mock import patch

    # Qwen3.5-style: model has quant suffix, mmproj uses base name
    model_file = tmp_path / "Qwen3.5-27B-HauhauCS-Aggressive-Q5_K_M.gguf"
    mmproj_file = tmp_path / "mmproj-Qwen3.5-27B-HauhauCS-Aggressive-f16.gguf"
    model_file.write_bytes(b"fake model data")
    mmproj_file.write_bytes(b"fake mmproj data")

    with patch("src.interface.server.get_brain_model_path", return_value=(str(model_file), "chatml")):
        result_model, result_mmproj = find_brain_mmproj("test_user")

    assert result_model == str(model_file)
    assert result_mmproj == str(mmproj_file)


def test_find_brain_mmproj_qwen_variant(tmp_path):
    """find_brain_mmproj should match mmproj for Qwen_Qwen3.5 variant model names."""
    from src.interface.server import find_brain_mmproj
    from unittest.mock import patch

    model_file = tmp_path / "Qwen_Qwen3.5-27B-Q5_K_M.gguf"
    mmproj_file = tmp_path / "mmproj-Qwen_Qwen3.5-27B-f16.gguf"
    model_file.write_bytes(b"fake model data")
    mmproj_file.write_bytes(b"fake mmproj data")

    with patch("src.interface.server.get_brain_model_path", return_value=(str(model_file), "chatml")):
        result_model, result_mmproj = find_brain_mmproj("test_user")

    assert result_model == str(model_file)
    assert result_mmproj == str(mmproj_file)


def test_settings_html_has_vision_mode():
    """Settings page should have vision mode dropdown."""
    import os
    html_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "settings.html")
    with open(html_path, "r", encoding="utf-8") as f:
        content = f.read()
    assert "visionModeSelect" in content
    assert "Brain Vision" in content
    assert "Caption Model" in content


def test_vision_html_has_vision_mode_selector():
    """Vision page should have a vision model mode selector."""
    import os
    html_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "vision.html")
    with open(html_path, "r", encoding="utf-8") as f:
        content = f.read()
    assert "visionModelSelect" in content
    assert "switchVisionMode" in content


def test_consolidate_session_in_transition_to_background():
    """transition_to_background should call consolidate_session on memory manager."""
    import inspect
    from src.main_service import transition_to_background
    source = inspect.getsource(transition_to_background)
    assert "consolidate_session" in source


def test_vision_prompt_natural_awareness():
    """Vision rule should mention natural/peripheral awareness, not constant narration."""
    import inspect
    from src.main_service import _build_chat_system_prompt
    source = inspect.getsource(_build_chat_system_prompt)
    assert "peripheral awareness" in source


# --- Brain Swap Improvements ---

def test_brain_swap_has_retry_logic():
    """swap_brain_model should retry brain load (matches transition_to_active pattern)."""
    import inspect
    from src.main_service import swap_brain_model
    source = inspect.getsource(swap_brain_model)
    assert "for attempt in range(3)" in source, "Brain swap should retry up to 3 times"
    assert "Retrying after VRAM cleanup" in source, "Should log retry attempts"


def test_brain_swap_skips_default_brain_from_background():
    """When swapping from BACKGROUND, should NOT call transition_to_active (avoids double load)."""
    import inspect
    from src.main_service import swap_brain_model
    source = inspect.getsource(swap_brain_model)
    # Should NOT call transition_to_active() — only reference should be in comments
    assert "await transition_to_active" not in source, "Should not load default brain first"
    assert "skip default brain load" in source, "Should document why default brain is skipped"


def test_unload_brain_helper_exists():
    """_unload_brain() helper should exist and handle model.close()."""
    import inspect
    from src.main_service import _unload_brain
    source = inspect.getsource(_unload_brain)
    assert "model.close()" in source
    assert "gc.collect()" in source
    assert "empty_cache" in source


def test_brain_swap_creates_memory_deps():
    """Brain swap should re-create memory manager, web search, and vision watcher."""
    import inspect
    from src.main_service import swap_brain_model
    source = inspect.getsource(swap_brain_model)
    assert "AsyncMemoryManager" in source
    assert "WebSearch" in source
    assert "VisionWatcher" in source


def test_brain_lock_exists():
    """A global _brain_lock should prevent concurrent brain operations."""
    import asyncio as _asyncio
    from src.main_service import _brain_lock
    assert isinstance(_brain_lock, _asyncio.Lock)


def test_brain_swap_uses_lock():
    """swap_brain_model should acquire _brain_lock during unload/load."""
    import inspect
    from src.main_service import swap_brain_model
    source = inspect.getsource(swap_brain_model)
    assert "_brain_lock" in source, "swap_brain_model should use _brain_lock"
    assert "async with _brain_lock" in source, "Should acquire lock via async with"


def test_transition_to_active_uses_lock():
    """transition_to_active should acquire _brain_lock during brain loading."""
    import inspect
    from src.main_service import transition_to_active
    source = inspect.getsource(transition_to_active)
    assert "_brain_lock" in source, "transition_to_active should use _brain_lock"


def test_transition_to_background_uses_lock():
    """transition_to_background should acquire _brain_lock during brain unloading."""
    import inspect
    from src.main_service import transition_to_background
    source = inspect.getsource(transition_to_background)
    assert "_brain_lock" in source, "transition_to_background should use _brain_lock"


def test_brain_swap_vram_polling():
    """swap_brain_model should poll VRAM instead of flat sleep."""
    import inspect
    from src.main_service import swap_brain_model
    source = inspect.getsource(swap_brain_model)
    assert "_verify_vram_freed" in source, "Should verify VRAM freed before loading new model"
    assert "asyncio.sleep(5)" not in source, "Should NOT use flat 5s sleep (replaced with polling)"


def test_brain_health_check_exists():
    """_brain_health_check function should exist and call stream_chat."""
    import inspect
    from src.main_service import _brain_health_check
    source = inspect.getsource(_brain_health_check)
    assert "stream_chat" in source, "Health check should generate tokens to verify model"
    assert "PASSED" in source and "FAILED" in source, "Should log pass/fail status"


def test_vram_helpers_exist():
    """VRAM monitoring helpers should exist and be centralized."""
    from src.utils.vram_monitor import get_vram_used_mb, verify_vram_freed
    import inspect
    assert inspect.iscoroutinefunction(verify_vram_freed)
    source = inspect.getsource(get_vram_used_mb)
    assert "nvidia_smi" in source or "query_nvidia_smi" in source, \
        "Should use centralized nvidia-smi query"


def test_brain_cycle_race_guard():
    """execute_brain_cycle should check _brain_lock to avoid streaming during swap."""
    import inspect
    from src.main_service import execute_brain_cycle
    source = inspect.getsource(execute_brain_cycle)
    assert "_brain_lock.locked()" in source, "Should check lock non-blocking before streaming"
    assert "switching models" in source.lower(), "Should notify user about model switch"


# --- Workspace Console Error Capture ---

def test_sandbox_render_returns_errors():
    """render_and_screenshot should return tuple (screenshot, console_errors)."""
    import inspect
    from src.tools.sandbox_manager import SandboxManager
    source = inspect.getsource(SandboxManager.render_and_screenshot)
    assert "console_errors" in source
    assert "pageerror" in source


def test_workspace_agent_feeds_errors_to_next_step():
    """Workspace agent should pass console errors to subsequent steps for fixing."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "_last_errors" in source
    assert "ERRORS FROM PREVIOUS STEP" in source


def test_workspace_prompt_allows_any_file_type():
    """Workspace agent prompt should not limit to html/css/js."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert ".json" in source
    assert ".py" in source
    assert "ANY file type" in source


# --- V3.0 WORKSPACE TOOLS ---

def test_sandbox_diff_file(tmp_path):
    """SandboxManager.diff_file should generate a unified diff."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    sm.write_file("test.txt", "line1\nline2\nline3\n")
    diff = sm.diff_file("test.txt", "line1\nline2_modified\nline3\n")
    assert "line2" in diff
    assert "line2_modified" in diff
    assert "---" in diff  # unified diff header


def test_sandbox_diff_file_new(tmp_path):
    """diff_file should indicate new file when file doesn't exist."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    result = sm.diff_file("nonexistent.txt", "new content")
    assert "does not exist" in result


def test_sandbox_diff_file_no_changes(tmp_path):
    """diff_file should return 'no changes' when content is identical."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    sm.write_file("same.txt", "hello world")
    result = sm.diff_file("same.txt", "hello world")
    assert "no changes" in result


def test_sandbox_search_files(tmp_path):
    """SandboxManager.search_files should find text across files."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    sm.write_file("app.js", "function hello() {\n  return 'world';\n}")
    sm.write_file("index.html", "<div>hello</div>")
    results = sm.search_files("hello")
    assert len(results) == 2
    assert all("file" in r and "line" in r and "text" in r for r in results)


def test_sandbox_search_files_no_match(tmp_path):
    """search_files should return empty list when no matches."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    sm.write_file("test.txt", "nothing here")
    results = sm.search_files("zzzzz_not_found")
    assert results == []


def test_sandbox_delete_file(tmp_path):
    """SandboxManager.delete_file should remove files."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    sm.write_file("removeme.txt", "bye")
    assert sm.delete_file("removeme.txt")
    assert sm.read_file("removeme.txt") is None


def test_sandbox_delete_file_missing(tmp_path):
    """delete_file should return False for missing files."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    assert not sm.delete_file("nope.txt")


def test_sandbox_delete_file_security(tmp_path):
    """delete_file should block path traversal."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    assert not sm.delete_file("../../etc/passwd")


def test_sandbox_search_skips_binary(tmp_path):
    """search_files should skip binary file types."""
    from src.tools.sandbox_manager import SandboxManager
    sm = SandboxManager(base_dir=str(tmp_path))
    # Write a "binary" file (png extension)
    (tmp_path / "image.png").write_bytes(b"fake png data with searchterm")
    sm.write_file("code.js", "searchterm in code")
    results = sm.search_files("searchterm")
    # Should only find the .js file, not the .png
    assert len(results) == 1
    assert "code.js" in results[0]["file"]


def test_workspace_prompt_has_tool_docs():
    """Workspace agent prompt should document available tools."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "TOOL: read_file" in source
    assert "TOOL: search" in source
    assert "TOOL: delete_file" in source


def test_workspace_agent_has_tool_loop():
    """Workspace agent should have a tool-calling loop."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "MAX_TOOL_ROUNDS" in source
    assert "tool_round" in source
    assert "TOOL RESULTS" in source


def test_workspace_agent_has_error_retry():
    """Workspace agent should retry fixing console errors within the same step."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "_retry_used" in source
    assert "auto-fix" in source.lower() or "retrying fix" in source


def test_workspace_project_md_includes_errors():
    """PROJECT.md should include a Known Issues section for console errors."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "Known Issues" in source
    assert "errors_section" in source


# ── V3.1 Tests ──────────────────────────────────────────────────────────

def test_workspace_prompt_has_diff_tool():
    """Workspace agent prompt should document the diff tool."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "TOOL: diff" in source


def test_workspace_prompt_has_note_tool():
    """Workspace agent prompt should document the note tool for AGENT_NOTES.md."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "TOOL: note" in source
    assert "AGENT_NOTES.md" in source


def test_workspace_agent_diff_dispatch():
    """Workspace agent tool dispatch handles 'diff' command."""
    import inspect
    from src.interface.routes.workspace import _dispatch_tool
    source = inspect.getsource(_dispatch_tool)
    assert 'cmd == "diff"' in source
    assert "unified_diff" in source or "difflib" in source


def test_workspace_agent_note_dispatch():
    """Workspace agent tool dispatch handles 'note' command."""
    import inspect
    from src.interface.routes.workspace import _dispatch_tool
    source = inspect.getsource(_dispatch_tool)
    assert 'cmd == "note"' in source
    assert "AGENT_NOTES.md" in source


def test_workspace_prompt_has_subdirectory_guidance():
    """Workspace agent prompt should tell agent about directory structure."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "directory structure" in source.lower() or "parent directories" in source.lower()


def test_workspace_prompt_has_library_info():
    """Workspace agent prompt should include available Python libraries."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "_get_available_libraries" in source


def test_get_available_libraries_function():
    """_get_available_libraries returns a string with library names."""
    import src.interface.server as server_mod
    import src.interface.routes.workspace as ws_mod
    # Reset cache (patch route module where the function actually lives)
    ws_mod._cached_libraries = ""
    result = server_mod._get_available_libraries()
    # Should find at least numpy or requests (installed in venv)
    assert isinstance(result, str)
    # Function should not crash even if nothing is available
    if result:
        assert "AVAILABLE PYTHON LIBRARIES" in result


def test_workspace_agent_reads_agent_notes():
    """Agent notes are included in project context alongside PROJECT.md."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "AGENT_NOTES.md" in source
    assert "agent_notes_path" in source


def test_llm_client_stores_model_name():
    """AsyncLlamaCPP should store model_path and model_name after loading."""
    import inspect
    from src.brain.llm_client import AsyncLlamaCPP
    source = inspect.getsource(AsyncLlamaCPP.__init__)
    assert "self.model_path" in source
    assert "self.model_name" in source


def test_brain_swap_logs_old_vs_new():
    """swap_brain_model should log old and new model names for diagnostics."""
    import inspect
    from src.main_service import swap_brain_model
    source = inspect.getsource(swap_brain_model)
    assert "BRAIN SWAP:" in source
    assert "old_model_name" in source


def test_brain_swap_post_verification():
    """swap_brain_model should verify the new brain is actually the expected model after swap."""
    import inspect
    from src.main_service import swap_brain_model
    source = inspect.getsource(swap_brain_model)
    assert "BRAIN SWAP VERIFIED" in source or "VERIFICATION FAILED" in source


def test_brain_cycle_logs_model_name():
    """execute_brain_cycle should log which model is handling the request."""
    import inspect
    from src.main_service import execute_brain_cycle
    source = inspect.getsource(execute_brain_cycle)
    assert "brain_model_name" in source
    assert "Brain cycle using:" in source


# ── V4 Tests: file linking, run tool, step snapshot removal ─────────────

def test_workspace_iframe_uses_src_not_srcdoc():
    """Workspace iframe should use src URL so relative CSS/JS paths resolve."""
    from pathlib import Path
    html = Path("src/interface/static/workspace.html").read_text(encoding="utf-8")
    assert "frame.src = data.url" in html
    # srcdoc should only be fallback when no URL is provided
    assert "frame.srcdoc = data.html_content" in html


def test_workspace_no_step_snapshot_html():
    """Workspace should NOT create step_N.html snapshot files (removed in V4)."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert 'step_{step_num}.html' not in source


def test_workspace_prompt_has_run_tool():
    """Workspace agent prompt should document the run tool."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "TOOL: run" in source


def test_workspace_agent_run_dispatch():
    """Workspace agent tool loop handles 'run' command."""
    import inspect
    from src.interface.routes.workspace import _dispatch_tool
    source = inspect.getsource(_dispatch_tool)
    assert 'cmd == "run"' in source


def test_workspace_prompt_has_file_linking_guidance():
    """Workspace prompt should guide the agent on using relative paths for CSS/JS linking."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "FILE LINKING" in source
    assert "rel=" in source or 'stylesheet' in source


def test_metadata_centralized_reader():
    """_load_track_meta should check data/song_metadata/ before sidecar."""
    import inspect
    from src.interface.server import _load_track_meta
    source = inspect.getsource(_load_track_meta)
    assert "song_metadata" in source


def test_metadata_centralized_writer():
    """_save_track_metadata should write to data/song_metadata/ directory."""
    import inspect
    from src.tools.comfyui.comfy_manager import _save_track_metadata, _get_metadata_dir
    source = inspect.getsource(_save_track_metadata)
    assert "_meta_path_for_track" in source
    # _get_metadata_dir should reference data/song_metadata
    dir_source = inspect.getsource(_get_metadata_dir)
    assert "song_metadata" in dir_source


def test_cuda_compat_adds_cuda13_toolkit():
    """ensure_cuda_dlls should register both CUDA 12.8 and 13.1 toolkit directories."""
    import inspect
    from src.utils.cuda_compat import ensure_cuda_dlls
    source = inspect.getsource(ensure_cuda_dlls)
    assert "CUDA_13_TOOLKIT_BIN" in source
    assert "CUDA_12_TOOLKIT_BIN" in source


def test_cuda_compat_module_has_both_paths():
    """cuda_compat module should define paths for both CUDA 12.8 and 13.1."""
    from src.utils import cuda_compat
    assert hasattr(cuda_compat, "CUDA_12_TOOLKIT_BIN")
    assert hasattr(cuda_compat, "CUDA_13_TOOLKIT_BIN")
    assert "v12.8" in cuda_compat.CUDA_12_TOOLKIT_BIN
    assert "v13.1" in cuda_compat.CUDA_13_TOOLKIT_BIN


def test_handle_activation_request_includes_tts():
    """handle_activation_request should respond to 'tts' keyword."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager.handle_activation_request)
    assert '"tts"' in source or "'tts'" in source
    assert '"text to speech"' in source or "'text to speech'" in source


def test_handle_activation_request_includes_stt():
    """handle_activation_request should respond to 'stt' keyword."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager.handle_activation_request)
    assert '"stt"' in source or "'stt'" in source
    assert '"speech to text"' in source or "'speech to text'" in source


def test_stop_command_handles_tts_and_stt():
    """Main loop stop command should handle 'tts' and 'stt' keywords."""
    import inspect
    from src.main_service import run_amina
    source = inspect.getsource(run_amina)
    assert '"stt"' in source or "'stt'" in source
    assert '"tts"' in source or "'tts'" in source


def test_vision_html_has_service_revert():
    """Vision page should stop temporarily-started services on page exit."""
    import os
    html_path = os.path.join(os.path.dirname(__file__), "..", "src", "interface", "static", "vision.html")
    with open(html_path, encoding="utf-8") as f:
        content = f.read()
    assert "sttStartedByVision" in content
    assert "ttsStartedByVision" in content
    assert "pagehide" in content
    assert "persist" in content


def test_stt_tts_api_persist_param():
    """STT/TTS toggle endpoints should support persist parameter."""
    import inspect
    from src.interface.server import api_stt_toggle, api_tts_toggle
    stt_source = inspect.getsource(api_stt_toggle)
    tts_source = inspect.getsource(api_tts_toggle)
    assert "persist" in stt_source
    assert "persist" in tts_source


# ── V5 Tests — append_file + TTS guard ─────────────────────────────────

def test_workspace_prompt_has_append_file_docs():
    """Workspace agent prompt should document append_file tool."""
    import inspect
    import src.interface.server as server_mod
    source = inspect.getsource(server_mod._run_workspace_agent)
    assert "TOOL: append_file" in source
    assert "large files" in source.lower() or "Large files" in source or "LARGE files" in source


def test_workspace_agent_handles_append_file_tool():
    """Workspace agent tool dispatch should handle append_file."""
    import inspect
    from src.interface.routes.workspace import _dispatch_tool
    source = inspect.getsource(_dispatch_tool)
    assert 'cmd == "append_file"' in source
    assert "sandbox.append_file" in source


def test_tts_guard_in_web_voice_consumer():
    """Web voice TTS consumer should check for None TTS before calling generate_audio_bytes."""
    import inspect
    import src.main_service as ms
    source = inspect.getsource(ms.execute_brain_cycle)
    assert "tts is None" in source or "tts = deps" in source


def test_tts_guard_in_voice_streaming():
    """Voice source TTS streaming should check for None TTS."""
    import inspect
    import src.main_service as ms
    source = inspect.getsource(ms.execute_brain_cycle)
    # Both the main sentence streaming and remainder flush should guard TTS
    assert "deps['router'].tts:" in source or "if deps['router'].tts" in source


def test_wake_prompt_uses_8_turns():
    """Wake prompt should include last 8 turns of recent memory."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._build_wake_prompt)
    assert "[-8:]" in source


def test_wake_prompt_includes_user_messages():
    """Wake prompt recent context should show both user and assistant messages."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._build_wake_prompt)
    assert "u_msg" in source or "user" in source
    # Should show user's messages too, not just assistant
    assert '{user}:' in source


def test_wake_prompt_allows_naming_media():
    """Wake prompt should NOT restrict Amina from naming songs or images."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._build_wake_prompt)
    # The old restrictive language should be gone
    assert "Do NOT name specific songs" not in source
    assert "just say you are making" not in source


def test_wake_prompt_cross_service_context():
    """V12: Wake prompt should show source labels (Telegram, Chat, Voice) in recent context."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._build_wake_prompt)
    assert "src_label" in source or "source" in source
    assert "Telegram" in source
    assert "Chat" in source
    assert "Voice" in source


def test_wake_prompt_tracks_unanswered():
    """V12: Wake prompt should detect when user hasn't responded to recent messages."""
    from src.brain.service_manager import ServiceManager
    from unittest.mock import AsyncMock, MagicMock
    router = AsyncMock()
    deps = {}
    flags = {"services": True}
    sm = ServiceManager(deps, router, flags)

    # Simulate memory with unanswered messages (Amina sent, no user reply)
    mem = MagicMock()
    mem.recent = [
        {"timestamp": "2026-04-18T10:00:00", "user": "[greeting]",
         "ai": "Good morning!", "source": "telegram"},
        {"timestamp": "2026-04-18T14:00:00", "user": "[greeting]",
         "ai": "Hey, how's it going?", "source": "telegram"},
    ]
    deps['memory'] = mem

    prompt = sm._build_wake_prompt("Ian", "")
    assert "has NOT responded" in prompt
    # Should suggest longer spacing
    assert "space" in prompt.lower() or "48" in prompt or "busy" in prompt.lower()


def test_wake_prompt_no_stats_reporting():
    """V12: Wake prompt should explicitly tell Amina NOT to report system stats."""
    import inspect
    from src.brain.service_manager import ServiceManager
    source = inspect.getsource(ServiceManager._build_wake_prompt)
    assert "GPU" in source  # Should mention NOT to report GPU
    assert "DO NOT" in source or "Do NOT" in source


def test_add_turn_stores_source():
    """add_turn should store the source field (telegram, chat, voice, etc.)."""
    import inspect
    from src.memory.memory_manager import AsyncMemoryManager
    source = inspect.getsource(AsyncMemoryManager.add_turn)
    assert "source" in source


def test_workspace_prompt_has_edit_file_docs():
    """Workspace agent prompt should document the edit_file tool."""
    import inspect
    from src.interface.server import _run_workspace_agent
    source = inspect.getsource(_run_workspace_agent)
    assert "edit_file" in source
    assert "<<<OLD" in source
    assert "<<<NEW" in source


def test_workspace_agent_handles_edit_file_tool():
    """Workspace agent tool dispatch should handle edit_file commands."""
    import inspect
    from src.interface.routes.workspace import _dispatch_tool
    source = inspect.getsource(_dispatch_tool)
    assert 'cmd == "edit_file"' in source
    assert "sandbox.edit_file" in source


def test_sandbox_edit_file_exists():
    """SandboxManager should have an edit_file method."""
    from src.tools.sandbox_manager import SandboxManager
    assert hasattr(SandboxManager, 'edit_file')


def test_workspace_max_tokens_increased():
    """Workspace agent should use at least 32k max_tokens."""
    import inspect
    from src.interface.server import _run_workspace_agent
    source = inspect.getsource(_run_workspace_agent)
    assert "max_tokens=32768" in source


def test_workspace_ws_reconnect_pattern():
    """workspace.html should use connectWS() wrapper for WebSocket reconnection."""
    from pathlib import Path
    html = Path("src/interface/static/workspace.html").read_text(encoding="utf-8")
    assert "function connectWS()" in html
    assert "setTimeout(connectWS, 3000)" in html
    # Should NOT have the broken pattern of creating new WS without reattaching handlers
    assert "ws = new WebSocket(wsUrl);\n    }, 3000)" not in html


def test_workspace_no_auto_switch_thinking_tab():
    """workspace.html should NOT auto-switch to thinking tab on every step."""
    from pathlib import Path
    html = Path("src/interface/static/workspace.html").read_text(encoding="utf-8")
    # The agent_thinking handler should NOT call switchTab('thinking')
    assert "switchTab('thinking')" not in html


def test_workspace_prompt_has_step_discipline():
    """Workspace agent prompt should have step discipline rule."""
    import inspect
    from src.interface.server import _run_workspace_agent
    source = inspect.getsource(_run_workspace_agent)
    assert "STEP DISCIPLINE" in source


def test_workspace_prompt_mentions_edit_file():
    """Workspace agent prompt should mention edit_file as an option for small changes."""
    import inspect
    from src.interface.server import _run_workspace_agent
    source = inspect.getsource(_run_workspace_agent)
    assert "edit_file" in source
