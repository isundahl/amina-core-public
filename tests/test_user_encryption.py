"""Tests for user data encryption/decryption."""
import os
import json
import pytest
from pathlib import Path


@pytest.fixture
def enc_env(tmp_path):
    """Set up a test environment with user dir and registry."""
    data_dir = str(tmp_path / "data")
    os.makedirs(data_dir)

    # Create user directory with some files
    user_dir = tmp_path / "data" / "users" / "TestUser"
    user_dir.mkdir(parents=True)
    (user_dir / "profile.json").write_text('{"test": true}', encoding="utf-8")
    (user_dir / "recent.json").write_text('[]', encoding="utf-8")
    (user_dir / "settings.json").write_text('{"encrypt_data": true}', encoding="utf-8")

    # Create user_registry.json with test keywords (flat dict format)
    registry = {"TestUser": ["test", "password"]}
    (tmp_path / "data" / "user_registry.json").write_text(json.dumps(registry), encoding="utf-8")

    return data_dir, user_dir


def test_encrypt_creates_archive(enc_env, monkeypatch):
    """Encrypting user data should create a .7z archive and remove the directory."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data
    result = encrypt_user_data(data_dir, "TestUser")
    assert result is True
    archive = Path(data_dir) / "users" / "TestUser.7z"
    assert archive.exists()
    assert archive.stat().st_size > 0
    assert not user_dir.exists()


def test_decrypt_restores_files(enc_env, monkeypatch):
    """Decrypting should restore the original files from the archive."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data, decrypt_user_data
    encrypt_user_data(data_dir, "TestUser")
    assert not user_dir.exists()

    result = decrypt_user_data(data_dir, "TestUser")
    assert result is True
    assert user_dir.is_dir()
    assert (user_dir / "profile.json").exists()
    content = json.loads((user_dir / "profile.json").read_text(encoding="utf-8"))
    assert content == {"test": True}
    # Archive should be removed after successful decryption
    assert not (Path(data_dir) / "users" / "TestUser.7z").exists()


def test_encrypt_no_dir_returns_false(enc_env, monkeypatch):
    """Encrypting a non-existent user should return False."""
    data_dir, _ = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data
    result = encrypt_user_data(data_dir, "NonExistent")
    assert result is False


def test_encrypt_no_key_returns_false(enc_env, monkeypatch):
    """Encrypting without a registry key should return False."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)
    # Remove the user from registry
    registry_path = Path(data_dir) / "user_registry.json"
    registry_path.write_text('{}', encoding="utf-8")

    from src.memory.user_encryption import encrypt_user_data
    result = encrypt_user_data(data_dir, "TestUser")
    assert result is False
    assert user_dir.is_dir()  # Directory should be preserved


def test_is_encrypted(enc_env, monkeypatch):
    """is_encrypted should detect the encryption state correctly."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data, is_encrypted
    assert is_encrypted(data_dir, "TestUser") is False
    encrypt_user_data(data_dir, "TestUser")
    assert is_encrypted(data_dir, "TestUser") is True


def test_decrypt_no_archive_returns_false(enc_env, monkeypatch):
    """Decrypting without an archive should return False."""
    data_dir, _ = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import decrypt_user_data
    result = decrypt_user_data(data_dir, "TestUser")
    assert result is False


def test_round_trip_preserves_all_files(enc_env, monkeypatch):
    """Encrypt then decrypt should preserve all original files."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    # Add a subdirectory with nested files
    subdir = user_dir / "chats"
    subdir.mkdir()
    (subdir / "chat_001.json").write_text('{"msgs": []}', encoding="utf-8")

    from src.memory.user_encryption import encrypt_user_data, decrypt_user_data
    encrypt_user_data(data_dir, "TestUser")
    decrypt_user_data(data_dir, "TestUser")

    assert (user_dir / "profile.json").exists()
    assert (user_dir / "recent.json").exists()
    assert (user_dir / "settings.json").exists()
    assert (user_dir / "chats" / "chat_001.json").exists()
    content = json.loads((user_dir / "chats" / "chat_001.json").read_text(encoding="utf-8"))
    assert content == {"msgs": []}


def test_settings_page_has_encrypt_toggle():
    """Settings page should have the encrypt data toggle."""
    html = Path("src/interface/static/settings.html").read_text(encoding="utf-8")
    assert "encryptDataToggle" in html
    assert "encrypt_data" in html
    assert "Encrypt User Data" in html


def test_transition_to_background_has_encryption_hook():
    """transition_to_background should call encrypt_user_data when enabled."""
    import inspect
    from src.main_service import transition_to_background
    source = inspect.getsource(transition_to_background)
    assert "encrypt_user_data" in source
    assert "encrypt_data" in source


def test_transition_to_active_has_decryption_hook():
    """transition_to_active should call decrypt_user_data for encrypted users."""
    import inspect
    from src.main_service import transition_to_active
    source = inspect.getsource(transition_to_active)
    assert "decrypt_user_data" in source
    assert "is_encrypted" in source


def test_logout_endpoint_calls_transition_to_background():
    """Logout API should call the transition_to_background callback."""
    import inspect
    from src.interface.server import api_auth_logout
    source = inspect.getsource(api_auth_logout)
    assert "_logout_callback" in source


def test_logout_callback_hook_exists():
    """Server should have set_logout_callback hook wired to transition_to_background."""
    import inspect
    from src.main_service import run_amina
    source = inspect.getsource(run_amina)
    assert "set_logout_callback" in source
    assert "transition_to_background" in source


def test_encryption_key_derives_from_keywords():
    """_get_encryption_key should derive a SHA-256 key from the user's keyword list."""
    import json
    import hashlib
    from pathlib import Path
    from unittest.mock import patch

    registry = {"TestUser": ["code", "821"]}
    expected = hashlib.sha256("code|821".encode()).hexdigest()

    with patch.object(Path, 'exists', return_value=True), \
         patch.object(Path, 'read_text', return_value=json.dumps(registry)):
        from src.memory.user_encryption import _get_encryption_key
        key = _get_encryption_key("TestUser")
        assert key == expected


def test_subpages_have_state_redirect():
    """All user-facing HTML pages should check /api/service/state for BACKGROUND."""
    pages_to_check = [
        "tickets.html",
        "story_studio.html",
    ]
    for page in pages_to_check:
        html = Path(f"src/interface/static/{page}").read_text(encoding="utf-8")
        assert "/api/service/state" in html, f"{page} missing state redirect check"
