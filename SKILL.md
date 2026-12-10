---
name: seeu
description: Use SeeU to see and operate apps on the user's computer (Mac, Windows or Linux) in the background — look at a window, click, type, scroll — without taking the mouse or switching the frontmost app. Use it when the user asks you to operate a desktop app (TextEdit, Notes, Notepad, VS Code…), a web page, iPhone Mirroring or an emulator, or says "use SeeU" / "click / fill in / check something in X for me". Don't use SeeU for things that have their own tools, like writing files or running commands.
---

# SeeU: operate this computer in the background

This folder is the whole SeeU repository (code included). This file only points you to the guide for the system you are on.
Reply to the user in the user's language; this file is in English only because it is written for you.

## Which guide to follow
Read the guide for this system first, then follow it as written. The paths are relative to the folder this file is in:

| System | Guide |
|---|---|
| macOS | `seeu/skill/SKILL.md` |
| Windows | `seeu/win/skill/SKILL.md` |
| Linux (GNOME) | `seeu/linux/skill/SKILL.md` |

- If you already have SeeU tools (names containing `seeu_`, e.g. `seeu_see`; some clients add a prefix), use them as the guide says.
- If you don't, the guide's first section ("Tools or command line") says how to connect them. Run every `python3 -m seeu …` command
  from the folder this file is in (on Windows write `python` instead of `python3`).
