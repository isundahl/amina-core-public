# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Still happened even after the update: (DONE — 2026-02-24)

Root cause: uncommitted local changes had reverted the tool_hint from "You MUST use" back to the soft "The chat AI determined...". Restored the strong MUST constraint. Also made the composer prompt explicitly say "SINGLE song only, NEVER use for multiple songs or albums — use playlist with generate action instead." Additionally, Playlist v3 workshop is now available at /playlist-studio — the interactive planning phase bypasses the orchestrator entirely, so this category of bug is eliminated for workshop-initiated playlists.

[PLAYLIST]'
   ► Tool Hint: playlist
INFO:Amina.ToolProcessor:👻 RAW TOOL OUTPUT:
{
  "tool": "composer",
  ...
}

Perhaps this will at least partially be addressed by our ticket though. Playlist v3.