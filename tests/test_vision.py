import asyncio
import sys
import os
import cv2
import logging

# --- PATH SETUP ---
# Ensures we can import 'src' from the parent directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.tools.vision import VisionSystem

# Configure simpler logging for this test
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger("VisionTest")

async def run_vision_diagnostic():
    print("\n🟢 DIAGNOSTIC: Initializing Vision System...")
    
    # 1. Initialize the Tool
    # Note: We pass None for the brain because we will call the analyze method manually
    # or handle the logic here, but the class expects a brain for full integration.
    # For this test, we just check hardware and raw inference.
    vision = VisionSystem(camera_index=0)
    
    if not vision.cap.isOpened():
        print("❌ CRITICAL: Camera failed to open. Check USB connection or permissions.")
        return

    # Warmup time for auto-focus/exposure
    print("⏳ Warming up camera (2s)...")
    await asyncio.sleep(2)
    
    # 2. CAPTURE CHECK
    print("📸 Capturing Snapshot...")
    frame_rgb = vision.get_snapshot()
    
    if frame_rgb is None:
        print("❌ CRITICAL: Camera returned no frame (Black output).")
        vision.shutdown()
        return

    # Save what the AI sees to disk (Essential for debugging lighting/aim)
    debug_filename = "debug_vision_capture.jpg"
    frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
    cv2.imwrite(debug_filename, frame_bgr)
    print(f"💾 Saved debug image to '{debug_filename}'. --> OPEN THIS FILE TO CHECK IMAGE QUALITY.")

    # 3. INFERENCE CHECK
    print("🧠 Sending to Qwen3-VL with 'Technical Mode' prompt...")
    
    # This is the strict prompt we want to test
    technical_prompt = (
        "Describe the person and environment in this image in extreme technical detail. "
        "Identify gender, hair color, clothing, and background objects. "
        "Do not be conversational. Output facts only."
    )

    # We call analyze. NOTE: If your VisionSystem.analyze method strictly requires 
    # a 'brain' object for some reason, we might need to mock it, but based on your 
    # code it uses 'aiohttp' directly, so passing None as the first arg might work 
    # if you haven't coupled them too tightly. 
    # If it fails, we will mock the brain below.
    
    class MockBrain:
        pass # Placeholder if needed
    
    try:
        result = await vision.analyze(MockBrain(), prompt=technical_prompt)
        
        print("\n" + "="*20 + " MODEL OUTPUT " + "="*20)
        print(result)
        print("="*54 + "\n")
        
        if "I see" in result or "lovely" in result:
             print("⚠️ WARNING: Output is still conversational. Prompt needs hardening.")
        else:
             print("✅ SUCCESS: Output appears technical/factual.")

    except Exception as e:
        print(f"❌ Inference Failed: {e}")

    # Cleanup
    vision.shutdown()
    print("🔴 Test Complete.")

if __name__ == "__main__":
    # Windows loop policy fix
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        
    asyncio.run(run_vision_diagnostic())