"""Tests for PersonaPlex Voice-to-Voice integration (ticket d4ac3b13).

Consolidated from V1-V10 test classes. HTML element/substring checks are parameterized.
Source code feature checks are parameterized. Functional tests (Opus codec, OGG, TTS reload)
are preserved individually.
"""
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
        for v in ALL_VOICES:
            assert v in VOICE_NAMES, f"Missing name for {v}"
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
        from src.brain.service_manager import PersonaPlexManager
        assert PersonaPlexManager is not None

    @pytest.mark.asyncio
    async def test_activation_request_personaplex(self):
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
            mock_manage.assert_not_called()
            assert "PersonaPlex" not in activated


class TestPersonaPlexEndpoints:
    """Test PersonaPlex API endpoints in server.py."""

    @pytest.mark.parametrize("route", [
        "/api/service/personaplex",
        "/ws/personaplex",
        "/api/service/personaplex/generate-prompts",
    ])
    def test_route_exists(self, route):
        from src.interface.server import app
        routes = [r.path for r in app.routes]
        assert route in routes


class TestPersonaPlexHTML:
    """Consolidated HTML feature tests for personaplex.html (V3-V6 UI elements)."""

    @pytest.fixture
    def html(self):
        html_path = Path(__file__).parent.parent / "src" / "interface" / "static" / "personaplex.html"
        return html_path.read_text(encoding="utf-8")

    @pytest.mark.parametrize("element_id", [
        "ppLaunchBtn", "voicePanel", "ppVoice", "ppPrompt", "ppConnectBtn",
        "ppTranscript", "ppMicBar", "ppMicBtn", "btnPTT", "btnAlwaysOn",
        "ppSwitchPromptBtn", "ppStyleDesc", "ppPromptCards",
    ])
    def test_html_element_exists(self, html, element_id):
        assert f'id="{element_id}"' in html

    @pytest.mark.parametrize("substring", [
        "togglePersonaPlex", "togglePPConnection", "switchPPPrompt", "generatePrompts",
        "mic-mode-toggle", "/ws/personaplex", "/api/service/personaplex/generate-prompts",
        "Amina", "warm, friendly, casual", "Kai", "Mimi", "NATF2", "NATM0",
        "PP_VOICE_NAMES", "PP_SAMPLE_RATE = 24000", "playPPPcm", "Int16Array",
        "createScriptProcessor", "onaudioprocess", "setPPMicMode",
        "0x04", "voice-active", "voice-speaking", "voice-breathe",
        "createAnalyser", "getByteFrequencyData", "startOrbAnimation",
        "Your name is", "fullPrompt", "NotAllowedError", "OverconstrainedError",
        "vp-collapse", "toggleVoicePanel",
    ])
    def test_html_contains(self, html, substring):
        assert substring in html

    @pytest.mark.parametrize("css_pattern", [
        "overflow-y: auto",
        "max-height: calc(100vh",
        "max-width: none",
        "font-size: 16px",
        "flex-shrink: 0",
        "sampleRate: { ideal:",
        "echoCancellation: { ideal:",
    ])
    def test_css_pattern_exists(self, html, css_pattern):
        assert css_pattern in html

    def test_script_processor_buffer_power_of_2(self, html):
        """ScriptProcessorNode buffer size must be a power of 2."""
        import re
        match = re.search(r'PP_FRAME_SIZE\s*=\s*(\d+)', html)
        assert match, "PP_FRAME_SIZE not found"
        size = int(match.group(1))
        assert size & (size - 1) == 0, f"PP_FRAME_SIZE={size} is not a power of 2"
        assert size >= 256
        assert "createScriptProcessor(PP_FRAME_SIZE" in html


class TestPersonaPlexVoiceMetadata:
    """Test voice metadata consistency."""

    def test_voice_descriptions_complete(self):
        from src.tools.personaplex_manager import VOICE_DESCRIPTIONS, ALL_VOICES
        assert len(VOICE_DESCRIPTIONS) == 18
        for voice in ALL_VOICES:
            assert voice in VOICE_DESCRIPTIONS, f"Missing description for {voice}"
            assert len(VOICE_DESCRIPTIONS[voice]) > 10, f"Description for {voice} too short"

    def test_torch_compile_disable_in_start(self):
        import inspect
        from src.tools.personaplex_manager import PersonaPlexManager
        source = inspect.getsource(PersonaPlexManager.start)
        assert "TORCH_COMPILE_DISABLE" in source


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
        assert enc.frame_size == 960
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
        pcm = b'\x00\x00' * 960
        opus_pkt = enc.encode(pcm)
        assert len(opus_pkt) > 0
        assert len(opus_pkt) < len(pcm)
        enc.destroy()

    def test_decode_roundtrip(self):
        from src.tools.opus_codec import OpusEncoder, OpusDecoder
        enc = OpusEncoder(24000, 1)
        dec = OpusDecoder(24000, 1)
        pcm = b'\x00\x00' * 960
        opus_pkt = enc.encode(pcm)
        decoded = dec.decode(opus_pkt)
        assert len(decoded) == len(pcm)
        enc.destroy()
        dec.destroy()

    def test_encode_nonsilence(self):
        import struct
        import math
        from src.tools.opus_codec import OpusEncoder
        enc = OpusEncoder(24000, 1)
        samples = []
        for i in range(960):
            val = int(16000 * math.sin(2 * math.pi * 440 * i / 24000))
            samples.append(struct.pack('<h', val))
        pcm = b''.join(samples)
        opus_pkt = enc.encode(pcm)
        assert len(opus_pkt) > 0
        silence_pkt = enc.encode(b'\x00\x00' * 960)
        assert opus_pkt != silence_pkt
        enc.destroy()


class TestPersonaPlexProxySource:
    """Consolidated proxy source code checks (V3-V10)."""

    @pytest.fixture
    def proxy_source(self):
        import inspect
        from src.interface.server import ws_personaplex_proxy
        return inspect.getsource(ws_personaplex_proxy)

    @pytest.mark.parametrize("required_string", [
        "OpusDecoder", "OpusEncoder", "opus_decoder",
        "_run_upstream_session",
        "pcm_buffer", "opus_frame_bytes", "pcm_buffer.extend(payload)",
        "OggOpusWriter", "OggOpusReader", "ogg_writer", "ogg_reader",
        "ogg_headers_sent", "get_headers()", "ogg_reader.feed(",
        "frames_sent_to_pp", "frames_recv_from_pp",
        "PP proxy: connecting to",
        "PP proxy: upstream connection established",
        "PP proxy: received handshake",
        "PP proxy: client_to_upstream error",
        "PP proxy: upstream_to_client error",
        "PP proxy: first audio frame sent to PP",
        "PP proxy: first audio frame received from PP",
        "PP proxy: Opus encode returned empty",
        "PP proxy: Opus decode failed on extracted packet",
        "PP proxy: audio stats:",
    ])
    def test_proxy_has_feature(self, proxy_source, required_string):
        assert required_string in proxy_source


class TestPersonaPlexSourceCodeFeatures:
    """Consolidated source code feature checks for non-proxy files (V4-V9)."""

    def test_port_check_methods_exist(self):
        from src.tools.personaplex_manager import PersonaPlexManager
        pp = PersonaPlexManager()
        assert hasattr(pp, '_is_port_in_use')
        assert hasattr(pp, '_wait_for_port_free')
        result = PersonaPlexManager._is_port_in_use(port=1)
        assert isinstance(result, bool)

    def test_socket_import(self):
        import src.tools.personaplex_manager as pm
        assert hasattr(pm, 'socket')

    @pytest.mark.parametrize("source_file,required_strings", [
        ("src/main_service.py", ["deps['router'].tts and deps['router'].tts.is_playing"]),
        ("src/main_service.py", ["deps['router'].tts and (not deps['router'].tts.audio_queue"]),
        ("src/brain/service_manager.py", ["transition_to_active", "TTSEngine()"]),
        ("src/brain/service_manager.py", ["asyncio.to_thread(TTSEngine)"]),
        ("src/brain/service_manager.py", ["TTS reload failed"]),
        ("src/interface/server.py", ["960", "1024"]),
    ])
    def test_source_has_feature(self, source_file, required_strings):
        source = Path(source_file).read_text(encoding="utf-8")
        for s in required_strings:
            assert s in source, f"Missing '{s}' in {source_file}"

    def test_manager_start_has_features(self):
        import inspect
        from src.tools.personaplex_manager import PersonaPlexManager
        source = inspect.getsource(PersonaPlexManager.start)
        assert "_is_port_in_use" in source
        assert "returncode" in source

    def test_manager_stop_has_features(self):
        import inspect
        from src.tools.personaplex_manager import PersonaPlexManager
        source = inspect.getsource(PersonaPlexManager.stop)
        assert "_wait_for_port_free" in source

    def test_auth_no_fallback_to_current_user(self):
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert "return session_user or _current_user" not in source

    def test_max_sessions_allows_multi_device(self):
        import src.interface.server as server_mod
        assert server_mod.MAX_SESSIONS >= 6

    def test_web_mic_uses_web_voice_source(self):
        source = Path("src/interface/server.py").read_text(encoding="utf-8")
        assert 'put((text, "web_voice", ws_user))' in source
        assert 'put((text, "voice", ws_user))' not in source

    def test_web_voice_processed_without_wake_word(self):
        source = Path("src/main_service.py").read_text(encoding="utf-8")
        assert 'source in ("text", "web_voice", "telegram")' in source


class TestPersonaPlexTTSReload:
    """Test TTS reload after PersonaPlex stop."""

    @pytest.mark.asyncio
    async def test_stop_personaplex_reloads_tts(self):
        from src.brain.service_manager import ServiceManager
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mock_router.tts = None

        mock_pp = MagicMock()
        mock_pp.running = True
        mock_pp.stop = AsyncMock()

        deps = {'personaplex': mock_pp, 'current_user_id': 'TestUser'}
        sm = ServiceManager(deps, mock_router, {})
        mock_tts_instance = MagicMock()

        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock), \
             patch('src.main_service.transition_to_active', new_callable=AsyncMock) as mock_transition, \
             patch('src.main_service._service_state'), \
             patch('src.outputs.tts_engine.TTSEngine', return_value=mock_tts_instance):
            await sm.manage_service("personaplex", "stop", "text")

        mock_pp.stop.assert_called_once()
        mock_transition.assert_called_once_with('TestUser', 'text')
        assert mock_router.tts is not None

    @pytest.mark.asyncio
    async def test_stop_personaplex_tts_failure_handled(self):
        from src.brain.service_manager import ServiceManager
        mock_router = MagicMock()
        mock_router.dispatch = AsyncMock()
        mock_router.tts = None

        mock_pp = MagicMock()
        mock_pp.running = True
        mock_pp.stop = AsyncMock()

        deps = {'personaplex': mock_pp, 'current_user_id': 'TestUser'}
        sm = ServiceManager(deps, mock_router, {})

        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock), \
             patch('src.main_service.transition_to_active', new_callable=AsyncMock) as mock_transition, \
             patch('src.main_service._service_state'), \
             patch('src.outputs.tts_engine.TTSEngine', side_effect=RuntimeError("VRAM exhausted")):
            await sm.manage_service("personaplex", "stop", "text")

        mock_pp.stop.assert_called_once()
        mock_transition.assert_called_once()
        assert mock_router.tts is None
        dispatch_calls = [call.args[0] for call in mock_router.dispatch.call_args_list]
        assert any("TTS failed" in msg for msg in dispatch_calls)


class TestOggOpusCodec:
    """Test OGG/Opus transcoding (V10)."""

    def test_ogg_opus_reader_import(self):
        from src.tools.opus_codec import OggOpusReader
        reader = OggOpusReader()
        assert reader is not None

    def test_ogg_opus_writer_import(self):
        from src.tools.opus_codec import OggOpusWriter
        writer = OggOpusWriter(24000, 1, 960)
        assert writer is not None

    def test_ogg_writer_produces_valid_headers(self):
        """OGG headers should start with OggS, have 2 pages, and contain OpusHead/OpusTags."""
        from src.tools.opus_codec import OggOpusWriter
        writer = OggOpusWriter(24000, 1, 960)
        headers = writer.get_headers()
        assert headers[:4] == b'OggS'
        assert headers.count(b'OggS') == 2
        assert b'OpusHead' in headers
        assert b'OpusTags' in headers

    def test_ogg_writer_wrap_packet(self):
        from src.tools.opus_codec import OggOpusWriter
        writer = OggOpusWriter(24000, 1, 960)
        ogg_page = writer.write_packet(b'\x00\x01\x02\x03')
        assert ogg_page[:4] == b'OggS'
        assert b'\x00\x01\x02\x03' in ogg_page

    def test_ogg_reader_extracts_packets(self):
        from src.tools.opus_codec import OggOpusWriter, OggOpusReader
        writer = OggOpusWriter(24000, 1, 960)
        reader = OggOpusReader()
        stream = writer.get_headers()
        opus_pkt = b'\xfc\x00\x01\x02\x03\x04\x05'
        stream += writer.write_packet(opus_pkt)
        packets = reader.feed(stream)
        assert len(packets) == 1
        assert packets[0] == opus_pkt

    def test_ogg_roundtrip_multiple_packets(self):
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
        from src.tools.opus_codec import OggOpusWriter, OggOpusReader
        writer = OggOpusWriter(24000, 1, 960)
        reader = OggOpusReader()
        stream = writer.get_headers()
        opus_pkt = b'\xab\xcd\xef' * 10
        stream += writer.write_packet(opus_pkt)
        all_packets = []
        for b in stream:
            pkts = reader.feed(bytes([b]))
            all_packets.extend(pkts)
        assert len(all_packets) == 1
        assert all_packets[0] == opus_pkt

    def test_ogg_reader_empty_feed(self):
        from src.tools.opus_codec import OggOpusReader
        reader = OggOpusReader()
        assert reader.feed(b'') == []
        assert reader.feed(b'not ogg data') == []

    def test_full_encode_decode_via_ogg(self):
        """Full pipeline: PCM -> Opus -> OGG -> extract -> Opus decode -> PCM."""
        from src.tools.opus_codec import OpusEncoder, OpusDecoder, OggOpusWriter, OggOpusReader
        enc = OpusEncoder(24000, 1)
        dec = OpusDecoder(24000, 1)
        writer = OggOpusWriter(24000, 1, enc.frame_size)
        reader = OggOpusReader()
        pcm_in = b'\x00\x00' * 960
        opus_pkt = enc.encode(pcm_in)
        assert opus_pkt
        stream = writer.get_headers() + writer.write_packet(opus_pkt)
        packets = reader.feed(stream)
        assert len(packets) == 1
        pcm_out = dec.decode(packets[0])
        assert len(pcm_out) == len(pcm_in)
        enc.destroy()
        dec.destroy()

    def test_ogg_crc_function(self):
        from src.tools.opus_codec import _ogg_crc
        crc = _ogg_crc(b'')
        assert crc == 0
        crc2 = _ogg_crc(b'OggS test data')
        assert crc2 != 0
        assert isinstance(crc2, int)
