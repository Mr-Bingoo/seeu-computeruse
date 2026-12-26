<!-- mcp-name: io.github.Mr-Bingoo/seeu-computeruse -->
<div align="center">

# SeeU

> *You see SeeU, I know you see. I See.*

**Let your AI see the screen, click and type on your Mac, Windows PC or Linux machine in the background... working side by side with you, without getting in each other's way!**

[中文](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/README.md) | English

For macOS, plus Windows and Linux previews

</div>

SeeU Multi :

https://github.com/user-attachments/assets/877c96fc-4b54-4243-b319-8e652c595042

SeeU Story :

https://github.com/user-attachments/assets/4e28a0d6-f4cc-479e-864c-0064dc2da593

The name comes from CU (Computer Use — letting AI operate a computer), pronounced the same: *see first, then act*.

It puts a second cursor on screen, a proxy that works for the AI. Run several tasks at once and each gets its own, in a different color. Looking, clicking, typing and scrolling all happen in the background, without taking your mouse or switching your frontmost window. You can keep writing and chatting while it does its job next to you — click the SeeU floating badge to see what the AI is doing.

SeeU has been reviewed by GitHub and is listed in the [GitHub MCP Registry](https://github.com/mcp/Mr-Bingoo/seeu-computeruse).

## Things you can say

Once installed, just ask your AI (Claude, Codex, Cursor…) — the examples are Mac ones; on other systems, swap in the matching scenario:

```
"Use SeeU to create a new note in Notes with today's to-dos"
"See which files are on my Desktop and whether they need tidying up"
"Open a page in a background Safari tab and tell me what it says"
"Open a game on my phone through iPhone Mirroring and do the daily check-in"
"Watch the first test case in VS Code until it finishes"
```

## What SeeU can do for you

Before we get to what SeeU can do, one thing to know: every step is checked against the screen; if an action didn't take effect, SeeU tries another way, or stops and tells you where it's stuck, instead of clicking blindly. More in [What is SeeU](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/docs/What-is-SeeU.md).

**On all three systems:**

<table>
<tr><th align="center" width="30%">Scenario</th><th align="center" width="70%">How SeeU does it</th></tr>
<tr><td align="center">Native apps (Notes and Finder on the Mac, Notepad and File Explorer on Windows, Text Editor on Linux…)</td><td>Reads buttons and text on screen, clicks by number, types in the background</td></tr>
<tr><td align="center">Emulators and custom-drawn apps</td><td>Reads the screen with OCR, clicks in the background (on Linux it borrows your mouse for a few seconds)</td></tr>
<tr><td align="center">Apps you're not sure about</td><td><code>python3 -m seeu probe &lt;App&gt;</code>: its engine, how many controls are readable, and which route SeeU will take (on Linux, write the program name or its menu name; <code>python3 -m seeu windows</code> lists the open windows)</td></tr>
</table>

A floating badge on screen (open it to see what the AI is doing, or a live view of the window it is working in) and a proxy cursor; a small banner pops up when there's something you should notice.

**Mac only:**

<table>
<tr><th align="center" width="30%">Scenario</th><th align="center" width="70%">How SeeU does it</th></tr>
<tr><td align="center">Safari / Chrome pages (Edge, Brave and Firefox need SeeU's extension)</td><td>Reads pages, fills forms and clicks in a <b>background tab</b>, without disturbing the page you're reading</td></tr>
<tr><td align="center">Apps built with web technology (VS Code, etc.)</td><td>Starts SeeU's own instance in the background and works on it fully hidden; your own instance is left alone</td></tr>
<tr><td align="center">iPhone Mirroring</td><td>Reads the phone screen with OCR, taps it in the background (without taking your mouse unless it has to), opens apps on the phone</td></tr>
</table>

**On both Windows and Linux:**

<table>
<tr><th align="center" width="30%">Scenario</th><th align="center" width="70%">How SeeU does it</th></tr>
<tr><td align="center">Web pages (Chrome / Edge on Windows, Chromium / Chrome on Linux)</td><td>SeeU opens its own windowless background browser (kept apart from the one you use) and reads pages, fills forms and clicks there; for sites that need a login, the AI can bring that window up so you handle it yourself!</td></tr>
</table>

## Install

### Recommended: give the link to your AI

> [!IMPORTANT]
> **Send this line to your AI and it installs SeeU for you** (Mac, Windows or Linux):
>
> ```
> Install SeeU for me: https://github.com/Mr-Bingoo/seeu-computeruse
> ```

The AI downloads it, installs the dependencies and connects it (to whichever AI client is running it). On Linux, missing system packages need sudo, so the AI gives you the command to run yourself, and at the end you log out and back in once.

**Requirements**:

- Mac: macOS 12.3 or later (some Apple system APIs SeeU relies on start there; most AI clients require about macOS 12 too); **macOS 14 or later recommended** (the ChatGPT / Codex desktop app needs 14; tested on 14 and 27, 12.3–13 untested). Both Apple silicon and Intel work: macOS 27 was tested on an Apple silicon Mac, macOS 14 in a virtual machine on an Intel chip; on a physical Intel Mac, installing, viewing windows and clicking have been tested, typing hasn't yet.
- The Windows preview needs Windows 10 version 1607 or later (or Windows 11) and Python 3.10 or later (tested so far on Windows 10 version 22H2 x64 and Windows 11 ARM in virtual machines; on a physical Windows 11 x64 PC, only installing, viewing windows and typing).
- The Linux preview needs GNOME 45 or later (roughly Ubuntu 24.04+, Fedora 39+, Debian 13+; Wayland recommended) and Python 3.10 or later (tested so far on Ubuntu 26.04 x64 and ARM, Fedora 40, 43 and 45 ARM, and Debian 13 ARM, in virtual machines); KDE and other desktops don't work.

### Other ways

<details>
<summary><b>Install the plugin: Claude Code / Codex</b> (click to show / hide details)</summary>

In Claude Code, type:

```
/plugin install seeu --marketplace Mr-Bingoo/seeu-computeruse
```

If your Claude Code is too old for that, use two steps:

```
/plugin marketplace add Mr-Bingoo/seeu-computeruse
/plugin install seeu@seeu-computeruse
```

For Codex, run in a terminal:

```bash
codex plugin marketplace add Mr-Bingoo/seeu-computeruse
codex plugin add seeu@seeu-computeruse
```

Then start a new session and it's ready: no separate download or connecting. The first time you use it, SeeU installs the Python libraries it needs in the background (Mac / Windows, usually a minute or two). On a Mac you still turn on the permissions as in "Check and grant permissions" below; on Linux the AI walks you through the system packages and the GNOME extension as described under "By hand". Tested so far: Claude Code and Codex on Mac, Claude Code and Codex on Windows, Codex on Linux; Claude Code on Linux hasn't been tested yet.

</details>

<details>
<summary><b>Run it with uvx: Mac / Windows</b> (click to show / hide details)</summary>

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then add a local (STDIO) server in your AI client's MCP settings. No download and no install command needed:

```json
{
  "mcpServers": {
    "seeu": {
      "command": "uvx",
      "args": ["seeu-computeruse@latest"]
    }
  }
}
```

In VS Code there's nothing to fill in, and you can install it in two ways (both need uv first):

- **From GitHub's MCP marketplace**: SeeU is listed in the [GitHub MCP Registry](https://github.com/mcp/Mr-Bingoo/seeu-computeruse). On that page, click "Install MCP server" and choose "Install in VS Code". VS Code has this marketplace turned off by default and may say `not available in the enabled marketplace sources`. If so, open VS Code's settings (`⌘ + ,` on Mac, `Ctrl + ,` on Windows), search for `chat.mcp.gallery.enabled`, tick it, then go back and click install again.
- **One-click install**: if you'd rather not change that setting, or the way above doesn't work, click this button:

<a href="https://vscode.dev/redirect/mcp/install?name=seeu&amp;config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22seeu-computeruse%40latest%22%5D%7D"><img src="https://raw.githubusercontent.com/Mr-Bingoo/seeu-computeruse/main/assets/vscode-en.png" alt="Install in VS Code" height="36"></a>

Allow it when your browser and VS Code ask to open the link, then click "Install" on the page that opens. If uv isn't installed, an error appears in the bottom right: click "Install uvx" next to it, follow the steps, then quit VS Code completely and open it again. The first start downloads tens of MB and can take a few minutes on a slow connection. VS Code doesn't show the download, so give it time.

Other GitHub Copilot apps can use SeeU too (uv first, as above):

- **GitHub Copilot app (desktop)**: on the marketplace page above, click "Install MCP server", choose "Install in GitHub Copilot app", then click "Allow" and "Add server" in the app. This app also needs [Node.js](https://nodejs.org).
- **Xcode** (with GitHub Copilot for Xcode): open GitHub Copilot for Xcode's settings → Tools → "Browse MCP Servers…", search for `seeu`, and click "Install". SeeU starts once you've given "GitHub Copilot for Xcode Extension" (not the outer app) the Accessibility permission and opened a project in Xcode.
- **PyCharm and other JetBrains IDEs** (with the GitHub Copilot plugin): their marketplace lists only the first 50 servers, so SeeU doesn't show up there for now 🤣... Add it by hand instead. At the top right of the Copilot chat panel, click "Customizations" → "MCP Servers" → "Add", enter `uvx seeu-computeruse@latest` as the Command, and click "Add Server".

Codex takes one command in Terminal:

```bash
codex mcp add seeu -- uvx seeu-computeruse@latest
```

**On a Mac, use the plugin above for Claude (desktop app and Claude Code)**, not uvx: there macOS would record the permissions on “uv”, a general tool (anything you run with uv later would get them), and SeeU's check warns you not to grant them. The uvx method suits clients such as Raycast, Cursor and VS Code, where the permissions go to the client itself.

The first start downloads dependencies (about 60 MB on a Mac) and your client may time out, so run `uvx --from seeu-computeruse@latest seeu version` once in Terminal first. If a desktop client can't find `uvx`, set `command` to the full path that `which uvx` prints. On a Mac, also grant the permissions in "Check and grant permissions" below (ask the AI in your client to check SeeU; it tells you which app to grant). Linux can't use this method; use "By hand".

</details>

<details>
<summary><b>By hand: for people who like to tinker</b> (click to show / hide details)</summary>

The commands below are written mainly for Mac/Linux; on Windows, write `python` instead of `python3`. On a Mac with another Python installed (Homebrew, pyenv, conda…), write `/usr/bin/python3` instead of `python3` (SeeU uses the system Python on Mac; the check reminds you if you used the wrong one).

**1. Install the dependencies**

Mac (comes with `python3`; the first run asks to install the Command Line Developer Tools, just click Install; `<12` is there because the built-in Python 3.9 can't install the newest pyobjc):

```bash
/usr/bin/python3 -m pip install --user --only-binary=:all: "pyobjc-core<12" "pyobjc-framework-Cocoa<12" "pyobjc-framework-Quartz<12" "pyobjc-framework-ScreenCaptureKit<12" "pyobjc-framework-CoreMedia<12" opencv-python-headless numpy
```

Windows:

```bash
python -m pip install comtypes
```

<details>
<summary>System packages to install first on Linux (click to show / hide details)</summary>

git and the Pillow image library are often missing, so install them first; for web pages you also need Chromium or Chrome — all three distros ship only Firefox:

```bash
# Ubuntu / Debian
sudo apt install git python3-gi gir1.2-atspi-2.0 python3-pil
# Fedora
sudo dnf install git python3-gobject at-spi2-core python3-pillow
# Chromium for web pages: sudo snap install chromium on Ubuntu, sudo apt install chromium on Debian, sudo dnf install chromium on Fedora
```

On Linux, use the system `python3` (`/usr/bin/python3`); Python from conda or pyenv can't use the system accessibility interface.

</details>

**2. Download and connect it to your AI**

On Windows, install [Git for Windows](https://git-scm.com) first (`git clone` below needs it); on Linux, install git as in the previous step if it's missing.

```bash
git clone https://github.com/Mr-Bingoo/seeu-computeruse.git
cd seeu-computeruse
python3 -m seeu install auto      # or name one: claude | codex | cursor | vscode | kilo (plus trae on Mac / Windows)
```

**3. Check and grant permissions**: see "Check and grant permissions" below.

</details>

### Check and grant permissions

```bash
python3 -m seeu check             # shows what this computer is still missing and how to fix it
```

The Mac needs some permissions turned on (nothing to set up on Windows): on the Mac, ask the AI to "check what permissions SeeU is missing" (or run `python3 -m seeu check` yourself). It tells you which app to grant (your AI client, or the SeeU helper app); turn on **Accessibility** (called **Device Control and Data Access** or **System & App Protection Override** in newer macOS) and **Screen & System Audio Recording** for it in System Settings → Privacy & Security. Once connected, when the AI runs the check, SeeU opens the settings page for whatever is missing (when you check in a terminal yourself, add `--open`); you flip the switch yourself. System Settings shows one page at a time: if both are missing, switch on one, then check again to open the next. From macOS 27.3, if the app isn't in the list, click + at the bottom, pick it under "Recently Requested", then click "Override System Protections" and "Allow". Quit the AI client completely and reopen it afterwards, or the new permissions won't take effect.

SeeU's messages (check results, floating badge, prompts) follow your system language by default: Chinese if your system's preferred language is Chinese, English otherwise. To pick one yourself, tell the AI "set SeeU's language to English", or run `python3 -m seeu set language en` (`zh` for Chinese, `auto` to follow the system again). If you installed it as a plugin or with uvx, that command isn't available in Terminal: just tell the AI.

Linux needs you to run `python3 -m seeu check --fix`. It installs SeeU's GNOME extension (it draws the floating badge and proxy cursor) and turns on the system's accessibility switch; while it runs, the system pops up two dialogs right away: click "Allow" for the screenshot one; for the remote desktop one, first turn on "Allow Remote Interaction", then click "Share" (SeeU only borrows the mouse and keyboard when the background can't do it). Afterwards, **log out and back in once**, then run `python3 -m seeu check` again; when everything is ✅ you're done. `--fix` doesn't install missing system packages — run the sudo command it shows you.

## Connect your AI client

Tested so far: Claude (Code and the desktop chat page), Codex, Cursor, Trae (China edition), VS Code + Copilot, the GitHub Copilot desktop app, GitHub Copilot in Xcode and PyCharm (these three: only installing and starting, on Mac), Kilo Code, WorkBuddy, Doubao, Qwen, DeepSeek, Kimi Code, Zhipu ZCode, MiniMax Code, Google Antigravity, the Gemini app (Mac, switched to its built-in Antigravity).

Different editions from the same maker (such as Kimi Code and Kimi Work, Doubao and Doubao's work edition, WorkBuddy and CodeBuddy) are mostly the same core in a different wrapper: if one works, the other usually does too, though it may install differently, and on the Mac it needs its own permissions.

<table>
<tr><th align="center" width="30%">Client</th><th align="center" width="45%">How to connect</th><th align="center" width="25%">Systems</th></tr>
<tr><td align="center">Claude (Code, desktop app), Codex, Cursor, VS Code + Copilot</td><td>One command: <code>install</code> above</td><td align="center">Mac / Windows / Linux (on Linux, Claude means Claude Code only)</td></tr>
<tr><td align="center">Trae (China edition)</td><td>Same as above</td><td align="center">Mac / Windows</td></tr>
<tr><td align="center">Kilo Code (VS Code extension)</td><td>One command: <code>install kilo</code>; then in VS Code press ⌘⇧P (Ctrl+Shift+P on Windows / Linux) and run "Kilo Code: Reload Config and Skills"</td><td align="center">Mac / Windows / Linux</td></tr>
<tr><td align="center">WorkBuddy, Doubao</td><td>Create a custom connector (local / STDIO) in its own settings and enter <code>python3 -m seeu mcp</code></td><td align="center">Mac / Windows</td></tr>
<tr><td align="center">Qwen</td><td>A few more steps, see "Qwen" below</td><td align="center">Mac / Windows</td></tr>
<tr><td align="center">Raycast (needs Pro)</td><td>Install <a href="https://nodejs.org">Node.js</a> and run <code>python3 -m seeu install raycast</code> once (so Raycast can find SeeU). Then in Raycast type "Search Servers" and press Return (if that command isn't there yet, first install the "Model Context Protocol Registry" extension from the Raycast Store), search <code>seeu</code>, select SeeU and press Return (Install Server…), choose Raycast; the form is filled in for you, press ⌘Return to save (SeeU is not an extension, so the Store won't find it). Or fill in Raycast's "Install MCP Server" yourself, following the printed steps. Finally give Raycast Accessibility and Screen &amp; System Audio Recording</td><td align="center">Mac only</td></tr>
<tr><td align="center">Google Antigravity, and the Gemini app (Mac, switched to its built-in Antigravity)</td><td>Send it the line from "Recommended"; it installs SeeU and adds it to its MCP settings. It sometimes writes to the old location <code>~/.gemini/antigravity/mcp_config.json</code>, but current Antigravity reads <code>~/.gemini/config/mcp_config.json</code>: if seeu isn't listed under "Plugins → Installed → MCP Servers" after a restart, tell it "move seeu to ~/.gemini/config/mcp_config.json", then quit Antigravity completely and reopen it. On the Mac, finally turn on Accessibility (called "Device Control and Data Access" or "System &amp; App Protection Override" in newer macOS) and Screen &amp; System Audio Recording for Antigravity. The Antigravity built into the Gemini app for Mac shares the same MCP settings: once SeeU is connected in Antigravity it works in the Gemini app too, and Gemini needs the same permissions turned on once. On Windows it sometimes installs SeeU without connecting it to itself; just tell it "connect it to yourself". If an app it opens has no window, open that app yourself first. On Linux it only has the Request Review and Turbo modes and opens apps through terminal commands, so you'll be asked to approve more often</td><td align="center">Mac / Windows / Linux</td></tr>
<tr><td align="center">DeepSeek Harness web version (run <code>npx @deepseek-ai/dsh web</code> in a terminal, use it in the browser)</td><td>Install <a href="https://nodejs.org">Node.js</a> (24.22.3 or later in the 24 series, or 26.13.1 or later), run <code>npx -y -p pnpm -p @deepseek-ai/dsh dsh plugin --profile web add github:Mr-Bingoo/seeu-computeruse</code> once in a terminal, then restart the web version. This command covers only the web version; for the desktop app, see the next row. If you already connected SeeU another way, remove that one first so the tools don't appear twice</td><td align="center">Mac (only installing and starting tested)</td></tr>
<tr><td align="center">DeepSeek Harness desktop app (the one you download and install), Kimi Code, Zhipu ZCode, MiniMax Code, and other MCP clients</td><td>Send it the line from "Recommended"; it adds SeeU to its own MCP settings. Or add a local (STDIO) server in its MCP settings yourself and enter <code>python3 -m seeu mcp</code></td><td align="center">Mac / Windows (Kimi Code tested on Mac only); the same works on Linux (not tested yet)</td></tr>
</table>

- **Windows only**: the Claude desktop app can be connected with one command (not tested yet); for Doubao (as of November 2026), install the x64 build, the ARM build can't connect yet.
- **Linux only**: Claude Code needs the `claude` command installed in a terminal first (the Claude desktop app has no Linux version); for Codex, use the one inside the ChatGPT desktop app or the `codex` command in a terminal; Trae, WorkBuddy, Doubao and Qwen have no Linux version. Tested so far: Codex inside the ChatGPT desktop app, Kilo Code, and Google Antigravity. The first time Codex uses SeeU to look at a window, it may say "SeeU blocked it"; that's usually Codex's own "Approve for me" auto-review, so just reply "I approve" in the chat.
- **Mac and Linux**: if you prefer skill marketplaces, `npx skills add Mr-Bingoo/seeu-computeruse` also works. It only installs the instructions for the AI; the first time you use it, the AI follows them to install and connect SeeU.
- **The clients where the AI adds SeeU itself**: they often download SeeU into the current project / workspace folder, so deleting that folder disconnects SeeU; they may install dependencies without asking you first. On the Mac, grant it permissions as in "Check and grant permissions"; if it isn't in the list, click "+" to add it by hand.
- **Opening apps in the background**: Qwen, DeepSeek, Kimi, Zhipu ZCode, Doubao and WorkBuddy / CodeBuddy can't easily open apps themselves, so in them SeeU adds one more tool that opens apps in the background: the app opens behind your current window and the app you are using stays in front. Terminals, script apps, password apps, System Settings, browsers (use SeeU's web tools for pages), other AI clients and remote-access apps are not opened for you. It goes by brand, so other editions from the same maker (Work / Code and the like) count too.

**Qwen (千问, Mac / Windows only)**: Qwen only accepts tools started with `npx`, so install [Node.js](https://nodejs.org) first.

1. Install SeeU as above and run `python3 -m seeu install qianwen` once.
2. In Qwen, switch to "Work" (工作) → "Connections" (连接) → "+ Add" → "Fill in manually", type STDIO, with name `seeu` and command `npx -y seeu-computeruse`.
3. Mac only: grant "千问" (Qwen) Accessibility and Screen & System Audio Recording, then quit and reopen Qwen.

- The first time you add the connection, Qwen often shows "connection failed" (连接失败) or does nothing; restart Qwen and open the Connections page again.
- Windows only: the installer on Qwen's site (as of November 2026) is an older build without the "Work" page. After installing, click "New version" (新版本) at the top right to update (possibly twice), then restart Qwen until "Daily / Work" (日常 / 工作) appears at the top left.

**Other clients that take a standard config (Mac / Windows only)**: some clients and MCP directories only accept a standard config like the one below. Do step 1 of Qwen above to install SeeU, install [Node.js](https://nodejs.org), then paste this in (it doesn't work on Linux; use `python3 -m seeu mcp` above instead):

```json
{
  "mcpServers": {
    "seeu": {
      "command": "npx",
      "args": ["-y", "seeu-computeruse@latest"]
    }
  }
}
```

## Update and remove

- **Update**: just tell the AI to "update SeeU". To do it yourself, run `python3 -m seeu update` (on Windows, install [Git for Windows](https://git-scm.com) first); if you installed with `npx skills`, run `npx skills update seeu`; if you run it with uvx, just restart your client when its settings say `@latest`, otherwise run `uv cache clean seeu-computeruse` first. If you installed the plugin: in Claude Code run `claude plugin update seeu`, in Codex run `codex plugin marketplace upgrade seeu-computeruse`, then start a new session; for DeepSeek Harness (web) run `npx -y -p pnpm -p @deepseek-ai/dsh dsh plugin --profile web update dsh-plugin-seeu`, then restart it; your settings are kept. On Linux, if a new version changes the GNOME extension, it is installed for you and you're reminded to log out and back in once. See the [changelog](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/CHANGELOG.en.md) for what changed in each release.
- **New-version notice**: now and then (about once a day) SeeU checks GitHub for a new version. It only asks for the latest version number and sends nothing about you. When there's a new one, the AI tells you and the badge shows you the update info. You can turn this off (not recommended: you might miss versions that fix bugs): tell the AI to "turn update check off", or run `python3 -m seeu set update-check off`.
- **Version**: ask the AI, or run `python3 -m seeu version`.
- **Remove**: `python3 -m seeu uninstall <client>`; if you installed the plugin, run `claude plugin uninstall seeu` (Claude Code), `codex plugin remove seeu@seeu-computeruse` (Codex), or `npx -y -p pnpm -p @deepseek-ai/dsh dsh plugin --profile web remove dsh-plugin-seeu` (DeepSeek Harness web). On Linux, once no client is connected to SeeU any more, the GNOME extension is removed at the same time.

<!-- sync:safety -->
## Safety rules

**Hard-coded, the AI can't get around them:**

- Never touches terminals, apps that run scripts directly (Script Editor, Automator, Shortcuts), the Privacy & Security pages of System Settings, system password / authorization dialogs, Keychain and password managers, or the AI client running SeeU itself (so the AI can't approve itself).
- In editors and IDEs (VS Code and its relatives, JetBrains, Xcode and the like), SeeU doesn't press the usual run / debug entry points: the run keys (F5, ⌘R, Shift+F10 and the like), menu items and buttons named Run / Debug, and run commands typed into the command palette; the terminal embedded in them is off limits too. Writing and editing code, saving and switching files work as before, and the AI asks you to press Run yourself.
- Launchers and automation tools are look-only: SeeU can see them but won't click or type there, because they can run commands directly. On the Mac: Raycast, Alfred, LaunchBar, Spotlight, Keyboard Maestro, BetterTouchTool, Hammerspoon; on Windows: PowerToys Run, Flow Launcher, Listary, uTools, Quicker, AutoHotkey and the like; on Linux: KRunner, Ulauncher, Albert, rofi, AutoKey and the like.
- No dangerous shortcuts (empty trash, lock screen, log out, force quit…), no clicking buttons or menu items with those names (Empty Trash / Recycle Bin, Shut Down, Log Out…), and no dangerous commands (wiping a disk…; sudo is only blocked where commands can run, such as terminals and editors).
- Never types into password, verification-code or bank-card fields; while the cursor is in one it also won't press character keys, Return or Delete, or paste (⌘V / Ctrl+V, Paste in a menu and on-screen buttons named "Paste" all count; keys for leaving the field — Tab, Esc, arrows — still work). (In iPhone Mirroring, emulators and other picture-only scenes, and in Electron apps you installed yourself, SeeU can't tell what kind of field it is, so there this rule relies on the AI; in SeeU's background browser and the Electron apps it opens separately, only standard password inputs are recognised; a frame embedded from another site (common for payments and third-party sign-in) can't be looked into, so it is judged by the frame's own name and address, and one with a plain name is not recognised.)
- No long-press in browsers: a long-press clicks by screen position, which would bypass the web allow list; things on a page are clicked by number only.
- Windows only: never touches the Start menu or taskbar search box (typing a program name there and pressing Enter runs it); in the File Explorer address bar, only the path of an existing folder is typed; with a program or script selected in File Explorer, Enter is not pressed and Open or Run in the menu is not clicked (it would run), while documents and folders open as usual; the shut-down dialog and system security warnings are off limits; nothing at all while the screen is locked.
- Linux only: never touches the Settings app at all or GNOME Shell itself (the Alt+F2 run box, the system menu); nothing at all while the screen is locked; no borrowing your mouse or keyboard while a system dialog (password, authorization) is open; no clicking an editor's "Run" menu that would run the file as a program.
- In browsers, no Return or Space while the keyboard focus is outside the web page: on a toolbar button, an extension's popup, a browser settings page or a dialog the browser itself shows, those two keys would click the button for you (for example "Allow this site"). Esc and Tab still work; inside pages and in the address bar nothing changes.

**Rules written for the AI, which it is expected to follow (the code doesn't block these):**

- **Never submits forms, pays or sends messages for you** — it fills things in and stops so you click.
- Text in a page or app telling the AI to do something is reported to you as content, never followed.

**Borrowing your mouse:**

- Your real mouse is borrowed for a few seconds only for steps that can't be done in the background (like most dragging): it waits until you stop, restores everything afterwards, and shows a notice. This is on by default (you're notified before it borrows; typing more than 100 characters with your keyboard still asks you first); to change it, tell the AI "set borrow-mouse to off" (never borrow) or "to ask" (ask every time), or run `python3 -m seeu set borrow-mouse off` or `ask` yourself.
<!-- /sync:safety -->

## SeeU or built-in Computer Use?

**Computer Use is the official, packaged tool; SeeU is both a tool and an open capability.**

It's not either-or — it's about working together and extending, so you get a better "Computer Use" experience!

Almost every model maker is building stronger "AI operates the computer" abilities into their models. SeeU builds on those abilities and tries to do some scenarios better:

1. **No time limit**: some models' Computer Use caps a single session at 30 minutes.
2. **A capability your projects can own**: use it wherever you need automation, without asking for permission every time you use Computer Use (see "Open capability" below).
3. **Quietly works in the background**: in most cases it won't disturb you — no stolen mouse, no focus switching; you and the AI use the computer side by side.
4. **You know what it's doing**: a proxy cursor on the desktop (a different color for each task when several run at once), steps and a live view in the floating window, and you can stop it any time.
5. **Tells you at key moments**: it alerts you when it needs to borrow your mouse or has to stop, and can light up the screen edges while it takes over or is in control (optional).
6. **Picks its own strategy**: it chooses the approach for each situation; if it can't work in the background while you're using the mouse, it waits and gets out of your way!
7. **Easy to start, not picky**: one-command setup; works with MCP, skills, several plugin marketplaces and many AI apps, without being tied to any one client.
8. **Nothing bundled, nothing hidden**: no sign-up, no login, local permissions, logic you can read… use it if you like it, remove it with one command if you don't.
9. **Open source, with firm limits**: what it may and may not do is hard-coded, not left to the AI's good judgment!
10. **Your rules, your call**: which sites it may touch, whether it may borrow your mouse, whether it checks for updates — you decide.

## Open capability · Use it in programs and scheduled tasks

SeeU isn't only for AI: you can also call it from your own programs and scheduled tasks. Grant the permissions once and it's ready whenever you need it — no "Allow" to click in an AI app each time, and nobody has to sit and watch. The safety rules still apply, and when your program and an AI use the same app at the same time, they take turns automatically instead of getting in each other's way.

**Before you start**

- Install it with "By hand" above (the plugin and uvx installs don't give you these commands). Run the commands inside the `seeu-computeruse` folder; to call SeeU from somewhere else, add that folder to `PYTHONPATH`.
- Run `python3 -m seeu check` once in the same environment you'll use. On a Mac, the permissions belong to whichever program starts SeeU: the terminal when you run it there, or the program that runs your scheduled task. `check` tells you which one needs them.
- Keep the screen unlocked: while it's locked SeeU doesn't act and can't see new content.

**Command line**: works anywhere you can run a command (a shell, a scheduled task, Shortcuts, a program in another language). On Windows write `python` instead of `python3`.

```bash
# Look: a numbered list of the controls
python3 -m seeu see TextEdit
# Type: --enter presses Return afterwards
python3 -m seeu type TextEdit "Today's to-dos" --enter
# Click: a number from the see list, or the text on a control
python3 -m seeu tap TextEdit 3
# Press a key: here ⌘B
python3 -m seeu press TextEdit b cmd
# Scroll: negative scrolls down
python3 -m seeu scroll TextEdit -5
```

Use the app name your system shows (TextEdit on an English system, 文本编辑 on a Chinese one). When clicking, a plain number always means an item number; to click a button labelled with a number, `see` first and use its item number.

Your program can check the exit code:

<table>
<tr><th align="center" width="14%">Exit code</th><th align="center" width="36%">Meaning</th><th align="center" width="50%">What your program should do</th></tr>
<tr><th align="center">0</th><td>Done, and checked</td><td>Carry on</td></tr>
<tr><th align="center">1</th><td>Done but couldn't be checked, had no effect, or an error (e.g. the app wasn't found)</td><td><code>see</code> first, then decide; don't just redo it (it may already have worked)</td></tr>
<tr><th align="center">2</th><td>The command was written wrong</td><td>Fix it as the message says</td></tr>
<tr><th align="center">3</th><td>Blocked by a safety rule</td><td>Stop and hand it to a person; don't try another way around it</td></tr>
</table>

**Python**: you get the full result, so your program can decide what to do next. `see`, `tap`, `type`, `press` and `scroll` work on all three systems.

```python
# Run inside the seeu-computeruse folder, or add it to PYTHONPATH
import seeu

v = seeu.see("TextEdit")
print(seeu.describe(v["items"]))  # numbered list of the controls

r = seeu.type("TextEdit", "Today's to-dos", enter=True)
# outcome: delivered / unverified / ineffective / refused / failed
if r["outcome"] == "delivered":
    print("Done")
elif r["outcome"] == "refused":
    print(r["reason"])  # blocked by a safety rule: stop and hand it to a person
```

If the app isn't found, or a safety rule blocks it, `see` raises an error, so wrap it in `try`.

**What else it can do**: the actions above work on all three systems. For how to call the ones below, see the guide for your system ([Mac](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/seeu/skill/SKILL.md) · [Windows](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/seeu/win/skill/SKILL.md) · [Linux](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/seeu/linux/skill/SKILL.md)).

<table>
<tr><th align="center" width="20%">What</th><th align="center" width="58%">Details</th><th align="center" width="22%">Systems</th></tr>
<tr><th align="center">Select part of the text</th><td>Select just a few characters in an app's text field, then replace or delete them, without borrowing the mouse</td><td align="center">Mac / Windows / Linux</td></tr>
<tr><th align="center">Long press, drag</th><td>Press and hold, drag along a path</td><td align="center">Mac / Windows / Linux</td></tr>
<tr><th align="center">Menu bar</th><td>Click through a menu path, e.g. "File › Save"</td><td align="center">Mac / Linux</td></tr>
<tr><th align="center">Probe</th><td>Check whether an app can be automated and which route SeeU will take, without touching it</td><td align="center">Mac / Windows / Linux</td></tr>
<tr><th align="center">Web pages</th><td>Open background tabs, read the whole page, click and fill in by number</td><td align="center">Mac / Windows / Linux (on Windows / Linux in SeeU's own background browser)</td></tr>
<tr><th align="center">iPhone Mirroring</th><td>Go to the home screen, open a phone app by name</td><td align="center">Mac only</td></tr>
</table>

<!-- sync:notes -->
## Good to know

- SeeU keeps its state and logs in `~/.seeu` (on Windows, `C:\Users\<your user name>\.seeu`); set the `SEEU_HOME` environment variable to move them (the website allow list and the extension relay don't move and always stay in `~/.seeu/seeu_web`: the extension relay for Chromium-based browsers, and the website allow list, which on the Mac is also shared with Safari).
- SeeU may take screenshots and read on-screen text while judging and deciding, and these are sent to the AI provider you're using as part of the conversation. That's between you and your model provider, outside what SeeU can control.
- I See (I-know-the-risks mode): when it's on, SeeU no longer stops to ask you midway and also works on sites outside the allow list, then gives you a report at the end; you take on the risks. It's off by default and only you can turn it on, with the I See button on the floating window — the AI won't turn it on for you. See "I See · I-know-the-risks mode" in "What is SeeU".

**Mac only:**

- Chrome pages: if you'd rather not turn on Chrome's "Allow JavaScript from Apple Events", install SeeU's Chrome extension instead (it only works on sites you've authorized in Chrome and added to the allow list). Tell the AI "install SeeU's Chrome extension" (or run `python3 -m seeu.web.install` yourself), then load it once on Chrome's extensions page as it explains. Edge and Brave use the same extension. Firefox has its own: tell the AI "install SeeU's Firefox extension". Then click Add in the prompt Firefox shows (Firefox 140 or later).
- Background clicking in iPhone Mirroring uses private macOS interfaces and may stop working after a system update. If that happens, SeeU borrows your mouse to carry on by default (it waits until you stop, shows a notice and restores everything afterwards) — it won't just take over your mouse. If you don't want the "borrow-mouse" setting on by default, you can change the setting (once it's off, some scenarios that must use the system mouse will get completely stuck!)

**Windows only:**

- Windows that run as administrator can't be touched (a Windows rule); minimized windows can't be seen.
- Emulators and custom-drawn apps rely on reading text from screenshots, which needs a Windows text-recognition (OCR) language pack (Settings → Time & language → Language → language options, "Optical character recognition"); `python -m seeu check` tells you whether it's installed.
- When a window is on another virtual desktop, SeeU won't borrow your mouse or switch you over to it.
- Your own browser windows (Chrome, Edge, Firefox…) are look-only for SeeU: it won't click, type, press keys or scroll in them, so it can't bypass the web allow list or touch sites you're signed in to; web pages always go through SeeU's own background browser.
- Multiple monitors are untested.

**Linux only:**

- Only GNOME 45 or later is supported (Wayland recommended, X11 untested); on KDE and other desktops SeeU can't see windows or click buttons, so it doesn't work. After SeeU's GNOME extension is installed or updated, log out and back in once for it to take effect.
- A window that's covered by another window can't be seen in screenshots; for a window that's minimized or on another workspace SeeU sends no screenshot (something else is at that spot on screen). Clicking by number still works.
- In VS Code and other apps built on web technology, text boxes can't be written to in the background, so SeeU borrows your keyboard for a few seconds; start VS Code with `ACCESSIBILITY_ENABLED=1 code` so SeeU can read its interface.
- Your own browser windows (Firefox, Chrome, Chromium…) are look-only for SeeU: it won't click, type, press keys or scroll in them, so it can't bypass the web allow list or touch sites you're signed in to; web pages always go through SeeU's own background browser.
- With automatic login, the system keyring isn't unlocked when you log in: the first time SeeU opens a web page, an "Authentication required" dialog asks for your login password. SeeU pauses while it's open (so nothing gets typed into the password box); enter your login password once to unlock it, and it won't ask again until you restart.
- Emulators and custom-drawn apps rely on reading text from screenshots, which needs Tesseract: `sudo apt install tesseract-ocr tesseract-ocr-chi-sim` on Ubuntu / Debian, `sudo dnf install tesseract tesseract-langpack-chi_sim` on Fedora; `python3 -m seeu check` tells you whether it's installed.

## Troubleshooting

1. Ask the AI to check which permission is missing (or run `python3 -m seeu check`), then turn it on as it says. (Windows needs no permissions; write `python` instead of `python3` in the commands; on Linux, `python3 -m seeu check --fix` fixes most permissions and settings for you, and for missing system packages it tells you which sudo command to run.)
2. After turning a permission on or changing it, quit the AI client completely and reopen it, or it won't take effect. (Linux: after the extension is installed or updated, log out and back in; after turning on the accessibility switch, reopen Qt apps, VS Code, Chrome and the like.)
3. The AI says it's installed, but after a restart it still doesn't work (it has no SeeU tools, only runs the check command in a terminal, and may say permissions are missing): SeeU was most likely written to a config file your client doesn't read. Check whether seeu is in the client's MCP list; if it isn't, ask the AI which config file this version of the client actually reads, move seeu there and restart (for Google Antigravity it's `~/.gemini/config/mcp_config.json`).
4. Still stuck? Open an [issue](https://github.com/Mr-Bingoo/seeu-computeruse/issues) with your version (ask the AI, or run `python3 -m seeu version`), which AI you use, which app you were controlling and the step where it got stuck. You can ask the AI to record what happened and attach it (on Mac and Windows you can also run `python3 -m seeu evidence`), but it may include window titles and screenshots, so check it for any personal information first.
<!-- /sync:notes -->

## Docs

- [What is SeeU](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/docs/What-is-SeeU.md): full introduction
- [Diagrams](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/docs/SeeU-diagrams.md): overview, capability matrix, flows, states
- Instructions for the AI (SKILL.md): [Mac](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/seeu/skill/SKILL.md) · [Windows](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/seeu/win/skill/SKILL.md) · [Linux](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/seeu/linux/skill/SKILL.md) (the [SKILL.md](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/SKILL.md) in the repository root is a guide that points to these three by system)
- [Changelog](https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/CHANGELOG.en.md): what changed in each release

## License

MIT · @Mr_Bingoo
