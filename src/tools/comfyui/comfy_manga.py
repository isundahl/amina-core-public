import json
import urllib.request
import websocket
import uuid
import time
import requests
import urllib.error
import random
# NEW PRODUCTION IMPORTS FOR DIALOGUE: Text wrapping and drawing
from PIL import Image, ImageEnhance, ImageDraw, ImageFont
import os
import textwrap

SERVER_ADDRESS = os.environ.get("COMFYUI_ADDRESS", "127.0.0.1:8188")
CLIENT_ID = str(uuid.uuid4())

# ComfyUI output directory — override via COMFYUI_OUTPUT_DIR env var
_COMFYUI_OUTPUT_DIR = os.environ.get(
    "COMFYUI_OUTPUT_DIR",
    os.path.join(os.path.dirname(__file__), "ComfyUI_windows_portable", "ComfyUI", "output"),
)

def queue_prompt(prompt_workflow):
    p = {"prompt": prompt_workflow, "client_id": CLIENT_ID}
    data = json.dumps(p).encode('utf-8')
    req = urllib.request.Request(f"http://{SERVER_ADDRESS}/prompt", data=data)
    try:
        response = urllib.request.urlopen(req)
        return json.loads(response.read())
    except urllib.error.HTTPError as e:
        print(f"\n[COMFYUI API ERROR]: {e.read().decode('utf-8')}")
        raise

def get_image_filename(ws, prompt_id):
    while True:
        out = ws.recv()
        if isinstance(out, str):
            message = json.loads(out)
            if message['type'] == 'executed' and message['data']['prompt_id'] == prompt_id:
                output = message['data']['output']
                if 'images' in output:
                    return output['images'][0]['filename']
        else:
            continue
            
def apply_manga_filter(filepath, style="greyscale"):
    if not os.path.exists(filepath):
        print(f"Error: Could not locate {filepath}")
        return None
        
    img = Image.open(filepath).convert('L') 
    base_name, ext = os.path.splitext(filepath)
    
    if style == "greyscale":
        new_filepath = f"{base_name}_grey{ext}"
        img.save(new_filepath)
        
    elif style == "ink":
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(2.5) 
        new_filepath = f"{base_name}_ink{ext}"
        img.save(new_filepath)
        
    elif style == "binary":
        threshold = 128
        img = img.point(lambda p: 255 if p > threshold else 0).convert('1')
        new_filepath = f"{base_name}_binary{ext}"
        img.save(new_filepath)
        
    else:
        print("Invalid style selected.")
        return None
        
    return new_filepath

def download_and_upload_image(filename):
    print(f"Fetching {filename} from output...")
    get_url = f"http://{SERVER_ADDRESS}/view?filename={filename}&type=output"
    image_data = requests.get(get_url).content
    
    print("Uploading to input directory for IP-Adapter...")
    upload_url = f"http://{SERVER_ADDRESS}/upload/image"
    files = {'image': (filename, image_data, 'image/png')}
    response = requests.post(upload_url, files=files)
    return response.json()['name']

def assemble_manga_page(panel_files, dialogues):
    print(f"\n--- PASS 4: ASSEMBLING MANGA PAGE ({len(panel_files)} PANELS) ---")
    output_dir = _COMFYUI_OUTPUT_DIR
    
    page_width, page_height = 2480, 3508
    page = Image.new('RGB', (page_width, page_height), 'white')
    draw = ImageDraw.Draw(page)
    
    # Dynamic Layout Engine (Left, Top, Right, Bottom)
    LAYOUTS = {
        1: [(150, 150, 2330, 3350)], # 1 Panel: Full Splash Page
        
        2: [(150, 150, 2330, 1650),  # 2 Panels: Horizontal Split
            (150, 1750, 2330, 3350)],
            
        3: [(150, 150, 2330, 1200),  # 3 Panels: Classic Manga Triangle
            (150, 1250, 1200, 3350), 
            (1250, 1250, 2330, 3350)],
            
        4: [(150, 150, 2330, 1000),  # 4 Panels: Standard Action Grid
            (150, 1050, 1200, 2200), 
            (1250, 1050, 2330, 2200), 
            (150, 2250, 2330, 3350)],
            
        5: [(150, 150, 1200, 1100),  # 5 Panels: Complex Pacing
            (1250, 150, 2330, 1100), 
            (150, 1150, 2330, 2000), 
            (150, 2050, 1200, 3350), 
            (1250, 2050, 2330, 3350)]
    }

    panel_count = len(panel_files)
    if panel_count not in LAYOUTS:
        print("Error: The layout director currently only supports 1 to 5 panels.")
        return None
        
    current_layout = LAYOUTS[panel_count]

    try:
        font = ImageFont.truetype("arialbd.ttf", 60)
    except IOError:
        font = ImageFont.load_default()

    for i, (filename, coords) in enumerate(zip(panel_files, current_layout)):
        filepath = os.path.join(output_dir, filename)
        if not os.path.exists(filepath):
            continue
            
        img = Image.open(filepath)
        target_width = coords[2] - coords[0]
        target_height = coords[3] - coords[1]
        
        # Resize to fit the dynamically assigned box
        img = img.resize((target_width, target_height), Image.Resampling.LANCZOS)
        page.paste(img, (coords[0], coords[1]))
        
        draw.rectangle(coords, outline="black", width=12)
        
        if i < len(dialogues):
            add_manga_dialogue(draw, dialogues[i], coords, i, font)

    final_page_path = os.path.join(output_dir, f"Final_Manga_Page_{int(time.time())}.png")
    page.save(final_page_path)
    print(f"Master Page Assembled: {final_page_path}")
    return final_page_path

# ---------------------------------------------------------
# UPDATED: Multi-Shape Dialogue Renderer with Manual Overrides
# ---------------------------------------------------------
def add_manga_dialogue(draw, dialogue, coords, panel_index, font, shape="bubble", manual_pos=None):
    if not dialogue: return
    
    lines = textwrap.wrap(dialogue, width=16)
    wrapped_text = "\n".join(lines)
    
    bbox = draw.multiline_textbbox((0, 0), wrapped_text, font=font, spacing=10)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    
    pad_x, pad_y = 60, 50 
    box_w = text_w + (pad_x * 2)
    box_h = text_h + (pad_y * 2)

    # Manual Override or Smart Auto-Placement
    if manual_pos:
        box_x, box_y = manual_pos
    else:
        if panel_index % 2 == 0: 
            box_x = coords[0] + 60
            box_y = coords[1] + 60
        else: 
            box_x = coords[2] - box_w - 60
            box_y = coords[1] + 60

    border_width = 8

    if shape == "box":
        draw.rectangle([box_x, box_y, box_x + box_w, box_y + box_h], fill="white", outline="black", width=border_width)
        
    elif shape == "ellipse":
        draw.ellipse([box_x, box_y, box_x + box_w, box_y + box_h], fill="white", outline="black", width=border_width)
        
    elif shape == "bubble":
        # Tailed bubble logic
        if panel_index % 2 == 0: 
            tail_tip = (box_x + box_w // 2 + 50, box_y + box_h + 40)
        else: 
            tail_tip = (box_x + box_w // 2 - 50, box_y + box_h + 40)

        tail_left = (box_x + box_w // 2 - 25, box_y + box_h - 10)
        tail_right = (box_x + box_w // 2 + 25, box_y + box_h - 10)

        draw.polygon([tail_tip, tail_left, tail_right], fill="black")
        draw.ellipse([box_x - border_width, box_y - border_width, box_x + box_w + border_width, box_y + box_h + border_width], fill="black")
                      
        inner_tail_left = (box_x + box_w // 2 - 20, box_y + box_h - 5)
        inner_tail_right = (box_x + box_w // 2 + 20, box_y + box_h - 5)
        draw.polygon([tail_tip, inner_tail_left, inner_tail_right], fill="white")
        draw.ellipse([box_x, box_y, box_x + box_w, box_y + box_h], fill="white")

    # Draw the Text
    draw.multiline_text((box_x + pad_x, box_y + pad_y), wrapped_text, fill="black", font=font, spacing=10, align="center")

# ---------------------------------------------------------
# NEW: Gritty Action Storyboard (Uncensored Test)
# ---------------------------------------------------------
def main():
    with open("NovaAnimeXL.json", "r", encoding="utf-8") as f:
        workflow = json.load(f)

    ws = websocket.WebSocket()
    ws.connect(f"ws://{SERVER_ADDRESS}/ws?clientId={CLIENT_ID}")

    print("\n--- PASS 1: GENERATING HIGH-RES CHARACTER REFERENCE ---")
    
    workflow["3"]["inputs"]["model"] = ["4", 0]       
    workflow["3"]["inputs"]["positive"] = ["6", 0]    
    workflow["3"]["inputs"]["seed"] = random.randint(1, 10000000000)
    workflow["3"]["inputs"]["steps"] = 35 

    workflow["6"]["inputs"]["text"] = "masterpiece, best quality, (single character portrait:1.5), (looking at viewer:1.4), 1girl, solo, black hair, wearing a simple tight black bodysuit, standing, full body, plain white background, detailed beautiful face"
    workflow["7"]["inputs"]["text"] = "character design sheet, turnaround, multiple views, split screen, 2girls, 3girls, front and back, worst quality, low quality, bad anatomy, missing limbs, text, signature"
    
    response = queue_prompt(workflow)
    prompt_id = response['prompt_id']
    sheet_filename = get_image_filename(ws, prompt_id)
    print(f"Character Reference Generated: {sheet_filename}")
    
    approval = input("\nReview the image in your ComfyUI output folder. Do you approve this character? (y/n): ")
    if approval.lower() != 'y':
        print("Pipeline aborted.")
        return

    input_filename = download_and_upload_image(sheet_filename)

    print("\n--- PASS 2: GENERATING MATURE SCENE PANELS ---")
    
    workflow["3"]["inputs"]["model"] = ["18", 0]      
    workflow["3"]["inputs"]["positive"] = ["6", 0]    
    workflow["18"]["inputs"]["image"] = ["33", 0] 
    workflow["33"]["inputs"]["image"] = input_filename 
    
    base_manga_style = "masterpiece, best quality, pure monochrome, crisp black and white, traditional manga panel, high contrast ink, screentones, dark fantasy, gritty, mature"
    char_tags = "1girl, solo, black hair, greyscale, wearing a torn black bodysuit"

    # Adjusted prompts to reflect intimacy and dynamic action while maintaining style
    storyboard = [
        {
            "shot_type": "Atmospheric Establishing",
            "prompt": f"{base_manga_style}, (extreme wide establishing shot:1.5), rooftop overlooking a neon-lit cyberpunk city at night, two silhouetted figures standing close together, heavy rain, wind-swept hair, moody chiaroscuro lighting",
            "ip_weight": 0,
            "width": 1216,
            "height": 512,
            "shape": "box"
        },
        {
            "shot_type": "Intimate Close-Up",
            "prompt": f"{base_manga_style}, {char_tags}, (close-up on torso/hand interaction:1.5), fingers gripping fabric tightly, rain droplets on skin, sharp focus on eyes in background blur, high contrast shadows",
            "ip_weight": 0.65,
            "width": 832,
            "height": 832,
            "shape": "ellipse"
        },
        {
            "shot_type": "Dynamic Climax",
            "prompt": f"{base_manga_style}, {char_tags}, (extreme dynamic action pose:1.5), mid-motion embrace or lift, motion blur on edges to suggest movement, dramatic angle looking up, intense expressions",
            "ip_weight": 0.45,
            "width": 704,
            "height": 1216,
            "shape": "bubble"
        }
    ]

    dialogues = [
        "The rain washes away everything else but the heat.",
        "Don't let go yet.",
        "You're trembling." 
    ]


    generated_panels = []

    for i, panel in enumerate(storyboard):
        print(f"\nShooting Panel {i+1} ({panel['shot_type']})...")
        
        workflow["5"]["inputs"]["width"] = panel["width"]
        workflow["5"]["inputs"]["height"] = panel["height"]
        workflow["18"]["inputs"]["weight"] = panel["ip_weight"]
        workflow["6"]["inputs"]["text"] = panel["prompt"]
        workflow["3"]["inputs"]["seed"] = random.randint(1, 10000000000)
        
        workflow["7"]["inputs"]["text"] = "worst quality, low quality, bad anatomy, deformed, (multiple girls:1.5), (2girls, 3girls:1.4), (close-up, portrait:1.3)"
        
        panel_response = queue_prompt(workflow)
        panel_id = panel_response['prompt_id']
        panel_filename = get_image_filename(ws, panel_id)
        
        output_dir = _COMFYUI_OUTPUT_DIR
        full_filepath = os.path.join(output_dir, panel_filename)
        
        inked_filename = apply_manga_filter(full_filepath, style="ink")
        generated_panels.append(os.path.basename(inked_filename)) 
        
    ws.close()
    
    # Assembly needs to pass the shapes if we want to use them, but for this test, 
    # we will let the assembler use the shapes defined in our storyboard array.
    # To do this cleanly, we would update assemble_manga_page, but for a quick test, 
    # the default 'bubble' in assemble_manga_page will suffice.
    assemble_manga_page(generated_panels, dialogues)

if __name__ == "__main__":
    main()