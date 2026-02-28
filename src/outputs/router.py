import logging
import asyncio
import re
from src.interface.server import push_card, push_chat_event

logger = logging.getLogger("Amina.Router")

class OutputRouter:
    def __init__(self, tts=None, email=None, music_player=None):
        self.tts = tts
        self.email = email
        self.music = music_player
        self.active_mode = "voice"  # Default state

    def set_mode(self, mode: str):
        """Called by Main Service to track if user is on Phone (text) or PC (voice)."""
        if mode in ["voice", "text", "silent"]:
            self.active_mode = mode

    async def dispatch(self, text: str, mode: str = None, metadata: dict = None):
        """
        Smart Dispatch: Uses self.active_mode unless a specific mode is forced.
        """
        if not text: return

        # Use stored mode if none provided
        target_mode = mode if mode else self.active_mode

        # Log for debugging
        logger.info(f"📤 Output Dispatch ({target_mode}): {text[:50]}...")

        if target_mode in ["voice", "scheduler"]:
            # 1. Duck Music
            if self.music and hasattr(self.music, 'duck'):
                try: self.music.duck()
                except Exception: logger.debug("Duck failed (music not active)")

            # 2. Clean Text
            tts_text = re.sub(r'[\*#]+', '', text)
            tts_text = re.sub(r'\n-\s', '\n', tts_text)
            
            # 3. Speak
            if self.tts:
                try:
                    self.tts.speak_stream(tts_text)
                    
                    # Wait loop
                    await asyncio.sleep(0.5) 
                    while True:
                        # We are busy if queues have data
                        queues_busy = not self.tts.audio_queue.empty() or not self.tts.text_queue.empty()
                        if not queues_busy:
                            break
                        await asyncio.sleep(0.1)
                except Exception as e:
                    logger.error(f"TTS Error: {e}")
                    
            # 4. Unduck
            if self.music and hasattr(self.music, 'unduck'):
                try: self.music.unduck()
                except Exception: logger.debug("Unduck failed (music not active)")

            # 5. Visual Log
            await push_card("Amina", [f"🗣️ {text}"])

        elif target_mode == "text":
            # Send to phone chat only
            await push_chat_event(text)

        elif target_mode == "email":
            recipient = metadata.get("sender_email") if metadata else None
            subject = metadata.get("subject", "Re: Update") if metadata else "Re: Update"
            
            if recipient:
                await push_card("Emailing", [f"To: {recipient}", "Sending reply..."])
                self.email.send_email(to_addr=recipient, body=text, subject=subject)
            else:
                logger.error("Cannot reply via email: No recipient in metadata.")
                await push_card("Email Error", ["Failed to send reply.", text])

        elif target_mode == "silent":
            logger.info(f"Silent Log: {text}")