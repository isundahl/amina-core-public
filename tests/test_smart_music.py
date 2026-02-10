# tests/test_smart_music.py
"""
Music player + brain selection tests.

The full agent test hits YouTube and the local LLM.
Mark it as a live test so it doesn't break the automated suite.
Run manually with: pytest tests/test_smart_music.py -m live -s
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


# === UNIT TESTS (always run, no network) ===

def test_music_player_imports():
    """Verify the music player module can be imported."""
    from src.tools.music_player import MusicPlayer
    assert MusicPlayer is not None


# === LIVE TESTS (manual only, need internet + LLM) ===

@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("AMINA_LIVE_TESTS") != "1",
    reason="Live test — set AMINA_LIVE_TESTS=1 to run"
)
@pytest.mark.asyncio
async def test_smart_agent_live():
    """Full end-to-end: search YouTube → brain selects → verify JSON."""
    import asyncio
    import json
    from src.tools.music_player import MusicPlayer
    from src.brain.llm_client import AsyncLlamaCPP

    player = MusicPlayer()
    # NOTE: Update model path if needed
    brain = AsyncLlamaCPP(
        model_path=r"C:\Users\Ian\Desktop\amina-core\data\Huihui-Qwen3-4B-Instruct-2507-abliterated.Q8_0.gguf",
        chat_format="chatml", n_ctx=4096, n_gpu_layers=-1, verbose=False
    )

    candidates = await asyncio.to_thread(player.search_videos, "Free Bird", limit=5)
    assert len(candidates) > 0, "YouTube search returned nothing"

    options_str = "\n".join(
        f"{i+1}. {c['title']} (Channel: {c['channel']})" 
        for i, c in enumerate(candidates)
    )

    prompt = [
        {"role": "system", "content": 'Return JSON {"id": "VIDEO_ID"} for the best match. Prefer Official Audio.'},
        {"role": "user", "content": f"Request: Free Bird\n\nOptions:\n{options_str}"}
    ]

    result = await brain.chat(prompt, json_mode=True)
    clean = result.replace("```json", "").replace("```", "").strip()
    data = json.loads(clean)
    assert "id" in data, f"Brain didn't return an 'id' key: {data}"
