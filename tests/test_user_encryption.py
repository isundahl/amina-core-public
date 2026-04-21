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


def test_encryption_key_derives_from_keywords(enc_env, monkeypatch):
    """_get_encryption_key should derive a SHA-256 key from the user's keyword list."""
    import hashlib

    data_dir, _ = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    expected = hashlib.sha256("test|password".encode()).hexdigest()

    from src.memory.user_encryption import _get_encryption_key
    key = _get_encryption_key(data_dir, "TestUser")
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


def test_is_encrypted_detects_orphaned_empty_dir(enc_env, monkeypatch):
    """is_encrypted should return True when archive exists alongside an empty directory."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data, is_encrypted
    encrypt_user_data(data_dir, "TestUser")
    # Simulate orphaned state: archive + empty dir
    user_dir.mkdir(parents=True, exist_ok=True)
    assert is_encrypted(data_dir, "TestUser") is True


def test_decrypt_handles_orphaned_empty_dir(enc_env, monkeypatch):
    """decrypt_user_data should remove empty orphaned dir and retry decryption."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data, decrypt_user_data
    encrypt_user_data(data_dir, "TestUser")
    # Simulate orphaned state: archive + empty dir
    user_dir.mkdir(parents=True, exist_ok=True)

    result = decrypt_user_data(data_dir, "TestUser")
    assert result is True
    assert (user_dir / "profile.json").exists()


def test_decrypt_cleanup_on_failure(enc_env, monkeypatch):
    """Failed decryption should clean up empty directory to preserve archive detectability."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data, decrypt_user_data, is_encrypted
    encrypt_user_data(data_dir, "TestUser")

    # Corrupt the archive to make extraction fail
    archive = Path(data_dir) / "users" / "TestUser.7z"
    archive.write_bytes(b"corrupted data")

    result = decrypt_user_data(data_dir, "TestUser")
    assert result is False
    # Archive should still be detectable after failed decryption
    assert archive.exists()
    # Empty dir should have been cleaned up
    assert not user_dir.exists() or not any(user_dir.iterdir())
    # is_encrypted should still return True
    assert is_encrypted(data_dir, "TestUser") is True


def test_raw_user_dir_guards_encrypted_archive(tmp_path):
    """_raw_user_dir should not create directory when encrypted archive exists."""
    data_dir = str(tmp_path / "data")
    os.makedirs(os.path.join(data_dir, "users"))
    # Create a fake archive
    archive_path = os.path.join(data_dir, "users", "EncUser.7z")
    with open(archive_path, "w", encoding="utf-8") as f:
        f.write("fake archive")

    from src.memory.memory_manager import _raw_user_dir
    result = _raw_user_dir(data_dir, "EncUser")
    # Should return the path but NOT create the directory
    assert result == os.path.join(data_dir, "users", "EncUser")
    assert not os.path.isdir(result)


def test_encrypt_refuses_to_overwrite_with_sparse_dir(enc_env, monkeypatch):
    """encrypt_user_data should refuse to overwrite an archive when the directory has too few files."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data
    # First encrypt normally
    encrypt_user_data(data_dir, "TestUser")
    archive = Path(data_dir) / "users" / "TestUser.7z"
    original_size = archive.stat().st_size
    assert original_size > 0

    # Simulate failed decryption aftermath: archive + dir with only marker files
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / ".migrated").write_text("migrated", encoding="utf-8")

    # Attempt to encrypt — should REFUSE because dir has < 2 content files
    result = encrypt_user_data(data_dir, "TestUser")
    assert result is False
    # Original archive should be preserved
    assert archive.exists()
    assert archive.stat().st_size == original_size


def test_raw_user_dir_guards_marker_only_dir(tmp_path):
    """_raw_user_dir should skip creation when archive exists and dir has only marker files."""
    data_dir = str(tmp_path / "data")
    users_dir = os.path.join(data_dir, "users")
    os.makedirs(users_dir)

    # Create fake archive
    archive_path = os.path.join(users_dir, "EncUser.7z")
    with open(archive_path, "w", encoding="utf-8") as f:
        f.write("fake archive")

    # Create dir with only marker files (failed decrypt aftermath)
    user_dir = os.path.join(users_dir, "EncUser")
    os.makedirs(user_dir)
    with open(os.path.join(user_dir, ".migrated"), "w", encoding="utf-8") as f:
        f.write("migrated")

    from src.memory.memory_manager import _raw_user_dir
    result = _raw_user_dir(data_dir, "EncUser")
    assert result == user_dir
    # Dir should still only contain marker files (not recreated/populated)
    contents = os.listdir(user_dir)
    assert contents == [".migrated"]


def test_decrypt_cleanup_removes_partial_dir(enc_env, monkeypatch):
    """Failed decryption should remove the directory even if it has partially extracted files."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    from src.memory.user_encryption import encrypt_user_data, decrypt_user_data, is_encrypted
    encrypt_user_data(data_dir, "TestUser")

    # Corrupt archive
    archive = Path(data_dir) / "users" / "TestUser.7z"
    archive.write_bytes(b"corrupted")

    result = decrypt_user_data(data_dir, "TestUser")
    assert result is False
    # Directory should be cleaned up completely
    assert not user_dir.exists()
    assert is_encrypted(data_dir, "TestUser") is True


def test_voice_preference_uses_centralized_function():
    """transition_to_active should use _apply_voice_preference from server.py, not inline code."""
    import inspect
    from src.main_service import transition_to_active
    source = inspect.getsource(transition_to_active)
    assert "_apply_voice_preference" in source
    # Should NOT have inline voice switching code (old pattern)
    assert "tts/set_voice" not in source


def test_active_state_recheck_after_queue_get():
    """Main loop should re-check state after INPUT_QUEUE.get() returns."""
    import inspect
    from src.main_service import run_amina
    source = inspect.getsource(run_amina)
    # After INPUT_QUEUE.get(), there should be a state re-check
    assert "State changed to" in source
    assert "while waiting on queue" in source


def test_requeue_input_on_state_change():
    """Main loop should re-queue dropped input instead of discarding it."""
    import inspect
    from src.main_service import run_amina
    source = inspect.getsource(run_amina)
    # Should re-queue, not drop
    assert "re-queuing input" in source
    assert "INPUT_QUEUE.put" in source


def test_encryption_has_timeout_in_transition_to_background():
    """Encryption in transition_to_background should use asyncio.wait_for with a timeout."""
    import inspect
    from src.main_service import transition_to_background
    source = inspect.getsource(transition_to_background)
    assert "wait_for" in source
    assert "timeout" in source
    assert "TimeoutError" in source


def test_user_paths_get_user_dir_guards_encrypted_archive(tmp_path, monkeypatch):
    """user_paths.get_user_dir should NOT create directory when .7z archive exists."""
    from src.utils import user_paths
    # Temporarily override _DATA_DIR
    monkeypatch.setattr(user_paths, "_DATA_DIR", tmp_path)
    users_dir = tmp_path / "users"
    users_dir.mkdir(parents=True)
    # Create a fake 7z archive
    (users_dir / "EncUser.7z").write_text("fake archive", encoding="utf-8")
    # get_user_dir should return the path but NOT create the directory
    result = user_paths.get_user_dir("EncUser")
    assert result == users_dir / "EncUser"
    assert not result.is_dir()


def test_user_paths_get_user_dir_creates_normally(tmp_path, monkeypatch):
    """user_paths.get_user_dir should create directory when no .7z archive exists."""
    from src.utils import user_paths
    monkeypatch.setattr(user_paths, "_DATA_DIR", tmp_path)
    users_dir = tmp_path / "users"
    users_dir.mkdir(parents=True)
    # No archive — should create directory
    result = user_paths.get_user_dir("NormalUser")
    assert result == users_dir / "NormalUser"
    assert result.is_dir()


def test_user_paths_images_dir_guards_encrypted_archive(tmp_path, monkeypatch):
    """get_user_images_dir should NOT create parent dir when .7z archive exists."""
    from src.utils import user_paths
    monkeypatch.setattr(user_paths, "_DATA_DIR", tmp_path)
    users_dir = tmp_path / "users"
    users_dir.mkdir(parents=True)
    # Create .7z archive
    (users_dir / "EncUser.7z").write_bytes(b"fake archive")
    result = user_paths.get_user_images_dir("EncUser")
    # Should return path but NOT create the user directory
    assert result == users_dir / "EncUser" / "generated_images"
    assert not (users_dir / "EncUser").is_dir()


def test_user_paths_videos_dir_guards_encrypted_archive(tmp_path, monkeypatch):
    """get_user_videos_dir should NOT create parent dir when .7z archive exists."""
    from src.utils import user_paths
    monkeypatch.setattr(user_paths, "_DATA_DIR", tmp_path)
    users_dir = tmp_path / "users"
    users_dir.mkdir(parents=True)
    (users_dir / "EncUser.7z").write_bytes(b"fake archive")
    result = user_paths.get_user_videos_dir("EncUser")
    assert result == users_dir / "EncUser" / "generated_videos"
    assert not (users_dir / "EncUser").is_dir()


def test_user_paths_stories_dir_guards_encrypted_archive(tmp_path, monkeypatch):
    """get_user_stories_dir should NOT create parent dir when .7z archive exists."""
    from src.utils import user_paths
    monkeypatch.setattr(user_paths, "_DATA_DIR", tmp_path)
    users_dir = tmp_path / "users"
    users_dir.mkdir(parents=True)
    (users_dir / "EncUser.7z").write_bytes(b"fake archive")
    result = user_paths.get_user_stories_dir("EncUser")
    assert result == users_dir / "EncUser" / "generated_stories"
    assert not (users_dir / "EncUser").is_dir()


def test_user_paths_images_dir_creates_when_no_archive(tmp_path, monkeypatch):
    """get_user_images_dir should create dir normally when no archive exists."""
    from src.utils import user_paths
    monkeypatch.setattr(user_paths, "_DATA_DIR", tmp_path)
    users_dir = tmp_path / "users"
    users_dir.mkdir(parents=True)
    result = user_paths.get_user_images_dir("NormalUser")
    assert result.is_dir()


def test_tts_api_passes_voice_id_on_start():
    """TTS API endpoint should pass user's preferred voice when starting CosyVoice."""
    import inspect
    # TTS toggle endpoint is now in routes/services.py (import server first to avoid circular import)
    import src.interface.server  # noqa: F401 — ensures routes are loaded
    import src.interface.routes.services as svc_mod
    source = inspect.getsource(svc_mod)
    # Find the TTS toggle section — it should pass voice_id to start()
    tts_section_start = source.find("start\", \"launch\", \"enable\"")
    assert tts_section_start > 0
    tts_section = source[tts_section_start:tts_section_start + 500]
    assert "voice_id" in tts_section or "preferred_voice" in tts_section


def test_find_7z_exe():
    """_find_7z_exe should detect the native 7z binary if installed."""
    from src.memory.user_encryption import _find_7z_exe
    result = _find_7z_exe()
    # On Ian's machine, 7z.exe is at C:\Program Files\7-Zip\7z.exe
    # On CI/other machines, it may not be installed — that's OK, we test the function works
    if os.path.isfile(r"C:\Program Files\7-Zip\7z.exe"):
        assert result is not None
        assert result.endswith("7z.exe")
    # If not installed, result is None — still valid


def test_native_encrypt_decrypt_round_trip(enc_env, monkeypatch):
    """Native 7z.exe encrypt+decrypt should preserve all files when available."""
    from src.memory.user_encryption import _find_7z_exe
    if not _find_7z_exe():
        pytest.skip("7z.exe not installed — skipping native test")

    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    # Add a subdirectory with nested files
    subdir = user_dir / "chats"
    subdir.mkdir()
    (subdir / "chat_001.json").write_text('{"msgs": ["hello"]}', encoding="utf-8")

    from src.memory.user_encryption import encrypt_user_data, decrypt_user_data
    assert encrypt_user_data(data_dir, "TestUser") is True
    assert not user_dir.exists()

    archive = Path(data_dir) / "users" / "TestUser.7z"
    assert archive.exists()
    assert archive.stat().st_size > 0

    assert decrypt_user_data(data_dir, "TestUser") is True
    assert user_dir.is_dir()
    assert (user_dir / "profile.json").exists()
    assert (user_dir / "chats" / "chat_001.json").exists()
    content = json.loads((user_dir / "chats" / "chat_001.json").read_text(encoding="utf-8"))
    assert content == {"msgs": ["hello"]}


def test_fallback_to_py7zr_when_no_7z_exe(enc_env, monkeypatch):
    """When 7z.exe is not found, encryption should fall back to py7zr."""
    data_dir, user_dir = enc_env
    monkeypatch.chdir(Path(data_dir).parent)

    # Force _find_7z_exe to return None
    import src.memory.user_encryption as enc_mod
    monkeypatch.setattr(enc_mod, "_find_7z_exe", lambda: None)

    result = enc_mod.encrypt_user_data(data_dir, "TestUser")
    assert result is True
    archive = Path(data_dir) / "users" / "TestUser.7z"
    assert archive.exists()
    assert not user_dir.exists()

    # Decrypt with py7zr fallback too
    result = enc_mod.decrypt_user_data(data_dir, "TestUser")
    assert result is True
    assert (user_dir / "profile.json").exists()


def test_encryption_uses_subprocess_for_native():
    """user_encryption module should use subprocess for native 7z.exe."""
    import inspect
    from src.memory.user_encryption import _encrypt_native, _decrypt_native
    enc_source = inspect.getsource(_encrypt_native)
    dec_source = inspect.getsource(_decrypt_native)
    assert "subprocess.run" in enc_source
    assert "subprocess.run" in dec_source
    assert "-mhe=on" in enc_source  # header encryption
    assert "-p{key}" in enc_source or "-p" in enc_source  # password flag


def test_encrypt_retries_cleanup_on_stubborn_dirs():
    """encrypt_user_data should retry directory cleanup if rmtree leaves empty dirs."""
    import inspect
    from src.memory import user_encryption
    source = inspect.getsource(user_encryption.encrypt_user_data)
    # Verify the retry cleanup pattern exists
    assert "ignore_errors=True" in source, "shutil.rmtree should use ignore_errors=True"
    assert "os.walk" in source, "Should walk remaining dirs bottom-up to clean up"
    assert "os.rmdir" in source, "Should try rmdir on each leftover dir"
