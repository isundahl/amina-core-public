import sys
import os
import logging

# FIX: Point to the parent directory of 'scripts' to find 'src'
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.inputs.microphone import MicrophoneListener

# Configure clean logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

def main():
    print("\n" + "="*50)
    print("   AMINA AUDITORY CORTEX DIAGNOSTIC")
    print("   Model: Faster-Whisper Large-v3-Turbo")
    print("="*50 + "\n")

    try:
        # Initialize Ears
        print("⚡ Loading Model on CUDA... (This may take a moment)")
        ears = MicrophoneListener(vad_mode=3, model_name="deepdml/faster-whisper-large-v3-turbo-ct2")
        print("✅ Model Loaded. Listening...\n")

        print("------------------------------------------------")
        print("  INSTRUCTIONS: ")
        print("  1. Speak a command (e.g., 'Schedule a meeting')")
        print("  2. Whisper something soft.")
        print("  3. Speak normally.")
        print("  (Press Ctrl+C to stop)")
        print("------------------------------------------------\n")

        # Listen Loop
        for text in ears.listen_utterances():
            print(f"📝 HEARD: \"{text}\"")
            print("-" * 30)

    except KeyboardInterrupt:
        print("\n🛑 Diagnostic Stopped.")
    except Exception as e:
        print(f"\n❌ FATAL ERROR: {e}")

if __name__ == "__main__":
    main()