"""Telegram bot integration for Amina — send and receive messages.

Sends and receives messages via Telegram Bot API. Requires:
- python-telegram-bot package (pip install python-telegram-bot)
- Bot token + chat IDs configured via Settings page OR .env

Token resolution order (first non-empty wins):
1. Settings page fields (telegram_bot_token, telegram_chat_id, telegram_allowed_ids)
2. Environment variables (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_ALLOWED_IDS)

Falls back gracefully if not configured or package not installed.
"""

import asyncio
import logging
import os
import time

logger = logging.getLogger("Amina.Telegram")

# Try importing the async telegram library
try:
    from telegram import Bot as TelegramBot, Update
    HAS_TELEGRAM = True
except ImportError:
    HAS_TELEGRAM = False
    logger.info("python-telegram-bot not installed — Telegram messaging disabled. "
                "Install with: pip install python-telegram-bot")


class AminaTelegramBot:
    """Async wrapper around python-telegram-bot for sending and receiving messages."""

    def __init__(self, bot_token: str = "", default_chat_id: str = "", allowed_ids: str = ""):
        """Initialize Telegram bot.

        Args:
            bot_token: Bot token (from @BotFather). Falls back to TELEGRAM_BOT_TOKEN env var.
            default_chat_id: Default/fallback chat ID. Falls back to TELEGRAM_CHAT_ID env var.
            allowed_ids: Comma-separated allowed chat IDs. Falls back to TELEGRAM_ALLOWED_IDS env var.
        """
        self.token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.default_chat_id = default_chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")
        self._bot = None
        self.available = False

        # Allowed chat IDs — only these can talk to Amina
        allowed_raw = allowed_ids or os.environ.get("TELEGRAM_ALLOWED_IDS", "")
        self._allowed_ids: set[str] = set()
        if allowed_raw:
            self._allowed_ids = {cid.strip() for cid in allowed_raw.split(",") if cid.strip()}
        # Always allow the default chat ID
        if self.default_chat_id:
            self._allowed_ids.add(self.default_chat_id)

        # Chat ID → username reverse lookup (populated by set_user_chat_ids)
        self._chat_id_to_user: dict[str, str] = {}

        # Polling state
        self._last_update_id = 0
        self._polling = False

        if not HAS_TELEGRAM:
            logger.info("Telegram bot unavailable (package not installed)")
            return

        if not self.token:
            logger.info("Telegram bot unavailable (no bot token in settings or environment)")
            return

        if not self.default_chat_id:
            logger.warning("No default chat ID set — will need explicit chat_id per message")

        try:
            self._bot = TelegramBot(token=self.token)
            self.available = True
            logger.info("Telegram bot initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Telegram bot: {e}")

    def set_user_chat_ids(self, user_chat_map: dict[str, str]):
        """Register per-user chat IDs for routing incoming messages.

        Args:
            user_chat_map: {username: chat_id} dict, e.g. {"Ian": "8119798554"}
        """
        self._chat_id_to_user = {}
        for user, chat_id in user_chat_map.items():
            if chat_id:
                self._chat_id_to_user[str(chat_id)] = user
                self._allowed_ids.add(str(chat_id))
        logger.info(f"Telegram user map updated: {len(self._chat_id_to_user)} users registered")

    def get_user_for_chat_id(self, chat_id: str) -> str | None:
        """Look up which Amina user owns a given Telegram chat ID."""
        return self._chat_id_to_user.get(str(chat_id))

    def get_chat_id_for_user(self, user: str) -> str | None:
        """Look up the Telegram chat ID for an Amina user."""
        for cid, u in self._chat_id_to_user.items():
            if u == user:
                return cid
        return None

    def is_allowed(self, chat_id: str) -> bool:
        """Check if a chat ID is authorized to talk to Amina."""
        if not self._allowed_ids:
            # No allowed IDs configured — allow default chat ID only
            return str(chat_id) == str(self.default_chat_id)
        return str(chat_id) in self._allowed_ids

    async def send_message(self, text: str, chat_id: str = None) -> str:
        """Send a text message via Telegram.

        Args:
            text: Message content
            chat_id: Target chat ID (defaults to TELEGRAM_CHAT_ID env var)

        Returns:
            Success/failure message string
        """
        if not self.available or not self._bot:
            return "Telegram messaging is not configured. Set bot token and chat ID in Settings page."

        target = chat_id or self.default_chat_id
        if not target:
            return "No chat ID specified and no default chat ID configured in Settings."

        try:
            await self._bot.send_message(chat_id=target, text=text)
            logger.info(f"Telegram message sent to {target}: {text[:50]}...")
            return "Message sent via Telegram."
        except Exception as e:
            logger.error(f"Telegram send failed: {e}")
            return f"Failed to send Telegram message: {e}"

    async def send_to_user(self, user: str, text: str) -> str:
        """Send a message to a specific Amina user via their Telegram chat ID.

        Looks up the user's chat ID from the registered user map.
        Falls back to default chat ID if user has no registered ID.
        """
        chat_id = self.get_chat_id_for_user(user)
        if chat_id:
            return await self.send_message(text, chat_id=chat_id)
        # Fallback to default
        return await self.send_message(text)

    async def send_photo(self, photo_path: str, caption: str = "", chat_id: str = None) -> str:
        """Send a photo via Telegram.

        Args:
            photo_path: Local file path to the image
            caption: Optional caption text
            chat_id: Target chat ID (defaults to default_chat_id)
        """
        if not self.available or not self._bot:
            return "Telegram not configured."
        target = chat_id or self.default_chat_id
        if not target:
            return "No chat ID specified."
        try:
            with open(photo_path, "rb") as f:
                await self._bot.send_photo(chat_id=target, photo=f, caption=caption[:1024] if caption else None)
            logger.info(f"Telegram photo sent to {target}: {photo_path}")
            return "Photo sent via Telegram."
        except Exception as e:
            logger.error(f"Telegram send_photo failed: {e}")
            return f"Failed to send photo: {e}"

    async def send_audio(self, audio_path: str, caption: str = "", chat_id: str = None) -> str:
        """Send an audio file via Telegram.

        Args:
            audio_path: Local file path to the audio (MP3, WAV, etc.)
            caption: Optional caption text
            chat_id: Target chat ID (defaults to default_chat_id)
        """
        if not self.available or not self._bot:
            return "Telegram not configured."
        target = chat_id or self.default_chat_id
        if not target:
            return "No chat ID specified."
        try:
            with open(audio_path, "rb") as f:
                await self._bot.send_audio(chat_id=target, audio=f, caption=caption[:1024] if caption else None)
            logger.info(f"Telegram audio sent to {target}: {audio_path}")
            return "Audio sent via Telegram."
        except Exception as e:
            logger.error(f"Telegram send_audio failed: {e}")
            return f"Failed to send audio: {e}"

    async def send_video(self, video_path: str, caption: str = "", chat_id: str = None) -> str:
        """Send a video file via Telegram.

        Args:
            video_path: Local file path to the video (MP4, etc.)
            caption: Optional caption text
            chat_id: Target chat ID (defaults to default_chat_id)
        """
        if not self.available or not self._bot:
            return "Telegram not configured."
        target = chat_id or self.default_chat_id
        if not target:
            return "No chat ID specified."
        try:
            with open(video_path, "rb") as f:
                await self._bot.send_video(chat_id=target, video=f, caption=caption[:1024] if caption else None)
            logger.info(f"Telegram video sent to {target}: {video_path}")
            return "Video sent via Telegram."
        except Exception as e:
            logger.error(f"Telegram send_video failed: {e}")
            return f"Failed to send video: {e}"

    async def send_media_to_user(self, user: str, file_path: str, media_type: str = "photo", caption: str = "") -> str:
        """Send media to a specific Amina user via their Telegram chat ID.

        Args:
            user: Amina username
            file_path: Local file path
            media_type: "photo", "audio", or "video"
            caption: Optional caption
        """
        chat_id = self.get_chat_id_for_user(user) or self.default_chat_id
        if not chat_id:
            return "No chat ID for user."
        if media_type == "audio":
            return await self.send_audio(file_path, caption=caption, chat_id=chat_id)
        elif media_type == "video":
            return await self.send_video(file_path, caption=caption, chat_id=chat_id)
        else:
            return await self.send_photo(file_path, caption=caption, chat_id=chat_id)

    async def send_chat_action(self, action: str = "typing", chat_id: str = None) -> None:
        """Send a chat action (e.g. 'typing') to show status in Telegram.

        Telegram displays the action for up to 5 seconds, then clears it.
        Call repeatedly every ~4s to keep the indicator alive.
        """
        if not self.available or not self._bot:
            return
        target = chat_id or self.default_chat_id
        if not target:
            return
        try:
            await self._bot.send_chat_action(chat_id=target, action=action)
        except Exception as e:
            logger.debug(f"Telegram chat_action failed: {e}")

    async def send_typing_to_user(self, user: str) -> None:
        """Send 'typing' chat action to a specific Amina user."""
        chat_id = self.get_chat_id_for_user(user)
        await self.send_chat_action("typing", chat_id=chat_id)

    def is_command(self, text: str) -> bool:
        """Check if a message is a bot command (starts with /)."""
        return bool(text and text.startswith("/"))

    def parse_command(self, text: str) -> tuple[str, str]:
        """Parse a /command message into (command_name, arguments).

        Returns:
            Tuple of (command, args_string). e.g. "/summary today" -> ("summary", "today")
        """
        if not text or not text.startswith("/"):
            return ("", text or "")
        parts = text.split(None, 1)
        cmd = parts[0].lstrip("/").lower().split("@")[0]  # Strip @botname suffix
        args = parts[1] if len(parts) > 1 else ""
        return (cmd, args)

    async def poll_updates(self) -> list[dict]:
        """Poll Telegram for new incoming messages.

        Returns list of dicts with keys:
        - chat_id: str
        - user: str|None (Amina username if mapped)
        - text: str (message text, or photo caption)
        - from_name: str
        - is_command: bool
        - command: str (e.g. "status", empty if not a command)
        - command_args: str (arguments after the command)
        - photo_bytes: bytes|None (raw JPEG bytes if user sent a photo)

        Only returns messages from allowed chat IDs.
        """
        if not self.available or not self._bot:
            return []

        try:
            updates = await self._bot.get_updates(
                offset=self._last_update_id + 1,
                timeout=0,  # Non-blocking
                allowed_updates=["message"],
            )
        except Exception as e:
            logger.warning(f"Telegram poll: temporary error, retrying ({e})")
            return []

        results = []
        for update in updates:
            self._last_update_id = update.update_id
            msg = update.message
            if not msg or (not msg.text and not msg.photo and not msg.voice and not msg.video_note and not msg.video and not msg.document and not msg.audio):
                continue

            chat_id = str(msg.chat_id)
            from_name = ""
            if msg.from_user:
                from_name = msg.from_user.first_name or ""
                if msg.from_user.last_name:
                    from_name += f" {msg.from_user.last_name}"

            # Security gate: only process messages from allowed chat IDs
            if not self.is_allowed(chat_id):
                preview = (msg.text or "")[:30]
                logger.warning(f"Telegram message from unauthorized chat_id {chat_id} ({from_name}): {preview}...")
                continue

            amina_user = self.get_user_for_chat_id(chat_id)

            # Download photo if present (use highest resolution)
            photo_bytes = None
            if msg.photo:
                try:
                    tg_file = await self._bot.get_file(msg.photo[-1].file_id)
                    raw = await tg_file.download_as_bytearray()
                    photo_bytes = bytes(raw)
                    logger.info(f"Telegram photo received from {from_name} ({len(photo_bytes)} bytes)")
                except Exception as e:
                    logger.warning(f"Could not download Telegram photo: {e}")

            # Download voice note if present (OGG/Opus — Whisper can decode via ffmpeg)
            voice_bytes = None
            if msg.voice:
                try:
                    tg_file = await self._bot.get_file(msg.voice.file_id)
                    raw = await tg_file.download_as_bytearray()
                    voice_bytes = bytes(raw)
                    duration = getattr(msg.voice, "duration", "?")
                    logger.info(f"Telegram voice note received from {from_name} ({len(voice_bytes)} bytes, {duration}s)")
                except Exception as e:
                    logger.warning(f"Could not download Telegram voice note: {e}")

            # Download video note (round video from phone) — MP4, extract audio via Whisper+ffmpeg
            video_note_bytes = None
            if msg.video_note:
                try:
                    tg_file = await self._bot.get_file(msg.video_note.file_id)
                    raw = await tg_file.download_as_bytearray()
                    video_note_bytes = bytes(raw)
                    duration = getattr(msg.video_note, "duration", "?")
                    logger.info(f"Telegram video note received from {from_name} ({len(video_note_bytes)} bytes, {duration}s)")
                except Exception as e:
                    logger.warning(f"Could not download Telegram video note: {e}")

            # Download regular video clip — MP4, extract audio via Whisper+ffmpeg
            video_bytes = None
            if msg.video:
                try:
                    tg_file = await self._bot.get_file(msg.video.file_id)
                    raw = await tg_file.download_as_bytearray()
                    video_bytes = bytes(raw)
                    duration = getattr(msg.video, "duration", "?")
                    logger.info(f"Telegram video received from {from_name} ({len(video_bytes)} bytes, {duration}s)")
                except Exception as e:
                    logger.warning(f"Could not download Telegram video: {e}")

            # Download document (text files, PDFs, code, etc.)
            document_bytes = None
            document_filename = None
            if msg.document:
                try:
                    tg_file = await self._bot.get_file(msg.document.file_id)
                    raw = await tg_file.download_as_bytearray()
                    document_bytes = bytes(raw)
                    document_filename = getattr(msg.document, "file_name", None) or "document"
                    logger.info(f"Telegram document received from {from_name}: {document_filename} ({len(document_bytes)} bytes)")
                except Exception as e:
                    logger.warning(f"Could not download Telegram document: {e}")

            # Download audio file (MP3, WAV, etc. sent from file browser)
            audio_bytes = None
            audio_filename = None
            if msg.audio:
                try:
                    tg_file = await self._bot.get_file(msg.audio.file_id)
                    raw = await tg_file.download_as_bytearray()
                    audio_bytes = bytes(raw)
                    audio_filename = getattr(msg.audio, "file_name", None) or "audio.mp3"
                    duration = getattr(msg.audio, "duration", "?")
                    logger.info(f"Telegram audio received from {from_name}: {audio_filename} ({len(audio_bytes)} bytes, {duration}s)")
                except Exception as e:
                    logger.warning(f"Could not download Telegram audio: {e}")

            text = msg.text or msg.caption or ""
            cmd, cmd_args = self.parse_command(text)
            results.append({
                "chat_id": chat_id,
                "user": amina_user,
                "text": text,
                "from_name": from_name,
                "is_command": self.is_command(text),
                "command": cmd,
                "command_args": cmd_args,
                "photo_bytes": photo_bytes,
                "voice_bytes": voice_bytes,
                "video_note_bytes": video_note_bytes,
                "video_bytes": video_bytes,
                "document_bytes": document_bytes,
                "document_filename": document_filename,
                "audio_bytes": audio_bytes,
                "audio_filename": audio_filename,
            })
            if photo_bytes:
                log_type = "[photo]"
            elif voice_bytes:
                log_type = "[voice]"
            elif video_note_bytes:
                log_type = "[video_note]"
            elif video_bytes:
                log_type = "[video]"
            elif document_bytes:
                log_type = f"[document:{document_filename}]"
            elif audio_bytes:
                log_type = f"[audio:{audio_filename}]"
            else:
                log_type = ""
            log_preview = text[:50] or log_type
            logger.info(f"Telegram received from {from_name} (chat={chat_id}, user={amina_user}): {log_preview}...")

        return results
