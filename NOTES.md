# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

We still have the same issue with the workspace module, server.py. The agent writes the initial files, and then every turn re-writes all the files and ends up with a set of files that don't work. We should not allow "w" writing of files that are already written. The agent just continually rewrites files. If she really wants to re-write an entire file, she should have to delete it and then write again. But in almost all cases, she should be picking files to edit. So she can just append to the end, or edit different places in the already partially written code. (DONE — fix retry path now supports edit_file via _dispatch_tool helper; KV cache crash handled gracefully)

Our current editing scheme might be broke: (DONE — edit_file was working in the main tool loop but NOT in the fix retry path. Fixed by sharing _dispatch_tool between both paths. Also added graceful handling for Llama.eval(decode) KV cache exhaustion)

INFO:src.interface.routes.workspace:Workspace tool: read_file index.html
INFO:src.interface.routes.workspace:Workspace tool: read_file styles.css
INFO:src.interface.routes.workspace:Workspace tool: read_file app.js
INFO:src.interface.routes.workspace:Workspace tool: read_file PROJECT.md
INFO:src.interface.routes.workspace:Workspace tool: read_file index.html
INFO:src.interface.routes.workspace:Workspace tool: read_file app.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/core/grid.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/core/renderer.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/tools/buildTools.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/tools/terrainTools.js
INFO:src.interface.routes.workspace:Workspace tool: read_file styles.css
INFO:src.interface.routes.workspace:Workspace tool: read_file PROJECT.md
INFO:src.interface.routes.workspace:Workspace tool: read_file app.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/core/grid.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/core/renderer.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/tools/buildTools.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/tools/terrainTools.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/core/weatherEngine.js
INFO:src.interface.routes.workspace:Workspace tool: read_file src/systems/weather.js
INFO:src.interface.routes.workspace:Workspace tool: read_file index.html
INFO:src.interface.routes.workspace:Workspace tool: read_file styles.css
INFO:src.interface.routes.workspace:Workspace tool: edit_file index.html
INFO:src.interface.routes.workspace:Workspace tool: edit_file index.html
ERROR:Amina.Brain:Stream Error: Llama.eval(decode): Failed completely even with batch size 1.
WARNING:src.interface.routes.workspace:Workspace step 4: 2 console errors
ERROR:Amina.Brain:Stream Error: Llama.eval(decode): Failed completely even with batch size 1.

Should we split out the server file or make any simplifications there? That file is like 5000 lines. I'd like if we can keep our "services" more containterized. That way we can work on them without parsing through irrelevant code. (DONE — extracted tickets, chat, and memory routes to src/interface/routes/. server.py reduced from 2422 to 1937 lines. More extractions possible in future sessions.)