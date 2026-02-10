import pyautogui
import logging

logger = logging.getLogger("Amina.Media")

class MediaController:
    def execute(self, action: str):
        """
        Executes global media keys.
        Action: "play", "pause", "next", "previous", "vol_up", "vol_down", "mute"
        """
        action = action.lower().strip()
        logger.info(f"🎵 Media Action: {action}")

        try:
            if action in ["play", "pause", "stop", "resume"]:
                pyautogui.press("playpause")
            
            elif action in ["next", "skip"]:
                pyautogui.press("nexttrack")
            
            elif action in ["prev", "previous", "back"]:
                pyautogui.press("prevtrack")
            
            elif action in ["vol_up", "louder"]:
                # Press it 5 times for a noticeable change
                for _ in range(5): pyautogui.press("volumeup")
            
            elif action in ["vol_down", "quieter", "softer"]:
                for _ in range(5): pyautogui.press("volumedown")
            
            elif action == "mute":
                pyautogui.press("volumemute")
            
            else:
                return "Unknown media command."
            
            return "Executed."
            
        except Exception as e:
            logger.error(f"Media Error: {e}")
            return "Error controlling media."