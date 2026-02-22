# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance, 
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it. 
Ian will clear out addressed notes periodically.

---


I attempted to use playlist v2, it worked this time, and the download from the webui worked. The issue was that it used the same name / same exact vibe for multiple songs:
(DONE — Three fixes applied:)
(1) Pre-planning: generate_playlist now calls _plan_tracklist() to plan ALL track names, artists, and style hints upfront in one LLM call. Duplicate titles get auto-suffixed. Each track's planned name+artist are passed to generate_single_track as overrides.
(2) Filename deduplication: _deduplicated_path() appends (2), (3), etc. if a file already exists in the playlist folder.
(3) DJ intros: _generate_dj_intro() uses TTS (generate_audio_bytes) to create short "Up next, [Title] by [Artist]" MP3 intros, interleaved during concatenation into the Full Mix. Intros are cleaned up after concat. Degrades gracefully if TTS is unavailable.