import os
import subprocess
import shutil

# Adjust this if you extracted it somewhere else
# We are looking for the folder containing 'run_nvidia_gpu.bat'
SEARCH_DIR = os.path.join(os.getcwd(), "src", "tools", "comfyui")
MANAGER_REPO = "https://github.com/ltdrdata/ComfyUI-Manager.git"
ARCHIVE_NAME = "comfy_package.7z"

def finish_install():
    print("[UME] Locating ComfyUI installation...")
    
    comfy_root = None
    # Walk through to find the bat file in case of nested folders from extraction
    for root, dirs, files in os.walk(SEARCH_DIR):
        if "run_nvidia_gpu.bat" in files:
            comfy_root = root
            break
            
    if not comfy_root:
        print(f"[ERROR] Could not find 'run_nvidia_gpu.bat' inside {SEARCH_DIR}")
        print("Please check where you extracted the files.")
        return

    print(f"[UME] Found ComfyUI at: {comfy_root}")

    # 1. Install Manager
    custom_nodes_path = os.path.join(comfy_root, "ComfyUI", "custom_nodes")
    manager_path = os.path.join(custom_nodes_path, "ComfyUI-Manager")
    
    if os.path.exists(manager_path):
        print("[UME] ComfyUI Manager is already installed.")
    else:
        print("[UME] Installing ComfyUI Manager...")
        try:
            os.makedirs(custom_nodes_path, exist_ok=True)
            subprocess.check_call(["git", "clone", MANAGER_REPO], cwd=custom_nodes_path)
            print("[SUCCESS] Manager installed.")
        except Exception as e:
            print(f"[ERROR] Failed to clone Manager: {e}")

    # 2. Cleanup
    if os.path.exists(ARCHIVE_NAME):
        choice = input(f"\nDelete installer '{ARCHIVE_NAME}' to save 2GB? (y/n): ")
        if choice.lower() == 'y':
            os.remove(ARCHIVE_NAME)
            print("[UME] Installer deleted.")

    print("\n[DONE] You are ready to launch 'run_nvidia_gpu.bat'.")

if __name__ == "__main__":
    finish_install()