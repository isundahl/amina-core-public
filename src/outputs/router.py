import logging
import asyncio

# Import your actual output drivers
from src.outputs.tts_engine import TTSEngine
from src.interface.server import push_card
from src.tools.email_interface import EmailInterface

logger = logging.getLogger("Amina.Router")

class OutputRouter:
    def __init__(self, tts: TTSEngine, email: EmailInterface):
        self.tts = tts
        self.email = email

    async def dispatch(self, text: str, mode: str, metadata: dict = None):
        """
        Routes the response text to the correct output channel based on mode.
        
        Args:
            text: The content to communicate (speech, body, or message).
            mode: "voice", "text", "email", or "scheduler".
            metadata: Extra info (e.g., recipient email address for email mode).
        """
        if not text:
            return

        logger.info(f"📤 Output Dispatch ({mode}): {text[:50]}...")

        # --- MODE: VOICE (Standard Interaction) ---
        if mode in ["voice", "scheduler"]:
            # 1. Speak it
            self.tts.speak(text)
            # 2. Show it (Visual backup is always good)
            await push_card("Amina", [f"🗣️ {text}"])

        # --- MODE: TEXT (Chat UI / Web) ---
        elif mode == "text":
            # Silent output, just UI updates
            await push_card("Amina", [text])

        # --- MODE: EMAIL (Reply to incoming message) ---
        elif mode == "email":
            recipient = metadata.get("sender_email")
            subject = metadata.get("subject", "Re: Update")
            
            if recipient:
                await push_card("Emailing", [f"To: {recipient}", "Sending reply..."])
                # Assuming email tool has a send method
                self.email.send_reply(to=recipient, subject=subject, body=text)
            else:
                logger.error("Cannot reply via email: No recipient in metadata.")
                # Fallback: Log it to UI so it's not lost
                await push_card("Email Error", ["Failed to send reply.", text])

        # --- MODE: SILENT (Background Logs) ---
        elif mode == "silent":
            logger.info(f"Silent Log: {text}")

        else:
            logger.warning(f"Unknown output mode '{mode}'. Defaulting to silent.")