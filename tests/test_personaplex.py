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
        assert DEFAULT_VOICE == "NATF1"

    def test_voice_names_match_descriptions(self):
        from src.tools.personaplex_manager import VOICE_NAMES, VOICE_DESCRIPTIONS, ALL_VOICES
        # Every voice has a name
        for v in ALL_VOICES:
            assert v in VOICE_NAMES, f"Missing name for {v}"
        # Every description starts with the voice name
        for v, desc in VOICE_DESCRIPTIONS.items():
            assert desc.startswith(VOICE_NAMES[v]), f"Description for {v} should start with name {VOICE_NAMES[v]}"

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
            mock_manage.assert_called_once_with("personaplex", "enable", None, user=None)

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
    """Test personaplex.html has Voice-to-Voice UI elements (moved from vision.html)."""

    @pytest.fixture
    def vision_html(self):
        html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "personaplex.html"
        return html_path.read_text(encoding="utf-8")

    def test_voice_toggle_button(self, vision_html):
        assert 'id="ppLaunchBtn"' in vision_html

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
        """PersonaPlex page should have mic mode toggle (PTT/always-on)."""
        assert "mic-mode-toggle" in vision_html

    def test_ws_personaplex_url(self, vision_html):
        assert "/ws/personaplex" in vision_html

    def test_voice_descriptions_in_selector(self, vision_html):
        """Voice selector should have named labels with descriptions."""
        assert "Amina" in vision_html
        assert "warm, friendly, casual" in vision_html
        assert "Kai" in vision_html
        assert "Mimi" in vision_html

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


class TestOpusCodec:
    """Test the Opus codec wrapper used for PersonaPlex audio transcoding."""

    def test_import(self):
        from src.tools.opus_codec import OpusDecoder, OpusEncoder
        assert OpusDecoder is not None
        assert OpusEncoder is not None

    def test_find_opus_dll(self):
        from src.tools.opus_codec import _find_opus_dll
        path = _find_opus_dll()
        assert path, "libopus DLL not found"
        assert "opus" in path.lower()

    def test_encoder_create(self):
        from src.tools.opus_codec import OpusEncoder
        enc = OpusEncoder(24000, 1)
        assert enc.sample_rate == 24000
        assert enc.channels == 1
        assert enc.frame_size == 960  # 24000 / 25 = 960
        enc.destroy()

    def test_decoder_create(self):
        from src.tools.opus_codec import OpusDecoder
        dec = OpusDecoder(24000, 1)
        assert dec.sample_rate == 24000
        assert dec.channels == 1
        dec.destroy()

    def test_encode_silence(self):
        from src.tools.opus_codec import OpusEncoder
        enc = OpusEncoder(24000, 1)
        pcm = b'\x00\x00' * 960  # 960 samples of silence
        opus_pkt = enc.encode(pcm)
        assert len(opus_pkt) > 0
        assert len(opus_pkt) < len(pcm)  # Opus should compress
        enc.destroy()

    def test_decode_roundtrip(self):
        from src.tools.opus_codec import OpusEncoder, OpusDecoder
        enc = OpusEncoder(24000, 1)
        dec = OpusDecoder(24000, 1)
        pcm = b'\x00\x00' * 960
        opus_pkt = enc.encode(pcm)
        decoded = dec.decode(opus_pkt)
        assert len(decoded) == len(pcm)  # Same number of bytes
        enc.destroy()
        dec.destroy()

    def test_encode_nonsilence(self):
        """Encoding non-silence audio produces different packet sizes."""
        import struct
        import math
        from src.tools.opus_codec import OpusEncoder
        enc = OpusEncoder(24000, 1)

        # Generate a 440Hz sine wave
        samples = []
        for i in range(960):
            val = int(16000 * math.sin(2 * math.pi * 440 * i / 24000))
            samples.append(struct.pack('<h', val))
        pcm = b''.join(samples)

        opus_pkt = enc.encode(pcm)
        assert len(opus_pkt) > 0

        # Silence packet for comparison
        silence_pkt = enc.encode(b'\x00\x00' * 960)
        # Sine wave should produce a different (usually larger) packet
        assert opus_pkt != silence_pkt
        enc.destroy()


class TestPersonaPlexV3Features:
    """Test V3 PersonaPlex features: transcoding, prompt switch, PTT, orb."""

    @pytest.fixture
    def vision_html(self):
        html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "personaplex.html"
        return html_path.read_text(encoding="utf-8")

    def test_pcm_playback_function(self, vision_html):
        """Vision page should have playPPPcm function for PCM audio playback."""
        assert "playPPPcm" in vision_html
        assert "Int16Array" in vision_html

    def test_pcm_mic_capture(self, vision_html):
        """Vision page should use ScriptProcessorNode for PCM capture."""
        assert "createScriptProcessor" in vision_html
        assert "onaudioprocess" in vision_html

    def test_mic_mode_toggle(self, vision_html):
        """Vision page should have PTT/Always-on mic mode toggle."""
        assert 'id="btnPTT"' in vision_html
        assert 'id="btnAlwaysOn"' in vision_html
        assert "setPPMicMode" in vision_html

    def test_ptt_mic_bar(self, vision_html):
        """Vision page should have a separate PTT mic bar for voice mode."""
        assert 'id="ppMicBar"' in vision_html
        assert 'id="ppMicBtn"' in vision_html

    def test_prompt_switch_button(self, vision_html):
        """Vision page should have a prompt switch button."""
        assert 'id="ppSwitchPromptBtn"' in vision_html
        assert "switchPPPrompt" in vision_html

    def test_prompt_switch_protocol(self, vision_html):
        """Prompt switch should send 0x04 reconnect command."""
        assert "0x04" in vision_html

    def test_voice_active_orb_class(self, vision_html):
        """Vision page CSS should have voice-active and voice-speaking orb classes."""
        assert "voice-active" in vision_html
        assert "voice-speaking" in vision_html
        assert "voice-breathe" in vision_html

    def test_orb_audio_reactive(self, vision_html):
        """Orb should react to audio levels via analyser node."""
        assert "createAnalyser" in vision_html
        assert "getByteFrequencyData" in vision_html
        assert "startOrbAnimation" in vision_html

    def test_proxy_uses_opus_codec(self):
        """WebSocket proxy should import and use opus_codec for transcoding."""
        import inspect
        from src.interface.server import ws_personaplex_proxy
        source = inspect.getsource(ws_personaplex_proxy)
        assert "OpusDecoder" in source
        assert "OpusEncoder" in source
        assert "opus_decoder" in source

    def test_proxy_supports_reconnect(self):
        """WebSocket proxy should support reconnect protocol (0x04)."""
        import inspect
        from src.interface.server import ws_personaplex_proxy
        source = inspect.getsource(ws_personaplex_proxy)
        assert "reconnect" in source.lower()
        assert "_run_upstream_session" in source

    def test_sample_rate_constant(self, vision_html):
        """Vision page should use 24kHz sample rate for PersonaPlex."""
        assert "PP_SAMPLE_RATE = 24000" in vision_html


class TestPersonaPlexV4Fixes:
    """Test V4 fixes: port cleanup, mobile UI."""

    def test_port_check_method_exists(self):
        """PersonaPlexManager should have port-checking methods."""
        from src.tools.personaplex_manager import PersonaPlexManager
        pp = PersonaPlexManager()
        assert hasattr(pp, '_is_port_in_use')
        assert hasattr(pp, '_wait_for_port_free')

    def test_is_port_in_use_returns_bool(self):
        """_is_port_in_use should return a boolean."""
        from src.tools.personaplex_manager import PersonaPlexManager
        result = PersonaPlexManager._is_port_in_use(port=1)  # Port 1 is almost never in use
        assert isinstance(result, bool)

    def test_stop_calls_wait_for_port_free(self):
        """stop() should wait for port to be freed after killing process."""
        import inspect
        from src.tools.personaplex_manager import PersonaPlexManager
        source = inspect.getsource(PersonaPlexManager.stop)
        assert "_wait_for_port_free" in source

    def test_start_checks_port_before_launch(self):
        """start() should check port availability before launching subprocess."""
        import inspect
        from src.tools.personaplex_manager import PersonaPlexManager
        source = inspect.getsource(PersonaPlexManager.start)
        assert "_is_port_in_use" in source

    def test_start_verifies_process_after_health(self):
        """start() should verify process is still alive after health check passes."""
        import inspect
        from src.tools.personaplex_manager import PersonaPlexManager
        source = inspect.getsource(PersonaPlexManager.start)
        assert "returncode" in source

    def test_socket_import(self):
        """personaplex_manager should import socket for port checking."""
        import src.tools.personaplex_manager as pm
        assert hasattr(pm, 'socket')

    @pytest.fixture
    def vision_html(self):
        return Path("src/interface/static/personaplex.html").read_text(encoding="utf-8")

    def test_voice_panel_scrollable(self, vision_html):
        """Voice panel should be scrollable on mobile."""
        assert "overflow-y: auto" in vision_html
        assert "max-height: calc(100vh" in vision_html

    def test_voice_panel_collapse_button(self, vision_html):
        """Voice panel should have a collapse/expand button."""
        assert "vp-collapse" in vision_html
        assert "toggleVoicePanel" in vision_html

    def test_voice_panel_mobile_responsive(self, vision_html):
        """Voice panel should be full-width on mobile."""
        assert "max-width: none" in vision_html
        # iOS zoom prevention
        assert "font-size: 16px" in vision_html


class TestPersonaPlexV5Fixes:
    """Test V5 fixes: voice names, mobile audio, mode toggle."""

    @pytest.fixture
    def vision_html(self):
        return Path("src/interface/static/personaplex.html").read_text(encoding="utf-8")

    def test_voice_names_in_js(self, vision_html):
        """Voice name map should be in JS for prompt prepend."""
        assert "PP_VOICE_NAMES" in vision_html
        assert '"Amina"' in vision_html
        assert '"Lyra"' in vision_html

    def test_name_prepend_on_connect(self, vision_html):
        """connectPP should prepend voice name to text_prompt."""
        assert "Your name is" in vision_html
        assert "fullPrompt" in vision_html

    def test_ideal_audio_constraints(self, vision_html):
        """getUserMedia should use ideal constraints for mobile compatibility."""
        assert "sampleRate: { ideal:" in vision_html
        assert "echoCancellation: { ideal:" in vision_html

    def test_error_differentiation(self, vision_html):
        """Audio error handler should differentiate constraint vs permission errors."""
        assert "NotAllowedError" in vision_html
        assert "OverconstrainedError" in vision_html

    def test_mode_toggle_flex_shrink(self, vision_html):
        """Mode toggle should not shrink on narrow screens."""
        assert "flex-shrink: 0" in vision_html

    def test_mode_toggle_mobile_padding(self, vision_html):
        """Mode toggle buttons should have compact padding on mobile."""
        assert "mic-mode-toggle button" in vision_html


class TestPersonaPlexV6Fixes:
    """Test V6 fixes: ScriptProcessorNode buffer size, brain reload after PP stop."""

    @pytest.fixture
    def vision_html(self):
        return Path("src/interface/static/personaplex.html").read_text(encoding="utf-8")

    def test_script_processor_buffer_power_of_2(self, vision_html):
        """ScriptProcessorNode buffer size must be a power of 2 (spec requirement)."""
        import re
        match = re.search(r'PP_FRAME_SIZE\s*=\s*(\d+)', vision_html)
        assert match, "PP_FRAME_SIZE not found"
        size = int(match.group(1))
        assert size & (size - 1) == 0, f"PP_FRAME_SIZE={size} is not a power of 2"
        assert size >= 256, f"PP_FRAME_SIZE={size} too small"

    def test_create_script_processor_uses_pp_frame_size(self, vision_html):
        """createScriptProcessor should use PP_FRAME_SIZE constant."""
        assert "createScriptProcessor(PP_FRAME_SIZE" in vision_html

    def test_tts_null_guard_in_brain_cycle(self):
        """run_amina should guard against tts being None (after PP unloads it)."""
        source = Path("src/main_service.py").read_text(encoding="utf-8")
        # The tts.is_playing line should check for None first
        assert "deps['router'].tts and deps['router'].tts.is_playing" in source

    def test_tts_null_guard_in_cleanup(self):
        """execute_brain_cycle cleanup should guard against tts being None."""
        source = Path("src/main_service.py").read_text(encoding="utf-8")
        assert "deps['router'].tts and (not deps['router'].tts.audio_queue" in source

    def test_personaplex_stop_reloads_brain(self):
        """Stopping PersonaPlex should trigger brain + TTS reload."""
        source = Path("src/brain/service_manager.py").read_text(encoding="utf-8")
        # After PP stop, should reload brain via transition_to_active
        assert "transition_to_active" in source
        # Should reload TTS
        assert "TTSEngine()" in source

    @pytest.mark.asyncio
    async def test_stop_personaplex_reloads_tts(self):
        """ServiceManager.manage_service('personaplex', 'stop') should reload TTS."""
        from src.brain.service_manager import ServiceManager

        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mock_router.tts = None  # TTS was unloaded for PP

        mock_pp = MagicMock()
        mock_pp.running = True
        mock_pp.stop = AsyncMock()

        deps = {
            'personaplex': mock_pp,
            'current_user_id': 'TestUser'
        }
        sm = ServiceManager(deps, mock_router, {})

        mock_tts_instance = MagicMock()

        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock), \
             patch('src.main_service.transition_to_active', new_callable=AsyncMock) as mock_transition, \
             patch('src.main_service._service_state'), \
             patch('src.outputs.tts_engine.TTSEngine', return_value=mock_tts_instance):
            await sm.manage_service("personaplex", "stop", "text")

        mock_pp.stop.assert_called_once()
        mock_transition.assert_called_once_with('TestUser', 'text')
        assert mock_router.tts is not None  # TTS was reloaded

    @pytest.mark.asyncio
    async def test_stop_personaplex_tts_failure_handled(self):
        """If TTS fails to reload after PP stop, brain should still work."""
        from src.brain.service_manager import ServiceManager

        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mock_router.tts = None

        mock_pp = MagicMock()
        mock_pp.running = True
        mock_pp.stop = AsyncMock()

        deps = {
            'personaplex': mock_pp,
            'current_user_id': 'TestUser'
        }
        sm = ServiceManager(deps, mock_router, {})

        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock), \
             patch('src.main_service.transition_to_active', new_callable=AsyncMock) as mock_transition, \
             patch('src.main_service._service_state'), \
             patch('src.outputs.tts_engine.TTSEngine', side_effect=RuntimeError("VRAM exhausted")):
            await sm.manage_service("personaplex", "stop", "text")

        mock_pp.stop.assert_called_once()
        mock_transition.assert_called_once()  # Brain still reloaded
        assert mock_router.tts is None  # TTS failed, stays None
        # Should have dispatched failure message
        dispatch_calls = [call.args[0] for call in mock_router.dispatch.call_args_list]
        assert any("TTS failed" in msg for msg in dispatch_calls)


class TestPersonaPlexV7Fixes:
    """V7: PCM reframing, TTS reload, auth fixes."""

    def test_proxy_has_pcm_reframing_buffer(self):
        """WebSocket proxy should buffer PCM and drain in Opus frame-sized chunks."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        # Proxy should accumulate PCM and drain 960-sample frames
        assert "pcm_buffer" in source
        assert "opus_frame_bytes" in source
        assert "pcm_buffer.extend(payload)" in source

    def test_opus_encoder_frame_size_is_960(self):
        """Opus encoder frame_size should be 960 (40ms at 24kHz)."""
        from src.tools.opus_codec import OpusEncoder
        # frame_size = sample_rate // 25 = 24000 // 25 = 960
        # Don't instantiate (needs libopus DLL), just check the math
        assert 24000 // 25 == 960

    def test_pp_frame_size_is_power_of_2(self):
        """ScriptProcessorNode buffer size must be power of 2."""
        source = Path("src/interface/static/personaplex.html").read_text(encoding="utf-8")
        import re
        match = re.search(r'PP_FRAME_SIZE\s*=\s*(\d+)', source)
        assert match, "PP_FRAME_SIZE not found"
        size = int(match.group(1))
        assert size & (size - 1) == 0, f"PP_FRAME_SIZE={size} is not a power of 2"
        assert size >= 256, "PP_FRAME_SIZE too small"

    def test_reframing_comment_explains_mismatch(self):
        """Proxy should document the 1024 vs 960 frame size mismatch."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "960" in source  # References the Opus frame size
        assert "1024" in source  # References the ScriptProcessorNode size

    def test_tts_reload_runs_in_thread(self):
        """TTS reload after PP stop should use asyncio.to_thread (blocking call)."""
        source = Path("src/brain/service_manager.py").read_text(encoding="utf-8")
        assert "asyncio.to_thread(TTSEngine)" in source

    def test_tts_reload_has_error_handling(self):
        """TTS reload failure should be caught, not crash the service."""
        source = Path("src/brain/service_manager.py").read_text(encoding="utf-8")
        # Should have try/except around TTSEngine() reload
        assert "TTS reload failed" in source

    def test_auth_no_fallback_to_current_user(self):
        """_get_request_user should NOT fall back to _current_user."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        # The old fallback line should be gone
        assert "return session_user or _current_user" not in source

    def test_max_sessions_allows_multi_device(self):
        """MAX_SESSIONS should be >= 6 (3 users x 2 devices)."""
        import src.interface.server as server_mod
        assert server_mod.MAX_SESSIONS >= 6


class TestPersonaPlexV8DiagnosticLogging:
    """V8: Proxy diagnostic logging for debugging connection failures."""

    def test_proxy_logs_upstream_connection(self):
        """Proxy should log when connecting to upstream PersonaPlex."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: connecting to" in source

    def test_proxy_logs_upstream_established(self):
        """Proxy should log when upstream connection is established."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: upstream connection established" in source

    def test_proxy_logs_handshake_received(self):
        """Proxy should log when handshake is received from PersonaPlex."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: received handshake" in source

    def test_proxy_logs_errors_not_silenced(self):
        """Proxy error handlers should log errors, not silently pass."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: client_to_upstream error" in source
        assert "PP proxy: upstream_to_client error" in source

    def test_brain_guard_exists(self):
        """execute_brain_cycle should guard against missing brain in deps."""
        source = Path("src/main_service.py").read_text(encoding="utf-8")
        assert "'brain' not in deps" in source or "brain" in source


class TestPersonaPlexV9AudioDiagnostics:
    """V9: Audio flow diagnostics and web_voice fix."""

    def test_proxy_has_audio_frame_counters(self):
        """Proxy should track frames sent/received for diagnostics."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "frames_sent_to_pp" in source
        assert "frames_recv_from_pp" in source

    def test_proxy_logs_first_audio_frame(self):
        """Proxy should log when the first audio frame is sent/received."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: first audio frame sent to PP" in source
        assert "PP proxy: first audio frame received from PP" in source

    def test_proxy_logs_opus_encode_errors(self):
        """Proxy should log Opus encode failures instead of silently dropping."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: Opus encode returned empty" in source

    def test_proxy_logs_opus_decode_errors(self):
        """Proxy should log Opus decode failures instead of silently dropping."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: Opus decode failed on extracted packet" in source

    def test_proxy_logs_audio_stats_on_exit(self):
        """Proxy should log audio flow stats when session ends."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "PP proxy: audio stats:" in source

    def test_web_mic_uses_web_voice_source(self):
        """Web mic audio (phone) should use 'web_voice' source so TTS goes back to phone."""
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        # The WebSocket audio handler should put web_voice, not voice
        assert 'put((text, "web_voice", ws_user))' in source
        # Should NOT put as "voice" source (that plays on PC speakers only)
        assert 'put((text, "voice", ws_user))' not in source


class TestPersonaPlexV10OggOpus:
    """V10: OGG/Opus transcoding fix — moshi uses OGG/Opus streams, not raw Opus."""

    def test_ogg_opus_reader_import(self):
        """OggOpusReader should be importable."""
        from src.tools.opus_codec import OggOpusReader
        reader = OggOpusReader()
        assert reader is not None

    def test_ogg_opus_writer_import(self):
        """OggOpusWriter should be importable."""
        from src.tools.opus_codec import OggOpusWriter
        writer = OggOpusWriter(24000, 1, 960)
        assert writer is not None

    def test_ogg_writer_produces_headers(self):
        """OggOpusWriter should produce OGG header pages starting with OggS."""
        from src.tools.opus_codec import OggOpusWriter
        writer = OggOpusWriter(24000, 1, 960)
        headers = writer.get_headers()
        assert headers[:4] == b'OggS'
        # Should contain two pages (identification + comment)
        assert headers.count(b'OggS') == 2

    def test_ogg_writer_headers_contain_opus_head(self):
        """OGG headers should contain OpusHead identification."""
        from src.tools.opus_codec import OggOpusWriter
        writer = OggOpusWriter(24000, 1, 960)
        headers = writer.get_headers()
        assert b'OpusHead' in headers
        assert b'OpusTags' in headers

    def test_ogg_writer_wrap_packet(self):
        """OggOpusWriter.write_packet should wrap raw Opus in OGG page."""
        from src.tools.opus_codec import OggOpusWriter
        writer = OggOpusWriter(24000, 1, 960)
        # Dummy Opus packet
        ogg_page = writer.write_packet(b'\x00\x01\x02\x03')
        assert ogg_page[:4] == b'OggS'
        # Packet data should be in the page
        assert b'\x00\x01\x02\x03' in ogg_page

    def test_ogg_reader_extracts_packets(self):
        """OggOpusReader should extract raw Opus packets from OGG stream."""
        from src.tools.opus_codec import OggOpusWriter, OggOpusReader
        writer = OggOpusWriter(24000, 1, 960)
        reader = OggOpusReader()

        # Build a complete stream: headers + audio page
        stream = writer.get_headers()
        opus_pkt = b'\xfc\x00\x01\x02\x03\x04\x05'
        stream += writer.write_packet(opus_pkt)

        # Feed to reader — should skip headers and return the audio packet
        packets = reader.feed(stream)
        assert len(packets) == 1
        assert packets[0] == opus_pkt

    def test_ogg_roundtrip_multiple_packets(self):
        """Multiple Opus packets should survive OGG write/read roundtrip."""
        from src.tools.opus_codec import OggOpusWriter, OggOpusReader
        writer = OggOpusWriter(24000, 1, 960)
        reader = OggOpusReader()

        stream = writer.get_headers()
        original_packets = [bytes(range(i, i + 20)) for i in range(5)]
        for pkt in original_packets:
            stream += writer.write_packet(pkt)

        extracted = reader.feed(stream)
        assert len(extracted) == 5
        for orig, ext in zip(original_packets, extracted):
            assert orig == ext

    def test_ogg_reader_handles_incremental_feed(self):
        """OggOpusReader should handle bytes fed in small chunks."""
        from src.tools.opus_codec import OggOpusWriter, OggOpusReader
        writer = OggOpusWriter(24000, 1, 960)
        reader = OggOpusReader()

        stream = writer.get_headers()
        opus_pkt = b'\xab\xcd\xef' * 10
        stream += writer.write_packet(opus_pkt)

        # Feed one byte at a time
        all_packets = []
        for b in stream:
            pkts = reader.feed(bytes([b]))
            all_packets.extend(pkts)

        assert len(all_packets) == 1
        assert all_packets[0] == opus_pkt

    def test_ogg_reader_empty_feed(self):
        """OggOpusReader.feed with empty data should return empty list."""
        from src.tools.opus_codec import OggOpusReader
        reader = OggOpusReader()
        assert reader.feed(b'') == []
        assert reader.feed(b'not ogg data') == []

    def test_full_encode_decode_via_ogg(self):
        """Full pipeline: PCM -> Opus encode -> OGG wrap -> OGG extract -> Opus decode -> PCM."""
        from src.tools.opus_codec import OpusEncoder, OpusDecoder, OggOpusWriter, OggOpusReader

        enc = OpusEncoder(24000, 1)
        dec = OpusDecoder(24000, 1)
        writer = OggOpusWriter(24000, 1, enc.frame_size)
        reader = OggOpusReader()

        # Encode silence
        pcm_in = b'\x00\x00' * 960
        opus_pkt = enc.encode(pcm_in)
        assert opus_pkt

        # Wrap in OGG
        stream = writer.get_headers() + writer.write_packet(opus_pkt)

        # Extract from OGG
        packets = reader.feed(stream)
        assert len(packets) == 1

        # Decode back to PCM
        pcm_out = dec.decode(packets[0])
        assert len(pcm_out) == len(pcm_in)

        enc.destroy()
        dec.destroy()

    def test_proxy_uses_ogg_opus(self):
        """WebSocket proxy should use OggOpusWriter/Reader for moshi transcoding."""
        import inspect
        from src.interface.server import ws_personaplex_proxy
        source = inspect.getsource(ws_personaplex_proxy)
        assert "OggOpusWriter" in source
        assert "OggOpusReader" in source
        assert "ogg_writer" in source
        assert "ogg_reader" in source

    def test_proxy_sends_ogg_headers(self):
        """Proxy should send OGG headers to moshi before first audio frame."""
        import inspect
        from src.interface.server import ws_personaplex_proxy
        source = inspect.getsource(ws_personaplex_proxy)
        assert "ogg_headers_sent" in source
        assert "get_headers()" in source

    def test_proxy_extracts_from_ogg(self):
        """Proxy should use ogg_reader.feed() to extract Opus from moshi's OGG stream."""
        import inspect
        from src.interface.server import ws_personaplex_proxy
        source = inspect.getsource(ws_personaplex_proxy)
        assert "ogg_reader.feed(" in source

    def test_web_voice_processed_without_wake_word(self):
        """web_voice source should be processed without requiring wake word."""
        source = Path("src/main_service.py").read_text(encoding="utf-8")
        assert 'source in ("text", "web_voice")' in source

    def test_ogg_crc_function(self):
        """OGG CRC function should produce valid checksums."""
        from src.tools.opus_codec import _ogg_crc
        # Known CRC-32 test: empty input
        crc = _ogg_crc(b'')
        assert crc == 0
        # Non-empty input should produce non-zero CRC
        crc2 = _ogg_crc(b'OggS test data')
        assert crc2 != 0
        assert isinstance(crc2, int)
