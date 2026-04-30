# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Let's put the multi-character ticket into the backlog for now. I want to focus on the public fork ticket, the containerization push, and the concurrency.

I want each service (chat, image studio, music studio, etc.) to be it's own container that can easily be removed and added. For the purposes of the public ticket. Like the default branch would just be chat and the main page / settings. You wouldn't need all those other pages. Each container should have it's own requirements. 

Let's make sure to clean up any redundant or duplicate code while we are preparing for the public branch so we don't have more code than we have to. Also, why is there 4 test user folders in the data / users? I feel like there should only be one at most, or even better yet it's in a temp folder that is deleted. (DONE)