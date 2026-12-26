# SeeU diagrams

> Written by @Mr_Bingoo x Claude · "the author" below = @Mr_Bingoo
>
> The diagrams show "what's there and how it flows"; the docs explain "why, and which pitfalls we hit". The diagrams are written in Mermaid: change a line of text and the diagram follows, and GitHub renders them directly.
> Five kinds: ① overview (what it's made of) ② capability matrix (how far each scenario goes) ③ swimlane diagrams (for one step: who does what, how it decides, how it returns; one per action, typing is split in two)
> ④ state diagrams (which states it can be in and how it switches) ⑤ mind map (all features at a glance).
> Permission names: "Accessibility" in the diagrams and tables is called "Device Control and Data Access" or "System & App Protection Override" on newer macOS.
>
> The diagrams only show SeeU's general approach; where a step was added because the author hit a problem in a real scenario, a short "Example:" paragraph under the diagram explains it.

> 💡 Diagrams marked "Windows preview" or "Linux preview" are for those systems (one overview and one capability matrix each; swimlanes 3.7 and 3.8 are Windows, 3.9 and 3.10 are Linux); 3.1 one-step setup and 3.13 queueing apply to all three systems; all the others show the Mac version. For how Windows and Linux differ, see the [README](../README.en.md).

**Contents**

- [Glossary](#glossary)
- [① Overview](#-overview)
- [② Capability matrix](#-capability-matrix)
- [③ Swimlane diagrams](#-swimlane-diagrams)
  - [3.1 One-step setup (give the link to your AI)](#31-one-step-setup-give-the-link-to-your-ai)
  - [3.2 Click a button (native app)](#32-click-a-button-native-app)
  - [3.3 Typing](#33-typing)
  - [3.4 iPhone Mirroring: background clicks and scrolling (private interface)](#34-iphone-mirroring-background-clicks-and-scrolling-private-interface)
  - [3.5 Background browser at work, then called out](#35-background-browser-at-work-then-called-out)
  - [3.6 Electron app through the debugging port (VS Code as the example)](#36-electron-app-through-the-debugging-port-vs-code-as-the-example)
  - [3.7 Windows preview: click a button](#37-windows-preview-click-a-button)
  - [3.8 Windows preview: web pages through the background browser](#38-windows-preview-web-pages-through-the-background-browser)
  - [3.9 Linux preview: click a button, type into a field](#39-linux-preview-click-a-button-type-into-a-field)
  - [3.10 Linux preview: web pages through the background browser](#310-linux-preview-web-pages-through-the-background-browser)
  - [3.11 Press a keyboard key / shortcut (native app)](#311-press-a-keyboard-key--shortcut-native-app)
  - [3.12 Reading, clicking and filling in your own Safari / Chrome](#312-reading-clicking-and-filling-in-your-own-safari--chrome)
  - [3.13 Several tasks using SeeU at once (queueing and scheduling)](#313-several-tasks-using-seeu-at-once-queueing-and-scheduling)
- [④ State diagrams](#-state-diagrams)
  - [4.1 Background browser](#41-background-browser)
  - [4.2 Badge and floating window](#42-badge-and-floating-window)
  - [4.3 I See (I know the risks: authorized to act first)](#43-i-see-i-know-the-risks-authorized-to-act-first)
- [⑤ Mind map](#-mind-map)

## Glossary

Words that come up again and again in the diagrams and are easy to mix up are explained here.

**Browsers**

<table>
<tr><th align="center" width="14%">Name</th><th align="center" width="17%">What it is</th><th align="center" width="33%">Logins</th><th align="center" width="13%">Can you see its window?</th><th align="center" width="23%">What SeeU does in it</th></tr>
<tr><th align="center">Your own browser</th><td align="center">The one you use every day, with its window on screen</td><td>Just as you have it: whatever sites you are signed in to, it is signed in to</td><td align="center">Yes</td><td>Mac: reads, clicks and fills in (see 3.12); Windows, Linux: look only</td></tr>
<tr><th align="center">Background browser</th><td align="center">A browser SeeU starts itself and keeps hidden while it works; same name on all three systems</td><td>Safari on the Mac: the same Safari you use, so the same logins (if you already have Safari open, SeeU doesn't use it this way). Chrome on the Mac and the ones on Windows and Linux: a separate copy, signed in to nothing at first; when a site needs a login it is shown so you can sign in yourself, and that login is kept</td><td align="center">No</td><td>Reads, clicks and fills in (see 3.5, 3.8, 3.10); on the Mac, SeeU stops at once if you open it and its window shows</td></tr>
</table>

<table>
<tr><th align="center" width="14%">Group</th><th align="center" width="17%">Term</th><th align="center" width="69%">Meaning</th></tr>
<tr><th rowspan="5" align="center">Browsers</th><td align="center">Stealth</td><td>The state of a background browser while it is hidden (the card says "Working hidden, no screen to show"). Not another kind of browser, and not the browser's private / incognito mode</td></tr>
<tr><td align="center">Called out</td><td>You opened the background browser and its window showed</td></tr>
<tr><td align="center">Allow list</td><td>The list of websites SeeU may work on; only you can add to it</td></tr>
<tr><td align="center">Debugging port</td><td>An interface built into browsers and Electron apps, open to this computer only; SeeU reads and writes pages through it without touching the mouse or keyboard</td></tr>
<tr><td align="center">Electron app</td><td>A desktop program built with web technology, such as VS Code</td></tr>
<tr><th rowspan="7" align="center">What you see on screen</th><td align="center">Badge</td><td>The small "SeeU" label at the top right of the screen; the collapsed form, showing status only</td></tr>
<tr><td align="center">Floating window</td><td>What the badge opens into; it says which step is under way</td></tr>
<tr><td align="center">Card</td><td>The block in the floating window that says "Now …"</td></tr>
<tr><td align="center">Island</td><td>The task list you see on opening the badge when two or more tasks use SeeU at once, one row per task</td></tr>
<tr><td align="center">Agent cursor</td><td>SeeU's own cursor. The AI's clicks are made with it, apart from the mouse in your hand; it is purple, and turns orange while your mouse is borrowed</td></tr>
<tr><td align="center">Toast</td><td>A notice that pops up at the top right of the screen, for example to ask whether the mouse may be borrowed</td></tr>
<tr><td align="center">Glow</td><td>A glow around the screen edges, set by the "Light" level on the floating window: off, orange only while your mouse is borrowed (default), or purple whenever SeeU is working</td></tr>
<tr><th rowspan="10" align="center">How SeeU acts</th><td align="center">Background</td><td>Getting it done without bringing the window forward or touching your mouse and keyboard</td></tr>
<tr><td align="center">Borrowing the real mouse or keyboard</td><td>When the background route fails, using your system mouse or keyboard for a few seconds: SeeU waits for you to stop first and restores things afterwards</td></tr>
<tr><td align="center">The borrow-mouse setting</td><td>You decide: on (default, with a notice on screen first), ask (asks every time), off (never borrows)</td></tr>
<tr><td align="center">Yielding</td><td>While you are using the computer, SeeU waits or stops and leaves the mouse and keyboard to you</td></tr>
<tr><td align="center">Queueing</td><td>One app serves one task at a time; when the mouse is borrowed, the whole computer lends it to one task at a time</td></tr>
<tr><td align="center">By number, by name, by position</td><td>Three ways the AI names a target. A number is what SeeU gives each clickable thing when it looks at the screen, and is the most exact; a position is a point on the screenshot</td></tr>
<tr><td align="center">Reading controls</td><td>Asking the system which buttons and text fields a window has and what they are called</td></tr>
<tr><td align="center">Reading text from the picture</td><td>Recognizing the words in a screenshot when controls can't be read</td></tr>
<tr><td align="center">Accessibility</td><td>The system's way of letting one program read and operate another program's interface; on the Mac you have to grant it</td></tr>
<tr><td align="center">Entry, Routes</td><td>Two roles in the diagrams. Entry queues, picks a route, verifies and reports back; Routes are the ways of actually acting</td></tr>
<tr><th rowspan="5" align="center">Safety</th><td align="center">Safety rules</td><td>A fixed set of rules every step passes before anything is done: terminals, password fields, dangerous buttons and the like are never touched. Also written as "checks" in the diagrams</td></tr>
<tr><td align="center">Look only</td><td>SeeU can see the screen and read the content, but doesn't click or type</td></tr>
<tr><td align="center">Screenshot can't be trusted</td><td>When a window is covered, on another desktop, or the screen is locked, the picture may be out of date; SeeU then doesn't click by position on it</td></tr>
<tr><td align="center">I See</td><td>The "I know the risks" mode: once on, SeeU doesn't stop to ask along the way, skips what it can't do, and gives a report at the end</td></tr>
<tr><td align="center">Preview</td><td>The Windows and Linux versions, which don't yet do everything the Mac version does</td></tr>
<tr><th rowspan="8" align="center">Results the AI gets back</th><td align="center">delivered</td><td>Done and verified</td></tr>
<tr><td align="center">unverified</td><td>Done but couldn't be verified; the AI should look first, not simply redo it</td></tr>
<tr><td align="center">ineffective</td><td>The screen didn't change; most likely it had no effect</td></tr>
<tr><td align="center">partial</td><td>Only part of the text went in</td></tr>
<tr><td align="center">refused</td><td>Blocked by a safety rule; this step is yours to do</td></tr>
<tr><td align="center">failed</td><td>Something went wrong. With stale, the AI's view of the screen is out of date and it must look again first</td></tr>
<tr><td align="center">busy</td><td>Another task is using it; try again shortly</td></tr>
<tr><td align="center">ask_user</td><td>You are asked first, and the AI goes on once you agree</td></tr>
</table>

## ① Overview

**Mac**

```mermaid
block-beta
  columns 6
  H1["① Who calls it"]:6
  U1["Your Python programs<br/>scheduled tasks, automation"]:2
  U2["AI (Claude, Codex, Qwen, DeepSeek…)<br/>MCP tools + Skill instructions<br/>one-step setup · npx launcher · AI adds it itself"]:2
  U3["Command line<br/>permission check, evidence, I See"]:2
  D1<["&nbsp;"]>(down):6
  H2["② SeeU"]:6
  J["Decisions<br/>entry: pick route · switch route · verify · report<br/>safety rules · stepping aside · mouse queue<br/>I See"]:2
  R["Routes<br/>browser: extension/switch/Accessibility<br/>background browser · debugging port<br/>Accessibility · background click · real mouse"]:2
  FB["Seeing and feedback<br/>screenshots + text recognition<br/>floating window · island · agent cursor<br/>glow · toast · permission check · evidence"]:2
  D2<["&nbsp;"]>(down):6
  H3["③ System abilities it relies on"]:6
  P1["Accessibility permission<br/>Screen & System Audio Recording permission"]:2
  P3["Private background-click interface<br/>falls back to the real mouse"]:2
  P4["AppleScript, granted per app<br/>debugging port (Chromium)"]:2
  D3<["&nbsp;"]>(down):6
  H4["④ Six scenarios"]:6
  A1["Safari"] A2["Chrome etc."] A3["Electron apps"] A4["Native apps"] A5["Emulators"] A6["iPhone Mirroring"]
  classDef head fill:none,stroke:none,font-weight:bold
  class H1,H2,H3,H4 head
```

**Windows preview**

```mermaid
block-beta
  columns 6
  H1["① Who calls it"]:6
  U1["Your Python programs<br/>scheduled tasks, automation"]:2
  U2["AI (Claude, Codex, Qwen, DeepSeek…)<br/>MCP tools + Skill instructions<br/>one-step setup · npx launcher · AI adds it itself"]:2
  U3["Command line<br/>check, evidence, settings"]:2
  D1<["&nbsp;"]>(down):6
  H2["② SeeU"]:6
  J["Decisions<br/>entry: pick route · switch · verify · report<br/>safety rules · step aside · no clicks by an untrustworthy picture<br/>I See"]:2
  R["Routes<br/>background browser (debugging port)<br/>read controls · post window messages<br/>borrow the foreground · borrow the real mouse"]:2
  FB["Seeing and feedback<br/>window capture + OCR<br/>floating window · island · agent cursor<br/>toast · check · evidence"]:2
  D2<["&nbsp;"]>(down):6
  H3["③ System abilities it relies on (no permissions to grant)"]:6
  P1["Control interface<br/>(UI Automation)"]:2
  P3["Mouse / keyboard messages to the window<br/>then borrow the foreground / real mouse"]:2
  P4["Window capture · built-in Windows OCR<br/>debugging port (Chrome / Edge)"]:2
  D3<["&nbsp;"]>(down):6
  H4["④ Three kinds of scenario"]:6
  A1["Native apps"]:2 A2["Chrome / Edge pages"]:2 A3["Emulators · custom-drawn apps"]:2
  classDef head fill:none,stroke:none,font-weight:bold
  class H1,H2,H3,H4 head
```

**Linux preview**

```mermaid
block-beta
  columns 6
  H1["① Who calls it"]:6
  U1["Your Python programs<br/>scheduled tasks, automation"]:2
  U2["AI (Claude Code, Codex, Cursor…)<br/>MCP tools + Skill instructions<br/>one-step setup"]:2
  U3["Command line<br/>check (can fix things itself), settings, update"]:2
  D1<["&nbsp;"]>(down):6
  H2["② SeeU"]:6
  J["Decisions<br/>entry: pick route · switch · verify · report<br/>safety rules (incl. lock screen, system dialogs) · step aside · queue<br/>I See"]:2
  R["Routes<br/>background browser (debugging port)<br/>act on controls · menu bars<br/>borrow the real mouse and keyboard"]:2
  FB["Seeing and feedback<br/>screenshot + OCR<br/>floating badge · island · agent cursor<br/>glow · toast · check"]:2
  D2<["&nbsp;"]>(down):6
  H3["③ System abilities it relies on"]:6
  P1["Accessibility interface (AT-SPI)<br/>accessibility master switch"]:2
  P3["System screenshot permission<br/>system remote-control permission"]:2
  P4["SeeU's GNOME extension<br/>debugging port (Chromium / Chrome)"]:2
  D3<["&nbsp;"]>(down):6
  H4["④ Three kinds of scenario"]:6
  A1["Native apps (GTK / Qt)"]:2 A2["Chromium / Chrome pages"]:2 A3["Emulators · custom-drawn apps"]:2
  classDef head fill:none,stroke:none,font-weight:bold
  class H1,H2,H3,H4 head
```

## ② Capability matrix

Legend: ✅ background, no disturbance · ⚡ briefly borrows the foreground or your mouse · ⚠️ with conditions · ❌ not possible

**Mac**

<table>
<tr><th align="center" width="17%">Scenario</th><th align="center" width="10%">Read content</th><th align="center" width="15%">Click</th><th align="center" width="10%">Type</th><th align="center" width="10%">Scroll</th><th align="center" width="19%">Works while hidden</th><th align="center" width="19%">Permissions needed</th></tr>
<tr><td align="center">Safari</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>background Safari</td><td>Accessibility, the Safari switch (asks for your password), control of Safari</td></tr>
<tr><td align="center">Chrome etc.</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>background Chrome (flashes 0.2–0.4 s at startup)</td><td>Accessibility, extension or switch; background Chrome uses the debugging port and needs nothing turned on</td></tr>
<tr><td align="center">Electron apps (desktop software built with web tech; Electron, CEF and the like all count; e.g. VS Code)</td><td align="center">✅<br>SeeU's own copy<br>⚠️<br>yours needs the window visible</td><td align="center">✅<br>SeeU's own copy<br>⚠️<br>yours needs the window visible</td><td align="center">✅<br>SeeU's own copy<br>⚠️<br>yours needs the window visible</td><td align="center">✅<br>SeeU's own copy<br>⚠️<br>yours needs the window visible</td><td align="center">✅<br>SeeU's own copy<br>❌<br>your own copy</td><td>None for SeeU's copy; yours needs Accessibility and Screen &amp; System Audio Recording</td></tr>
<tr><td align="center">Native apps (Notes…)</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>opening a specific note flashes briefly</td><td>Accessibility; control of that app when AppleScript is used</td></tr>
<tr><td align="center">Emulators (e.g. MuMu, BlueStacks)</td><td align="center">✅<br>text recognition</td><td align="center">✅<br>background click (private interface)</td><td align="center">✅</td><td align="center">✅</td><td align="center">❌<br>window must be there</td><td>Accessibility, Screen &amp; System Audio Recording</td></tr>
<tr><td align="center">iPhone Mirroring</td><td align="center">✅<br>text recognition</td><td align="center">✅<br>background click (private interface)</td><td align="center">✅</td><td align="center">✅<br>adds a small drag when stuck</td><td align="center">❌<br>window must be there, any size</td><td>Accessibility, Screen &amp; System Audio Recording</td></tr>
<tr><td align="center">Dragging (not in browsers)</td><td align="center">—</td><td align="center">✅<br>iPhone Mirroring tries the background first (private interface)<br>⚡<br>borrows the real mouse if that fails, and in other scenarios</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td>Same as above</td></tr>
</table>

Dragging (same on all three systems): never in browsers (it works by screen position, which would bypass the allow list); the tools for the AI have no drag, it can only be called from Python or the command line.

Every scenario goes through the safety rules first: Terminal, system permission prompts, the Privacy & Security part of System Settings, password apps (Keychain, Passwords, 1Password and so on), the AI client running SeeU itself (such as Claude or Codex), SeeU's own floating window buttons (so the AI can't turn on I See for itself), and dangerous shortcuts / commands / menu items are all blocked; password, verification-code and bank card fields are never touched. When opening apps in the background (a tool that only exists in clients such as Qwen, DeepSeek, Kimi, ZCode, Doubao and WorkBuddy), terminals, script apps, password apps, System Settings, browsers, other AI clients and remote-access apps are never opened. In editors and IDEs (VS Code, JetBrains, Xcode and the like) SeeU doesn't press the run / debug entry points: run keys (F5, ⌘R and the like), Run and Debug menus and buttons, and run commands in the command palette; writing and editing code works as before (same on all three systems).

"Background click (private interface)" = posting the click straight to the window through an interface macOS hasn't made public. It may stop working after a system update, and then SeeU automatically falls back to the real mouse (see 3.4).

For emulators we suggest ADB first (Android's official debugging tool, a public interface that doesn't go through SeeU): clicks, swipes and screenshots are fully in the background with accurate coordinates. SeeU fills in with background clicks, for example typing Chinese (ADB's built-in input only handles English letters and numbers) or when ADB isn't enabled in the emulator.

**Windows preview**

<table>
<tr><th align="center" width="17%">Scenario</th><th align="center" width="10%">Read content</th><th align="center" width="15%">Click</th><th align="center" width="10%">Type</th><th align="center" width="10%">Scroll</th><th align="center" width="19%">Works while hidden</th><th align="center" width="19%">Permissions needed</th></tr>
<tr><td align="center">Native apps (Notepad, File Explorer…)</td><td align="center">✅<br>reads controls</td><td align="center">✅<br>background click<br>⚡<br>newer UI (e.g. the new Notepad's dialogs) briefly borrows the foreground</td><td align="center">✅</td><td align="center">✅</td><td align="center">⚠️<br>fine when covered by other windows;minimized windows can't be seen</td><td>None</td></tr>
<tr><td align="center">Chrome / Edge pages (background browser)</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>never shows a window;shown only when you need to sign in yourself</td><td>None; only sites on the allow list</td></tr>
<tr><td align="center">Electron apps (e.g. VS Code)</td><td align="center">✅<br>reads controls</td><td align="center">✅<br>background click</td><td align="center">✅<br>the input field must be named first</td><td align="center">✅</td><td align="center">❌<br>when the window is covered, clicks don't reach inside</td><td>None</td></tr>
<tr><td align="center">Your own browser (Chrome, Edge, Firefox…)</td><td align="center">✅<br>look only</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">—</td><td>Not touched: it would bypass the allow list and carries your logins; web pages go through the background browser</td></tr>
<tr><td align="center">Emulators, custom-drawn apps</td><td align="center">✅<br>text recognition</td><td align="center">✅<br>background click</td><td align="center">✅</td><td align="center">✅</td><td align="center">❌<br>window must be there, not minimized</td><td>None; OCR needs a Windows text-recognition language pack</td></tr>
<tr><td align="center">Dragging (not in browsers)</td><td align="center">—</td><td align="center">✅<br>background first<br>⚡<br>borrows the real mouse if that fails</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td align="center">—</td></tr>
</table>

Three more things on Windows: windows running as administrator can't be touched (a Windows rule); when a window is on another virtual desktop, SeeU won't borrow your mouse or switch you over; when the picture can't be trusted (window covered, machine busy, another desktop), it won't click by a position on the screenshot, but clicks the control instead or asks the AI to look again.

**Linux preview**

<table>
<tr><th align="center" width="17%">Scenario</th><th align="center" width="10%">Read content</th><th align="center" width="15%">Click</th><th align="center" width="10%">Type</th><th align="center" width="10%">Scroll</th><th align="center" width="19%">Works while hidden</th><th align="center" width="19%">Permissions needed</th></tr>
<tr><td align="center">Native apps (Text Editor, FeatherPad…)</td><td align="center">✅<br>reads controls</td><td align="center">✅<br>acts on the control<br>⚡<br>clicking by screen position borrows the real mouse</td><td align="center">✅</td><td align="center">✅<br>where there's a scroll bar<br>⚡<br>otherwise borrows the mouse</td><td align="center">⚠️<br>covered, minimized or on another workspace: clicking by number still works, but its picture can't be captured</td><td>Screenshot permission; Qt apps also need the accessibility master switch; clicking by screen position needs remote-control permission</td></tr>
<tr><td align="center">Chromium / Chrome pages (background browser)</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>never shows a window;shown only when you need to sign in yourself</td><td>No permission, but install Chromium or Chrome first; only sites on the allow list</td></tr>
<tr><td align="center">VS Code and other web-technology apps</td><td align="center">✅<br>reads controls (start VS Code with the accessibility flag)</td><td align="center">✅<br>acts on the control</td><td align="center">⚡<br>borrows the keyboard for a few seconds</td><td align="center">⚡<br>borrows the mouse</td><td align="center">❌<br>to borrow the keyboard or mouse the window must be on the current workspace, not minimized</td><td>Accessibility master switch, started with ACCESSIBILITY_ENABLED=1, remote-control permission</td></tr>
<tr><td align="center">Your own browser (Firefox, Chrome…)</td><td align="center">✅<br>look only</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">—</td><td>Not touched: it would bypass the allow list and carries your logins; web pages go through the background browser</td></tr>
<tr><td align="center">Emulators, custom-drawn apps</td><td align="center">✅<br>text recognition (needs Tesseract)</td><td align="center">⚡<br>borrows the real mouse</td><td align="center">⚡<br>borrows the keyboard</td><td align="center">⚡<br>borrows the mouse</td><td align="center">❌<br>window must be visible</td><td>Screenshot and remote-control permissions</td></tr>
<tr><td align="center">Long-press, dragging (not in browsers)</td><td align="center">—</td><td align="center">⚡<br>borrows the real mouse</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td>Remote-control permission</td></tr>
</table>

More things on Linux: only GNOME 45 or later is supported (Wayland recommended), and after SeeU's GNOME extension is installed or updated you need to log out and back in once; nothing happens while the screen is locked, and SeeU won't borrow your mouse or keyboard while a system dialog (password, authorization) is open; when clicking by screen position, it won't click if that point is covered by another window.

## ③ Swimlane diagrams

Each diagram has one column per module, with time running top to bottom. `alt` = a choice between branches, `opt` = only happens when the condition holds, `loop` = repeats (always with a limit).
The "Desktop feedback" column is what you see on screen; the glow depends on the floating window's "Light" setting: off / takeover (orange only while borrowing the mouse, default) / controlled (purple whenever it's operating).
The badge just says "SeeU", or "I See" while I See is on (a breathing dot = working); borrowing the mouse and getting stuck aren't shown by color: the floating window expands and says so.

### 3.1 One-step setup (give the link to your AI)

> You say just one line, "Install SeeU for me: https://github.com/Mr-Bingoo/seeu-computeruse", and the AI does the rest by following the instructions SeeU gives it. The only things you do yourself are turning on permissions (Mac), installing system packages with sudo and logging out and back in (Linux). On Windows there's nothing extra: just follow the AI's prompts.
> Installing the plugin (Claude Code / Codex) or with uvx skips the "download, connect" steps below; the permission part is the same.

```mermaid
sequenceDiagram
  autonumber
  participant U as You
  participant AI as AI client
  participant I as SeeU installer
  participant C as Client settings
  participant M as System Settings (Mac)
  U->>AI: Install SeeU for me + the link
  AI->>AI: Download SeeU, install the Python libraries
  opt Linux is missing system packages / the GNOME extension
    AI-->>U: Gives you the sudo commands to run yourself
    U->>U: Run them, then log out and back in once
  end
  AI->>I: install auto
  I->>I: Recognize which AI is running this command
  alt Claude, Codex (they have their own command)
    I->>C: Back up the settings, then add seeu with the client's own command
  else Cursor, Trae, VS Code, Kilo, Antigravity (settings file)
    I->>C: Back up, then add only the seeu entry to mcp.json, nothing else touched
  else Other clients
    AI->>C: Adds SeeU to its own MCP settings
  end
  I->>I: Install SeeU's usage notes (Skill) if not there yet
  I->>I: Connect once as a test, count the tools
  I-->>AI: Connected / can't connect (with how to see the error)
  AI-->>U: Start a new conversation (some clients need a restart)
  U->>AI: Use SeeU to look at Finder<br/>(File Explorer on Windows)
  AI->>AI: Calls the SeeU check
  alt Windows
    AI-->>U: No system permissions needed, just follow the AI's prompts
  else Mac permissions missing
    AI->>M: Opens the right page (Accessibility / Screen Recording)
    AI-->>U: Passes on the exact message: which app to allow, then restart it
    U->>M: Turn the switch on yourself
    Note over U,M: The permission belongs to "the app that starts SeeU":<br/>claude in the Claude Code tab, the SeeU helper in the chat tab,<br/>Cursor inside Cursor… the SeeU check says which
  end
  AI-->>U: Ready to use
```

To remove it: `python3 -m seeu uninstall <client>`; where there's a backup, the settings are restored as they were.

### 3.2 Click a button (native app)

In two diagrams: the first covers what happens before the click (queueing, checks, finding the right target), the second the click itself and what follows (three routes, verifying, borrowing the real mouse); the step numbers continue. Web pages in browsers are covered in 3.12.

**Diagram 1: before the click — queueing, checks, finding the target**

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant Q as Queue
  participant S as Safety
  participant F as Desktop feedback
  AI->>E: Click a button (number / name / position on the screenshot)
  E->>F: Badge "SeeU" breathes,<br/>card says "Clicking 'OK'"<br/>(with only coordinates, it reads the text at the click point:<br/>on the text it says so,<br/>next to it, "Clicking near 'OK'")
  opt The AI gave a reason
    E->>F: Reason in grey under "Now…",<br/>at the bottom of the picture in live view,<br/>fades after 3 s
  end
  E->>Q: Queue
  Note over Q: iPhone Mirroring / an emulator (MuMu, BlueStacks) in use by another automation program of yours → refused (device_busy)<br/>One task at a time per app, waits up to 30 s, then → busy<br/>Click by position that queued for over 3 s: the window moved or the picture at that point changed → stale (look again first)
  E->>S: Safety rules check
  alt Blocked (Terminal, password apps, system prompts,<br/>the AI client running SeeU…)
    S-->>AI: refused "please do this step yourself"
    AI-->>U: Passes it on
  end
  E->>E: Find the target
  alt By number
    E->>E: Ask whether this control is still there, and where<br/>(gone, or a different window was looked at → stale, the AI looks again first)
  else By name
    E->>E: Look the control up by name
  else By position on the screenshot
    alt A Chrome / Electron window that is fully covered, on another desktop<br/>or hidden, or the Mac is locked or its display asleep (the screenshot can't be trusted)
      E-->>AI: No click (failed), use a number, a menu or a shortcut,<br/>or ask the user to uncover the window
    else That point is on a button that can be pressed
      E->>E: Press that button directly instead (as accurate as using its number)
    end
  end
  E->>S: Check what is about to be clicked
  Note over S: Buttons and menus called "Empty Trash", "Delete Permanently", "Log Out", "Shut Down",<br/>"Restart", "Switch User", "Erase" and the like → refused<br/>"Paste" (or a menu item with ⌘V / ⌘X / ⌘Z) while the cursor is in a password<br/>or verification-code field → refused<br/>Run and Debug buttons and menus in an editor → refused (run_in_editor)
  E->>E: Line up the routes: Accessibility, by control → background click → real mouse
  Note over E: A background click crashes the interface of Antigravity, Gemini, Kimi and ZCode,<br/>so that route is skipped for them
```

**Diagram 2: the click and after — three routes, verifying, borrowing the real mouse**

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant S as Safety · step aside
  participant R as Route
  participant A as Target app
  participant F as Desktop feedback
  E->>R: Route 1: Accessibility, by control
  R->>A: Press (no front-window change, mouse untouched)
  opt Light = controlled
    F-->>U: Purple glow around the screen
  end
  F-->>U: Purple agent cursor "SeeU" moves onto the button
  E->>E: Verify: compare screenshots before and after (one every 0.4 s, up to 2.5 s),<br/>and the text in the window<br/>Checkboxes and switches: did their own value change within 0.6 s
  alt Took effect
    E-->>AI: delivered<br/>(names the control it hit, with its number if a number was used,<br/>e.g. Button "Delete" (#14))
  else An ordinary button was pressed, but the screen barely changed
    E-->>AI: unverified<br/>(the button's response counts, no other route is tried,<br/>so nothing is pressed twice, the AI looks first)
    Note over E: If the AI clicks the same button again within 20 s:<br/>route 1 is skipped, background click first, then the real mouse
  else Most of the picture moves by itself (video, carousel)
    E-->>AI: unverified (screenshots can't tell, not done again)
  else No effect / can't be pressed
    E->>R: Route 2: background click<br/>(focus only, not brought to front, then compare screenshots again,<br/>no change = next route)
    E->>E: Two checks before borrowing the mouse:<br/>a text field with the cursor already in it → delivered<br/>a button or checkbox that can't be "pressed": read its state, the focus<br/>and the area around the click, still no change → unverified, the AI looks first<br/>(only if the AI clicks it again within 60 s is the mouse borrowed)
    alt Borrow mouse = off
      E-->>AI: ineffective "the mouse wasn't borrowed, per your settings,<br/>check whether it already worked"
    else Borrow mouse = ask
      F-->>U: Toast at the top right for 12 s:<br/>just this once / automatic for this round / decline
      E-->>AI: ask_user (once you choose, the AI comes back with your choice)
    else Borrow mouse = on (default)
      E->>R: Route 3: borrow the real mouse
      R->>S: May I borrow it?
      alt The window is on another desktop
        S-->>AI: refused (other_desktop)<br/>"please switch over, or move the window here"
      else You used the mouse/keyboard in the last second
        S->>S: Wait for you to stop (up to 6 s)
        S-->>AI: Still in use → refused (user_busy)<br/>"you're using the computer, not borrowing it"<br/>the window or the target spot changed meanwhile → failed (stale), the AI looks first<br/>you stopped and nothing changed → go on and borrow
      else The target app shows a dialog
        S-->>AI: No click<br/>(exception: the target is in the dialog the AI last looked at)
      end
      S->>S: Mouse queue<br/>(one task at a time on the whole computer, waits up to 15 s,<br/>then → busy, in use by another project of yours → refused)
      F-->>U: Floating window expands:<br/>"Borrowing your mouse<br/>(on 'OK') / please don't move it,<br/>back in a few seconds"<br/>(top of the island when multitasking)
      F-->>U: Bright orange agent cursor,<br/>name tag shows the name you set
      opt Light = takeover or controlled
        F-->>U: Orange glow around the screen
      end
      F->>F: The badge gets out of the way<br/>(ignores the mouse for these seconds)
      S->>S: Refuse if SeeU's own badge is still on top
      Note over S,F: So the AI can't click SeeU's own buttons and turn on I See for itself
      S->>A: Bring to front, click with the real mouse
      Note over U,S: If you touch the mouse/keyboard while it's borrowed, the step stops, hands back to you<br/>and switches back to the app you were in (so what you're typing doesn't land in the one SeeU brought forward).<br/>Called from a program / scheduled task it uses another level: pauses only after about 1.5 s of continuous use,<br/>resumes about 3 s after you stop
      S->>A: Restore the previous front app and mouse position
      F-->>U: 2.5 s after borrowing,<br/>the expanded window collapses itself
      E->>E: Verify (screenshots again, the cursor landing in the clicked text field also counts)
      alt Success
        E-->>AI: delivered
      else Still no luck
        E-->>AI: Failed (where · why · what to do)<br/>(a native app that can't be clicked doesn't<br/>open the "Stuck" window, the AI tells you)
      end
    end
  end
```

Whoever opens it closes it: a window that opened itself to say the mouse is being borrowed collapses by itself 2.5 s afterwards; a window you opened stays open until you collapse it, and while the mouse is borrowed it only shows the notice and then switches back. Getting stuck also opens the window by itself; it waits for you to collapse it, or goes back to normal when the AI carries on.
Fallback: after 60 s idle it shrinks to the badge, then fades after another 60 s; on Windows and Linux it simply disappears after 120 s idle. Stuck is the exception: the window stays open for up to 1 hour, and only then goes away like this.

**Several tasks at once** (drawn as a diagram in 3.13)

- What SeeU does:
  - Only one task acts on the same app at a time (on Windows and Linux, the same window); after a step it keeps the app for a few seconds for its next step. The others queue for up to 30 seconds; if their turn doesn't come, the AI is told "busy, try again shortly" — nobody barges in. Several conversations in one AI client and different clients such as Claude and Codex all queue the same way.
  - Slow work such as typing a long passage keeps reporting "still working", so nobody cuts in; a step that was stopped because another task had just touched the app, so nothing was done, gives the app up right away.
  - If a click by position had to queue for more than 3 seconds and meanwhile the window moved or the picture near the click point changed, SeeU doesn't click and asks the AI to look again; if another task moved the focus in the same app, typing or a key press without a target field is skipped this time and the AI is asked to name the field (tapping the field and typing then happen in one go, with nobody in between).
  - Only one task borrows the real mouse at a time; the others queue. If a borrow had to wait, SeeU takes a fresh "before" picture after the wait, so a screen that changed by itself while waiting isn't mistaken for a successful click.
  - If a task exits unexpectedly without letting go, its claim expires after a while instead of blocking forever.
  - Each task has its own cursor, labeled with its conversation name (Claude, Claude2…) in its own color; a queued one dozes off (Zz) and fades. The island splits into two parts, with queued tasks below.
- Suggestions:
  - Stagger scheduled tasks, especially ones that borrow the mouse (dragging, clicks that don't land in the background);
  - Run mouse-heavy tasks when you're not using the computer;
  - Give SeeU a desktop of its own and work on another one, so you don't get in each other's way;
  - Use background routes wherever possible (ADB first for emulators, SeeU's own copy for Electron apps); the fewer mouse borrows the better.

Example: running several automation projects at once (a phone app, an Android emulator, web form filling) needs a set of cross-project rules: who's using the mouse, who should give way, how scheduled tasks are staggered, how a crashed program's claim is taken over. The queue above is the smallest piece taken from those rules.

### 3.3 Typing

In two parts: Part 1 covers what happens before typing (whether to type, and where), Part 2 what happens after (did it go in, should Return be pressed); the step numbers continue.

**Part 1: before typing — queueing, checks, choosing a route**

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant S as Safety · step aside
  participant R as Route
  participant A as Target app
  participant F as Desktop feedback
  AI->>E: Type some text into a field<br/>(optionally naming the field, optionally with Return)
  opt Another task is using this app too
    E->>E: Wait in the queue, up to 30 seconds
    alt The wait runs out
      E-->>AI: busy "try again shortly"
    else Another task moved the focus,<br/>and no field was named this time
      E-->>AI: Not typed (focus_moved):<br/>"type again, naming the field"
    end
  end
  E->>S: Six checks before typing
  Note over E,S: ① The Mac is locked, or a system password is being entered<br/>② The text contains a dangerous command<br/>③ The cursor is in a password, verification-code or bank-card field<br/>④ The cursor is in an editor's built-in terminal<br/>⑤ Browser: the current page isn't on the allow list<br/>⑥ Apps whose cursor can't be read: a password field is recognized on screen
  alt Any check hits
    E-->>AI: refused "please do this step yourself"
    AI-->>U: Pass it on
  else All clear
    opt A field was named
      E->>R: Click that field in the background first<br/>(clicking and typing are done in one go,<br/>no other task can cut in between,<br/>if the click doesn't land nothing is typed)
    end
    E->>F: Card says "Typing into 'Search'"<br/>(the AI's reason in grey below if given)
    alt SeeU's own instance (debugging port)
      R->>A: Hand the text straight to the page (works while hidden),<br/>then press Return if asked
      E-->>AI: unverified<br/>(this route can't read back, the AI should take a look)
    else Everything else
      E->>S: Take this app's typing lock<br/>(wait if another task is typing into it, up to 10 seconds)
      opt It really waited (queue, or for you to stop)
        S->>S: Redo checks ③④⑥,<br/>re-read the field as the "before typing" text
      end
      S->>S: Is the cursor still in the window to type into
      alt No
        E-->>AI: Not typed (wrong_window):<br/>"click the field in that window first"
      else Yes
        E->>R: Route 1: background typing
        R->>A: Focus without bringing to front,<br/>send characters straight to the target process<br/>(Chinese and English both work)
        Note over E,A: The text has been sent → continued in Part 2, from step 18
      end
    end
  end
```

**Part 2: after typing — verifying, Return, and what happens if it didn't go in**

```mermaid
sequenceDiagram
  autonumber 18
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant S as Safety · step aside
  participant R as Route
  participant A as Target app
  participant F as Desktop feedback
  Note over E,A: Continued from Part 1, step 17: the text has been sent to the target app
  E->>E: Verify: read the field,<br/>or, if it can't be read (web-built fields, mirrored screens),<br/>recognize text in a screenshot and look for the last few characters
  alt The new text is all there, in the right order
    Note over E: Spelling auto-corrected by the app<br/>still counts as typed,<br/>the result says which word changed
    opt Return needed
      E->>S: Check again before Return:<br/>the cursor hasn't moved elsewhere ·<br/>the default button isn't a dangerous one
      alt Passed
        E->>R: Press Return once, separately<br/>(posted to the target process, no retry)
      else Not passed
        E->>E: Return isn't pressed, the result says why
      end
    end
    E-->>AI: delivered
  else All there, but the order doesn't match
    E-->>AI: unverified, Return not pressed:<br/>"take a look, if it's wrong delete that part and retype"
  else The last few characters weren't found,<br/>or fewer characters went in than were typed
    E-->>AI: partial (only part went in,<br/>or some were dropped in the middle):<br/>no Return, and no retyping (retyping would double the text)
  else It didn't go in (the screen didn't change)
    alt Browsers · web-shell apps whose text can't be read
      E-->>AI: unverified, no retyping with your keyboard:<br/>"look at the field first, if the text is there don't retype"
    else Emulators
      E-->>AI: ineffective<br/>(no foreground typing, see the example below)
    else Borrow-mouse is set to "off" or "ask"
      E-->>AI: off: ineffective + explanation<br/>ask: the AI should ask you
    else Everything else
      E->>R: Route 2: foreground typing
      R->>S: Step-aside check + mouse queue
      F-->>U: Floating window expands:<br/>"Borrowing your keyboard<br/>/ please don't touch it,<br/>back in a few seconds"
      S->>A: Bring to front and type
      S->>A: Restore the front app
      E->>E: Back to step 18 and verify again<br/>(order, ending and the check before Return are the same)
      E-->>AI: delivered / unverified /<br/>partial / ineffective
    end
  end
```

**How typing differs in the Windows preview** (the same skeleton: checks first, type in the background, then verify; Linux works quite differently, see the second diagram in 3.9)

<table>
<tr><th align="center" width="17%">Stage</th><th align="center" width="83%">What Windows does</th></tr>
<tr><td align="center">Before typing</td><td>Doesn't type when the screen is locked, the window runs as administrator or its program can't be identified; when the named field is a password, verification-code or bank-card field, or has a dangerous name; when the field was given by screenshot position and the screenshot can't be trusted (no click either); when a dialog blocks the window (failed). In File Explorer's address bar it only types paths of existing folders</td></tr>
<tr><td align="center">Your own browser</td><td>Only types into a field SeeU has just clicked into</td></tr>
<tr><td align="center">How it types</td><td>Clicks the field in the background first, then sends the characters one by one in the background; the foreground isn't borrowed</td></tr>
<tr><td align="center">Verifying</td><td>First checks whether the picture, the text read back, the window title or the controls changed; if so, reads back and looks for the last 3 characters (waits up to 1.2 s more when reading back is slow). There's no step that looks for the ending by text recognition in a screenshot</td></tr>
<tr><td align="center">Scrambled order, dropped characters</td><td>Not judged under 4 characters, nor in your own browser ("the last few characters are missing" is still judged)</td></tr>
<tr><td align="center">Only part went in (partial)</td><td>Four cases: a line break didn't go through partway in background typing; you switched windows partway while the keyboard was borrowed; the last few characters weren't found when reading back; fewer characters read back than were typed (read once more 0.4 s later and still fewer)</td></tr>
<tr><td align="center">Windows only</td><td>The field's content was read before typing and reads back exactly the same afterwards → unverified, Return isn't pressed</td></tr>
<tr><td align="center">It didn't go in</td><td>Only when the field can be read back and clearly nothing went in does it borrow the keyboard and retype, following the borrow-mouse setting (with the same conditions first: not on another virtual desktop, allowed by the settings, its turn in the queue); if it can't be read back nothing is borrowed, so the text isn't typed twice. After typing with the borrowed keyboard it only checks for a change, not the order or the ending</td></tr>
<tr><td align="center">Return</td><td>Typed in the background: only checks that File Explorer's address bar holds an existing folder, otherwise Return isn't pressed. Typed with the borrowed keyboard: Return is pressed with it too, after checking again that the cursor isn't in a password-type field and the target window is still in front</td></tr>
<tr><td align="center">Spelling auto-correction</td><td>Not handled (Mac only)</td></tr>
</table>

Example: when the author tested in BlueStacks (an Android emulator), text that wouldn't go in was caused by Android's input connection breaking, so even a real keyboard couldn't type; and with the window on another desktop, switching to the front just grabbed the front window for nothing. So emulators skip foreground typing and report no effect straight away.

### 3.4 iPhone Mirroring: background clicks and scrolling (private interface)

> **Highlight**: clicks and scrolling in Mirroring use macOS's unpublished SkyLight interface (`SLEventPostToPid`) to post events straight to the mirroring window: **your mouse doesn't move and the front window doesn't change**. This is what lets SeeU work truly in the background in iPhone Mirroring and emulators.
> **⚠️ Good to know up front**: ① a system update may change it → SeeU checks every time whether the interface is still there and goes straight to the real mouse if not; ② posted events come with no receipt, so there's no telling whether a click landed → it verifies by comparing screenshots, and if nothing changed it falls back to the real mouse;
> ③ buttons are found by recognizing text in screenshots, which doesn't depend on this interface and keeps working if it breaks; ④ the approach was learned from the public code of the open-source project Cua; no closed-source program was reverse-engineered.

```mermaid
sequenceDiagram
  autonumber
  participant AI as AI / project
  participant E as SeeU entry
  participant R as Background click
  participant M as iPhone Mirroring
  participant S as Safety · step aside
  participant F as Desktop feedback
  AI->>E: Click "OK" / scroll down somewhere<br/>(can give a blank spot)
  E->>E: Capture only the mirroring window and recognize text<br/>to find where "OK" is<br/>(public interface, not a phone screenshot)
  E->>R: Is the private interface still there?
  alt No (changed by a system update)
    R-->>E: Unavailable
    E->>S: Click → go straight to the real mouse<br/>(step aside + mouse queue,<br/>see 3.2)<br/>Scroll → report failure right away
  else Yes
    E->>F: Card says "Clicking 'OK'"<br/>("…near" when next to the text)<br/>/ "Scrolling down"
    opt You have Apps<br/>or Spotlight open<br/>(a background click would close them)
      E->>E: Wait up to 15 s for you to finish,<br/>on timeout click anyway and save a screenshot of the panel
    end
    R->>M: First give the mirroring window focus without bringing it to the front:<br/>before a click, a primer click just outside its top-left corner,<br/>before scrolling, "mouse moving in from outside the window"
    R->>M: Post the click / scroll events straight to the mirroring process<br/>(mouse untouched, front window unchanged)
    Note over R,M: No receipt for posted events, only the screen shows whether they arrived
    E->>E: Compare screenshots
    alt Screen changed
      E-->>AI: Success
    else No change · click
      E->>S: Fall back to the real mouse and click again<br/>(step aside + mouse queue)
      E-->>AI: Success / failed (where · why ·<br/>what to do)
    else No change · first scroll right after a click
      R->>M: Add a small drag on a blank spot to unstick it<br/>(won't hit a list row)
      R->>M: Scroll again
      E-->>AI: Scrolled / didn't move<br/>(the caller decides)
    end
  end
```

Dragging: in iPhone Mirroring SeeU drags in the background first (the same private interface — the author's phone-app gesture unlocks and panel flipping rely on it), and borrows the real mouse only if the screen doesn't change or the private interface is gone (see 3.2); in other Mac scenarios there's no background drag, so it borrows the real mouse right away. If it can't tell whether a drag worked, it doesn't drag a second time (gesture unlocks only allow a few wrong tries).

Example: when the author used iPhone Mirroring on mini program pages inside an app (web pages embedded in the app), they found that after one background click, pop-up panels stopped scrolling; the "small drag" above was added for that, landing on blank space in the list so nothing gets clicked by mistake.
When an automation needs the mirroring window fixed at 391×859, it can turn on the "fixed size" switch (`SEEU_BASELINE=1`); SeeU doesn't pin the size by default, and any window size works.

### 3.5 Background browser at work, then called out

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant ST as Background browser
  participant W as Watchdog
  participant B as Browser
  participant F as Desktop feedback
  AI->>ST: Launch Safari / Chrome in stealth and open a page
  alt You already have this browser open
    ST-->>AI: Leave it alone (stealth is for SeeU only)
  else Not open
    ST->>B: Hide it right after launch<br/>(Safari shows no window,<br/>Chrome shows for 0.2–0.4 s)
    ST->>W: Start the watchdog,<br/>checking every 0.3 s whether a window shows
    loop Working
      AI->>B: Read pages / click / fill in<br/>(Safari via the Apple Events switch,<br/>Chrome via the debugging port)
      F-->>U: Badge just says SeeU,<br/>card says "Safari is working hidden in the background,<br/>don't open it", live view greyed out
    end
    opt You click the Dock icon or "live view"
      B-->>W: A window is showing
      W->>W: Noticed within about 0.3 s<br/>(about 1.5 s if the window is on another desktop),<br/>notes "was called out"
      W->>F: Floating window expands "Stuck:<br/>called onto the desktop / what to do:<br/>reopen with one command" + toast
      W->>W: Records evidence once in the background
      AI->>B: Click / type again
      W-->>AI: Always refused (even if hidden again)
      U->>ST: After looking, runs the one-command reopen
      ST->>B: Close → reopen in stealth → tabs restored as they were
      ST->>W: New watchdog
    end
    AI->>ST: Quit when done
  end
```

### 3.6 Electron app through the debugging port (VS Code as the example)

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant C as Debugging port
  participant A as Electron app
  participant F as Desktop feedback
  AI->>E: Change some text in VS Code and save
  alt It's the copy you have open yourself
    E->>A: Can't connect to the debugging port, use the old way<br/>(Accessibility → background typing)
    E->>A: ⌘S and the like press the matching menu item<br/>(File → Save), done in the background
    E-->>AI: Success,<br/>noting which menu item was pressed
  else Left to SeeU on its own
    alt SeeU's own copy is already running
      E->>C: Connect directly
    else Not open yet
      E->>C: Open SeeU's own copy<br/>(separate profile, random port,<br/>local machine only)
      C->>A: Hide it as soon as a window appears,<br/>hand the front back to you (may flash)
    end
    F-->>U: Floating window says "Working in VS Code"
    C->>A: Make the page think it has focus
    alt Focus is in VS Code's built-in terminal / a dangerous command is about to be typed /<br/>a run or debug key (F5 and the like) is about to be pressed
      C-->>E: Refuse (safety rules)
      E-->>AI: refused "please do this step yourself"
    else Normal
      C->>A: Read the whole file / type / send ⌘S to save
      C-->>E: Sent (this route can't read the result back)
      E-->>AI: unverified<br/>(the AI should read the file again to check)
    end
    opt You call it out from the Dock
      F-->>U: Stops within about 0.3 s (about 1.5 s on another desktop),<br/>floating window expands with an explanation + toast
      U->>E: After looking, runs the one-command reopen<br/>(same files)
    end
    E->>C: Close it when done, the port closes with it
  end
```

### 3.7 Windows preview: click a button

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant S as Safety · step aside
  participant R as Routes
  participant A as Target window
  participant F as Desktop feedback
  AI->>E: Click a button<br/>(number / name / screen position)
  E->>F: "SeeU" badge breathes,<br/>card says "Clicking 'OK'"
  E->>S: Safety rules check
  alt Hit (screen locked (including the lock screen's clock page), admin window, can't tell which program it is<br/>or whether it runs as admin, command-line window, password app,<br/>Start menu / Windows Search / Settings,<br/>SeeU's own floating window, the AI client running SeeU…)<br/>Your own browser windows, launchers (PowerToys Run and the like): look only
    S-->>E: Refuse
    E-->>AI: refused "please do this step yourself"
    AI-->>U: Passes it on
  else Passed
    E->>E: Find the target: a number is checked first<br/>(gone = don't click, ask the AI to look again),<br/>a name is looked up in controls, then in OCR results
    Note over E: Several windows of the same program: no click if the topmost one changed,<br/>the AI names one with "#window number".<br/>Buttons with dangerous names such as "Empty Recycle Bin", "Shut down", "Sign out" → no click<br/>Run and Debug buttons and menus in an editor, its built-in terminal → no click
    opt Only a screen position (or an OCR result)
      E->>E: Can the picture be trusted?<br/>(window covered, machine busy, another virtual desktop)
      alt Can't
        E-->>AI: Don't click, use a number or look again
      end
    end
    F-->>U: Purple agent cursor moves to the button
    E->>R: Step 1: background click
    R->>A: Mouse messages to the child window under that point<br/>(no front switch, mouse untouched)
    E->>E: Verify (picture, window title,<br/>control contents, text read back,<br/>any change counts)
    alt Took effect
      E-->>AI: delivered<br/>(the result names the control it hit)
    else No effect
      E->>S: May it borrow?
      alt Window on another virtual desktop
        S-->>E: No borrowing, no switching you over
        E-->>AI: refused "please switch over, or move the window here"
      else Borrow mouse = off
        E-->>AI: Stops and says where it's stuck
      else Borrow mouse = ask
        F-->>U: Orange toast: needs to borrow
        E-->>AI: ask_user (the AI retries once you agree)
      else Borrow mouse = on (default)
        E->>S: Queue with other SeeU tasks<br/>(one at a time, waits up to 15 s)
        Note over E,S: No turn → busy.<br/>If the background click has already been sent, it's ineffective (busy_after_try) instead,<br/>the AI looks first and then decides
        opt The control can be "pressed" (buttons, checkboxes,<br/>drop-downs, options and other directly triggerable controls)
          loop You're moving the mouse or typing (waits about 3 s at most)
            S->>S: Wait until you stop
          end
          alt Same button pressed this way within 20 s and the screen didn't change
            E->>E: Skip borrowing the foreground this time, go straight on to the real mouse
          else Still in use after 3 s
            E-->>AI: refused (user_busy)<br/>"You're using the computer, not borrowing the foreground"
          else You stopped
            F-->>U: Cursor keeps its color, " · borrowing focus" added to its name
            E->>R: Step 2: borrow the foreground and press
            R->>A: Front for about 0.03–0.2 s,<br/>then handed straight back
            alt It worked
              E-->>AI: delivered
            else A button, pressed, but the screen didn't change
              E-->>AI: unverified<br/>(the button's response counts, no going on to the real mouse)
            else Another control, no change
              E->>E: Go on to borrow the real mouse
            end
          end
        end
        E->>R: Step 3: borrow the real mouse<br/>(when it's not a button,<br/>or the press didn't work)
        R->>S: Are you using the computer?
        loop Mouse or keyboard used in the last second (waits up to 6 s)
          S->>S: Wait until you stop
        end
        alt Still in use
          E-->>AI: refused "you're using the computer, not borrowing now"
        else You stopped
          F-->>U: Bright orange agent cursor,<br/>the floating window turns orange: "Borrowing your mouse"<br/>(lets the mouse through for these seconds, back to normal 2.5 s afterwards)
          opt Light = takeover (default) or controlled
            F-->>U: Orange glow around the screen
          end
          R->>A: Bring to front, check nothing covers the point,<br/>real mouse click (about 0.2 s)
          R->>A: Mouse back where it was, front back to the previous app
          E->>E: Verify
          E-->>AI: delivered, or failed (where · why · what to do)
        end
      end
    end
  end
```

Main differences from the Mac (3.2): Windows has no private-interface step, background clicks are window messages; there's an extra "borrow the foreground and press" step, faster than the real mouse and without moving it; no system permissions to grant.

### 3.8 Windows preview: web pages through the background browser

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant N as Allow list
  participant B as Background browser
  participant F as Desktop feedback
  AI->>E: Open a page
  opt Screen is locked
    E-->>AI: refused (web tools stop while locked too)
  end
  E->>N: Is this site on the list?<br/>(no limit while I See is on)
  alt Not on it
    E-->>AI: refused "not on the allow list"
    AI-->>U: Asks whether to add it
    opt You agree
      AI->>N: Add it, open again
    end
  else On it
    alt Background browser already running
      E->>B: Attach
    else Not started
      E->>B: Start SeeU's own Chrome or Edge<br/>(windowless, separate profile, random port,<br/>local only, your own browser untouched)
    end
    loop Work
      AI->>E: Read the page / click by number / fill in
      E->>B: Through the debugging port
      alt Cursor in a password, verification-code or bank-card field
        B-->>E: No typing, no keys that change the contents
        E-->>AI: refused "please do this step yourself"
      else Normal
        B-->>E: Verify (click: compare page text and address,<br/>typing: read back)
        alt It matches
          E-->>AI: delivered
        else Clicked, but the page shows no change
          E-->>AI: unverified
        else Typed text not seen when read back
          E-->>AI: ineffective (no Return pressed)
        end
        Note over E,B: Key presses on this route can't be read back, always unverified
      end
      F-->>U: Floating window says it's working on a page,<br/>live view greyed out (no window to show)
    end
    opt The site needs a login
      AI-->>U: Please sign in yourself
      U->>E: Agree to show it
      E->>B: Ask each tab first: any unsaved content?
      opt Unsaved content, or a page doesn't answer
        E-->>AI: refused (unsaved), nothing is closed
        AI-->>U: Asks whether you still need it,<br/>reopens only after you say no
      end
      E->>B: Close, reopen as a normal window
      U->>B: Sign in yourself
      E->>B: Close the window, reopen windowless<br/>(the login stays in this profile,<br/>asks about unsaved content first here too)
    end
  end
```

No long-press or dragging in browsers (both act by screen position and would bypass the allow list); things on a page are clicked by number only.

### 3.9 Linux preview: click a button, type into a field

In two diagrams: the first clicks a button, the second types into a field.

**Diagram 1: click a button**

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant S as Safety · step aside
  participant R as Routes
  participant A as Target window
  participant F as Desktop feedback
  AI->>E: Click a button<br/>(number / name / screen position)
  E->>F: "SeeU" badge breathes,<br/>card says "Clicking 'OK'"
  E->>S: Safety rules check
  alt Hit (terminal, password field, screen locked, Settings,<br/>the AI client running SeeU…)<br/>Your own browser windows and launchers: look only<br/>Buttons / menus called "Empty Trash", "Power Off", "Log Out", "Run" and the like: no click
    S-->>E: Refuse
    E-->>AI: refused "please do this step yourself"
    AI-->>U: Passes it on
  else Passed
    E->>E: Queue: one task at a time per window, waits up to 30 s
    Note over E: Click by position that queued for over 3 s:<br/>no click if the window moved or was resized (stale)<br/>(Linux can't capture the window, so the picture at the click point isn't compared)
    E->>E: Find the target: back to the window it last looked at<br/>(several same-named windows don't get mixed up),<br/>a number is checked first
    alt By number / name, and the control can act
      F-->>U: Purple agent cursor glides to the target
      E->>R: Step 1: act on the control
      R->>A: The control's own action<br/>(mouse and keyboard untouched, no front switch, works when covered)
      E->>E: Verify (control or window title changed,<br/>or the text read back matches)
      alt Changed
        E-->>AI: delivered
      else The control is greyed out
        E-->>AI: ineffective
      else No visible change
        E-->>AI: unverified (no borrowing the real mouse, the AI should take a look)
      end
    else Only a screen position, or the background can't do it<br/>(VS Code input fields, emulators)
      opt Only a screen position
        E->>E: Is that point covered by another window?
        alt Covered
          E-->>AI: Don't click, use a number or look again
        end
      end
      E->>S: May it borrow?
      alt Screen locked, a system dialog open, the Activities overview showing,<br/>can't tell whether you're using the computer (taken as yes),<br/>window minimized or on another workspace
        S-->>E: No borrowing
        E-->>AI: refused (with the reason)
      else Borrow mouse = off
        E-->>AI: Stops and says where it's stuck
      else Borrow mouse = ask
        F-->>U: Orange toast: needs to borrow
        E-->>AI: ask_user (the AI retries once you agree)
      else Borrow mouse = on (default)
        E->>S: Queue with other SeeU tasks, one at a time
        R->>S: System remote-control permission
        alt Never allowed
          S-->>AI: refused (need_grant)<br/>"run python3 -m seeu check --fix once<br/>and click Allow in the dialog"
        else Allowed before, but the grant has expired
          S-->>U: The system may ask again, waits 20 s for you
          Note over S: Not allowed → refused (need_grant), old grant discarded
        end
        loop Mouse or keyboard used in the last second (waits up to 6 s)
          S->>S: Wait until you stop
        end
        alt Still in use
          E-->>AI: refused "you're using the computer, not borrowing now"
        else You stopped
          F-->>U: Orange named cursor + orange glow around the screen,<br/>the window opens by itself: "Borrowing your mouse",<br/>collapses 2.5 s afterwards
          R->>A: Bring to front, move the pointer, click
          R->>A: Pointer back where it was, front back to the previous app<br/>(not if you've already switched to another program yourself)
          E->>E: Verify
          E-->>AI: delivered, or failed (where · why · what to do)
        end
      end
    end
  end
```

**Diagram 2: type into a field**

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant S as Safety · step aside
  participant R as Routes
  participant A as Target window
  participant F as Desktop feedback
  AI->>E: Type some text into a field (optionally with Return)
  E->>S: Safety rules check
  Note over S: Dangerous commands aren't typed · nothing while locked · nothing in your own browser windows<br/>Password-type fields, built-in terminals, anything that isn't a text field → not typed<br/>In fields that can run commands, sudo and the like are stopped as well
  E->>E: Find the field: the named one if given (not by screen position)<br/>otherwise the field typed into last time, the focused field,<br/>the only text field in the window, in that order, and if none, the AI must name one
  E->>E: Remember the text already in the field
  alt The field accepts direct edits
    F-->>U: Purple agent cursor glides to the field
    E->>R: Step 1: insert the text at the cursor through the control interface<br/>(no front switch, keyboard untouched)
  else It doesn't (Chrome, Electron and the like), or the insert failed
    E->>S: May it borrow the keyboard? (same as "May it borrow?" in Diagram 1)
    alt Borrow mouse = off / ask
      E-->>AI: refused / ask_user
    else On (default)
      S->>S: Queue → wait until you stop
      R->>A: Click into the field → check the focus is still in this field,<br/>not in a password field or terminal → confirm it's in front
      loop Key by key
        R->>A: Every 20 characters, and before each line break, check<br/>the target window is still in front, stop if it isn't
      end
      Note over R,A: Over 200 characters, or text the keys can't produce (such as Chinese):<br/>pasted in one go via the clipboard, then your clipboard text is put back<br/>(if the clipboard holds an image or files nothing is pasted, and SeeU says it can't do it)
      Note over E: Results of borrowing: no turn in the queue → busy, you're using the computer → user_busy,<br/>no permission → need_grant, you switched away partway / the front window can't be read → partial
    end
  end
  E->>E: Verify: does the text show up when reading back within 1.2 s?
  alt It's there
    E-->>AI: delivered (remembers this field, next time it's used when none is named)
  else It doesn't match / the order is scrambled
    E-->>AI: unverified (Return isn't pressed)
  end
  opt Return was asked for, and the result is delivered
    alt Multi-line field
      R->>A: Insert a line break directly
    else Single-line field
      R->>A: Use the field's own "activate" action
    else Neither works, and the settings allow borrowing
      R->>A: Press Return with the borrowed keyboard (a single-line field is clicked first, and the focus checked again before pressing)
    else Borrowing isn't allowed
      E-->>AI: Not pressed, and it says so
    end
  end
```

Main differences from Windows (3.7): on Linux the background has only one step, "act on the control" (no mouse messages to windows), so when that can't do it SeeU borrows the real mouse and keyboard; borrowing needs the system's remote-control permission (run "check --fix" once first and click Allow); nothing is borrowed while the screen is locked or a system dialog is open.

### 3.10 Linux preview: web pages through the background browser

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant AI as AI / project
  participant E as SeeU entry
  participant N as Allow list
  participant B as Background browser
  participant F as Desktop feedback
  AI->>E: Open a page
  opt Screen is locked
    E-->>AI: refused (web tools stop while locked too)
  end
  E->>N: Is this site on the list?<br/>(no limit while I See is on)
  alt Not on it
    E-->>AI: refused "not on the allow list"
    AI-->>U: Asks whether to add it
    opt You agree
      AI->>N: Add it, open again
    end
  else On it
    alt Background browser already running
      E->>B: Attach
    else Not started
      E->>B: Start SeeU's own Chromium or Chrome<br/>(windowless, separate profile, random port,<br/>local only, your own browser untouched)
    end
    loop Work
      AI->>E: Read the page / click by number / fill in
      E->>B: Through the debugging port
      alt Cursor in a password, verification-code or bank-card field
        B-->>E: No typing, no keys that change the contents
        E-->>AI: refused "please do this step yourself"
      else Normal
        B-->>E: Verify (click: compare page text and address,<br/>typing: read back)
        alt It matches
          E-->>AI: delivered
        else Clicked, but the page shows no change
          E-->>AI: unverified
        else Typed text not seen when read back
          E-->>AI: ineffective (no Return pressed)
        end
        Note over E,B: Key presses on this route can't be read back, always unverified
      end
      F-->>U: Floating window says it's working on a page,<br/>live view greyed out (no window to show)
    end
    opt The site needs a login
      AI-->>U: Please sign in yourself
      U->>E: Agree to show it
      E->>B: Ask each tab first: any unsaved content?
      opt Unsaved content, or a page doesn't answer
        E-->>AI: refused (unsaved), nothing is closed
        AI-->>U: Asks whether you still need it,<br/>reopens only after you say no
      end
      E->>B: Close, reopen as a normal window
      U->>B: Sign in yourself
      E->>B: Close the window, reopen windowless<br/>(the login stays in this profile,<br/>asks about unsaved content first here too)
    end
  end
```

Same as Windows (3.8); only the browser differs: Linux uses Chromium or Chrome (the snap Chromium on Ubuntu works too). Your own browser is look-only for SeeU (tapping, typing, pressing keys and scrolling are refused), so web pages always go to this background browser.

### 3.11 Press a keyboard key / shortcut (native app)

> Key presses have **no fallback to borrowing the real keyboard**: if the background press doesn't go in, SeeU says so, and doesn't borrow your keyboard to press again (Return or ⌘V twice would be bad).

```mermaid
sequenceDiagram
  autonumber
  participant AI as AI / project
  participant E as SeeU entry
  participant S as Safety
  participant R as Route
  participant A as Target app
  participant F as Desktop feedback
  AI->>E: Press Return / ⌘S / Tab …
  E->>F: Card says "Pressing ⌘S" (with the reason in grey, if given)
  E->>E: Queue (one task per app at a time, waits 30 s at most)
  Note over E: Can't get a turn → busy, device held by another project → refused<br/>another task just moved this app's focus → failed (focus_moved),<br/>the AI should click the spot first, then press
  E->>S: A dangerous shortcut?<br/>(empty Trash, lock screen, log out, force quit)
  opt Yes
    S-->>AI: refused
  end
  E->>S: A run / debug key in an editor?<br/>(F5, ⌘R and the like)
  opt Yes
    S-->>AI: refused (run_in_editor)<br/>"please press this one yourself"
  end
  alt SeeU's own copy (VS Code, Chrome…) is running
    E->>R: Find the page by window title<br/>(not found → wrong_window)
    alt Focus in the built-in terminal / a password field, or the site isn't on the allow list
      R-->>AI: refused
    else Normal
      R->>A: Send the key through the debugging port
      R-->>AI: unverified (this route can't read the result back)
    end
  else Everything else (native apps, your own browser)
    E->>S: Checks before pressing
    Note over S: Keys that put text in a field or submit:<br/>cursor in a password, verification-code or bank-card field → refused<br/>browser: current page not on the allow list → refused<br/>Return / Space: focused button has a dangerous name such as "Delete",<br/>or focus is on the browser's own buttons or an extension page → refused<br/>focus in an editor's built-in terminal → refused<br/>a window was named and the app doesn't answer → failed (no_reply)
    alt A single-character ⌘ key with a matching menu item (not browsers)
      R->>A: Choose that menu item (e.g. File → Save)
      alt Screen changed
        R-->>AI: delivered (says which menu item)
      else No change / the app doesn't answer in time
        R-->>AI: unverified (no key sent as well, so it isn't done twice)
      end
    else ⌘A while Select All in the menu is greyed out (common when the app is hidden)
      R->>A: Find the focused field, set its selection to all the text, read back to check
      R-->>AI: delivered
    else Everything else
      R->>A: Focus without bringing to the front,<br/>if a window was named, check focus is in it (if not → wrong_window)
      R->>S: Check password fields, terminal and window once more before sending
      R->>A: Post the key straight to the target process (background, your keyboard untouched)
      E->>E: Verify: compare screenshots first, then text, cursor and focus
      alt Changed
        E-->>AI: delivered
      else One character into a field, text and cursor readable but neither moved
        E-->>AI: ineffective (it really didn't go in)
      else Can't tell
        E-->>AI: unverified "take a look first, don't just press again"
      end
    end
  end
```

### 3.12 Reading, clicking and filling in your own Safari / Chrome

> This is the browser you use every day (not the background browser of 3.5). SeeU only touches **sites on the allow list**, and only you can add to it: if the AI wants to add one, it must ask you first and pass on your exact words.
> Three routes, tried in order: ① the browser extension ② the browser's own "Allow JavaScript from Apple Events" switch ③ Accessibility (always there, but it can only read the tab currently showing). Firefox and the like only have route ③.

```mermaid
sequenceDiagram
  autonumber
  participant U as You
  participant AI as AI / project
  participant W as SeeU web layer
  participant P as Three routes<br/>(extension / switch / Accessibility)
  participant B as Your browser
  participant F as Desktop feedback
  AI->>W: Look at this page
  opt SeeU's own copy (debugging port) is running
    W->>B: Use it, pages not on the list aren't read
  end
  W->>P: ① Extension installed and connected?
  alt Site already allowed
    P->>B: Read the page (numbered list + text)
  else The extension hasn't been allowed on this site
    P-->>W: "Click the SeeU icon on the page to allow it"<br/>(with I See on, move to the next route)
  else A page the browser keeps extensions off (web store etc.)
    P-->>W: Move to the next route and say why
  end
  W->>P: ② Switch on, and the site on the allow list?
  alt Yes
    P->>B: Read the page
  else Not on the list
    P-->>W: No tab named → fall back to ③,<br/>tab named → not_allowed_ae
  end
  W->>P: ③ Accessibility (only the tab currently showing)
  W-->>AI: The list + which route was used
  AI->>W: Click 12 / type into field 5
  W->>W: Only the last list seen counts<br/>(not seen yet, or tab changed → stale, look again first)
  W->>W: Before typing: dangerous commands,<br/>password / verification-code / bank-card fields → refused<br/>(typing on a web page always needs the field's number)
  W->>B: Check the page's address right now
  alt It has moved to a site not on the list
    W-->>AI: Not done, says why
  else Still on the list
    P->>B: Click / fill in (your mouse and keyboard untouched)
    W->>W: Verify: after a click, compare page text and address<br/>(re-read up to 4 times within about 1.5 s), typing is read back
    alt It worked
      W-->>AI: delivered
    else I See off, can't be done
      F-->>U: Floating window expands "Stuck: why / what to do"
      W-->>AI: Failed (why · what to do)
    else I See on, the page changed
      W->>W: Look again and retry automatically, 3 times at most
    end
  end
  opt The AI wants to open a site that isn't on the list (I See off)
    W-->>AI: Not opened, the AI should ask you first
    AI-->>U: "Allow xxx.com?"
    U-->>AI: Yes
    AI->>W: Add it to the list (with your exact words)
    W->>F: Toast says which site was added and the first 40 characters of your words<br/>(empty words → refused)
    Note over U,F: On the extension route you also click the SeeU icon on the page once yourself
  end
```

Things it doesn't do: no long-press, dragging or clicking by screen position in browsers. Before scrolling it asks the page whether it can scroll.

### 3.13 Several tasks using SeeU at once (queueing and scheduling)

> A "task" = one AI conversation or one automation project. Only one task at a time acts on the same app (on Windows and Linux, the same window). Borrowing the real mouse goes to one task at a time for the whole computer.

```mermaid
sequenceDiagram
  autonumber
  participant T1 as Task 1<br/>(e.g. Claude)
  participant T2 as Task 2<br/>(e.g. Codex)
  participant Q as SeeU queue
  participant A as The same app
  participant F as Desktop feedback
  T1->>Q: Wants to click a button in A
  Q->>A: Nobody holds it → task 1 acts
  F-->>F: Task 1's cursor (name tag "Claude")
  T2->>Q: Also wants to act on A
  Q-->>T2: Waits in the queue (30 s at most)
  F-->>F: Task 2's cursor dozes (Zz) and fades,<br/>the island's lower part says "queued"
  loop Task 1 takes long (e.g. typing a long passage)
    T1->>Q: Reports "still working" every 20 s, nobody can cut in
  end
  A-->>T1: This step is done
  Q->>Q: Keeps A for task 1 for 5 s to do its next step<br/>(not renewed if someone has already waited 10 s or more)
  alt Task 2's turn comes within 30 s
    opt This step clicks by position and waited 3 s or more
      Q->>A: Compare the picture near the click point and the window position
      alt Changed (over 3%) / window moved
        Q-->>T2: Not clicked, stale "look again first"
      end
    end
    opt Task 1 moved A's focus and task 2 types / presses keys without naming a field
      Q-->>T2: failed (focus_moved)<br/>"name the field, clicking it and typing happen in one go"
    end
    Q->>A: Task 2 acts
  else 30 s are up
    Q-->>T2: busy "busy, try again later" (no pushing in)
  end
  opt Any task wants to borrow the real mouse
    Q->>Q: One queue for the whole computer, waits 15 s at most<br/>(no turn → busy)
    Q->>Q: If it waited, takes a fresh "before" picture when its turn comes
  end
  opt A task quits unexpectedly without letting go
    Q->>Q: No report for 2 minutes → treated as stuck, cleared automatically
  end
```

Queueing is **per app** only: task 1 in Notes and task 2 in VS Code each get on with their own work, no waiting. On Mac and Linux, in browsers and in SeeU's own copy, clicks and scrolling go through scripts in the page and don't hold the app, only typing does. On Windows they always hold it.

## ④ State diagrams

### 4.1 Background browser

```mermaid
stateDiagram-v2
  NotOpen: Not open
  Hidden: Working hidden
  Out: Called out
  Stopped: Stopped
  [*] --> NotOpen
  NotOpen --> Hidden: Launch in stealth (left alone if you have it open)
  Hidden --> Hidden: Read / click / type
  Hidden --> Out: You click the Dock icon or live view
  Out --> Stopped: Noticed within about 0.3 s (about 1.5 s on another desktop), window expands + toast + evidence
  Stopped --> Stopped: Any further action refused (even if hidden again)
  Stopped --> Hidden: You run the one-command reopen (tabs as they were)
  Hidden --> NotOpen: Quit when done
```

### 4.2 Badge and floating window

```mermaid
stateDiagram-v2
  None: Not shown
  Badge: Badge
  Win: Floating window
  Borrow: Borrowing notice (opened by itself)
  WinBorrow: The window you opened shows the borrowing notice
  Stuck: Stuck notice
  Island: Island
  [*] --> None
  None --> Badge: SeeU starts acting (always starts as the badge, no memory of last time)
  Badge --> Win: You open it
  Win --> Badge: You collapse it, or 60 s idle
  Badge --> None: Auto · another 60 s idle, fades out
  Badge --> Borrow: Auto · borrows mouse / keyboard / foreground, or may switch desktop
  Borrow --> Badge: Auto · collapses 2.5 s after handing back
  Win --> WinBorrow: Auto · borrows mouse / keyboard / foreground, or may switch desktop
  WinBorrow --> Win: Auto · switches back, stays open
  Badge --> Stuck: Auto · a step gets stuck
  Win --> Stuck: Auto · a step gets stuck
  Stuck --> Win: Auto · the AI carries on, stays open
  Stuck --> Badge: You collapse it, or 1 hour unattended
  state Win {
    Live: Live view
    Steps: Steps
    [*] --> Live
    Live --> Steps: Click "Steps" (the only option for background browsers)
    Steps --> Live: Click "Live view"
  }
  Badge --> Island: Two or more tasks running (shares the badge's position)
  Island --> Badge: Only one left
  note right of Badge
    Says "SeeU", or "I See" while I See is on
    Dot color = current mode (purple = background, orange = borrowing the mouse, changeable in settings), breathing = working
  end note
  note left of Win
    While an AI is using it: reason in grey under "Now…"
    The button bar gets a "Reason" switch (on by default)
  end note
  note left of Borrow
    Four notices, one line each
    Mouse "Borrowing your mouse", keyboard "Borrowing your keyboard"
    Foreground "Bringing the app to the front", desktop "May switch to the app's desktop" (the desktop one on Mac only)
  end note
  note right of Island
    Opened: one row per task
    Order: borrowing the mouse > stuck > most recent activity
  end note
```

### 4.3 I See (I know the risks: authorized to act first)

```mermaid
stateDiagram-v2
  Off: Off
  On: On
  [*] --> Off
  Off --> On: You click the floating window button yourself (SeeU never clicks its own, and the AI won't turn it on for you) / you turn it on from the command line
  On --> Off: You turn it off
  On --> Off: Turns off automatically after 24 h by default (reminds you if the browser's extra permission is still on)
  state On {
    Work: Working
    Try: Trying another way
    Skip: Skipped
    Halt: Stuck
    [*] --> Work
    Work --> Try: Hits a problem, doesn't stop to ask
    Try --> Work: Found a way (if the page changed, look again and retry, 3 times at most)
    Try --> Skip: Can't do it, nothing later depends on it (noted, reported at the end)
    Skip --> Work
    Try --> Halt: Everything later depends on it (stops and reports at once)
  }
  note right of Off
    When off, anything it can't do is reported straight away:
    where it's stuck, why, what to do
    Web pages only · stepping aside, password fields and safety rules still apply when on
  end note
```

## ⑤ Mind map

Everything SeeU can do, in one picture.

```mermaid
mindmap
  root((SeeU))
    See
      Screenshots + text recognition
      Read controls via Accessibility
      List of page elements
    Act
      Click · long-press
      Type · keys · menus
      Scroll · unstick with a drag
      Dragging: background in Mirroring · mouse elsewhere
    Six scenarios
      Safari
      Chrome and others
      Electron apps
      Native apps
      Emulators
      iPhone Mirroring
    Stays out of your way
      Background clicks · front window untouched
      Steps aside · mouse queue
      Several AIs at once · same app takes turns
      Background browsers
      Debugging port
    Lets you see
      Floating window · badge
      Island · multitasking
      Agent cursor · glow
      Toasts
      The AI's reasons
      Always tells you before borrowing the mouse
      Also tells you when an app comes to front or you switch desktops
    Safety rules
      Hard-coded safety rules
      Never touches password apps
      Never clicks its own badge
      AI rule: never submits or pays for you
      I See, I know the risks
    Evidence when things go wrong
      Permission check
      One-command evidence
      Stops when called out
    Who uses it
      Python programs
      AI · MCP plus Skill
      One command for Claude, Codex, Cursor and more
      Add WorkBuddy, Doubao, Qwen by hand
      AI adds it itself · DeepSeek, Kimi, ZCode and more
      Opens apps in the background · Qwen, DeepSeek and more
      Command line
```
