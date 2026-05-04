"""Tests for multi-user Phase 3: service ownership and VRAM conflict resolution."""
import pytest
import time
from unittest.mock import MagicMock, AsyncMock, patch

from src.brain.service_manager import ServiceManager


def _make_sm(deps=None):
    """Create a ServiceManager with minimal mock deps."""
    deps = deps if deps is not None else {}
    router = MagicMock()
    router.dispatch = AsyncMock()
    sm = ServiceManager(deps, router, {})
    return sm


class TestServiceOwnership:
    """Test service ownership tracking."""

    def test_set_owner(self):
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        assert sm.get_owner("composer") == "Ian"

    def test_clear_owner(self):
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        sm.clear_owner("composer")
        assert sm.get_owner("composer") is None

    def test_get_owner_returns_none_if_unowned(self):
        sm = _make_sm()
        assert sm.get_owner("composer") is None

    def test_set_owner_only_vram_services(self):
        sm = _make_sm()
        sm.set_owner("vision", "Ian")  # Not a VRAM service
        assert sm.get_owner("vision") is None

    def test_get_all_owners(self):
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        sm.set_owner("personaplex", "Maia")
        owners = sm.get_all_owners()
        assert owners == {"composer": "Ian", "personaplex": "Maia"}


class TestVRAMConflicts:
    """Test VRAM conflict detection."""

    def test_no_conflict_same_user(self):
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        conflicts = sm.get_vram_conflicts("image_gen", "Ian")
        assert conflicts == []

    def test_no_conflict_when_no_services(self):
        sm = _make_sm()
        conflicts = sm.get_vram_conflicts("composer", "Ian")
        assert conflicts == []

    def test_personaplex_conflicts_with_other_user_service(self):
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        conflicts = sm.get_vram_conflicts("personaplex", "Maia")
        assert len(conflicts) == 1
        assert conflicts[0] == ("composer", "Ian")

    def test_existing_personaplex_blocks_other_user(self):
        sm = _make_sm()
        sm.set_owner("personaplex", "Ian")
        conflicts = sm.get_vram_conflicts("composer", "Maia")
        assert len(conflicts) == 1
        assert conflicts[0] == ("personaplex", "Ian")


class TestDeloadRequests:
    """Test deload request lifecycle."""

    @pytest.mark.asyncio
    async def test_request_deload_creates_pending(self):
        sm = _make_sm()
        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock):
            request_id = await sm.request_deload("Maia", "personaplex", "composer", "Ian")
        assert request_id in sm._pending_requests
        req = sm._pending_requests[request_id]
        assert req["requester"] == "Maia"
        assert req["owner"] == "Ian"
        assert req["blocking_service"] == "composer"

    @pytest.mark.asyncio
    async def test_request_deload_sends_websocket_event(self):
        sm = _make_sm()
        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock) as mock_broadcast:
            await sm.request_deload("Maia", "personaplex", "composer", "Ian")
        mock_broadcast.assert_called_once()
        payload = mock_broadcast.call_args[0][0]
        assert payload["type"] == "service_deload_request"
        assert payload["requester"] == "Maia"
        assert mock_broadcast.call_args[1]["user"] == "Ian"

    @pytest.mark.asyncio
    async def test_respond_approved(self):
        sm = _make_sm()
        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock):
            request_id = await sm.request_deload("Maia", "personaplex", "composer", "Ian")
        # Mock the stop/start to avoid real service calls
        with patch.object(sm, '_stop_service', new_callable=AsyncMock) as mock_stop, \
             patch.object(sm, '_start_service', new_callable=AsyncMock) as mock_start, \
             patch('src.interface.server.broadcast_event', new_callable=AsyncMock):
            result = await sm.respond_to_deload(request_id, True, source="text")
        assert result is True
        mock_stop.assert_called_once_with("composer", "text")
        mock_start.assert_called_once_with("personaplex", "text")
        assert request_id not in sm._pending_requests

    @pytest.mark.asyncio
    async def test_respond_denied(self):
        sm = _make_sm()
        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock):
            request_id = await sm.request_deload("Maia", "personaplex", "composer", "Ian")
        with patch('src.interface.server.broadcast_event', new_callable=AsyncMock) as mock_broadcast:
            result = await sm.respond_to_deload(request_id, False, source="text")
        assert result is False
        # Should notify requester
        assert any(c[1].get("user") == "Maia" for c in mock_broadcast.call_args_list)

    @pytest.mark.asyncio
    async def test_respond_expired_request(self):
        sm = _make_sm()
        result = await sm.respond_to_deload("nonexistent", True)
        assert result is False

    def test_cleanup_expired_requests(self):
        sm = _make_sm()
        sm._pending_requests["old"] = {
            "requester": "Maia", "requested_service": "personaplex",
            "blocking_service": "composer", "owner": "Ian",
            "timestamp": time.time() - 300,  # 5 minutes ago
        }
        sm._pending_requests["recent"] = {
            "requester": "Maia", "requested_service": "image_gen",
            "blocking_service": "composer", "owner": "Ian",
            "timestamp": time.time(),
        }
        sm.cleanup_expired_requests(max_age=120)
        assert "old" not in sm._pending_requests
        assert "recent" in sm._pending_requests


class TestManageServiceOwnership:
    """Test that manage_service integrates ownership tracking."""

    @pytest.mark.asyncio
    async def test_start_sets_owner(self):
        sm = _make_sm({"composer": True})
        with patch.object(sm, '_start_service', new_callable=AsyncMock):
            await sm.manage_service("composer", "enable", source="text", user="Ian")
        assert sm.get_owner("composer") == "Ian"

    @pytest.mark.asyncio
    async def test_stop_clears_owner(self):
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        with patch.object(sm, '_stop_service', new_callable=AsyncMock):
            await sm.manage_service("composer", "stop", source="text", user="Ian")
        assert sm.get_owner("composer") is None

    @pytest.mark.asyncio
    async def test_conflict_auto_reclaim_idle_user(self):
        """If the owner is idle (>60s), their service is auto-reclaimed."""
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        # Mock LAST_INTERACTION to be very old (idle for 5 minutes)
        with patch.object(sm, '_stop_service', new_callable=AsyncMock) as mock_stop, \
             patch.object(sm, '_start_service', new_callable=AsyncMock) as mock_start, \
             patch('src.main_service.LAST_INTERACTION', time.time() - 300), \
             patch('src.main_service.CONVERSATION_TIMEOUT', 10):
            await sm.manage_service("personaplex", "enable", source="text", user="Maia")
        # Should have stopped the blocking service and started the new one
        mock_stop.assert_called_once_with("composer", "text")
        mock_start.assert_called_once_with("personaplex", "text")
        assert sm.get_owner("composer") is None
        assert sm.get_owner("personaplex") == "Maia"

    @pytest.mark.asyncio
    async def test_conflict_sends_popup_to_active_user(self):
        """If the owner is active, a deload popup is sent instead of auto-claiming."""
        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        with patch.object(sm, '_stop_service', new_callable=AsyncMock) as mock_stop, \
             patch.object(sm, '_start_service', new_callable=AsyncMock) as mock_start, \
             patch('src.main_service.LAST_INTERACTION', time.time() - 5), \
             patch('src.main_service.CONVERSATION_TIMEOUT', 10), \
             patch('src.interface.server.broadcast_event', new_callable=AsyncMock) as mock_broadcast:
            await sm.manage_service("personaplex", "enable", source="text", user="Maia")
        # Should NOT have stopped the service or started the new one
        mock_stop.assert_not_called()
        mock_start.assert_not_called()
        # Should have sent a deload request popup
        assert len(sm._pending_requests) == 1
        # Should have broadcast to the owner
        calls = [c for c in mock_broadcast.call_args_list
                 if c[0][0].get("type") == "service_deload_request"]
        assert len(calls) == 1


class TestServiceStatusOwner:
    """Test that service status endpoints include owner."""

    def test_composer_status_includes_owner(self):
        from src.interface.server import app
        from starlette.testclient import TestClient

        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        with patch('src.interface.server._deps', {'composer': True, 'service_manager': sm}):
            client = TestClient(app)
            resp = client.get("/api/service/composer")
            data = resp.json()
        assert data["active"] is True
        assert data["owner"] == "Ian"

    def test_owners_endpoint(self):
        from src.interface.server import app
        from starlette.testclient import TestClient

        sm = _make_sm()
        sm.set_owner("composer", "Ian")
        sm.set_owner("image_gen", "Maia")
        with patch('src.interface.server._deps', {'service_manager': sm}):
            client = TestClient(app)
            resp = client.get("/api/service/owners")
            data = resp.json()
        assert data["owners"]["composer"] == "Ian"
        assert data["owners"]["image_gen"] == "Maia"


class TestAtmosphereOwnership:
    """Test multi-user atmosphere ownership (Phase 3.3)."""

    def _make_atm(self):
        from src.tools.atmosphere import AtmosphereManager
        atm = AtmosphereManager()
        return atm

    @pytest.mark.asyncio
    async def test_first_user_sets_owner(self):
        atm = self._make_atm()
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='{"lights": [], "mode": "static"}')
        result = await atm.generate_room_scene("cozy", brain, user="Ian")
        assert result is True
        assert atm.owner == "Ian"
        assert atm.owner_last_active > 0

    @pytest.mark.asyncio
    async def test_same_owner_updates_scene(self):
        atm = self._make_atm()
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='{"lights": [], "mode": "static"}')
        await atm.generate_room_scene("cozy", brain, user="Ian")
        result = await atm.generate_room_scene("bright", brain, user="Ian")
        assert result is True

    @pytest.mark.asyncio
    async def test_different_user_blocked_when_owner_active(self):
        atm = self._make_atm()
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='{"lights": [], "mode": "static"}')
        await atm.generate_room_scene("cozy", brain, user="Ian")
        # Maia tries to change lighting while Ian is active
        result = await atm.generate_room_scene("party", brain, user="Maia")
        assert result is False
        assert atm.owner == "Ian"  # Ian still owns

    @pytest.mark.asyncio
    async def test_different_user_allowed_after_owner_idle(self):
        atm = self._make_atm()
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='{"lights": [], "mode": "static"}')
        await atm.generate_room_scene("cozy", brain, user="Ian")
        # Simulate Ian being idle for >60s
        atm.owner_last_active = time.monotonic() - 61.0
        result = await atm.generate_room_scene("party", brain, user="Maia")
        assert result is True
        assert atm.owner == "Maia"

    @pytest.mark.asyncio
    async def test_no_user_always_applies(self):
        """Calls without user context (legacy / PC mood) always pass through."""
        atm = self._make_atm()
        brain = AsyncMock()
        brain.chat_text = AsyncMock(return_value='{"lights": [], "mode": "static"}')
        await atm.generate_room_scene("cozy", brain, user="Ian")
        result = await atm.generate_room_scene("dim", brain, user=None)
        assert result is True  # No user = no ownership check

    def test_owners_endpoint_includes_atmosphere(self):
        from src.interface.server import app
        from starlette.testclient import TestClient

        sm = _make_sm()
        with patch('src.interface.server._deps', {'service_manager': sm}), \
             patch('src.tools.atmosphere.manager') as mock_atm:
            mock_atm.owner = "Ian"
            client = TestClient(app)
            resp = client.get("/api/service/owners")
            data = resp.json()
        assert data["owners"].get("atmosphere") == "Ian"


class TestVRAMAutoPrompt:
    """Test that _start_service checks VRAM and broadcasts warnings."""

    @pytest.mark.asyncio
    async def test_start_service_warns_on_low_vram(self):
        """When VRAM is insufficient, a vram_warning event is broadcast before starting."""
        sm = _make_sm({"current_user_id": "Ian"})
        low_vram = {"ok": False, "free_mb": 2000, "needed_mb": 6000,
                     "suggestions": ["Need ~6000MB VRAM, only 2000MB free (short 4000MB)",
                                     "Stop the Composer service"]}
        with patch('src.main_service.check_vram_for_service', return_value=low_vram), \
             patch('src.interface.server.broadcast_event', new_callable=AsyncMock) as mock_broadcast:
            # _start_service will fail on the actual service init, but VRAM warning should fire first
            await sm._start_service("composer", source="text")
        # Find the vram_warning broadcast
        vram_calls = [c for c in mock_broadcast.call_args_list
                      if c[0][0].get("type") == "vram_warning"]
        assert len(vram_calls) == 1
        payload = vram_calls[0][0][0]
        assert payload["service"] == "composer"
        assert payload["free_mb"] == 2000
        assert payload["needed_mb"] == 6000
        assert "Stop the Composer service" in payload["suggestions"]

    @pytest.mark.asyncio
    async def test_start_service_no_warning_when_vram_ok(self):
        """When VRAM is sufficient, no vram_warning event is broadcast."""
        sm = _make_sm({"current_user_id": "Ian"})
        ok_vram = {"ok": True, "free_mb": 10000, "needed_mb": 4000, "suggestions": []}
        with patch('src.main_service.check_vram_for_service', return_value=ok_vram), \
             patch('src.interface.server.broadcast_event', new_callable=AsyncMock) as mock_broadcast:
            await sm._start_service("composer", source="text")
        vram_calls = [c for c in mock_broadcast.call_args_list
                      if c[0][0].get("type") == "vram_warning"]
        assert len(vram_calls) == 0

    @pytest.mark.asyncio
    async def test_start_service_vram_check_covers_vision(self):
        """Vision service also gets VRAM checked even though not in VRAM_SERVICES."""
        sm = _make_sm({"current_user_id": "Ian"})
        low_vram = {"ok": False, "free_mb": 1000, "needed_mb": 5500,
                     "suggestions": ["Need ~5500MB VRAM"]}
        with patch('src.main_service.check_vram_for_service', return_value=low_vram), \
             patch('src.interface.server.broadcast_event', new_callable=AsyncMock) as mock_broadcast:
            await sm._start_service("vision", source="text")
        vram_calls = [c for c in mock_broadcast.call_args_list
                      if c[0][0].get("type") == "vram_warning"]
        assert len(vram_calls) == 1
