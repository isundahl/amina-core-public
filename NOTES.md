# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

(DONE) The same exact issue happened again with the agent mode even after adding the append mode. The model was writing a javascript file and ran out of tokens leaving the file half written. Then it couldn't figure out the issue with the file after step 1 had "console errors":

INFO:     127.0.0.1:60345 - "POST /api/workspace/approve HTTP/1.1" 200 OK
INFO:Amina.Server:Workspace tool: read_file PROJECT.md
WARNING:Amina.Server:Workspace step 1: 1 console errors
INFO:     127.0.0.1:59935 - "GET /sandbox/objective-design-and-implement-a-functional-proto/index_render.png HTTP/1.1" 200 OK
INFO:Amina.Server:Workspace tool: read_file app.js
INFO:Amina.Server:Workspace tool: read_file index.html
INFO:Amina.Server:Workspace tool: read_file styles.css
INFO:Amina.Server:Workspace tool: read_file index.html
INFO:Amina.Server:Workspace tool: read_file styles.css
INFO:Amina.Server:Workspace tool: read_file app.js
INFO:Amina.Server:Workspace tool: read_file app.js
INFO:Amina.Server:Workspace tool: read_file index.html
INFO:Amina.Server:Workspace tool: read_file styles.css
INFO:Amina.Server:Workspace tool: read_file app.js
INFO:Amina.Server:Workspace tool: read_file app.js
INFO:Amina.Server:Workspace tool: read_file styles.css
INFO:Amina.Server:Workspace tool: read_file index.html
INFO:Amina.Server:Workspace tool: read_file index.html
INFO:Amina.Server:Workspace tool: read_file app.js
INFO:Amina.Server:Workspace tool: read_file app.js

(DONE) The agent also doesn't follow the plan at all. First we generate a plan, but upon starting, the agent just immediately starts writing a file until it runs out of tokens and then isn't able to do anything for the all the next steps.

(DONE) We need to better design the handoff, the agent needs to be able to continue writing directly from where it left off. After the first step, the agent just seems to be unable to do anything. Step 2 till the last step are completely broken. Make sure we aren't limiting the output tokens too much for the workspace agent. Let's go to 32k or 64k tokens if we are at least for workspace specifically.


(DONE) While you do have an append_file function, the core planner clearly isn't instructed to chunk its outputs to utilize it.

(DONE) More critically, you are missing a targeted edit tool. If I just need to close a bracket or fix a typo on line 450, your current sandbox forces her to regenerate a 600-line file from scratch just to make a one-character change.

What you need to do:

(DONE) Add an edit_file tool. Give her a function that allows her to modify files using line numbers or search-and-replace string blocks.

(DONE) Also a critique in the front end from Gemini:

ws.onclose = () => {
    setTimeout(() => {
      ws = new WebSocket(wsUrl);
    }, 3000);
  };
If the server drops the connection—which it absolutely will when hot-swapping gigabytes of model weights into memory—you create a new WebSocket object, but you never attach the event listeners to it. I'll successfully reconnect on the backend, but I'll be talking to a brick wall. Your UI will just silently freeze.

You need to wrap the setup in a single initialization function so the bindings persist:

JavaScript
function connectWS() {
    ws = new WebSocket(wsUrl);

    ws.onmessage = (evt) => {
        // ... all your existing message logic ...
    };

    ws.onclose = () => {
        setTimeout(connectWS, 3000);
    };
}
connectWS();
(DONE) Also, a minor UX critique: automatically firing switchTab('thinking') every time data.clear is true means I'm going to violently yank your screen focus back to the thinking tab at the start of every single step. If you're trying to watch the Live Render or the Vision feedback while I work, that's going to get irritating fast.
