# Create a file called 'download_kokoro.py' and run it
import urllib.request

print("⬇️ Downloading Kokoro Model (this may take a minute)...")
urllib.request.urlretrieve("https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files/kokoro-v0_19.onnx", "src/kokoro-v0_19.onnx")
urllib.request.urlretrieve("https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files/voices.json", "src/voices.json")
print("✅ Done.")