"""Encrypt/decrypt per-user data directories using 7zip (AES-256).

Encrypts data/users/{user}/ into data/users/{user}.7z on logout/background.
Decrypts back on login/active transition.
Encryption key derived from user_registry.json passcodes (already hashed).
"""
import os
import shutil
import logging
from pathlib import Path

logger = logging.getLogger("Amina.Encryption")

_ARCHIVE_EXT = ".7z"


def _get_user_dir(base_data_dir: str, user: str) -> Path:
    return Path(base_data_dir) / "users" / user


def _get_archive_path(base_data_dir: str, user: str) -> Path:
    return Path(base_data_dir) / "users" / f"{user}{_ARCHIVE_EXT}"


def _get_encryption_key(base_data_dir: str, user: str) -> str | None:
    """Derive encryption key from the user's passcode keywords in user_registry.json.

    Registry format: {"Ian": ["code", "821"], "Maia": ["silly", "bunny"], ...}
    Key is derived by joining the keyword list with a separator and hashing.
    """
    import json
    import hashlib
    
    # main_service.py creates user_registry.json in the working directory (often root)
    root_dir = Path(base_data_dir).parent
    
    candidates = [
        root_dir / "user_registry.json",
        Path("user_registry.json"),
        Path(base_data_dir) / "user_registry.json"
    ]
    
    registry_path = None
    for c in candidates:
        if c.exists():
            registry_path = c
            break
            
    if not registry_path:
        logger.error(f"Cannot find user_registry.json to derive encryption key for {user}")
        return None
        
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        keywords = registry.get(user)
        if keywords and isinstance(keywords, list):
            # Derive a stable key from the user's keyword list
            raw = "|".join(keywords)
            return hashlib.sha256(raw.encode()).hexdigest()
        return None
    except Exception as e:
        logger.error(f"Failed to read encryption key for {user}: {e}")
        return None


def encrypt_user_data(base_data_dir: str, user: str) -> bool:
    """Encrypt the user's data directory into a password-protected 7z archive.

    Called during transition_to_background. The original directory is removed
    after successful archival.

    Returns True on success, False on failure (original dir preserved).
    """
    user_dir = _get_user_dir(base_data_dir, user)
    archive_path = _get_archive_path(base_data_dir, user)

    if not user_dir.is_dir():
        logger.warning(f"No data directory found at {user_dir}, skipping encryption.")
        return False

    key = _get_encryption_key(base_data_dir, user)
    if not key:
        logger.error(f"No encryption key derived for {user}, skipping encryption.")
        return False

    try:
        import py7zr

        # Count content files (excluding dot-files like .migrated markers)
        content_files = [
            f for f in user_dir.rglob("*")
            if f.is_file() and not f.name.startswith(".")
        ]

        if len(content_files) < 2:
            if archive_path.exists():
                # Refuse to overwrite a legitimate archive with a near-empty directory
                logger.error(
                    f"Refusing to overwrite archive for {user}: directory has only "
                    f"{len(content_files)} content file(s) — likely corrupted from a "
                    f"failed decryption. Archive preserved at {archive_path}"
                )
            else:
                logger.error(
                    f"Skipping encryption for {user}: directory has only "
                    f"{len(content_files)} content file(s) — nothing to encrypt"
                )
            return False

        if archive_path.exists():
            archive_path.unlink()

        # Create encrypted 7z archive of the user directory
        total_bytes = sum(f.stat().st_size for f in content_files)
        total_mb = total_bytes / (1024 * 1024)
        logger.info(f"Encrypting {len(content_files)} files ({total_mb:.1f} MB) for {user}...")
        with py7zr.SevenZipFile(str(archive_path), mode='w', password=key) as archive:
            for file_path in content_files:
                arcname = str(file_path.relative_to(user_dir))
                archive.write(file_path, arcname)

        # Verify archive was created and is non-empty
        if not archive_path.exists() or archive_path.stat().st_size == 0:
            logger.error(f"Encryption failed: archive is empty for {user}")
            return False

        # Remove the original directory only after successful encryption
        shutil.rmtree(user_dir)
        logger.info(f"User data encrypted: {user} ({archive_path.stat().st_size} bytes)")
        return True

    except ImportError:
        logger.error("Missing dependency. Please run: pip install py7zr")
        return False
    except Exception as e:
        logger.error(f"Failed to encrypt data for {user}: {e}")
        # Clean up partial archive — but only if the original directory still exists
        # (don't delete archive if dir was already removed)
        if archive_path.exists() and user_dir.is_dir():
            try:
                archive_path.unlink()
            except Exception:
                pass
        return False


def decrypt_user_data(base_data_dir: str, user: str) -> bool:
    """Decrypt the user's 7z archive back into the data directory.

    Called during transition_to_active. The archive is removed after
    successful extraction.

    Returns True on success, False on failure or if no archive exists.
    """
    user_dir = _get_user_dir(base_data_dir, user)
    archive_path = _get_archive_path(base_data_dir, user)

    if not archive_path.exists():
        # No archive — user data is already decrypted or doesn't exist
        return False

    if user_dir.is_dir():
        if any(user_dir.iterdir()):
            # Non-empty directory alongside archive — data already exists, skip
            logger.warning(f"Both archive and directory exist for {user}, using directory.")
            return False
        else:
            # Empty directory from a failed previous decryption — remove it and retry
            logger.warning(f"Empty orphaned directory for {user}, removing to retry decryption")
            shutil.rmtree(user_dir)

    key = _get_encryption_key(base_data_dir, user)
    if not key:
        logger.error(f"Cannot decrypt: no key found for {user}")
        return False

    try:
        import py7zr

        # Create the user directory
        user_dir.mkdir(parents=True, exist_ok=True)

        # Extract archive
        with py7zr.SevenZipFile(str(archive_path), mode='r', password=key) as archive:
            archive.extractall(path=str(user_dir))

        # Verify extraction produced files
        extracted = list(user_dir.rglob("*"))
        if not extracted:
            logger.error(f"Decryption produced no files for {user}")
            # Clean up the empty directory so is_encrypted() still detects the archive
            try:
                shutil.rmtree(user_dir)
            except Exception:
                pass
            return False

        # Remove the archive after successful decryption
        archive_path.unlink()
        logger.info(f"User data decrypted: {user} ({len(extracted)} files)")
        return True

    except ImportError:
        logger.error("Missing dependency. Please run: pip install py7zr")
        _cleanup_partial_dir(user_dir, user)
        return False
    except Exception as e:
        logger.error(f"Failed to decrypt data for {user}: {e}")
        _cleanup_partial_dir(user_dir, user)
        return False


def _cleanup_partial_dir(user_dir: Path, user: str):
    """Remove a partial/empty user directory after a failed decryption.

    Always removes the directory so the archive remains detectable by
    is_encrypted(). Even partially extracted files are removed because
    the archive is the authoritative copy.
    """
    if user_dir.is_dir():
        try:
            shutil.rmtree(user_dir)
            logger.info(f"Cleaned up partial directory for {user} after failed decryption")
        except Exception as cleanup_err:
            logger.error(f"Failed to clean up partial directory for {user}: {cleanup_err}")


def is_encrypted(base_data_dir: str, user: str) -> bool:
    """Check if a user's data is currently encrypted.

    Returns True if an encrypted archive exists AND either:
    - No user directory exists, OR
    - User directory exists but is empty (orphaned from a failed decryption)
    """
    archive_path = _get_archive_path(base_data_dir, user)
    user_dir = _get_user_dir(base_data_dir, user)
    if not archive_path.exists():
        return False
    if not user_dir.is_dir():
        return True
    # Archive exists alongside directory — check if directory is empty (orphaned state)
    if not any(user_dir.iterdir()):
        logger.warning(f"Orphaned state for {user}: archive + empty directory. Will retry decryption.")
        return True
    return False
