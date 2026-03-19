# Notes for Claude Code

This file is read by Claude Code at the start of every review session.
Write anything here that Claude Code should know — general guidance,
warnings, or answers to questions from DAILY_REVIEW.md.

Claude Code: after you've addressed a note, add "(DONE)" next to it.
Ian will clear out addressed notes periodically.

---

Okay, so you changed the sublink on the menu to link to a settings page, but I think you forgot to change the name of the memory page to settings.html so I just changed that for you. That button was not working, it still didn't work after I changed the name but maybe I needed to restart Amina. (DONE — server route now points to settings.html, all tests updated)

Also, I'd prefer if the vision and persona plex were linked with the same button in the menu. I was just talking about the layout of that subpage. Maybe we can start with a splash page that let's you select which mode you want it in and what camera / microphone you want to give access too. (DONE — new /live splash page with mode selection + device pickers, single "Live" menu card replaces Vision + PersonaPlex)

Also, for the menu page. Can you make the text Amina says and the buttons bigger on desktop (same size on mobile). I like the 6 big button layout of the menu and the greeting she puts up top but it's a little small. (DONE — desktop: title 48px, greeting 18px, icons 42px, labels 18px, desc 14px, cards 36px padding. Mobile stays at original sizes.)
