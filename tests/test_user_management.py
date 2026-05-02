# tests/test_user_management.py
"""Tests for user management API endpoints in auth.py."""
import pytest
from unittest.mock import MagicMock, patch, AsyncMock


def _make_registry(**extra):
    base = {
        "_privileged": ["Admin", "Ian"],
        "Admin": ["override", "admin"],
        "Ian": ["code", "1234"],
        "Default": ["default", "1"],
    }
    base.update(extra)
    return base


# ── _is_privileged ────────────────────────────────────────────────────────────

class TestIsPrivileged:
    def test_admin_always_privileged(self):
        import src.interface.routes.auth as auth
        registry = _make_registry()
        with patch.object(auth, "_get_registry", return_value=registry):
            assert auth._is_privileged("Admin") is True

    def test_listed_user_privileged(self):
        import src.interface.routes.auth as auth
        registry = _make_registry()
        with patch.object(auth, "_get_registry", return_value=registry):
            assert auth._is_privileged("Ian") is True

    def test_unlisted_user_not_privileged(self):
        import src.interface.routes.auth as auth
        registry = _make_registry()
        with patch.object(auth, "_get_registry", return_value=registry):
            assert auth._is_privileged("Default") is False

    def test_unknown_user_not_privileged(self):
        import src.interface.routes.auth as auth
        registry = _make_registry()
        with patch.object(auth, "_get_registry", return_value=registry):
            assert auth._is_privileged("Ghost") is False


# ── api_list_users ────────────────────────────────────────────────────────────

class TestListUsers:
    def test_privileged_can_list(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        request = MagicMock()
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True):
            result = auth.api_list_users(request)
        assert "error" not in result
        assert "Ian" in result["users"]
        assert "Ian" in result["privileged"]

    def test_non_privileged_denied(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        with patch.object(srv, "_get_request_user", return_value="Default"), \
             patch.object(auth, "_is_privileged", return_value=False):
            result = auth.api_list_users(request)
        assert "error" in result

    def test_unauthenticated_denied(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        with patch.object(srv, "_get_request_user", return_value=None):
            result = auth.api_list_users(request)
        assert "error" in result

    def test_internal_keys_excluded(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        request = MagicMock()
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True):
            result = auth.api_list_users(request)
        assert "_privileged" not in result["users"]


# ── api_add_user ──────────────────────────────────────────────────────────────

class TestAddUser:
    @pytest.mark.asyncio
    async def test_add_new_user(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        request = MagicMock()
        request.json = AsyncMock(return_value={"username": "Maia", "keywords": ["code", "5678"]})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry") as mock_save:
            result = await auth.api_add_user(request)
        assert result.get("ok") is True
        assert "Maia" in registry
        mock_save.assert_called_once()

    @pytest.mark.asyncio
    async def test_duplicate_user_rejected(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        request = MagicMock()
        request.json = AsyncMock(return_value={"username": "Ian", "keywords": ["code", "9999"]})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True):
            result = await auth.api_add_user(request)
        assert "error" in result

    @pytest.mark.asyncio
    async def test_internal_key_rejected(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        request.json = AsyncMock(return_value={"username": "_special", "keywords": ["a"]})
        with patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True):
            result = await auth.api_add_user(request)
        assert "error" in result

    @pytest.mark.asyncio
    async def test_non_privileged_denied(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        request.json = AsyncMock(return_value={"username": "NewGuy", "keywords": ["a", "b"]})
        with patch.object(srv, "_get_request_user", return_value="Default"), \
             patch.object(auth, "_is_privileged", return_value=False):
            result = await auth.api_add_user(request)
        assert "error" in result

    @pytest.mark.asyncio
    async def test_new_user_auto_privileged(self):
        """Any user created via api_add_user is automatically added to _privileged list."""
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        request = MagicMock()
        request.json = AsyncMock(return_value={"username": "NewPerson", "keywords": ["hello", "world"]})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry"), \
             patch("src.interface.routes.memory.PROTECTED_USERS", set()), \
             patch("src.memory.memory_manager.AsyncMemoryManager") as mock_amm:
            mock_amm.privileged_users = []
            result = await auth.api_add_user(request)
        assert result.get("ok") is True
        assert "NewPerson" in registry.get("_privileged", [])


# ── api_delete_user ───────────────────────────────────────────────────────────

class TestDeleteUser:
    def test_delete_other_user(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry(Maia=["code", "5678"])
        request = MagicMock()
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry"):
            result = auth.api_delete_user("Maia", request)
        assert result.get("ok") is True
        assert "Maia" not in registry

    def test_cannot_delete_self(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        with patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True):
            result = auth.api_delete_user("Ian", request)
        assert "error" in result

    def test_cannot_delete_admin(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        with patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True):
            result = auth.api_delete_user("Admin", request)
        assert "error" in result

    def test_delete_removes_from_privileged(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        registry["_privileged"] = ["Ian", "Maia"]
        registry["Maia"] = ["code", "5678"]
        request = MagicMock()
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry"):
            result = auth.api_delete_user("Maia", request)
        assert result.get("ok") is True
        assert "Maia" not in registry.get("_privileged", [])

    def test_non_privileged_denied(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        with patch.object(srv, "_get_request_user", return_value="Default"), \
             patch.object(auth, "_is_privileged", return_value=False):
            result = auth.api_delete_user("Ian", request)
        assert "error" in result


# ── api_update_pin ────────────────────────────────────────────────────────────

class TestUpdatePin:
    @pytest.mark.asyncio
    async def test_privileged_can_update_any_pin(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        request = MagicMock()
        request.json = AsyncMock(return_value={"keywords": ["new", "9999"]})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry"), \
             patch.object(srv, "_sessions", {}):
            result = await auth.api_update_pin("Default", request)
        assert result.get("ok") is True
        assert registry["Default"] == ["new", "9999"]

    @pytest.mark.asyncio
    async def test_user_can_update_own_pin(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        request = MagicMock()
        request.json = AsyncMock(return_value={"keywords": ["code", "9999"]})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=False), \
             patch.object(auth, "_save_registry"), \
             patch.object(srv, "_sessions", {}):
            result = await auth.api_update_pin("Ian", request)
        assert result.get("ok") is True

    @pytest.mark.asyncio
    async def test_non_privileged_cannot_update_other(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        request.json = AsyncMock(return_value={"keywords": ["code", "9999"]})
        with patch.object(srv, "_get_request_user", return_value="Default"), \
             patch.object(auth, "_is_privileged", return_value=False):
            result = await auth.api_update_pin("Ian", request)
        assert "error" in result

    @pytest.mark.asyncio
    async def test_sessions_invalidated_on_pin_change(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        fake_sessions = {"tok1": "Ian", "tok2": "Default"}
        request = MagicMock()
        request.json = AsyncMock(return_value={"keywords": ["new", "pass"]})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry"), \
             patch.object(srv, "_sessions", fake_sessions):
            await auth.api_update_pin("Ian", request)
        assert "tok1" not in fake_sessions
        assert "tok2" in fake_sessions


# ── api_set_privileged ────────────────────────────────────────────────────────

class TestSetPrivileged:
    @pytest.mark.asyncio
    async def test_grant_privileged(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        assert "Default" not in registry["_privileged"]
        request = MagicMock()
        request.json = AsyncMock(return_value={"privileged": True})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Ian"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry"):
            result = await auth.api_set_privileged("Default", request)
        assert result.get("ok") is True
        assert "Default" in registry["_privileged"]

    @pytest.mark.asyncio
    async def test_revoke_privileged(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        registry = _make_registry()
        assert "Ian" in registry["_privileged"]
        request = MagicMock()
        request.json = AsyncMock(return_value={"privileged": False})
        with patch.object(auth, "_get_registry", return_value=registry), \
             patch.object(srv, "_get_request_user", return_value="Admin"), \
             patch.object(auth, "_is_privileged", return_value=True), \
             patch.object(auth, "_save_registry"):
            result = await auth.api_set_privileged("Ian", request)
        assert result.get("ok") is True
        assert "Ian" not in registry["_privileged"]

    @pytest.mark.asyncio
    async def test_non_privileged_denied(self):
        import src.interface.routes.auth as auth
        import src.interface.server as srv
        request = MagicMock()
        request.json = AsyncMock(return_value={"privileged": True})
        with patch.object(srv, "_get_request_user", return_value="Default"), \
             patch.object(auth, "_is_privileged", return_value=False):
            result = await auth.api_set_privileged("Default", request)
        assert "error" in result
