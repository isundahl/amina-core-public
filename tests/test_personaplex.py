"""Tests for PersonaPlex Voice-to-Voice integration (ticket d4ac3b13)."""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from pathlib import Path


class TestPersonaPlexManager:
    """Test PersonaPlexManager lifecycle and config."""

    def test_import(self):
        from src.tools.personaplex_manager import PersonaPlexManager
        pp = PersonaPlexManager()
        assert pp is not None
        assert pp.running is False
        assert pp.ready is False

    def test_voices_available(self):
        from src.tools.personaplex_manager import VOICES, ALL_VOICES, DEFAULT_VOICE
        assert "natural_female" in VOICES
        assert "natural_male" in VOICES
        assert len(ALL_VOICES) == 18
        assert DEFAULT_VOICE == "NATF2"

    def test_default_text_prompt(self):
        from src.tools.personaplex_manager import DEFAULT_TEXT_PROMPT
        assert "conversation" in DEFAULT_TEXT_PROMPT.lower()

    def test_personaplex_dir_path(self):
        from src.tools.personaplex_manager import PERSONAPLEX_DIR
        assert PERSONAPLEX_DIR.name == "personaplex"
        assert "models" in str(PERSONAPLEX_DIR)

    def test_ws_url_format(self):
        from src.tools.personaplex_manager import PersonaPlexManager
        url = PersonaPlexManager.get_ws_url(
            voice="NATF2",
            text_prompt="You are a test.",
            seed=42
        )
        assert "ws://localhost:8998/api/chat" in url
        assert "voice_prompt=NATF2.pt" in url
        assert "text_prompt=You+are+a+test." in url
        assert "seed=42" in url

    def test_get_voices_static(self):
        from src.tools.personaplex_manager import PersonaPlexManager
        voices = PersonaPlexManager.get_voices()
        assert "natural_female" in voices
        assert "NATF0" in voices["natural_female"]

    def test_installed_checks_python_exe(self):
        from src.tools.personaplex_manager import PersonaPlexManager
        pp = PersonaPlexManager()
        # installed property checks for venv/Scripts/python.exe
        # On CI/test machines this may or may not exist
        result = pp.installed
        assert isinstance(result, bool)

    def test_setup_instructions(self):
        from src.tools.personaplex_manager import PersonaPlexManager
        pp = PersonaPlexManager()
        instructions = pp.get_setup_instructions()
        assert "venv" in instructions
        assert "pip install" in instructions
        assert "HF_TOKEN" in instructions

    def test_port_constant(self):
        from src.tools.personaplex_manager import PERSONAPLEX_PORT
        assert PERSONAPLEX_PORT == 8998


class TestPersonaPlexServiceManager:
    """Test PersonaPlex integration in ServiceManager."""

    def test_service_manager_imports_personaplex(self):
        """ServiceManager can import PersonaPlexManager."""
        from src.brain.service_manager import PersonaPlexManager
        assert PersonaPlexManager is not None

    @pytest.mark.asyncio
    async def test_activation_request_personaplex(self):
        """handle_activation_request detects 'personaplex' keyword."""
        from src.brain.service_manager import ServiceManager
        deps = {'tasks': {}}
        router = AsyncMock()
        router.dispatch = AsyncMock()
        sm = ServiceManager.__new__(ServiceManager)
        sm.deps = deps
        sm.router = router
        sm.flags = {}
        sm.tasks = {}
        sm.docker_client = None

        with patch.object(sm, 'manage_service', new_callable=AsyncMock) as mock_manage:
            activated = await sm.handle_activation_request("launch personaplex")
            assert "PersonaPlex" in activated
            mock_manage.assert_called_once_with("personaplex", "enable", None)

    @pytest.mark.asyncio
    async def test_activation_request_voice_mode(self):
        """handle_activation_request detects 'voice mode' keyword."""
        from src.brain.service_manager import ServiceManager
        deps = {'tasks': {}}
        router = AsyncMock()
        router.dispatch = AsyncMock()
        sm = ServiceManager.__new__(ServiceManager)
        sm.deps = deps
        sm.router = router
        sm.flags = {}
        sm.tasks = {}
        sm.docker_client = None

        with patch.object(sm, 'manage_service', new_callable=AsyncMock) as mock_manage:
            activated = await sm.handle_activation_request("launch voice mode")
            assert "PersonaPlex" in activated

    @pytest.mark.asyncio
    async def test_activation_skips_if_running(self):
        """handle_activation_request skips personaplex if already running."""
        from src.brain.service_manager import ServiceManager
        from src.tools.personaplex_manager import PersonaPlexManager

        mock_pp = MagicMock(spec=PersonaPlexManager)
        mock_pp.running = True

        deps = {'tasks': {}, 'personaplex': mock_pp}
        router = AsyncMock()
        router.dispatch = AsyncMock()
        sm = ServiceManager.__new__(ServiceManager)
        sm.deps = deps
        sm.router = router
        sm.flags = {}
        sm.tasks = {}
        sm.docker_client = None

        with patch.object(sm, 'manage_service', new_callable=AsyncMock) as mock_manage:
            activated = await sm.handle_activation_request("launch personaplex")
            # Should NOT call manage_service since already running
            mock_manage.assert_not_called()
            assert "PersonaPlex" not in activated


class TestPersonaPlexEndpoints:
    """Test PersonaPlex API endpoints in server.py."""

    def test_status_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/service/personaplex" in routes

    def test_toggle_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/service/personaplex" in routes

    def test_ws_proxy_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/ws/personaplex" in routes

    def test_generate_prompts_route_exists(self):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert "/api/service/personaplex/generate-prompts" in routes


class TestVisionPageVoiceMode:
    """Test vision.html has Voice-to-Voice UI elements."""

    @pytest.fixture
    def vision_html(self):
        html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "vision.html"
        return html_path.read_text(encoding="utf-8")

    def test_voice_toggle_button(self, vision_html):
        assert 'id="btnVoice"' in vision_html

    def test_voice_panel_element(self, vision_html):
        assert 'id="voicePanel"' in vision_html

    def test_voice_selector(self, vision_html):
        assert 'id="ppVoice"' in vision_html
        assert "NATF2" in vision_html
        assert "NATM0" in vision_html

    def test_persona_prompt_textarea(self, vision_html):
        assert 'id="ppPrompt"' in vision_html

    def test_launch_button(self, vision_html):
        assert 'id="ppLaunchBtn"' in vision_html
        assert "togglePersonaPlex" in vision_html

    def test_connect_button(self, vision_html):
        assert 'id="ppConnectBtn"' in vision_html
        assert "togglePPConnection" in vision_html

    def test_pp_transcript_element(self, vision_html):
        assert 'id="ppTranscript"' in vision_html

    def test_mode_toggle_includes_voice(self, vision_html):
        assert "setMode('voice')" in vision_html

    def test_ws_personaplex_url(self, vision_html):
        assert "/ws/personaplex" in vision_html

    def test_voice_descriptions_in_selector(self, vision_html):
        """Voice selector should have descriptive labels, not just codes."""
        assert "Natural Female 1" in vision_html
        assert "calm, conversational" in vision_html
        assert "Natural Male 1" in vision_html
        assert "Variety Female 1" in vision_html

    def test_prompt_workshop_elements(self, vision_html):
        """Vision page should have prompt workshop UI elements."""
        assert 'id="ppStyleDesc"' in vision_html
        assert 'id="ppPromptCards"' in vision_html
        assert "generatePrompts" in vision_html

    def test_prompt_workshop_generate_api(self, vision_html):
        """Vision page should call the generate-prompts API."""
        assert "/api/service/personaplex/generate-prompts" in vision_html


class TestPersonaPlexV2Fixes:
    """Test V2 bug fixes from Ian's NOTES.md feedback."""

    def test_voice_descriptions_dict_exists(self):
        from src.tools.personaplex_manager import VOICE_DESCRIPTIONS
        assert len(VOICE_DESCRIPTIONS) == 18
        assert "NATF0" in VOICE_DESCRIPTIONS
        assert "VARM4" in VOICE_DESCRIPTIONS

    def test_voice_descriptions_have_content(self):
        from src.tools.personaplex_manager import VOICE_DESCRIPTIONS
        for voice, desc in VOICE_DESCRIPTIONS.items():
            assert len(desc) > 10, f"Description for {voice} is too short"

    def test_torch_compile_disable_in_start(self):
        """PersonaPlex start() should set TORCH_COMPILE_DISABLE env var."""
        import inspect
        from src.tools.personaplex_manager import PersonaPlexManager
        source = inspect.getsource(PersonaPlexManager.start)
        assert "TORCH_COMPILE_DISABLE" in source

    def test_all_voices_have_descriptions(self):
        from src.tools.personaplex_manager import ALL_VOICES, VOICE_DESCRIPTIONS
        for voice in ALL_VOICES:
            assert voice in VOICE_DESCRIPTIONS, f"Missing description for {voice}"
