"""Telegram bot integration for Amina — send and receive messages.

Sends and receives messages via Telegram Bot API. Requires:
- python-telegram-bot package (pip install python-telegram-bot)
- TELEGRAM_BOT_TOKEN in .env (from @BotFather)
- TELEGRAM_CHAT_ID in .env (default/fallback chat ID)
- Per-user chat IDs stored in user settings (telegram_chat_id field)

Allowed chat IDs are set via TELEGRAM_ALLOWED_IDS in .env (comma-separated).
Only messages from allowed chat IDs are processed. This prevents random people
from talking to Amina through Telegram.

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

    def __init__(self):
        self.token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.default_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
        self._bot = None
        self.available = False

        # Allowed chat IDs — only these can talk to Amina
        # Format: TELEGRAM_ALLOWED_IDS=8119798554,1234567890
        allowed_raw = os.environ.get("TELEGRAM_ALLOWED_IDS", "")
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
            logger.info("Telegram bot unavailable (TELEGRAM_BOT_TOKEN not set in .env)")
            return

        if not self.default_chat_id:
            logger.warning("TELEGRAM_CHAT_ID not set — will need explicit chat_id per message")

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
            return "Telegram messaging is not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env"

        target = chat_id or self.default_chat_id
        if not target:
            return "No chat ID specified and TELEGRAM_CHAT_ID not set in .env"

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

    async def poll_updates(self) -> list[dict]:
        """Poll Telegram for new incoming messages.

        Returns list of dicts: [{"chat_id": str, "user": str|None, "text": str, "from_name": str}]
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
            logger.error(f"Telegram poll error: {e}")
            return []

        results = []
        for update in updates:
            self._last_update_id = update.update_id
            msg = update.message
            if not msg or not msg.text:
                continue

            chat_id = str(msg.chat_id)
            from_name = ""
            if msg.from_user:
                from_name = msg.from_user.first_name or ""
                if msg.from_user.last_name:
                    from_name += f" {msg.from_user.last_name}"

            # Security gate: only process messages from allowed chat IDs
            if not self.is_allowed(chat_id):
                logger.warning(f"Telegram message from unauthorized chat_id {chat_id} ({from_name}): {msg.text[:30]}...")
                continue

            amina_user = self.get_user_for_chat_id(chat_id)
            results.append({
                "chat_id": chat_id,
                "user": amina_user,
                "text": msg.text,
                "from_name": from_name,
            })
            logger.info(f"Telegram received from {from_name} (chat={chat_id}, user={amina_user}): {msg.text[:50]}...")

        return results
