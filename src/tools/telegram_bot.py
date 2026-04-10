"""Telegram bot integration for Amina's schedule messaging.

Sends messages via Telegram Bot API. Requires:
- python-telegram-bot package (pip install python-telegram-bot)
- TELEGRAM_BOT_TOKEN in .env (from @BotFather)
- TELEGRAM_CHAT_ID in .env (user's chat ID — get by messaging the bot and checking /getUpdates)

Falls back gracefully if not configured or package not installed.
"""

import asyncio
import logging
import os

logger = logging.getLogger("Amina.Telegram")

# Try importing the async telegram library
try:
    from telegram import Bot as TelegramBot
    HAS_TELEGRAM = True
except ImportError:
    HAS_TELEGRAM = False
    logger.info("python-telegram-bot not installed — Telegram messaging disabled. "
                "Install with: pip install python-telegram-bot")


class AminaTelegramBot:
    """Lightweight async wrapper around python-telegram-bot for sending messages."""

    def __init__(self):
        self.token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.default_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
        self._bot = None
        self.available = False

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
            return f"Message sent via Telegram."
        except Exception as e:
            logger.error(f"Telegram send failed: {e}")
            return f"Failed to send Telegram message: {e}"

    async def send_to_user(self, user: str, text: str) -> str:
        """Send a message to a specific user by looking up their chat ID.

        For now, uses the default chat ID. Future: per-user chat IDs in user settings.
        """
        # Future: look up user-specific chat ID from settings
        return await self.send_message(text)
