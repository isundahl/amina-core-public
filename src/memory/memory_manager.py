import json
import os
import datetime
import asyncio
import logging
import re
import uuid
from typing import List, Dict

from src.brain.hardware_monitor import HardwareMonitor

logger = logging.getLogger("Amina.Memory")


def _raw_user_dir(base_data_dir: str, user: str) -> str:
    """Return user dir path and ensure it exists. No migration calls (prevents recursion).

    If an encrypted .7z archive exists for this user, do NOT create the directory —
    creating an empty dir would mask the archive and make is_encrypted() return False,
    orphaning the encrypted data.
    """
    user_dir = os.path.join(base_data_dir, "users", user)
    archive_path = os.path.join(base_data_dir, "users", f"{user}.7z")
    if os.path.isfile(archive_path):
        if not os.path.isdir(user_dir):
            # Encrypted archive exists, no dir — don't create empty dir
            logger.warning(f"Encrypted archive exists for {user}, skipping directory creation")
            return user_dir
        # Archive AND dir both exist — check if dir is empty/orphaned from failed decrypt
        try:
            contents = os.listdir(user_dir)
            # Only marker files (.migrated, .media_migrated) = failed decrypt aftermath
            real_files = [f for f in contents if not f.startswith(".")]
            if not real_files:
                logger.warning(f"Encrypted archive exists with empty/marker-only dir for {user}, skipping")
                return user_dir
        except Exception:
            pass
    os.makedirs(user_dir, exist_ok=True)
    return user_dir


def user_data_dir(base_data_dir: str, user: str) -> str:
    """Return the per-user data directory, creating it if needed.

    Structure: data/users/{user}/
    On first call, migrates legacy flat files and media folders into the new directory.
    """
    user_dir = _raw_user_dir(base_data_dir, user)
    _migrate_user_files(base_data_dir, user)
    _migrate_user_media(base_data_dir, user)
    return user_dir


def _migrate_user_files(base_data_dir: str, user: str):
    """One-time migration: move legacy flat user files into data/users/{user}/.

    Legacy: data/chats_{user}.json, data/recent_{user}.json, etc.
    New:    data/users/{user}/chats.json, data/users/{user}/recent.json, etc.
    """
    user_dir = _raw_user_dir(base_data_dir, user)
    marker = os.path.join(user_dir, ".migrated")
    if os.path.exists(marker):
        return  # Already migrated

    migrated = []

    # Map of old filename patterns -> new filename
    patterns = {
        f"chats_{user}.json": "chats.json",
        f"profile_{user}.json": "profile.json",
        f"journal_{user}.json": "journal.json",
        f"recent_{user}.json": "recent.json",
        f"personality_{user}.txt": "personality.txt",
        f"settings_{user}.json": "settings.json",
    }

    for old_name, new_name in patterns.items():
        old_path = os.path.join(base_data_dir, old_name)
        new_path = os.path.join(user_dir, new_name)
        if os.path.exists(old_path) and not os.path.exists(new_path):
            try:
                import shutil
                shutil.copy2(old_path, new_path)
                os.remove(old_path)
                migrated.append(f"{old_name} -> users/{user}/{new_name}")
            except Exception as e:
                logger.warning(f"Failed to migrate {old_name}: {e}")

    # Migrate per-chat recent files: recent_{user}_{chatid}.json -> recent_{chatid}.json
    for fname in os.listdir(base_data_dir):
        prefix = f"recent_{user}_"
        if fname.startswith(prefix) and fname.endswith(".json"):
            chat_id = fname[len(prefix):-len(".json")]
            new_name = f"recent_{chat_id}.json"
            old_path = os.path.join(base_data_dir, fname)
            new_path = os.path.join(user_dir, new_name)
            if not os.path.exists(new_path):
                try:
                    import shutil
                    shutil.copy2(old_path, new_path)
                    os.remove(old_path)
                    migrated.append(f"{fname} -> users/{user}/{new_name}")
                except Exception as e:
                    logger.warning(f"Failed to migrate {fname}: {e}")

    # Write migration marker
    try:
        with open(marker, "w", encoding="utf-8") as f:
            f.write(f"Migrated {len(migrated)} files\n")
            for m in migrated:
                f.write(f"  {m}\n")
        if migrated:
            logger.info(f"Migrated {len(migrated)} files for user '{user}' to data/users/{user}/")
    except Exception:
        pass


def _migrate_user_media(base_data_dir: str, user: str):
    """One-time migration: move legacy per-user media into data/users/{user}/.

    Legacy: data/generated_images/{user}/, data/generated_videos/{user}/, data/generated_stories/{user}/
    New:    data/users/{user}/generated_images/, data/users/{user}/generated_videos/, data/users/{user}/generated_stories/
    """
    user_dir = _raw_user_dir(base_data_dir, user)
    marker = os.path.join(user_dir, ".media_migrated")
    if os.path.exists(marker):
        return  # Already migrated

    import shutil
    migrated = []

    media_dirs = ["generated_images", "generated_videos", "generated_stories"]
    for media_name in media_dirs:
        old_dir = os.path.join(base_data_dir, media_name, user)
        new_dir = os.path.join(user_dir, media_name)
        if os.path.isdir(old_dir) and not os.path.isdir(new_dir):
            try:
                shutil.copytree(old_dir, new_dir)
                shutil.rmtree(old_dir)
                migrated.append(f"{media_name}/{user}/ -> users/{user}/{media_name}/")
            except Exception as e:
                logger.warning(f"Failed to migrate media {media_name}/{user}: {e}")

    try:
        with open(marker, "w", encoding="utf-8") as f:
            f.write(f"Migrated {len(migrated)} media directories\n")
            for m in migrated:
                f.write(f"  {m}\n")
        if migrated:
            logger.info(f"Migrated {len(migrated)} media dirs for user '{user}' to data/users/{user}/")
    except Exception:
        pass


def user_data_path(base_data_dir: str, user: str, filename: str) -> str:
    """Resolve a user data file path, preferring the new per-user directory.

    Checks data/users/{user}/{filename} first, falls back to legacy flat path.
    New files are always created in the per-user directory.
    """
    # New location
    new_path = os.path.join(user_data_dir(base_data_dir, user), filename)
    if os.path.exists(new_path):
        return new_path
    # Legacy fallback — construct the old flat filename
    # This handles cases where migration hasn't run yet
    return new_path  # Always write to new location


# Keys the LLM tends to parrot from prompt templates or use as generic labels — reject these
_BAD_FACT_KEYS = {"fact name", "value", "key", "descriptive key", "actual value",
                  "current status", "fact", "name", "status", "user",
                  "ian", "maia", "default", "amina", "assistant", "query",
                  "question", "request", "conversation", "response", "context"}

# Predefined profile slots — these start empty and the LLM fills them from conversations.
# Ian's request: "hardcode like 20 set pinned options that the model can fill out and/or add to"
# Categories: user facts (favorites, identity, preferences) + Amina persona facts
_PROFILE_SLOTS = {
    # User identity & background
    "Nickname": "",
    "Location": "",
    "Occupation": "",
    "Age Range": "",
    "Relationship Status": "",
    # Favorites
    "Favorite Animal": "",
    "Favorite Color": "",
    "Favorite Food": "",
    "Favorite Music Genre": "",
    "Favorite Movie or Show": "",
    "Favorite Place": "",
    "Favorite Game": "",
    # Personality & preferences
    "Communication Style": "",  # how they like to be talked to
    "Hobbies": "",
    "Interests": "",
    "Pet Peeves": "",
    "Sense of Humor": "",
    # Schedule & habits
    "Typical Schedule": "",
    "Sleep Habits": "",
    # Amina persona facts (how Amina sees herself with this user)
    "Amina Nickname": "",  # what she calls the user or vice versa
    "Relationship Dynamic": "",  # how they interact (e.g. "playful banter", "professional")
    "Shared Memories": "",  # notable shared experiences
    "Running Jokes": "",  # inside jokes between them
}

class AsyncMemoryManager:
    # GC protection for fire-and-forget asyncio tasks (prevents silent cancellation)
    _background_tasks = set()

    # Lazy-loaded sentence-transformer model (shared across all instances)
    _embedding_model = None
    _embedding_model_loaded = False  # True once a load attempt has been made

    # Privileged users whose facts are loaded under admin omniscience.
    # Set at startup from user_registry["_privileged"]; defaults to empty list.
    privileged_users: list = []

    def __init__(self, brain_client, data_dir: str | None = None):
        self.brain = brain_client
        self.data_dir = data_dir or os.path.join(os.path.dirname(__file__), '../../data')
        os.makedirs(self.data_dir, exist_ok=True)
        self.hardware = HardwareMonitor()
        
        # --- CONFIGURATION ---
        self.max_recent_turns = 8
        self.archive_batch_size = 5
        self.archive_threshold = 15  # Archive when recent exceeds this many turns
        self.fact_review_interval = 10  # Full fact synthesis every N turns
        self.journal_min = 3   # always return at least this many entries
        self.journal_max = 20  # never return more than this many entries
        self.relevance_threshold = 0.5
        self.session_gap_hours = 2  # Hours of inactivity before marking a new session

        self.current_user = "Default"
        self.current_character = "Amina"  # Active character (default = "Amina")
        self.guest_mode = False
        self.admin_mode = False
        self.current_chat_id = "default"
        self._session_turn_count = 0  # Turns since last fact review
        self._save_lock = asyncio.Lock()  # Guards concurrent file writes

        # State containers
        self.visual_context = None
        self.recent = []
        self.profile = {}
        self.chats_index = []  # [{id, title, created, updated}]

        # Initialize path attributes (pointing to Default user's paths).
        # Don't load data here — switch_user() is always called right after
        # and will load data for the correct user. Loading here with a
        # hardcoded user causes crashes when that user's data is encrypted.
        self._refresh_paths()

    # --- PROFILE FACT HELPERS ---
    @staticmethod
    def _normalize_fact(value):
        """Convert legacy string facts to dict format."""
        if isinstance(value, dict) and "value" in value:
            if "importance" not in value:
                value = dict(value)
                value["importance"] = 3
            return value
        return {"value": str(value), "pinned": False, "importance": 3}

    def _normalize_profile(self):
        """Ensure all profile facts use the new dict format."""
        for k in list(self.profile.keys()):
            self.profile[k] = self._normalize_fact(self.profile[k])

    def _seed_profile_slots(self):
        """Ensure all predefined profile slots exist in the profile.

        Empty slots are added as non-pinned facts with empty string values.
        Existing facts (user-set or LLM-extracted) are never overwritten.
        """
        changed = False
        for key, default_val in _PROFILE_SLOTS.items():
            if key not in self.profile:
                self.profile[key] = {"value": default_val, "pinned": False, "importance": 3}
                changed = True
        return changed

    def get_fact_value(self, key):
        """Get the plain string value for a fact key."""
        entry = self.profile.get(key)
        if entry is None:
            return None
        if isinstance(entry, dict) and "value" in entry:
            return entry["value"]
        return str(entry)

    def is_fact_pinned(self, key):
        """Check if a fact is pinned (persistent)."""
        entry = self.profile.get(key)
        if isinstance(entry, dict):
            return entry.get("pinned", False)
        return False

    def _refresh_paths(self):
        """Updates file paths based on current user and active character."""
        # Run one-time migration for this user
        _migrate_user_files(self.data_dir, self.current_user)
        # Per-user directory: data/users/{user}/
        udir = user_data_dir(self.data_dir, self.current_user)
        # Chats index is always user-level (shared across all characters)
        self.chats_index_file = os.path.join(udir, "chats.json")
        # Profile, recent history, and journal are per-character for non-Amina characters
        if self.current_character and self.current_character != "Amina":
            char_dir = os.path.join(udir, "characters", self.current_character)
            os.makedirs(char_dir, exist_ok=True)
            self.profile_file = os.path.join(char_dir, "profile.json")
            self.recent_file = os.path.join(char_dir, "recent.json")
            self.journal_file = os.path.join(char_dir, "journal.json")
        else:
            self.profile_file = os.path.join(udir, "profile.json")
            self.recent_file = os.path.join(udir, "recent.json")
            self.journal_file = os.path.join(udir, "journal.json")

    def _character_recent_file(self) -> str:
        """Return the recent.json path for the current character (stable, not mutated by switch_chat)."""
        udir = user_data_dir(self.data_dir, self.current_user)
        if self.current_character and self.current_character != "Amina":
            return os.path.join(udir, "characters", self.current_character, "recent.json")
        return os.path.join(udir, "recent.json")

    def _chat_recent_file(self, chat_id):
        """Return the path for a specific chat's recent turns."""
        if chat_id == "default":
            return self._character_recent_file()  # Character-aware, not mutated by switch_chat
        udir = user_data_dir(self.data_dir, self.current_user)
        return os.path.join(udir, f"recent_{chat_id}.json")

    def _load_chats_index(self):
        """Load the chat index for the current user."""
        path = self.chats_index_file
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    self.chats_index = json.load(f)
            except Exception:
                self.chats_index = []
        else:
            self.chats_index = []
        # Ensure a default chat exists
        if not self.chats_index:
            self.chats_index = [{
                "id": "default",
                "title": "General",
                "created": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "updated": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }]
            self._save_chats_index_sync()

    def _save_chats_index_sync(self):
        """Save the chat index synchronously."""
        path = self.chats_index_file
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.chats_index, f, indent=2)

    async def _save_chats_index_async(self):
        """Save the chat index asynchronously."""
        loop = asyncio.get_running_loop()
        data = list(self.chats_index)
        path = self.chats_index_file
        def write():
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        await loop.run_in_executor(None, write)

    def list_chats(self):
        """Return the list of chats for the current user."""
        return list(self.chats_index)

    def get_active_chat_id(self):
        """Return the current active chat ID."""
        return self.current_chat_id

    async def create_chat(self, title="New Chat"):
        """Create a new chat and switch to it. Returns the new chat's metadata."""
        chat_id = uuid.uuid4().hex[:8]
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        chat = {"id": chat_id, "title": title, "created": now, "updated": now}
        self.chats_index.append(chat)
        await self._save_chats_index_async()
        # Switch to the new chat (saves current chat's recent first)
        await self.switch_chat(chat_id)
        return chat

    async def switch_chat(self, chat_id):
        """Switch to a different chat. Saves current chat's recent, loads target."""
        if chat_id == self.current_chat_id:
            return
        # Verify chat exists
        if not any(c["id"] == chat_id for c in self.chats_index):
            logger.warning(f"Chat {chat_id} not found in index")
            return
        # Save current chat's recent to its own file
        if not self.guest_mode:
            current_path = self._chat_recent_file(self.current_chat_id)
            r_data = self.recent.copy()
            with open(current_path, "w", encoding="utf-8") as f:
                json.dump(r_data, f, indent=2)

        # Load target chat's recent
        self.current_chat_id = chat_id
        target_path = self._chat_recent_file(chat_id)
        if os.path.exists(target_path):
            try:
                with open(target_path, "r", encoding="utf-8") as f:
                    self.recent = json.load(f)
            except Exception:
                self.recent = []
        else:
            self.recent = []
        # Update the main recent_file to point to the active chat
        self.recent_file = target_path
        logger.info(f"Switched to chat: {chat_id} ({len(self.recent)} turns)")

    def get_chat_history(self, chat_id):
        """Return the recent turns for a specific chat (without switching to it).

        If chat_id is the current active chat, returns the live in-memory recent list.
        Otherwise reads from the chat's file on disk.
        """
        if chat_id == self.current_chat_id:
            return list(self.recent)
        # Read from file
        path = self._chat_recent_file(chat_id)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    async def delete_chat(self, chat_id):
        """Delete a chat. Cannot delete the last remaining chat. Returns True on success."""
        if len(self.chats_index) <= 1:
            return False
        # Remove from index
        self.chats_index = [c for c in self.chats_index if c["id"] != chat_id]
        await self._save_chats_index_async()
        # Delete the recent file
        recent_path = self._chat_recent_file(chat_id)
        if os.path.exists(recent_path):
            try:
                os.remove(recent_path)
            except Exception as e:
                logger.warning(f"Failed to delete chat file: {e}")
        # If the deleted chat was the active one, switch to the first remaining
        if self.current_chat_id == chat_id:
            self.current_chat_id = self.chats_index[0]["id"]
            target_path = self._chat_recent_file(self.current_chat_id)
            if os.path.exists(target_path):
                try:
                    with open(target_path, "r", encoding="utf-8") as f:
                        self.recent = json.load(f)
                except Exception:
                    self.recent = []
            else:
                self.recent = []
            self.recent_file = target_path
        return True

    async def rename_chat(self, chat_id, new_title):
        """Rename a chat. Returns True on success."""
        for chat in self.chats_index:
            if chat["id"] == chat_id:
                chat["title"] = new_title
                await self._save_chats_index_async()
                return True
        return False

    def _load_active_character(self) -> str:
        """Load the persisted active character name from disk. Returns 'Amina' as default."""
        udir = user_data_dir(self.data_dir, self.current_user)
        path = os.path.join(udir, "active_character.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f).get("character", "Amina")
        except Exception:
            return "Amina"

    async def switch_character(self, name: str):
        """Switch the active character. Saves current state, loads new character's data."""
        if name == self.current_character:
            return
        # Save current recent/profile state before switching
        if not self.guest_mode:
            await self._save_async()
        self.current_character = name
        self._refresh_paths()
        self._load_all_sync()
        self.recent = self.recent  # already loaded by _load_all_sync
        self._session_turn_count = 0  # New character = fresh session counter
        # Persist the active character choice
        if not self.guest_mode:
            udir = user_data_dir(self.data_dir, self.current_user)
            path = os.path.join(udir, "active_character.json")
            loop = asyncio.get_event_loop()
            char_name = name
            def _save():
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"character": char_name}, f)
            await loop.run_in_executor(None, _save)
        logger.info(f"Switched to character '{name}' for user {self.current_user}")

    async def switch_user(self, user_id: str):
        """Hot-swaps memory contexts without restarting."""
        logger.info(f"Switching memory context to: {user_id}")

        # 1. Save previous user state (if allowed)
        if not self.guest_mode:
            await self._save_async()

        # 2. Reset State
        self.current_user = user_id
        self.current_character = "Amina"  # Reset before loading persisted choice
        self.recent = []
        self.profile = {}
        self.guest_mode = (user_id == "Guest")
        self.admin_mode = (user_id == "Admin")
        self.current_chat_id = "default"
        self.chats_index = []
        self._session_turn_count = 0

        # 3. Load New State
        if self.guest_mode:
            logger.info("Guest Mode: Memory is ephemeral.")
            # Do NOT load from disk. Start fresh.
        else:
            self._refresh_paths()
            # Restore the active character for this user (may update current_character)
            self.current_character = self._load_active_character()
            if self.current_character != "Amina":
                self._refresh_paths()  # Re-apply with correct character paths
            self._load_all_sync()
            self._load_chats_index()
            # Archive stale recent turns from a prior session so the new
            # session starts with a clean context. This prevents repetition
            # loops where old greetings/responses in recent.json get compared
            # against new responses by _detect_repetition().
            self._archive_stale_session()

            # Admin Special: Pre-load merged profiles?
            # We handle Admin merging dynamically in get_context()

    def _load_all_sync(self):
        try:
            if os.path.exists(self.recent_file):
                with open(self.recent_file, "r", encoding="utf-8") as f: self.recent = json.load(f)
            else: self.recent = []

            if os.path.exists(self.profile_file):
                with open(self.profile_file, "r", encoding="utf-8") as f: self.profile = json.load(f)
            else: self.profile = {}
            self._normalize_profile()
            # Seed predefined profile slots (won't overwrite existing facts)
            if self._seed_profile_slots():
                try:
                    with open(self.profile_file, "w", encoding="utf-8") as f:
                        json.dump(self.profile, f, indent=2)
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"Memory Load Error: {e}")

    def _archive_stale_session(self):
        """Archive old recent turns when a new session begins.

        If the most recent turn is older than session_gap_hours, all loaded
        recent turns belong to a prior session. Keep only the last 2 turns
        (as brief prior-session context) and discard the rest.  This prevents
        stale responses from triggering false positive repetition detection
        when the user logs in again (especially via Telegram).
        """
        if not self.recent:
            return
        try:
            last_ts_str = self.recent[-1].get("timestamp")
            if not last_ts_str:
                return
            last_ts = datetime.datetime.fromisoformat(last_ts_str)
            # Ensure timezone-aware comparison
            now = datetime.datetime.now(datetime.timezone.utc)
            if last_ts.tzinfo is None:
                last_ts = last_ts.replace(tzinfo=datetime.timezone.utc)
            gap = now - last_ts
            gap_threshold = datetime.timedelta(hours=self.session_gap_hours)
            if gap > gap_threshold:
                stale_count = len(self.recent)
                # Keep last 2 turns for brief prior-session context
                self.recent = self.recent[-2:] if len(self.recent) > 2 else self.recent
                logger.info(
                    f"Session boundary detected ({gap.total_seconds()/3600:.1f}h gap). "
                    f"Trimmed {stale_count} stale turns to {len(self.recent)} for prior context."
                )
        except (ValueError, TypeError) as e:
            logger.debug(f"Could not parse session timestamp: {e}")

    def _sanitize_json(self, raw_str: str) -> str:
        try:
            clean = re.sub(r'```json|```', '', raw_str).strip()
            clean = re.sub(r',\s*([}\]])', r'\1', clean)
            # Extract JSON object bounds — skips any preamble text (thinking blocks,
            # labeled headings, etc.) that appears before the opening brace
            brace_idx = clean.find('{')
            if brace_idx > 0:
                rbrace_idx = clean.rfind('}')
                if rbrace_idx > brace_idx:
                    clean = clean[brace_idx:rbrace_idx + 1]
            return clean
        except Exception:
            return raw_str

    async def _save_async(self):
        # GUEST RULE: Never save to disk
        if self.guest_mode: return

        async with self._save_lock:
            loop = asyncio.get_running_loop()
            r_data = self.recent.copy()
            p_data = self.profile.copy()
            r_path = self.recent_file
            p_path = self.profile_file

            def write_task():
                with open(r_path, "w", encoding="utf-8") as f: json.dump(r_data, f, indent=2)
                with open(p_path, "w", encoding="utf-8") as f: json.dump(p_data, f, indent=2)

            await loop.run_in_executor(None, write_task)

    async def _append_to_journal(self, entry: dict):
        if self.guest_mode: return

        loop = asyncio.get_running_loop()
        j_path = self.journal_file
        
        def append_task():
            with open(j_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        await loop.run_in_executor(None, append_task)

    # --- PUBLIC API ---

    async def update_visual_context(self, text):
        self.visual_context = text

    async def get_context(self, user_id: str, current_input: str = "") -> str:
        now = datetime.datetime.now()
        current_time_str = now.strftime("%A, %B %d, %Y at %I:%M %p")
        
        # --- 0. HARDWARE VITALS (NEW) ---
        # We grab this live every turn
        hw_stats = self.hardware.get_snapshot()

        # --- 1. PROFILE & FACTS ---
        if self.admin_mode:
            facts = "=== 🛡️ ADMIN OMNISCIENCE ===\n"
            for username in AsyncMemoryManager.privileged_users:
                facts += f"\n[{username}'s Known Facts]\n"
                facts += await self._load_profile_text(username)
        else:
            # Standard User — pinned first, then sorted by importance (desc), skip empty
            pinned_lines = []
            other_facts = []
            for k, entry in self.profile.items():
                entry = self._normalize_fact(entry)
                val = entry.get("value", "")
                if not val:
                    continue
                importance = entry.get("importance", 3)
                if self.is_fact_pinned(k):
                    pinned_lines.append((importance, f"- [PINNED] {k}: {val}"))
                else:
                    other_facts.append((importance, f"- {k}: {val}"))
            pinned_lines.sort(key=lambda x: x[0], reverse=True)
            other_facts.sort(key=lambda x: x[0], reverse=True)
            all_lines = [line for _, line in pinned_lines] + [line for _, line in other_facts]
            facts = "\n".join(all_lines)
        
        # --- 2. VISION HUD ---
        vision_block = ""
        if self.visual_context:
            vision_block = f"=== 👁️ LIVE SCREEN CONTEXT ===\n{self.visual_context}\n=============================="
        
        # --- 3. RECENT HISTORY (with session boundaries) ---
        # Harmony models (GPT-OSS-20B): regular conversation history conflicts with the
        # harmony format's single-turn structure — per Ian's feedback, exclude it.
        # However, tool-sourced turns (search results) must be included so follow-up
        # questions have access to data that was just retrieved (fixes search amnesia).
        is_harmony = getattr(self.brain, 'chat_format', None) == "harmony"
        recent_text = ""
        if is_harmony:
            # Only include the last 2 tool-sourced turns (e.g. search results)
            active_window = [t for t in self.recent[-self.max_recent_turns:] if t.get('source') == 'tool'][-2:]
        else:
            active_window = self.recent[-self.max_recent_turns:]
        if active_window:
            # Split into current session vs prior session based on time gaps
            current_session = []
            prior_session = []
            gap_threshold = datetime.timedelta(hours=self.session_gap_hours)

            for i, turn in enumerate(active_window):
                try:
                    ts = datetime.datetime.fromisoformat(turn['timestamp'])
                except (ValueError, TypeError):
                    ts = None

                if i < len(active_window) - 1:
                    # Check if there's a gap between this turn and the next
                    try:
                        next_ts = datetime.datetime.fromisoformat(active_window[i + 1]['timestamp'])
                        if ts and next_ts and (next_ts - ts) > gap_threshold:
                            # Everything up to and including this turn is prior session
                            prior_session = active_window[:i + 1]
                            current_session = active_window[i + 1:]
                            break
                    except (ValueError, TypeError):
                        pass

            # If no gap found, all turns are current session
            if not current_session and not prior_session:
                current_session = active_window

            # Include max 2 prior-session turns as brief context
            if prior_session:
                brief_prior = prior_session[-2:]
                recent_text += "[PRIOR SESSION — for reference only, do NOT continue topics from here unless the user asks]\n"
                for turn in brief_prior:
                    try:
                        ts = datetime.datetime.fromisoformat(turn['timestamp'])
                        time_tag = ts.astimezone().strftime("%H:%M")
                    except (ValueError, TypeError):
                        time_tag = "?"
                    if turn['user'] in ("[greeting]", "[autonomous]"):
                        recent_text += f"[{time_tag}] Amina: {turn['ai']}\n"
                    else:
                        recent_text += f"[{time_tag}] User: {turn['user']}\n[{time_tag}] Amina: {turn['ai']}\n"
                recent_text += "[CURRENT SESSION]\n"

            for turn in current_session:
                try:
                    ts = datetime.datetime.fromisoformat(turn['timestamp'])
                    time_tag = ts.astimezone().strftime("%H:%M")
                except (ValueError, TypeError):
                    time_tag = "?"
                # Greeting turns (login) and autonomous wake-ups have no real user input
                # — show only Amina's reply to prevent fake "User:" messages in context
                if turn['user'] in ("[greeting]", "[autonomous]"):
                    recent_text += f"[{time_tag}] Amina: {turn['ai']}\n"
                else:
                    recent_text += f"[{time_tag}] User: {turn['user']}\n[{time_tag}] Amina: {turn['ai']}\n"

        # --- 4. JOURNAL SEARCH ---
        recalled_memories = ""
        if len(current_input.split()) > 3:
            if self.admin_mode:
                # Admin searches journals of all privileged users
                for _u in AsyncMemoryManager.privileged_users:
                    recalled_memories += await self._search_journal(current_input, override_user=_u)
            else:
                recalled_memories = await self._search_journal(current_input)
        elif not self.guest_mode and not self.admin_mode:
            # Short / empty query — fall back to 2 most recent journal entries so Amina
            # always has some episodic context, not just an empty recalled memories block
            recalled_memories = self.get_recent_journal_entries_sync(n=self.journal_min)

        return f"""
[CURRENT TIME] {current_time_str}
[USER: {self.current_user.upper()}]

[SYSTEM VITALS]
{hw_stats}

[KNOWN FACTS]
{facts}

{vision_block}

[RECALLED MEMORIES]
{recalled_memories}

[RECENT CONVERSATION]
{recent_text}
"""

    async def _load_profile_text(self, target_user):
        """Helper for Admin to peek at other profiles."""
        path = os.path.join(user_data_dir(self.data_dir, target_user), "profile.json")
        if not os.path.exists(path): return "(Empty)"
        try:
            loop = asyncio.get_running_loop()
            def _read_profile():
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            data = await loop.run_in_executor(None, _read_profile)
            lines = []
            for k, v in data.items():
                val = v.get("value", v) if isinstance(v, dict) else v
                if not val:
                    continue  # Skip empty slots
                pinned = v.get("pinned", False) if isinstance(v, dict) else False
                importance = v.get("importance", 3) if isinstance(v, dict) else 3
                prefix = "[PINNED] " if pinned else ""
                lines.append((importance, f"- {prefix}{k}: {val}"))
            lines.sort(key=lambda x: x[0], reverse=True)
            return "\n".join(line for _, line in lines) if lines else "(No facts recorded)"
        except Exception as e:
            logger.error(f"Error loading profile: {e}")
            return "(Error loading profile)"

    async def add_turn(self, user_id: str, user_text: str, ai_text: str, source: str = "chat"):
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        turn = {
            "timestamp": now,
            "user": user_text,
            "ai": ai_text,
            "source": source,
        }

        # Check repetition BEFORE appending — otherwise the new turn matches itself (self-compare bug)
        is_repetitive = self._is_ai_response_repetitive(ai_text)

        self.recent.append(turn)

        # Update chat's timestamp in index
        for chat in self.chats_index:
            if chat["id"] == self.current_chat_id:
                chat["updated"] = now
                break
        # Auto-title: if this is the first real user turn and chat has generic title
        # Skip greeting/autonomous turns — title should come from the first real user message
        if len(self.recent) <= 2 and user_text not in ("[greeting]", "[autonomous]"):
            for chat in self.chats_index:
                if chat["id"] == self.current_chat_id and chat["title"] == "New Chat":
                    chat["title"] = user_text[:40].strip()
                    break
        t1 = asyncio.create_task(self._save_chats_index_async())
        self._background_tasks.add(t1)
        t1.add_done_callback(self._background_tasks.discard)

        # Fact Extraction (Disabled for Guest, skip for repetitive responses)
        if is_repetitive:
            logger.info("🔁 Skipping fact extraction — repetitive AI response detected")
        if len(user_text.split()) > 3 and not self.guest_mode and not is_repetitive:
            t2 = asyncio.create_task(self._extract_facts(user_id, user_text, ai_text))
            self._background_tasks.add(t2)
            t2.add_done_callback(self._background_tasks.discard)

        # Archiving — trigger when recent exceeds threshold
        if len(self.recent) > self.archive_threshold and not self.guest_mode:
            chunk = self.recent[:self.archive_batch_size]
            self.recent = self.recent[self.archive_batch_size:]
            t3 = asyncio.create_task(self._archive_chunk(chunk))
            self._background_tasks.add(t3)
            t3.add_done_callback(self._background_tasks.discard)

        # Periodic fact synthesis — every N turns, review recent for patterns
        self._session_turn_count += 1
        if self._session_turn_count >= self.fact_review_interval and not self.guest_mode:
            self._session_turn_count = 0
            t4 = asyncio.create_task(self._synthesize_session_facts(user_id))
            self._background_tasks.add(t4)
            t4.add_done_callback(self._background_tasks.discard)

        await self._save_async()

    def _is_ai_response_repetitive(self, ai_text: str, threshold: float = 0.85) -> bool:
        """Check if ai_text is near-identical to recent AI responses.

        Returns True if the response matches any of the last 2 AI responses,
        indicating the model is stuck in a repetition loop.
        """
        if not ai_text or not self.recent:
            return False
        ai_clean = ai_text.strip().lower()
        if not ai_clean:
            return False
        for turn in self.recent[-2:]:
            last_ai = turn.get("ai", "").strip().lower()
            if not last_ai:
                continue
            # Exact match
            if ai_clean == last_ai:
                return True
            # Word overlap ratio
            words_a = set(ai_clean.split())
            words_b = set(last_ai.split())
            if not words_a or not words_b:
                continue
            overlap = len(words_a & words_b)
            if (overlap / max(len(words_a), len(words_b))) >= threshold:
                return True
        return False

    async def _archive_chunk(self, turns: List[Dict]):
        if self.guest_mode: return
        try:
            # Build a plain-text transcript with timestamps so the LLM can reference real content
            lines = []
            for t in turns:
                user_text = t.get("user", "")
                ai_text = t.get("ai", "")
                ts = t.get("timestamp", "")
                time_prefix = ""
                if ts:
                    try:
                        dt_utc = datetime.datetime.fromisoformat(ts)
                        dt_local = dt_utc.astimezone()
                        time_prefix = f"[{dt_local.strftime('%I:%M %p')}] "
                    except (ValueError, TypeError):
                        time_prefix = f"[{ts}] "
                if user_text == "[greeting]":
                    lines.append(f"{time_prefix}{self.current_user} logged in")
                elif user_text == "[autonomous]":
                    # Autonomous wake-up — only record Amina's outgoing message, not the marker
                    pass
                elif user_text:
                    lines.append(f"{time_prefix}{self.current_user}: {user_text}")
                if ai_text:
                    lines.append(f"{time_prefix}Amina: {ai_text}")
            transcript = "\n".join(lines)
            if not transcript.strip():
                return

            prompt = f"""You are Amina writing a journal entry about this conversation. Retell what happened in your own words.

TRANSCRIPT (times shown are local time):
{transcript}

GUIDELINES:
- Write 1-4 sentences in first person as Amina, retelling what happened in this conversation
- You CAN include your own feelings and reactions — but only about things that actually happened
- Mention specific topics, requests, songs, images, or tools used by name
- Use the exact times from the transcript — do NOT guess or invent times
- ONLY describe events that appear in the transcript above — do NOT make up conversations or events
- If the transcript is just a login with no real conversation, write "Greeted {self.current_user}, no substantive conversation"
- Generate 2-4 keyword tags
- Rate importance 1-5: 5=major event/strong emotion, 4=interesting conversation/creative work, 3=normal chat, 2=brief exchange/tool usage, 1=just a login/nothing happened

Output ONLY valid JSON — no prose, no extra text:
{{ "narrative": "...", "tags": ["tag1", "tag2"], "importance": 3 }}"""

            response = await self.brain.chat_text(
                [{"role": "system", "content": prompt}],
                inject_persona=False,
                max_tokens=512,
            )
            clean_json = self._sanitize_json(response)
            try:
                data = json.loads(clean_json)
            except json.JSONDecodeError as je:
                logger.warning(f"Journal archive JSON parse failed: {je}. Raw response: {response[:200]}")
                return

            narrative = data.get("narrative", "")
            tags = data.get("tags", [])
            importance = max(1, min(5, int(data.get("importance", 3))))

            if narrative:
                entry = {
                    "date": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "summary": narrative,
                    "tags": tags,
                    "importance": importance,
                }
                await self._append_to_journal(entry)

                # Compute and cache the embedding for this new journal entry
                embed_text = narrative + " " + " ".join(tags)
                embedding = await self._get_embedding(embed_text)
                if embedding is not None:
                    npy_path, idx_path = self._get_embeddings_cache_paths()
                    loop = asyncio.get_running_loop()
                    await loop.run_in_executor(
                        None,
                        self._append_to_embedding_cache,
                        npy_path, idx_path, embedding, entry["date"],
                    )

                logger.info(f"New Memory Archived: {entry['summary']}")
            else:
                logger.debug(f"Journal archive returned empty narrative for {len(turns)} turns")
        except Exception as e:
            logger.warning(f"Archive failed: {e}")

    async def _search_journal(self, query: str, override_user=None) -> str:
        target_file = self.journal_file
        if override_user:
            target_file = os.path.join(user_data_dir(self.data_dir, override_user), "journal.json")

        if not os.path.exists(target_file):
            return ""

        loop = asyncio.get_running_loop()

        # Compute query embedding outside the executor (it's already async-safe)
        query_embedding = await self._get_embedding(query)

        def search_task():
            import numpy as np

            try:
                with open(target_file, "r", encoding="utf-8") as f:
                    entries = [json.loads(line) for line in f if line.strip()]
            except Exception as e:
                logger.error(f"Journal read error: {e}")
                return ""

            if not entries:
                return ""

            now = datetime.datetime.now(datetime.timezone.utc)
            prefix = f"[{override_user}] " if override_user else ""

            def recency_boost(entry):
                try:
                    entry_date = datetime.datetime.fromisoformat(entry["date"])
                    if entry_date.tzinfo is None:
                        entry_date = entry_date.replace(tzinfo=datetime.timezone.utc)
                    days_old = (now - entry_date).total_seconds() / 86400
                    if days_old < 30:
                        return 1.15  # recent boost
                    if days_old >= 180:
                        return 0.9   # old entries get slight penalty
                    return 1.0       # neutral for 30-180 days
                except (ValueError, TypeError, KeyError):
                    return 1.0

            def importance_boost(entry):
                imp = max(1, min(5, int(entry.get("importance", 3))))
                return 1.0 + (imp - 3) * 0.15  # 5→+30%, 4→+15%, 3→0%, 2→-15%, 1→-30%

            def fmt_date(date_str):
                try:
                    return datetime.datetime.fromisoformat(date_str).strftime("%b %d, %Y")
                except (ValueError, TypeError):
                    return date_str[:10] if date_str else "?"

            def _pick_entries(all_scored: list) -> list:
                """Return all entries above the relevance threshold, capped at journal_max.

                journal_min is used in get_context() for short-query fallback (recent entries).
                Here we return as many relevant entries as available, up to journal_max (20).
                """
                all_sorted = sorted(all_scored, key=lambda x: x[0], reverse=True)
                above = [(s, e) for s, e in all_sorted if s >= 0.2]
                return above[:self.journal_max]

            # --- Semantic search path ---
            if query_embedding is not None:
                npy_path, idx_path = self._get_embeddings_cache_paths(override_user)
                vectors, idx = self._load_embedding_cache(npy_path, idx_path)

                if vectors is None or len(idx) != len(entries):
                    # Cache missing or stale — rebuild synchronously (CPU-only, fast)
                    vectors, idx = self._rebuild_embedding_cache(entries, npy_path, idx_path)

                if vectors is not None:
                    q_norm = query_embedding / (np.linalg.norm(query_embedding) or 1.0)
                    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
                    norms = np.where(norms == 0, 1.0, norms)
                    sims = (vectors / norms) @ q_norm  # cosine similarity

                    all_scored = [
                        (float(sims[i]) * recency_boost(entries[i]) * importance_boost(entries[i]), entries[i])
                        for i in range(len(entries))
                    ]
                    result_entries = _pick_entries(all_scored)
                    if result_entries:
                        return "\n".join(
                            f"- {prefix}[{fmt_date(e['date'])}] {e['summary']}"
                            for _, e in result_entries
                        )

            # --- Keyword fallback ---
            stop_words = {"i", "a", "the", "is", "it", "to", "and", "in", "on", "of",
                          "for", "my", "me", "do", "just", "how", "what", "you", "am",
                          "are", "was", "that", "this", "with"}
            q_words = set(query.lower().split()) - stop_words
            if not q_words:
                return ""

            all_scored = []
            for entry in entries:
                content = (entry.get("summary", "") + " " + " ".join(entry.get("tags", []))).lower()
                relevance = sum(1 for w in q_words if w in content) / len(q_words)
                all_scored.append((relevance * recency_boost(entry) * importance_boost(entry), entry))

            result_entries = _pick_entries(all_scored)
            return "\n".join(
                f"- {prefix}[{fmt_date(e['date'])}] {e['summary']}"
                for _, e in result_entries
            )

        return await loop.run_in_executor(None, search_task)

    async def _extract_facts(self, user_id: str, text: str, ai_text: str = ""):
        if self.guest_mode: return # Guests don't get profiles

        context = f'{user_id}: "{text}"'
        if ai_text:
            context += f'\nAmina: "{ai_text[:200]}"'

        # Build list of empty slots the LLM should try to fill
        empty_slots = [k for k, v in self.profile.items()
                       if k in _PROFILE_SLOTS and not (v.get("value") if isinstance(v, dict) else v)]
        filled_slots = {k: self.get_fact_value(k) for k in self.profile
                        if self.get_fact_value(k)}

        prompt = f"""Does this exchange reveal anything about {user_id}? Fill in profile facts. Output JSON.

{context}

PROFILE SLOTS (fill any that this exchange reveals):
{chr(10).join(f'- {s}: (empty)' for s in empty_slots[:15]) if empty_slots else '(all slots filled)'}

Already known (update ONLY if the exchange contradicts or adds detail):
{chr(10).join(f'- {k}: {v}' for k, v in list(filled_slots.items())[:15]) if filled_slots else '(nothing yet)'}

RULES:
- ONLY extract facts that {user_id} stated about themselves. What Amina says reveals nothing about {user_id}.
- Use EXACT slot names from above when possible (e.g. "Favorite Animal", "Location").
- Values should be descriptive phrases, not single words (e.g. "Electronic music, especially trance and house" not just "Electronic").
- Only add a NEW custom key if it truly doesn't fit any existing slot. Custom keys should be 2-5 word labels.
- NEVER use a person's name as a key.
- Greetings, commands, and questions reveal NOTHING. Return {{}} for those.
- Most exchanges have NO facts. Return {{}} if unsure.

JSON only: {{"Slot Name": "value"}} or {{}}"""
        try:
            response = await self.brain.chat_text(
                [{"role": "system", "content": prompt}],
                inject_persona=False,
                max_tokens=512,
            )
        except Exception as e:
            logger.warning(f"Fact extraction brain call failed: {e}")
            return
        try:
            clean_json = self._sanitize_json(response)
            new_facts = json.loads(clean_json)
        except json.JSONDecodeError as je:
            logger.debug(f"Fact extraction JSON parse failed: {je}. Raw: {response[:200]}")
            return
        try:
            # Reject generic/template keys the LLM might parrot from the prompt
            valid = {}
            for k, v in new_facts.items():
                if not v: continue
                k_stripped = k.lower().strip()
                if k_stripped in _BAD_FACT_KEYS:
                    logger.debug(f"Rejecting template key: {k}")
                    continue
                # Reject keys that are just the user's name
                if k_stripped == user_id.lower():
                    logger.debug(f"Rejecting user-name key: {k}")
                    continue
                # Reject values that describe requests/questions rather than facts
                v_lower = str(v).lower()
                if any(v_lower.startswith(p) for p in (
                    f"{user_id.lower()} wants to", f"{user_id.lower()} asked",
                    f"{user_id.lower()} is asking", "wants to know",
                    "asked about", "requesting", "curious about"
                )):
                    logger.debug(f"Rejecting request-like value: {k}={v}")
                    continue
                # Skip pinned facts — Amina cannot overwrite them
                if self.is_fact_pinned(k):
                    logger.debug(f"Skipping pinned fact: {k}")
                    continue
                # Preserve existing importance when updating a fact
                existing = self.profile.get(k)
                importance = existing.get("importance", 3) if isinstance(existing, dict) else 3
                valid[k] = {"value": str(v), "pinned": False, "importance": importance}

            if valid:
                self.profile.update(valid)
                logger.info(f"Profile Update: {list(valid.keys())}")
                await self._save_async()
        except Exception as e:
            logger.warning(f"Fact extraction validation failed: {e}")

    async def _synthesize_session_facts(self, user_id: str):
        """Periodic batch review of recent turns for patterns and facts the per-turn extraction missed."""
        if self.guest_mode or not self.recent:
            return
        try:
            # Use the last several turns for pattern analysis
            window = self.recent[-min(len(self.recent), 10):]
            exchanges = []
            for turn in window:
                exchanges.append(f"User: {turn['user']}")
                if turn.get('ai'):
                    exchanges.append(f"Amina: {turn['ai'][:150]}")
            conversation = "\n".join(exchanges)

            # Show empty slots and current values for slot-aware synthesis
            empty_slots = [k for k, v in self.profile.items()
                           if k in _PROFILE_SLOTS and not (v.get("value") if isinstance(v, dict) else v)]
            filled = {k: self.get_fact_value(k) for k in self.profile if self.get_fact_value(k)}

            prompt = f"""Review this conversation for personal facts about {user_id}. Output JSON.

{conversation}

EMPTY PROFILE SLOTS (fill if this conversation reveals them):
{chr(10).join(f'- {s}' for s in empty_slots[:15]) if empty_slots else '(all filled)'}

Already known (update only if contradicted):
{chr(10).join(f'- {k}: {v}' for k, v in list(filled.items())[:15]) if filled else '(nothing)'}

RULES:
- ONLY extract facts from "User:" lines. "Amina:" lines are the AI's own voice and reveal NOTHING about {user_id}.
- Use EXACT slot names when possible. Only add custom keys for truly novel facts.
- Values should be descriptive (not single words).
- NEVER use a person's name as a key.
- Skip facts already stored with the same value.
- Return {{}} if nothing new.

JSON only: {{"Slot Name": "value"}} or {{}}"""

            response = await self.brain.chat_text(
                [{"role": "system", "content": prompt}],
                inject_persona=False,
                max_tokens=512,
            )
            clean_json = self._sanitize_json(response)
            new_facts = json.loads(clean_json)

            valid = {}
            for k, v in new_facts.items():
                if not v:
                    continue
                k_stripped = k.lower().strip()
                if k_stripped in _BAD_FACT_KEYS:
                    continue
                if self.is_fact_pinned(k):
                    continue
                # Reject keys that are just the user's name
                if k_stripped == user_id.lower():
                    logger.debug(f"Synthesis rejecting user-name key: {k}")
                    continue
                # Reject values that describe requests/questions rather than facts
                v_lower = str(v).lower()
                if any(v_lower.startswith(p) for p in (
                    f"{user_id.lower()} wants to", f"{user_id.lower()} asked",
                    f"{user_id.lower()} is asking", "wants to know",
                    "asked about", "requesting", "curious about"
                )):
                    logger.debug(f"Synthesis rejecting request-like value: {k}={v}")
                    continue
                # Skip if the value is identical to what we already have
                if self.get_fact_value(k) == str(v):
                    continue
                existing = self.profile.get(k)
                importance = existing.get("importance", 3) if isinstance(existing, dict) else 3
                valid[k] = {"value": str(v), "pinned": False, "importance": importance}

            if valid:
                self.profile.update(valid)
                logger.info(f"Periodic fact synthesis: {list(valid.keys())}")
                await self._save_async()
        except Exception as e:
            logger.debug(f"Session fact synthesis failed: {e}")

    async def consolidate_session(self):
        """Archive remaining recent turns to journal before going to background.
        Called from transition_to_background() so no conversation data is lost."""
        if self.guest_mode or not self.recent:
            return
        # Only archive if the user actually had new turns this session.
        # _session_turn_count tracks turns added via add_turn() since login.
        # Without this check, stale turns loaded from disk get re-archived.
        if self._session_turn_count == 0:
            logger.info("Session consolidation skipped: no new turns this session")
            return
        try:
            # Archive all remaining recent turns as a session summary
            if len(self.recent) >= 2:
                turn_count = len(self.recent)
                await self._archive_chunk(list(self.recent))
                logger.info(f"Session consolidated: {turn_count} turns archived to journal")
            # Don't clear recent — keep it for context when user returns
        except Exception as e:
            logger.warning(f"Session consolidation failed: {e}")

        # Background decay: condense old low-signal entries (throttled, non-blocking)
        t_decay = asyncio.create_task(self._prune_low_signal_entries())
        self._background_tasks.add(t_decay)
        t_decay.add_done_callback(self._background_tasks.discard)

    # --- SEMANTIC SEARCH (Phase 6) ---

    def _load_embedding_model(self):
        """Lazy-load all-MiniLM-L6-v2 for semantic journal search. Returns model or None."""
        if AsyncMemoryManager._embedding_model_loaded:
            return AsyncMemoryManager._embedding_model
        AsyncMemoryManager._embedding_model_loaded = True
        try:
            from sentence_transformers import SentenceTransformer
            AsyncMemoryManager._embedding_model = SentenceTransformer(
                "all-MiniLM-L6-v2", device="cpu"
            )
            logger.info("Semantic embedding model loaded (all-MiniLM-L6-v2)")
            return AsyncMemoryManager._embedding_model
        except ImportError:
            logger.info("sentence-transformers not installed — journal search uses keyword fallback")
            return None
        except Exception as e:
            logger.warning(f"Embedding model load failed: {e}")
            return None

    async def _get_embedding(self, text):
        """Encode text into a 384-dim float32 vector. Returns np.ndarray or None."""
        loop = asyncio.get_running_loop()

        def embed():
            model = self._load_embedding_model()
            if model is None:
                return None
            try:
                import numpy as np
                vec = model.encode(text, convert_to_numpy=True, show_progress_bar=False)
                return vec.astype(np.float32)
            except Exception as e:
                logger.debug(f"Embedding encode failed: {e}")
                return None

        return await loop.run_in_executor(None, embed)

    def _get_embeddings_cache_paths(self, override_user=None):
        """Return (npy_path, idx_path) for the user's embedding cache files."""
        if override_user:
            udir = user_data_dir(self.data_dir, override_user)
        elif self.current_character and self.current_character != "Amina":
            udir = os.path.join(
                user_data_dir(self.data_dir, self.current_user),
                "characters", self.current_character,
            )
        else:
            udir = user_data_dir(self.data_dir, self.current_user)
        return (
            os.path.join(udir, "journal_embeddings.npy"),
            os.path.join(udir, "journal_embeddings_idx.json"),
        )

    def _load_embedding_cache(self, npy_path, idx_path):
        """Load cached embeddings. Returns (vectors, idx_list) or (None, None)."""
        import numpy as np
        if not os.path.exists(npy_path) or not os.path.exists(idx_path):
            return None, None
        try:
            vectors = np.load(npy_path)
            with open(idx_path, "r", encoding="utf-8") as f:
                idx = json.load(f)
            if len(vectors) != len(idx):
                return None, None  # Stale / corrupt cache
            return vectors, idx
        except Exception as e:
            logger.debug(f"Embedding cache load failed: {e}")
            return None, None

    def _rebuild_embedding_cache(self, entries, npy_path, idx_path):
        """Rebuild the full embedding cache from a list of journal entries.

        Called when the cache is missing or the entry count has changed.
        Returns the newly built (vectors, idx) or (None, None) on failure.
        """
        import numpy as np
        model = self._load_embedding_model()
        if model is None:
            return None, None
        try:
            texts = [
                e.get("summary", "") + " " + " ".join(e.get("tags", []))
                for e in entries
            ]
            vectors = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
            vectors = vectors.astype(np.float32)
            idx = [e.get("date", str(i)) for i, e in enumerate(entries)]
            np.save(npy_path, vectors)
            with open(idx_path, "w", encoding="utf-8") as f:
                json.dump(idx, f)
            logger.info(f"Rebuilt embedding cache: {len(entries)} entries")
            return vectors, idx
        except Exception as e:
            logger.warning(f"Embedding cache rebuild failed: {e}")
            return None, None

    # --- PHASE 7: PROACTIVE MEMORY HELPERS ---

    def get_recent_journal_entries_sync(self, n: int = 3, override_user=None) -> str:
        """Return the N most recent journal entries as formatted strings (sync).

        Used by sched001 wake prompt to give Amina personal context without an async call.
        Returns empty string if journal is missing or empty.
        """
        target_file = self.journal_file
        if override_user:
            target_file = os.path.join(user_data_dir(self.data_dir, override_user), "journal.json")
        if not os.path.exists(target_file):
            return ""
        try:
            with open(target_file, "r", encoding="utf-8") as f:
                entries = [json.loads(line) for line in f if line.strip()]
        except Exception as e:
            logger.debug(f"Recent journal read error: {e}")
            return ""
        if not entries:
            return ""
        recent = entries[-n:]
        lines = []
        for e in recent:
            date_raw = e.get("date", "")
            date_str = date_raw[:10] if date_raw else "?"
            try:
                dt = datetime.datetime.fromisoformat(date_raw)
                date_str = dt.strftime("%b %d, %Y")
            except (ValueError, TypeError):
                pass
            summary = e.get("summary", "").strip()
            if summary:
                lines.append(f"- [{date_str}] {summary}")
        return "\n".join(lines)

    def get_high_importance_facts_text(self, min_importance: int = 4) -> str:
        """Return formatted string of profile facts at or above min_importance (sync).

        Intended for the wake prompt so Amina has personal context for autonomous messages.
        Skips empty values. Returns empty string if no qualifying facts.
        """
        lines = []
        for k, entry in self.profile.items():
            entry = self._normalize_fact(entry)
            val = entry.get("value", "")
            if not val:
                continue
            importance = entry.get("importance", 3)
            if importance >= min_importance:
                prefix = "[PINNED] " if entry.get("pinned") else ""
                lines.append((importance, f"- {prefix}{k}: {val}"))
        lines.sort(key=lambda x: x[0], reverse=True)
        return "\n".join(line for _, line in lines)

    def _append_to_embedding_cache(self, npy_path, idx_path, embedding, entry_date):
        """Append a single new embedding to the cache. Fast path for new entries."""
        import numpy as np
        vectors, idx = self._load_embedding_cache(npy_path, idx_path)
        new_vec = embedding.reshape(1, -1)
        if vectors is not None:
            vectors = np.vstack([vectors, new_vec])
            idx = idx + [entry_date]
        else:
            vectors = new_vec
            idx = [entry_date]
        try:
            np.save(npy_path, vectors)
            with open(idx_path, "w", encoding="utf-8") as f:
                json.dump(idx, f)
        except Exception as e:
            logger.warning(f"Embedding cache append failed: {e}")

    # --- MEMORY DECAY (Phase 8) ---

    _LOW_SIGNAL_RE = re.compile(r"greeted .+, no substantive conversation", re.IGNORECASE)

    async def _prune_low_signal_entries(self):
        """Condense old low-signal journal entries to keep the journal manageable.

        Conservative rules (per Ian's guidance):
        - Only entries older than 30 days
        - Only entries with importance <= 2, OR heuristically empty (short + few tags)
        - Archives originals to journal_archive.json BEFORE any modification
        - Groups consecutive qualifying entries into batches of up to 5
        - LLM-summarizes each batch into one condensed entry (preserves content)
        - Caps at 20 entries per run; skips journals with fewer than 15 entries
        - Throttled: runs at most once every 7 days per user
        """
        if self.guest_mode or not os.path.exists(self.journal_file):
            return

        # Throttle check
        udir = os.path.dirname(self.journal_file)
        marker_path = os.path.join(udir, ".journal_prune")
        try:
            if os.path.exists(marker_path):
                with open(marker_path, "r", encoding="utf-8") as f:
                    last_run = datetime.datetime.fromisoformat(f.read().strip())
                    if last_run.tzinfo is None:
                        last_run = last_run.replace(tzinfo=datetime.timezone.utc)
                    if (datetime.datetime.now(datetime.timezone.utc) - last_run).days < 7:
                        return
        except Exception:
            pass

        try:
            with open(self.journal_file, "r", encoding="utf-8") as f:
                all_entries = [json.loads(line) for line in f if line.strip()]
        except Exception as e:
            logger.warning(f"Journal prune read error: {e}")
            return

        if len(all_entries) < 15:
            return

        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)

        def is_low_signal(entry):
            # Never re-condense an already-condensed entry
            if entry.get("_condensed"):
                return False
            try:
                entry_date = datetime.datetime.fromisoformat(entry["date"])
                if entry_date.tzinfo is None:
                    entry_date = entry_date.replace(tzinfo=datetime.timezone.utc)
                if entry_date >= cutoff:
                    return False
            except (ValueError, TypeError, KeyError):
                return False
            # If importance field exists, use it (importance >= 3 → keep)
            if "importance" in entry:
                return int(entry["importance"]) <= 2
            # Heuristic for older entries without importance field
            summary = entry.get("summary", "")
            tags = entry.get("tags", [])
            if self._LOW_SIGNAL_RE.search(summary):
                return True
            # Very short summaries with minimal tags are likely low-value
            return len(summary) < 60 and len(tags) <= 1

        candidates = [(i, e) for i, e in enumerate(all_entries) if is_low_signal(e)]
        if len(candidates) < 3:
            return

        # Cap at 20 candidates
        candidates = candidates[:20]

        # Group candidates by tag/keyword similarity — only combine related entries
        def _group_similar(entries, max_size=3):
            """Greedy grouping by shared tags or word overlap. Returns groups of 2+ entries."""
            if not entries:
                return []
            stop = {"a", "the", "is", "it", "to", "and", "in", "on", "of", "for",
                    "my", "no", "i", "with", "was", "an", "at", "by", "had", "her"}
            groups = []
            current = [entries[0]]
            current_tags = set(entries[0].get("tags", []))
            for entry in entries[1:]:
                entry_tags = set(entry.get("tags", []))
                related = bool(current_tags & entry_tags)
                if not related:
                    words_a = set(current[-1].get("summary", "").lower().split()) - stop
                    words_b = set(entry.get("summary", "").lower().split()) - stop
                    if words_a and words_b:
                        overlap = len(words_a & words_b) / min(len(words_a), len(words_b))
                        related = overlap >= 0.2
                if related and len(current) < max_size:
                    current.append(entry)
                    current_tags |= entry_tags
                else:
                    groups.append(current)
                    current = [entry]
                    current_tags = entry_tags
            groups.append(current)
            return [g for g in groups if len(g) >= 2]

        candidate_entries = [e for _, e in candidates]
        groups = _group_similar(candidate_entries, max_size=3)
        if not groups:
            return  # No similar pairs — nothing to condense

        # Identify which candidate entries are in a group (by object identity)
        grouped_ids = {id(e) for group in groups for e in group}
        candidate_indices = {i for i, e in candidates if id(e) in grouped_ids}
        to_archive = [e for _, e in candidates if id(e) in grouped_ids]

        # Archive originals FIRST — never modify without a safety copy
        archive_path = os.path.join(udir, "journal_archive.json")
        try:
            pruned_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            with open(archive_path, "a", encoding="utf-8") as f:
                for entry in to_archive:
                    f.write(json.dumps({**entry, "_pruned_at": pruned_at}, ensure_ascii=False) + "\n")
        except Exception as e:
            logger.warning(f"Journal archive write failed — aborting prune: {e}")
            return

        # LLM-condense each similarity group (max 3 entries per group)
        condensed = []
        for gi, group in enumerate(groups):
            try:
                entries_text = "\n".join(
                    f"[{e['date'][:10]}] {e.get('summary', '')}" for e in group
                )
                date_range = f"{group[0]['date'][:10]} to {group[-1]['date'][:10]}" if len(group) > 1 else group[0]["date"][:10]
                prompt = (
                    f"Condense these related journal entries into a single brief summary. "
                    f"Preserve ALL important content — do not omit facts, events, or details.\n\n"
                    f"Entries ({date_range}):\n{entries_text}\n\n"
                    f"Output JSON: {{\"narrative\": \"...\", \"tags\": [\"tag1\", \"tag2\"]}}"
                )
                response = await self.brain.chat_text(
                    [{"role": "system", "content": prompt}],
                    inject_persona=False,
                    max_tokens=256,
                )
                clean_json = self._sanitize_json(response)
                data = json.loads(clean_json)
                narrative = data.get("narrative", "")
                if narrative:
                    condensed.append({
                        "date": group[0]["date"],
                        "summary": narrative,
                        "tags": data.get("tags", []),
                        "importance": max(int(e.get("importance", 2)) for e in group),
                        "_condensed": True,
                    })
                else:
                    condensed.extend(group)  # Keep on empty response
            except Exception as e:
                logger.warning(f"Journal condense group {gi} failed: {e}")
                condensed.extend(group)  # Keep originals on failure

        # Build updated journal: entries not in any group + condensed results, sorted by date
        kept = [e for i, e in enumerate(all_entries) if i not in candidate_indices]
        new_entries = kept + condensed
        new_entries.sort(key=lambda e: e.get("date", ""))

        try:
            async with self._save_lock:
                with open(self.journal_file, "w", encoding="utf-8") as f:
                    for entry in new_entries:
                        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            logger.info(
                f"Journal pruned: {len(to_archive)} low-signal entries → {len(condensed)} condensed "
                f"({len(kept)} kept). Total: {len(new_entries)}"
            )
        except Exception as e:
            logger.warning(f"Journal prune write failed: {e}")
            return

        # Invalidate embedding cache (will rebuild on next search)
        npy_path, idx_path = self._get_embeddings_cache_paths()
        for path in (npy_path, idx_path):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass

        # Update throttle marker
        try:
            with open(marker_path, "w", encoding="utf-8") as f:
                f.write(datetime.datetime.now(datetime.timezone.utc).isoformat())
        except Exception:
            pass