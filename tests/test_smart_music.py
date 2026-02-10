import pytest
import asyncio
import json
import logging
from src.tools.music_player import MusicPlayer
from src.main_service import AsyncOllamaClient

# Configure logging to show us errors if YT fails
logging.basicConfig(level=logging.ERROR)

@pytest.mark.asyncio
async def test_smart_agent():
    print("\n🧪 --- STARTING MUSIC AGENT TEST ---")
    
    # 1. Setup
    player = MusicPlayer()
    brain = AsyncOllamaClient()
    
    # Test Queries
    test_cases = [
        "Free Bird",       
        "Lofi beats",      
        "Never Gonna Give You Up" 
    ]

    for query in test_cases:
        print(f"\n🔎 Testing Query: '{query}'")
        
        # 2. SEARCH (The Tool)
        # We run this in a thread because it blocks
        print("   ... Searching YouTube...")
        try:
            candidates = await asyncio.to_thread(player.search_videos, query, limit=5)
        except Exception as e:
            print(f"   ❌ CRITICAL TOOL ERROR: {e}")
            continue
        
        if not candidates:
            print("   ❌ No results found! (Check your internet or update yt-dlp)")
            # DEBUG: Print why it might be empty
            continue

        # Print what the tool found
        print(f"   ✅ Found {len(candidates)} options:")
        options_str = ""
        for i, c in enumerate(candidates):
            line = f"{i+1}. {c['title']} (Channel: {c['channel']}, Time: {c['duration']}s) [ID: {c['id']}]"
            print(f"      {line}")
            options_str += f"{line}\n"

        # 3. SELECT (The Brain)
        print("   ... Asking Brain to select best match...")
        
        selector_prompt = [
            {"role": "system", "content": "Analyze the song options. Return JSON { \"id\": \"VIDEO_ID\" } for the best match. Prefer Official Audio over covers/reactions."},
            {"role": "user", "content": f"User Request: {query}\n\nOptions:\n{options_str}"}
        ]
        
        # Timing the brain
        start_time = asyncio.get_running_loop().time()
        selection_json = await brain.chat(selector_prompt, json_mode=True)
        end_time = asyncio.get_running_loop().time()
        
        print(f"   🧠 Brain Response ({end_time - start_time:.2f}s): {selection_json}")
        
        # 4. VERIFY JSON
        try:
            # Handle potential markdown wrapping (```json ... ```)
            clean_json = selection_json.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean_json)
            selected_id = data.get("id")
            
            # Find the title for that ID
            match = next((c for c in candidates if c['id'] == selected_id), None)
            if match:
                print(f"   🎉 WINNER: '{match['title']}'")
            else:
                print(f"   ⚠️ Brain picked ID '{selected_id}' which is not in the list?")
        except Exception as e:
            print(f"   ❌ JSON Parse Error: {e} | Raw: {selection_json}")

if __name__ == "__main__":
    # Allows you to run it via 'python test_smart_music.py' without pytest
    asyncio.run(test_smart_agent())