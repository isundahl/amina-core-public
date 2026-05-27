# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know -- general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---


- **`tests/test_chats.py`**: `temp_data_dir` and `mock_brain` fixtures are locally redefined — intentionally different from conftest versions (different return types/behavior), so they're NOT true duplicates. Leave as-is.

Okay, noted.

- **`_h(token)` helper function**: Defined identically in 7 test files (`test_gallery.py`, `test_leaderboard.py`, `test_memory_api.py`, `test_playlist_workshop.py`, `test_story_manager.py`, `test_workspace_v2.py`, `test_characters.py`). To share, it would need a `tests/helpers.py` module or be promoted to a pytest fixture in conftest. The 7 copies are only 2 lines each (14 lines total) — not worth the churn unless Ian wants it.

Okay, we don't have to update that then.

- **`sys.modules.setdefault("llama_cpp", MagicMock())` duplication**: Present in 9 test files at module load time. Could be moved to conftest.py to run once — but the order-of-operations with cuda_compat is subtle and this could break imports in live tests. Higher risk, modest gain.

Let's test this change then and switch it back if our ptest fails. (DONE)

- **`story_manager.py` `_get_user_stories_dir()`**: Maintains its own local copy of the get-user-stories-dir pattern when `get_user_stories_dir()` already exists in `src/utils/user_paths.py`. Safe to consolidate but tests mock `sm._DATA_DIR` so switching would require test updates.

Okay, let's consolidate this. (DONE — encryption guard added; full wrapper removal needs 50+ test updates, see DAILY_REVIEW)


I'd like to reduce the redundant code or tests if possible. Can you find anyway to combine or reduce the total amount of code? If there are any obvious ways that won't affect anything, go ahead and just do it. If there are any deleteable files or larger scale changes, compile a list.

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade certifi
Requirement already satisfied: certifi in .\venv\Lib\site-packages (2026.2.25)
WARNING: Cache entry deserialization failed, entry ignored
Collecting certifi
  Using cached certifi-2026.5.20-py3-none-any.whl.metadata (2.5 kB)
Using cached certifi-2026.5.20-py3-none-any.whl (134 kB)
Installing collected packages: certifi
  Attempting uninstall: certifi
    Found existing installation: certifi 2026.2.25
    Uninstalling certifi-2026.2.25:
      Successfully uninstalled certifi-2026.2.25
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed. This behaviour is the source of the following dependency conflicts.
openai 1.3.5 requires anyio<4,>=3.5.0, but you have anyio 4.13.0 which is incompatible.
unsloth 2026.4.4 requires torch<2.11.0,>=2.4.0, but you have torch 2.12.0.dev20260411+cu130 which is incompatible.
unsloth-zoo 2026.4.6 requires torch<2.11.0,>=2.4.0, but you have torch 2.12.0.dev20260411+cu130 which is incompatible.
Successfully installed certifi-2026.5.20

(venv) C:\Users\Ian\Desktop\amina-core>pip install --upgrade ctranslate2
Requirement already satisfied: ctranslate2 in .\venv\Lib\site-packages (4.7.1)
Collecting ctranslate2
  Downloading ctranslate2-4.7.2-cp313-cp313-win_amd64.whl.metadata (11 kB)
Requirement already satisfied: setuptools in .\venv\Lib\site-packages (from ctranslate2) (78.1.0)
Requirement already satisfied: numpy in .\venv\Lib\site-packages (from ctranslate2) (2.3.2)
Requirement already satisfied: pyyaml<7,>=5.3 in .\venv\Lib\site-packages (from ctranslate2) (6.0.3)
Downloading ctranslate2-4.7.2-cp313-cp313-win_amd64.whl (18.8 MB)
   ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 18.8/18.8 MB 10.5 MB/s  0:00:01
Installing collected packages: ctranslate2
  Attempting uninstall: ctranslate2
    Found existing installation: ctranslate2 4.7.1
    Uninstalling ctranslate2-4.7.1:
      Successfully uninstalled ctranslate2-4.7.1
Successfully installed ctranslate2-4.7.2

(venv) C:\Users\Ian\Desktop\amina-core>pip install upgrade accelerate
ERROR: Could not find a version that satisfies the requirement upgrade (from versions: none)
ERROR: No matching distribution found for upgrade