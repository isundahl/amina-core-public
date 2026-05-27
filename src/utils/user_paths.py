"""Centralized user data path construction.

All user data lives under data/users/{user}/.
Media subdirectories: generated_images/, generated_videos/, generated_stories/.
Legacy paths (data/generated_images/{user}/, data/profile_{user}.json etc.)
are handled by migration code in memory_manager.py.
"""

import os
from pathlib import Path

# Base data directory: project_root/data
_DATA_DIR = Path(os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data")
))


def get_data_dir() -> Path:
    """Return the project's base data directory (data/)."""
    return _DATA_DIR


def get_user_dir(user: str) -> Path:
    """Return the base per-user directory: data/users/{user}/

    Creates the directory if it doesn't exist, UNLESS an encrypted .7z archive
    exists — creating an empty dir would mask the archive and orphan the
    encrypted data.

    Does NOT trigger migration — call user_data_dir() from memory_manager
    for that (migration is only needed at login time).
    """
    d = _DATA_DIR / "users" / user
    archive = _DATA_DIR / "users" / f"{user}.7z"
    if archive.exists() and not d.is_dir():
        # Encrypted archive exists with no dir — don't create empty dir
        return d
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_user_file(user: str, filename: str) -> Path:
    """Return a specific file path within the user directory.

    Example: get_user_file("Ian", "settings.json") -> data/users/Ian/settings.json
    """
    return get_user_dir(user) / filename


def _is_user_encrypted(user: str) -> bool:
    """Check if a user's .7z archive exists (data not yet decrypted)."""
    return (_DATA_DIR / "users" / f"{user}.7z").exists()


def get_user_images_dir(user: str | None) -> Path:
    """Return the image output directory for a user.

    New: data/users/{user}/generated_images/
    No user: data/generated_images/ (shared/legacy root)
    Creates the directory if it doesn't exist, UNLESS user data is encrypted.
    """
    if user:
        d = _DATA_DIR / "users" / user / "generated_images"
        if _is_user_encrypted(user):
            return d
    else:
        d = _DATA_DIR / "generated_images"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_user_videos_dir(user: str | None) -> Path:
    """Return the video output directory for a user.

    New: data/users/{user}/generated_videos/
    No user: data/generated_videos/ (shared/legacy root)
    Creates the directory if it doesn't exist, UNLESS user data is encrypted.
    """
    if user:
        d = _DATA_DIR / "users" / user / "generated_videos"
        if _is_user_encrypted(user):
            return d
    else:
        d = _DATA_DIR / "generated_videos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_user_stories_dir(user: str) -> Path:
    """Return the stories directory for a user.

    data/users/{user}/generated_stories/
    Creates the directory if it doesn't exist, UNLESS user data is encrypted.
    """
    d = _DATA_DIR / "users" / user / "generated_stories"
    if _is_user_encrypted(user):
        return d
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_music_dir() -> Path:
    """Return the root music library directory (AMINA_MUSIC_DIR or ~/Music)."""
    return Path(os.environ.get("AMINA_MUSIC_DIR", os.path.join(os.path.expanduser("~"), "Music")))


def get_generations_dir() -> Path:
    """Return the Amina Generations directory inside the music library."""
    return get_music_dir() / "Amina Generations"


def resolve_media_path(user: str, media_type: str, filename: str) -> Path | None:
    """Resolve a media file path, checking new per-user location first, then legacy.

    Args:
        user: user ID
        media_type: "generated_images", "generated_videos", or "generated_stories"
        filename: the file to look for

    Returns:
        Path to the file if found, or None.
    """
    # New per-user location
    new_path = _DATA_DIR / "users" / user / media_type / filename
    if new_path.exists():
        return new_path
    # Legacy location
    legacy_path = _DATA_DIR / media_type / user / filename
    if legacy_path.exists():
        return legacy_path
    return None
