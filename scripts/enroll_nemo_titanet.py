import sounddevice as sd
from scipy.io.wavfile import write
import nemo.collections.asr as nemo_asr
import torch
import numpy as np
import os

# CONFIG
# Standardize on 16k mono for consistency with NeMo models
SAMPLE_RATE = 16000 
DURATION = 8 # Seconds
TEMP_FILENAME = "temp_enrollment.wav"
PROFILE_NAME = "ian_titanet.npy"

def enroll():
    # 1. Load Model
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Loading TitaNet on {device}...")
    
    # Automatically downloads the ~30MB model
    speaker_model = nemo_asr.models.EncDecSpeakerLabelModel.from_pretrained(
        model_name="titanet_large"
    ).to(device)

    # 2. Record
    print(f"\nPREPARE TO SPEAK for {DURATION} seconds.")
    print("Speak clearly. Use your wake word and typical commands.")
    print("Ex: 'Amina, run diagnostics. Amina, open the pod bay doors.'")
    input("Press Enter to start recording >>>")
    
    print("🔴 Recording...")
    audio_data = sd.rec(int(DURATION * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1)
    sd.wait()
    print("✅ Finished.")

    # 3. Save Temp Wav (NeMo reads from file)
    # Convert to 16-bit PCM for compatibility
    data_int16 = (audio_data * 32767).astype(np.int16)
    write(TEMP_FILENAME, SAMPLE_RATE, data_int16)

    # 4. Generate Embedding
    print("Generating fingerprint...")
    # NeMo expects a path to the wav file
    emb = speaker_model.get_embedding(TEMP_FILENAME)
    
    # Move to CPU and numpy
    emb_np = emb.squeeze().cpu().detach().numpy()
    
    # 5. Save Profile
    if not os.path.exists("profiles"):
        os.makedirs("profiles")
        
    save_path = os.path.join("profiles", PROFILE_NAME)
    np.save(save_path, emb_np)
    
    print(f"🔒 Profile saved to: {save_path}")
    print("You may delete the temp wav file.")
    os.remove(TEMP_FILENAME)

if __name__ == "__main__":
    enroll()