# Changelog

[中文](CHANGELOG.md) | English

Plain talk about each release, no scapegoats to sacrifice here! What's new, what changed, and whether you need to do anything. To update or check your version, just tell the AI "update SeeU" or "check SeeU's version", or run it yourself (`python3` on the Mac and Linux, `python` on Windows): update with `python3 -m seeu update`, check the version with `python3 -m seeu version`.

## v2.1.1 (2026-12-27)

A small follow-up to the "borrowing the foreground" notice in v2.1.0. Nothing for you to do.

### Changed
- **The badge no longer turns orange when SeeU borrows the foreground** (all three systems): borrowing the foreground only brings an app to the front for a moment; it doesn't touch your mouse or keyboard. In v2.1.0 it turned orange (and lit the orange halo on Windows and Linux) and made the badge unclickable for a few seconds, just like borrowing the mouse. Now it only expands to say "Bringing the app to the front"; the color stays as it was and you can click the badge as usual. The Mac's "May switch to the app's desktop" notice is handled the same way. Orange is kept for when SeeU really borrows your mouse or keyboard.
- **When an app jumps to the front by itself, SeeU switches back first and tells you after** (Windows, Linux): it used to show the notice first and then give the foreground back; if the badge happened not to be running, that took a few extra seconds, and anything you typed meanwhile landed in that app. Now the foreground goes back first and the notice is sent on the side.

## v2.1.0 (2026-12-27)

This release is mostly about **safety and not losing your work**; there are no big new features. Three things now work differently, so start with the first section.

### What works differently
- **SeeU no longer runs code for you in editors** (all three systems): in editors and IDEs such as VS Code, JetBrains and Xcode, SeeU doesn't press the usual run / debug entry points: run keys (F5, ⌘R and the like), Run and Debug menus and buttons, and run commands in the command palette. Writing and editing code works as before; when something needs running, the AI asks you to do it.
- **Your own browser windows are look-only on Windows**: as on Linux, web pages always go through SeeU's background browser. SeeU used to click and type right in your browser windows, without checking the site allow list. If you worked that way, have the AI open the page in the background browser instead; it is shown when you need to sign in yourself.
- **Web tools stop while the screen is locked** (Windows, Linux): the background browser used to keep working on a locked screen. If you run web tasks with the screen locked, unlock it first.

### New
- **Selecting just part of the text** (all three systems): in an app's text field the AI could only select everything; it can now select just the words it names (and which occurrence) in the background, then type to replace them or press delete, without borrowing your mouse. Not available on web pages or in apps whose text can't be read (such as WeChat).
- **SeeU now recognizes the MuMu emulator** (Mac): on the Mac only BlueStacks used to be treated as an emulator, and nothing could be read from a MuMu window. In MuMu's Android screen SeeU can now read text from a screenshot, click, scroll and type (English and Chinese) in the background, even when the window is on another desktop. Use the app name "MuMu安卓设备"; with several instances open, add the instance name, e.g. "MuMu安卓设备「Helper」". This is the mainland-China edition of MuMu; dragging, long-press, several instances at once and in-game screens have not been tried on MuMu yet.

### Safer
- **SeeU stops on the Windows lock screen's clock page**: it used to be taken for unlocked, so other actions went ahead too; it is now recognized and nothing is done.
- **Borrow-mouse off means off**: after you turned it off, the AI could still borrow the mouse with an earlier "just this once" or "don't ask again" answer.
- **More verification-code and card fields recognized in the background browser**: SeeU no longer types or pastes into fields labeled as verification codes, card numbers or confirm-password.
- **Tapping by position and long-pressing now check for risky buttons** (Windows, Linux): on Linux, tapping a spot on the screenshot didn't check whether a button such as Log Out or Run was there; on Windows, run buttons slipped through when long-pressed or when the editor was covered by another window. They are now blocked whenever the controls can be read.
- **The terminal inside an editor is off limits on Windows**: SeeU used to type and press Enter in VS Code's integrated terminal, and the commands really ran.
- **No screenshot on Linux when the window is minimized or on another workspace**: what the AI got was actually whatever other window was at that spot on screen.
- **The notice for an added site shows the site actually added** (Windows, Linux): it used to repeat the address as the AI wrote it, which could look like a different site.
- **The AI can't click SeeU's own notices** (Windows): they are for you, and only you can click them.
- **Shut-down and security prompts are off limits** (Windows): the AI won't click or press keys in the Shut Down Windows dialog, the "Open File - Security Warning" prompt or SmartScreen's warning about an unknown app; you decide.
- **Programs and scripts are yours to open** (Windows): with one selected in File Explorer or on the desktop, the AI doesn't press Enter, click Open or Run as administrator in the menu, or drop files onto a program's icon. Documents and folders open as usual.
- **Clicking a file that is already selected no longer opens it** (Windows): a second click on the same file in File Explorer used to open it, or run it if it was a program.
- **Running the SeeU helper app directly no longer keeps spawning processes** (Mac): in some AI clients' terminals, running the SeeU helper app directly made it and the SeeU service launch each other without end, piling up processes; it now hands over only once.

### No lost work, no interruptions
- **Showing or hiding SeeU's background browser checks for unsaved changes first** (Windows, Linux): SeeU restarts its background browser when you need to sign in to a site, and unsaved work in it used to be lost. If a tab has unsaved changes or doesn't answer, SeeU now stops and tells you, and restarts only if you agree to lose them.
- **SeeU waits for you to stop before borrowing the mouse** (Mac): a step that needed your mouse or keyboard used to be dropped if you were using the computer; SeeU now waits for you to stop (up to about 6 seconds) and carries on, as on Windows and Linux. If you keep going, it doesn't borrow them; if the window or the target spot changed while it waited, it doesn't click at the old position.
- **The badge speaks up before SeeU brings an app to the front** (Mac): the "Borrowing your mouse" card used to appear only after the switch, right before the click, so if you were working full screen in another app you were suddenly taken away; the card now opens first, then SeeU switches.
- **The badge also speaks up when SeeU borrows the foreground** (all three systems): borrowing the foreground means bringing an app to the front for a moment and giving it back, for example when a button on Windows can only be pressed with the window in front, or when using a menu, a right-click menu or opening an app makes that app pop up. SeeU used to say nothing; the badge now opens with "Bringing the app to the front", and SeeU still switches back when done. On the Mac, when the app's window lives on another desktop and you may be taken there, it first says "May switch to the app's desktop".
- **Interrupting SeeU while it borrows the mouse returns you to your app** (Mac): SeeU used to stop but leave the app it had just brought up in front, so what you were typing could land there.

### Small fixes
- **Bold, italic and underline now really apply in the background** (Mac): the button used to change while the selected text didn't, and SeeU still reported success; the text now changes, and SeeU checks the text itself before saying so.
- **The DeepSeek Harness web version works now** (started from a terminal, used in the browser): SeeU used to install there without giving the AI any tools; it now connects by itself after installing. See the README; only installing and starting were tested, on Mac.
- **Typing into Kimi Code can be verified while its window is on another desktop** (Mac): the text did go in, but SeeU could only say it couldn't check, so the AI held back from sending.
- **Two tasks working at once no longer mix** (Windows): while one task held Ctrl, Return pressed by another task in a different window of the same app could turn into Ctrl+Return; clicks, scrolling and drags were affected too.
- **Steadier background browser start** (Windows, Linux): SeeU no longer reports by mistake that the browser didn't start when the computer's clock happens to be syncing.
- **The badge dot breathes only while working**: after a minute without new actions the dot holds still instead of looking busy.
- **Only the latest settings backup is kept after you remove SeeU from a client**: SeeU backs up a client's settings before connecting or removing, and those backups, which may contain other tools' keys, used to pile up. After a successful removal only the latest one stays, and SeeU tells you where it is.
- **Other**: the Firefox line in the English check results no longer mixes in Chinese; some clients don't offer the "open app in the background" tool, and the guide for the AI now says how to open apps there.

### If you call SeeU from your own programs
- **Closing a tab checks for unsaved changes first** (Windows, Linux): `seeu.web.close_tab` leaves a page open with the error `unsaved` if it has unsaved changes or doesn't answer; pass `discard=True` to close it anyway.
- **The dry-run switch now covers background clicks and keys** (Mac): with the environment variable `SEEU_INPUT_DRYRUN=1`, background clicks, scrolling and key presses only print a line and are not sent. Without it nothing changes.

After updating, quit your client completely and open it again for the new version to take effect.

**Thanks** : ＠A股匿名韭菜一枚 (contributor to this release)

## v2.0.0 (2026-12-20)

The biggest change in this release is **online sheets and documents**: the AI can now read, write and edit Feishu, Tencent, Google, Kingsoft, Notion and Yuque, all in the background.

- **More browsers work**: on the Mac, Edge, Brave and Firefox work once SeeU's extension is installed.
- **WeChat works** (Mac / Windows): view, type and send, and the AI asks you before sending.
- **Fewer wrong clicks and false reports**: when SeeU can't tell whether something went through, it says so instead of having the AI do it again, so nothing gets clicked or sent twice.
- **The safety rules are now the same on all three systems**: risky actions that only one system used to block are now blocked everywhere.
- **Reworked under the hood**: the code the three systems share is now a single copy. You'll hardly notice a difference in use.

If you only use SeeU through an AI client, just quit the client completely after updating and open it again. If you call SeeU from your own code, see "Before you upgrade" at the end.

### Online sheets and documents

Sheets and documents in Feishu, Tencent, Google and Kingsoft (WPS), Feishu Base, Tencent smart sheets, Notion (including its databases) and Yuque can be created, written, edited and deleted in the background, without your mouse and without bringing the browser to the front. Safari works, and so does Chrome with the extension.

- **Reads a whole sheet or document at once**: rows off the screen are included, and data separated by blank rows is read in full. Reading only the selection works too. Your clipboard isn't touched.
- **Everyday editing in sheets**: jump to a cell, select a range, write several rows and columns at once, enter formulas, make text bold, insert rows and columns, merge cells, insert charts, clear a range. Works in Google, Tencent, Feishu and Kingsoft.
  - Feishu is filled cell by cell, at most 60 cells per call. SeeU checks the position before each cell, and if it is ever wrong, it stops and says how far it got.
  - Tencent smart sheets take one cell at a time; given a block, they add columns by themselves.
- **Pictures**: tell the AI where the picture is, and SeeU hands it straight to the page with no file dialog. The picture is uploaded to that site, so SeeU only inserts the ones you name.
- **Comments**: other people can read comments, so the AI asks you before submitting.
- **Bold and headings in documents**: several lines typed at once become real paragraphs instead of being squeezed into one.
- **Notion databases can be filled in**: each cell is listed as "column name · row number"; adding rows and columns and editing cells all work.
- **No wiping a whole document by accident**: where the whole document is one big field (Yuque, Feishu), SeeU holds off if there is already content, and replaces everything only if you really want it to.
- **Clicking New no longer creates two files**: browsers often block the new tab the page wants to open, although the file already exists, so the AI used to click again and create another one. Now SeeU opens the file that was created.
- **The background browser on Windows and Linux can read and write like this too**: sign in there first. On Windows every service was tested with real accounts; on Linux, the main uses of sheets and docs from all six were tested with real accounts too; Tencent smart sheets and Notion databases haven't been tried there yet.

### More browsers and apps

- **Firefox works** (Mac): it has its own extension; tell the AI "install SeeU's Firefox extension". Then click Add in the prompt Firefox shows. Needs Firefox 140 or later.
- **Edge and Brave tested with real accounts** (Mac): they use the same extension as Chrome. Allowing a site takes two clicks: one in SeeU's small window, one in the box the browser shows.
- **WeChat for Mac: view, click, type and send**: Recall and Quote in the right-click menu work too. WeChat comes to the front when the menu opens; SeeU waits until you pause, clicks, and switches straight back to the window you were in.
- **WeChat for Windows: view, click, type and send too**: WeChat sometimes jumps to the front for a moment when SeeU types or clicks, and SeeU switches straight back to the window you were in. Emoji can't be typed in the background; SeeU says which ones were left out.
- **Right-click menus on web pages work**: delete and rename in document lists, for example. Buttons that only appear when the mouse moves over them can be brought up too.
- **Buttons that only accept a real person's click now respond**: if a click does nothing and is repeated, SeeU switches to a click the browser treats as real, without using your mouse wherever possible.
- **The Gemini app can be clicked in the background** (Mac): buttons that didn't respond used to need your mouse.
- **Apps with only an always-on-top window work** (Mac): such as WeChat DevTools with only its simulator window open.
- **The Chrome extension has a new look, and English** (Mac): each site gets a small card showing whether it works or still needs you to click Allow. Removing a site takes two clicks, so it can't happen by accident.
- **Install into the GitHub Copilot app from GitHub's MCP marketplace, even without SeeU installed** (Mac): with uv and Node.js in place, SeeU is downloaded the first time it starts.

### Steadier and safer

- **The same safety rules on all three systems**: SeeU doesn't type into bank-card or security-code fields; doesn't type commands that raise privileges where text can run as a command; doesn't type commands that delete the whole user folder or system folders; doesn't click menus like Sign Out or Empty Recycle Bin; and doesn't touch a window when it can't tell which program it belongs to.
- **Something already sent that got no answer is no longer called a failure**: the AI would redo it, clicking or sending twice. Now SeeU says it may already have gone through and to look first.
- **Windows that can't be captured are named as such**: some programs turn on the system's screenshot protection, so their windows come out black. SeeU recognises this and says the window can't be viewed; it doesn't try to get around it.
- **Long text asks before borrowing your keyboard**: when background typing doesn't go in and your keyboard would have to type more than 100 characters, SeeU stops and asks first.
- **Keys no longer land in the wrong place** (Mac): if SeeU can't confirm the cursor got into the field, or the tab to press in isn't the front one, it doesn't press.
- **Typing in Safari is more reliable** (Mac): after you close a window and open a new one, text typed in the background still gets in; and after you open the same page in two windows and close one, SeeU no longer says it can't tell them apart.
- **Buttons that open a menu are no longer clicked twice, closing it again** (Mac).
- **The same action isn't done twice** (Mac): when a button press worked but macOS reported an error, or the app was busy and its field couldn't be read, SeeU no longer clicks or types again.
- **The renamed permission page is recognized** (Mac): macOS 27.3 renamed the Accessibility page; SeeU still recognizes it and never clicks there for you, and when a permission is missing it explains how to add it on the new page.
- **The site allow list is harder to break**: if the list file is damaged, no site is allowed, the original list isn't overwritten, and the permissions you gave in the browser aren't taken back.
- **No clicking around while the browser asks for a permission** (Mac): SeeU stops and tells you which site is asking, and you decide.
- **The floating badge no longer lingers over small things** (Mac): small failures the AI can carry on from by itself no longer show "stuck".

### Small fixes

- **Windows / Linux**: the AI can change settings and manage the site list for you; changes it tries without asking you are blocked; unknown modifier keys are no longer silently dropped.
- **Linux**: a stale number now says to look again first; English messages no longer contain Chinese; the background browser no longer fails to open pages when the computer signs in automatically (found on Debian; if you signed in to sites there before and pages still don't open, unlock the system keyring first).
- **Mac**: ⌘A that didn't really select everything is no longer reported as done; a web page that fails to open is reported as a failure; when text doesn't go into a field, SeeU tries once more in the background before borrowing the keyboard.
- **Code editors**: in Kiro, Qoder, CodeBuddy, Positron and Void, multi-line typing uses plain Return for new lines, so the current line isn't sent to the terminal.
- **Fuller page lists**: small windows embedded in the page and options in pop-up panels are listed; icon buttons without text show the icon's name; buttons inside web tables are no longer listed twice (Mac).
- **Other**: several waits now have a limit, so nothing hangs forever; bad characters from a client no longer break SeeU; viewing settings in the terminal shows what is actually in effect; the one-click incident report records every browser.

### Before you upgrade

- **The Chrome extension updates itself**: the first time SeeU uses the extension after you upgrade, it has the extension reload itself and switch to the new version, with nothing for you to do. If that doesn't work, SeeU reminds you: open the extensions page (chrome://extensions in Chrome, edge://extensions in Edge), find SeeU and click "Reload".
- **Some results changed**:
  - A tap was already sent in the background and borrowing the mouse couldn't get a turn: was `busy`, now `ineffective` with `code: busy_after_try` (Mac tap and drag). Look at the screen before deciding; don't simply retry.
  - Adding a site or changing a setting without asking you first: was `failed`, now `refused` (Windows / Linux).
  - Unknown modifier keys: were silently dropped and the key pressed anyway, now `refused` (Windows).
  - The site allow-list file can't be read: no site is allowed; adding / removing a site says the list can't be read (instead of overwriting it), and listing sites says the list can't be read instead of showing an empty list.
  - ⌘A through the menu's Select All that didn't actually select the text, and a web button click after which the page couldn't be read: were `delivered`, now `unverified`.
  - Tapping into a field before pressing a key, when SeeU can't confirm the cursor got in, or the tab to press in isn't the front one: the key is not pressed. The latter reports `refused` with `code: background_tab`.
  - Typing into a web field by number on a canvas-based spreadsheet (Feishu Sheets, Tencent Docs and the like) or into a hidden field (web code editors like vscode.dev): was `delivered`, now `unverified` (with the right way to do it). Page listings have a new `placeholder` item (the "click here to start typing" line next to an editor).
  - Background typing didn't go in and the real keyboard would have to type more than 100 characters: SeeU asks you first even when borrow-mouse is on, reporting `ask_user` with `code: long_text`; once you agree, repeat with `allow_real`.
- **Result fields are now the same everywhere**: on Windows / Linux the separate `how` field is merged into `note`; typing with Enter always adds a line `return key: pressed / NOT pressed — reason / failed — reason`; new `code` values are `real_off` (borrowing the mouse is turned off and the background route didn't work), `shot_untrusted` (the screenshot is out of date) and `other_desktop` (the window is on another desktop).
- **Mac `seeu_press` and `seeu_scroll` now accept `target`**: before, it was accepted but ignored.
- **Mac `seeu_type` on web pages works without `target`**: before, it said a number was required; now the key presses go to the tab showing in the browser (for canvas-drawn pages like Feishu Sheets, Google Docs and Tencent Docs; web code editors too), reported as `unverified`, with Return not pressed automatically; if the tab to type into isn't the front one it reports `refused` with `code: background_tab`, if the focus isn't in the page (e.g. it's in the address bar) `code: focus_not_in_page`, and if the browser has several windows `code: many_windows` (keep only the window you want to write in); if the browser is in front and you used the keyboard or mouse in the last few seconds it doesn't type, reporting `refused` with `code: user_busy`.
- **An action that was sent but got no answer now reports `unverified`, not `failed`**: this applies to taps, typing and key presses. Look before deciding; don't simply repeat it.
- **New tool `seeu_web_image`**: inserts a picture from the computer into a web page.
- **Typing a block of cells on a web page**: call `seeu_type` without `target`, with tabs between columns and newlines between rows. Read everything with `part: "body"` in `seeu_web_read`, or only the selection with `"selection"`. To write into a big field that already has content, use `mode: "append"` (add to the end) or `mode: "replace_all"` (replace everything); without it the result is `refused` with `code: has_content`.
- **`seeu_tap` has a new `button`**: `"right"` opens the page's own right-click menu, `"hover"` moves the pointer over an item.

## v1.9.6 (2026-12-10)

This release mainly fixes Windows typing and floating-window details: background typing on Windows no longer occasionally scrambles the order of characters, the floating window no longer shows a blank area when there's no picture, and Linux can connect Google Antigravity with one command.

- **Background typing on Windows no longer occasionally scrambles characters** (Windows): when typing into fields like the new Notepad, a character or two sometimes landed earlier than it should (e.g. 第二行 came out as 行第二) while SeeU still reported success. SeeU now waits for each character to be handled before sending the next; and when checking afterwards, if all the characters are there but not in the right order, it reports "unverified", says characters may have swapped, and holds back the Return it was asked to press.
- **Typing on Mac is checked for order too; Linux now says why** (Mac / Linux): on Mac, when checking after typing, if all the new characters are there but not in the right order, SeeU likewise reports "unverified", says characters may have swapped, and holds back the Return. On Linux this case already didn't count as typed; now the result says the characters may have swapped. On Mac, when an app like TextEdit or Notes auto-corrects a spelling (e.g. recieve to receive), SeeU recognises it, still counts the text as typed, and says which word was changed.
- **One-command setup supports Google Antigravity on Linux** (Linux): as on Mac and Windows, `python3 -m seeu install antigravity` (or `install auto` run inside Antigravity) writes to the settings file Antigravity actually reads.
- **No more blank floating window when there's no picture** (Mac): when the window being worked on was put away (e.g. an app closed to the menu bar, whose window still exists but isn't on any desktop), the floating window used to open as a large blank area; it now shows the text card (which step is running). That text card also had a bug of its own: it turned transparent right after appearing, leaving only the small badge on screen. That's fixed too.
- **The caption strip has some breathing room** (Mac): when watching the screen during a browser task, "Clicking" and the reason below it at the bottom of the picture were too close together; there's now a little more space between them.
- **Up to 12 task cursors, in 12 zodiac colors** (Mac / Windows / Linux): when several AIs use SeeU at once, each task gets its own coloured cursor on screen. There used to be at most 8, and a 9th task pushed out the one that had been idle longest; now there can be 12, and the palette has grown from 8 to 12 colours (Aries, Leo, Scorpio and Capricorn added), so 12 cursors on screen never share a colour. The Windows floating window lists up to 12 rows under "All tasks" too.
- **The README section "Use it in your own programs and scheduled tasks" is now "Open capability"**: it ends with a "What else it can do" table (long press, drag, menu bar, probe, web pages, iPhone Mirroring, with the systems each works on), linking to the instructions for the AI on each system for how to call them.
- **SKILL.md at the top of the repository now points the way by system**: it used to be a copy of the Mac instructions, which made SeeU look Mac-only; it now says which file to read on Mac, Windows and Linux. If you install with `npx skills add`, the AI reads the one for your system.
- **Working with web pages from your own programs is written the same way on Windows, Linux and Mac** (Windows / Linux): when your own program or scheduled task uses `seeu.web` to open, read, click or fill in pages, the three systems now take the same calls and return results in the same format, so the same code runs on any of them (on Windows and Linux it uses SeeU's own background browser). The old way of writing it still works.
- **`npx skills add` now works on Linux too** (Linux): it used to be Mac only.
- **Long press and drag from your own programs on Windows and Linux** (Windows / Linux): these used to work there only from the command line or through the AI's tools, and `seeu.long_press(...)` or `seeu.drag(...)` in a program reported that the action wasn't available yet; they now work the same way as on the Mac, and on Linux `seeu.menu(...)` clicks through the menu bar too.
- **The plugin version on Windows recovers when Python can't be found at startup** (Windows): some AI clients start SeeU's plugin with a very short program search path, which used to end in "Python not found"; SeeU now reads the paths registered in the system and adds them back when that happens.
- **A damaged settings file now means "ask" for borrowing the mouse** (Mac): on Mac, a settings file that couldn't be read (a missing bracket after a hand edit, say) used to count as no settings at all, which meant borrowing the mouse was "on"; now it counts as "ask", the same as on Windows and Linux, and files saved with a BOM are read correctly too.
- **Typing mistakes are caught even when the field already holds the same text** (Mac / Windows): if the field already contained "12345" and typing it again came out as "12435", or only half went in, the check used to be fooled by the text that was already there, reported success and pressed Return; now it looks only at the part that was just typed.
- **A character dropped in the middle is caught too** (Mac / Windows): on a very busy computer a character in the middle of the typed text could occasionally go missing ("abc123" arriving as "abc23"); the check only looked at the last few characters and the order, so it reported success. Now, if fewer characters went in than were typed, SeeU reports "partial" and doesn't press Return.
- **No more second click when the mouse can't be borrowed** (Windows): when a background click had already been sent and another task was holding the mouse, SeeU used to tell the AI just "busy, try again shortly", and the retry clicked again; now, as on Mac, it says the background click may already have worked and to take a look first.
- **Removing the setup no longer deletes an entry you changed yourself** (Mac): if you rewrote the seeu entry in a client's settings after setup, `uninstall` used to delete it anyway; now it only removes the entry the setup command wrote, and backs up the settings file first.
- **Setup and removal keep the settings file's permissions** (Linux): some AI clients make their settings file readable only by you (it may hold keys for other services); rewriting it used to make it readable by others too. SeeU now keeps the original permissions.
- **If the safety check itself fails, nothing is done** (Mac): should the safety module ever fail to load, SeeU used to skip the check and go ahead; now it refuses the step.
- **Minimum Windows version spelled out**: the Windows version needs Windows 10 version 1607 or later, or Windows 11 (the system features SeeU uses start at 1607; on Windows 10 only version 22H2 has been tested).

## v1.9.5 (2026-12-08)

This release is mostly about more AI clients and details: one-command setup for Google Antigravity, launchers are look-only on Windows and Linux too, and several web-wrapper clients can now be read in full.

- **Launchers and automation tools are look-only on Windows and Linux too** (Windows, Linux): on Windows PowerToys Run / Command Palette, Flow Launcher, Raycast, Listary, Wox, uTools, Quicker, AutoHotkey, AutoIt, Power Automate; on Linux KRunner, Ulauncher, Albert, rofi, wofi, AutoKey and the like can run commands directly (Return runs them, shut down, run scripts), so the AI can now only look at them; clicking, typing and keys are refused, same as on the Mac.
- **New README section "Use it in your own programs and scheduled tasks"**: how to call SeeU from the command line and Python, and what each exit code means.
- **Long names fit in the floating window**: the name column in each task row is wider, so Antigravity and DeepSeek are no longer cut off; on the Mac a name can show up to 12 letters (was 8), so the number of a second session (DeepSeek2, say) is visible too. MiniMax shows its full name as well.
- **One-command setup supports Google Antigravity** (Mac, Windows): say "install SeeU" in Antigravity and SeeU writes itself into the settings file Antigravity actually reads, instead of the wrong place. On Windows, Antigravity doesn't let terminal commands change its settings, so SeeU asks it to add the entry with its own file-editing tool; approve when it asks.
- **No background clicks in Antigravity (including the one inside the Gemini app), Kimi and Zhipu ZCode** (Mac): when a synthesized background click landed on something that switches pages, these AI clients' windows crashed to black. Controls that can be pressed directly are still pressed in the background; clicks by position now borrow the real mouse for a moment and give it back (with "borrow the mouse" off, it says it can't click). Windows doesn't have this problem and still clicks in the background.
- **MiniMax, DeepSeek, Kimi, Antigravity and ChatGPT can now be read in full** (Mac): these web-wrapper apps don't normally expose their controls, and tapping a text field doesn't change the screen, so SeeU used to decide the tap did nothing and borrow the real mouse to tap again. SeeU now asks these apps to expose their whole interface when it looks at them (buttons and fields get names and can be tapped by number), and when tapping a text field it first checks whether the cursor is already in it.
- **Line breaks in multi-line fields are visible on Windows and Linux**: SeeU's control list used to squash line breaks into spaces, so the AI thought two lines had been joined; they now show as ⏎. On Linux, pressing Return in a multi-line field now reports "inserted a line break" instead of "used the field's confirm action".
- **Each window gets its number when a program has several open** (Windows, Linux): when two windows had the same title (two "Untitled - Notepad", say), the AI only saw two identical titles and couldn't pick the one underneath; each window is now listed with its `#number`, which can be used to look at and operate the covered one.
- **"Open app in background" accepts program names** (Windows): names like `mspaint` and `calc` used to fail (it wanted "Paint" / "Calculator"); they now work.
- **Says so plainly when it's installed but not working**: if the AI says SeeU is installed but there are no SeeU tools after a restart, the check now starts by saying the client has never started SeeU as a tool (the settings most likely didn't take effect), instead of only reporting missing permissions.
- **Permission pages open one at a time**: System Settings shows one page at a time, so if two are missing, switch one on and check again to open the next.
- **Antigravity on Windows can open apps in the background too**: apps it opened itself often had no window; it now opens them through SeeU.
- **AI-driven installs open the permissions page** (Mac): when an AI client that one-command setup doesn't recognise (e.g. Antigravity) adds SeeU itself, it used to only list the missing permissions; now it's told to open that System Settings page. You still flip the switch yourself.
- **Mac command line explains missing arguments**: it used to print a long program error; now it says what's missing and exits with code 2.
- **Linux: program names in English messages no longer keep Chinese corner brackets**: some used to come out half-converted, like 「KeePassXC".

## v1.9.4 (2026-12-07)

This release is mostly about safety and polish: launchers and automation tools are now look-only, menu-bar apps can be operated, dropdowns and checkboxes on web pages are more reliable, and the Chrome extension has a new icon.

- **Launchers and automation tools are look-only** (Mac): Raycast, Alfred, LaunchBar, Spotlight, Keyboard Maestro, BetterTouchTool and Hammerspoon can run commands directly (empty the Trash, shut down, run scripts), so the AI can now only look at them; clicking, typing and keys are refused, just as careful as with terminals.
- **Menu-bar apps can be operated** (Mac): apps that aren't in the Dock (windows opened from a menu-bar icon, panels called up by a shortcut) used to be invisible to SeeU, and the AI said it couldn't find the app; now SeeU finds them and can look and act (except the launchers above). SeeU's own floating window is not among them, so the AI can't click it.
- **More reliable dropdowns and checkboxes on web pages** (all three systems): dropdowns can be picked through the Chrome extension too, with a reminder to reload it if it's an old version; the list from looking at a page shows the dropdown's options; custom-drawn checkboxes (as in webmail) are read again after ticking to confirm they're ticked; very large pages are no longer read twice in a row until the client times out; when a dropdown can't be picked, SeeU says what to do instead of always suggesting the allow list.
- **The floating window shows a reason while reading web pages too** (all three systems): the card's second line used to stay empty while the AI read a page; now it shows the reason the AI gave.
- **Automatic notes when Safari types a beat late** (Mac): in rare cases text arrived a beat late; SeeU now records the state at that moment so the cause can be found later (only the state, never what you type).
- **New Chrome extension icon**: the same purple cursor as the floating badge.
- **Complete Raycast instructions**: added the first step of installing the "Model Context Protocol Registry" extension from the Raycast Store.
- **What you need to do**: after updating, quit your AI client completely and reopen it. If you use the Chrome extension, click "Reload" for "SeeU Browser Helper" on the Extensions page (to get the new icon).

## v1.9.3 (2026-12-04)

This release is mostly about web pages: the AI can pick dropdowns, ticks boxes in a row faster, and no longer types into the wrong field in Safari. Also, SeeU follows your system language if you never chose one, and the floating window's reason matches the current step.

- **No more text landing in the wrong field in Safari** (Mac): on sites not on SeeU's allow list, filling a web form field by field could also overwrite the field filled before it (e.g. typing the description also replaced the name). Now the text goes only into the field you picked.
- **The AI can pick web dropdowns** (all three systems): dropdowns on web pages (such as "Category" in a form) used to be out of reach, so the AI had to ask you to pick; now it picks by the option's text, and lists the available options if there's no match. On sites not on SeeU's allow list it still can't, and says so.
- **Faster checking of several boxes in a row** (all three systems): when ticking checkboxes one after another on a web page (e.g. a list of emails), the AI used to have to look at the page again after every tick; now, as long as nothing on the page changed except the ticks, it can go straight on. If the page did change (e.g. a new button appeared), it still looks first so it doesn't click the wrong thing.
- **No language chosen? SeeU now follows your system** (all three systems): if you never picked a language in the settings (usual for plugin, uvx and pip installs), SeeU used to show Chinese; it now follows your system's preferred language — Chinese systems stay Chinese, others switch to English. To switch, just tell the AI "set SeeU's language to Chinese".
- **The floating window's reason now matches the current step** (all three systems): when the AI looks at the screen or reads a page, the card's second line used to keep the previous step's reason (e.g. still saying "submit the form" while checking the result); now it shows the reason the AI gave for this step (e.g. "check that it was submitted"), or stays empty if none was given. Looking at the screen still doesn't open the floating window if it isn't showing.
- **What you need to do**: after updating, quit your AI client completely and reopen it. If you use the Chrome extension, click "Reload" for "SeeU Browser Helper" on the Extensions page (extension updated to 0.1.2).

## v1.9.2 (2026-12-04)

This release is mostly about language: SeeU's text now follows your system language by default, and the English UI is complete. It also tells you how to install SeeU when it's missing, and the floating window is clearer.

- **Tells you how to install SeeU if it isn't there yet** (apps that start SeeU with npx, such as Raycast and Qwen): if you added SeeU in the app but SeeU itself wasn't installed on the computer, the app only showed "Connection closed" with no reason; now it still connects, and the first time the AI uses SeeU it passes you the setup steps.
- **Language follows your system by default** (all three systems): a new install of SeeU now shows its text in your system's preferred language — Chinese on a Chinese system, English otherwise (it used to be Chinese for everyone). Git installs that never changed "语言" (language) switch too when they update; to switch, just tell the AI "set SeeU's language to Chinese / English / follow the system" (or run `python3 -m seeu set language en`). Plugin, uvx and pip installs keep their current setting.
- **English UI filled in** (all three systems): with the language set to English, the reason and suggestion on the stuck card for web pages, the notice when a hidden browser is brought to the front, the I See expiry notice, the "evidence saved" notice, the question Windows asks before borrowing your mouse, and a few step names on Windows / Linux cards were still in Chinese; they are now in English. On Linux, the "I See expired" and "The AI did this for you" notices didn't show at all; now they do.
- **Clearer floating window** (Mac): it now shows up when SeeU presses buttons (e.g. in Calculator), which it used to skip; and when the whole app is hidden it shows which step is running instead of a blank window; after recovering from "stuck", the card shrinks back instead of leaving a big empty space.
- **What you need to do**: after updating, quit your AI client completely and reopen it.

## v1.9.1 (2026-12-03)

This release mostly cuts down on false blocks and missed key presses: on Windows, typing "sudo" is allowed in more places, and on the Mac ⌘ shortcuts land more reliably; SeeU also no longer runs a mix of old and new code while updating.

- **sudo is only blocked where it can run commands** (Windows): now the same as the Mac and Linux. A line like "sudo apt install …" in Notepad, Word or a chat box used to be refused; now it's only blocked in programs that can run commands, such as terminals, editors, AI clients and browsers. Other dangerous commands (like download-and-run) are still blocked everywhere.
- **⌘ shortcuts land more reliably** (Mac): for background shortcuts like ⌘A, ⌘C and ⌘Z, SeeU first looks for the matching item in the app's menus and clicks it, and only sends the key press if there isn't one. Separately, a background ⌘A in DeepSeek used to select nothing; it now selects the whole field's text directly, so select-all works. When an app is hidden, Select All in its menu is greyed out, so apps like TextEdit now select all the same way.
- **Dragging in iPhone Mirroring tries the background first** (Mac): dragging in Mirroring used to always borrow your mouse; now SeeU drags in the background first and only borrows the mouse if the screen didn't change (if borrowing is set to "ask me", it asks first).
- **No more mixing old and new code during updates** (all three systems): SeeU loads everything it needs as soon as it starts, so an update in the middle keeps using the version it started with until you reopen your AI client — no odd errors from half-old, half-new code.
- **Small improvements**: on Windows, the Chinese and English parts of the floating badge's "new version" line no longer sit at different heights; the description of "your own mouse pointer" in the settings file is now accurate (black by default on the Mac, white on Windows, follows the desktop theme on Linux); one spot of mixed Chinese and English in English results is fixed; newer macOS versions renamed the Accessibility and Screen Recording permissions in Chinese, and the Chinese hints and docs now give both names.
- **README**: the "SeeU or built-in Computer Use?" section now opens by spelling out how the two relate (Computer Use is the official, packaged tool; SeeU is both a tool and an open capability — not either-or, but working together and extending); point 7 now says it works with MCP, skills, several plugin marketplaces and many AI apps; and there's a new tenth point, "Your rules, your call": which sites it may touch, whether it may borrow your mouse, whether it checks for updates — you decide.
- **What you need to do**: after updating, quit your AI client completely and reopen it.

## v1.9.0 (2026-11-30)

This release can be installed with a single uvx line and works with Raycast; it also clears the backlog of known issues in one go: a batch of safety gaps closed, clicks into text fields twice as fast, and buttons that did get pressed are no longer reported as "can't verify".

- **Run it with uvx** (Mac, Windows): SeeU is now on PyPI, so writing `uvx seeu-computeruse@latest` in your client's MCP settings is enough — no need to download the repository first. For Claude on the Mac (desktop app, Claude Code), keep using the plugin: with uvx, macOS records the permissions on "uv", a general tool, and SeeU's check warns you not to grant them. Linux can't use this method.
- **Raycast** (Mac): run `python3 -m seeu install raycast` and fill in the steps it prints in Raycast (Raycast needs Pro; 7-day trial).
- **Hands off editors' built-in terminals** (Mac): in editors like VS Code, Cursor, Trae and Windsurf, no typing or key presses while the focus is in the built-in terminal (typing there could run any command). These editors normally don't tell SeeU where the focus is, so SeeU briefly turns on their accessibility to check and turns it back off within 15 seconds; the first check takes two or three seconds longer.
- **More safety gaps closed** (all three systems): with the browser in the background, Return is also checked against the allow list, and payment frames for bank cards and 3D Secure on web pages are recognized more reliably (Mac); the "Apple Account", "Transfer or Reset", "Startup Disk" and "Profiles" pages in System Settings are off limits, and "Sleep" in menus isn't clicked (Mac; Linux won't click "Suspend" either); verification-code and new-password fields count as hands-off fields (Windows, Linux); pasting into a password field from the right-click menu is blocked, and so are combinations with one extra key like Ctrl+Shift+Delete (Windows); Shift+Delete in file managers (permanent delete) and Alt+Tab are blocked (Linux); Shift+Delete is also blocked in editors like VS Code and JetBrains (in the file tree it deletes permanently; to cut a line in the editor, use Ctrl+X instead; Windows, Linux).
- **sudo is only blocked where it can run commands** (Mac, Linux): a line like "sudo apt install …" in a document or chat box used to be refused too; now it's only blocked in terminals, command boxes, Jupyter and the like.
- **Fewer wrong reports, fewer double presses**: when acting on a web page by number and the list is out of date, SeeU asks the AI to look first instead of clicking the same number in a new list (it may be something else now; all three systems); on the Mac, screens that move on their own, like carousels and videos, are no longer taken as "the click worked", when a button press barely changes the screen SeeU checks the text in the window and the button's state (pressing digits and equals on Calculator now reports success right away), after you close earlier tabs in Safari, SeeU still finds the tab it was using — and when it can't, it asks the AI to look at the tab list instead of guessing by position — and clicking a link that opens a new page now reports success; on Windows, a dialog or message box popping up after a click counts as success instead of being taken as no reaction and clicked again.
- **A bit faster** (Mac): clicking into a text field went from about 3.8 to about 1.7 seconds, and other clicks, typing and key presses are each a few tenths of a second faster. To avoid taking videos and animations as "the click worked", clicks verified by screenshot wait an extra 0.15 seconds.
- **Small improvements**: when an update is interrupted, the settings you hadn't touched are put back automatically, and the ones you changed afterwards keep your values (SeeU tells you which); iPhone Mirroring being in use no longer makes BlueStacks report busy; when the system is in secure input mode, the message names the app that turned it on; on the Mac, emoji and rare characters no longer get typed only halfway, short background scrolls now work, and apps inside folders like Adobe's or Setapp's can be opened in the background too; on Linux, when a background scroll hits the end, SeeU tries another scroll bar and then borrows the real scroll wheel; when the floating window or cursor can't start, SeeU no longer waits 3 seconds on every step (all three systems); on Windows the floating window exits by itself when idle; connecting from two windows at once, or installing dependencies at the same time, no longer overwrites each other's records; on unsupported systems SeeU says right away which systems it supports.
- **Two notes missing from v1.8.0**: on Windows, if Chrome is installed somewhere other than the default (like drive D), the web tools switch back from Edge to Chrome after updating, so sites you signed in to in that Edge profile need signing in again; if you installed the SeeU Chrome extension, click "Reload" for "SeeU 浏览器助手" (the SeeU extension) on Chrome's Extensions page (the extension is now 0.1.1).
- **What you need to do**: after updating, quit your AI client completely and reopen it. If you use the Chrome extension, reload it once on the Extensions page.

## v1.8.0 (2026-11-30)

This release adds new-version notices and Kilo Code support; it also went over all three systems end to end and closed a batch of safety gaps and error-prone spots.

- **New-version notice** (Mac, Windows, Linux): about once a day SeeU checks GitHub for a new version. It only asks for the latest version number and sends nothing about you. When there's a new one, the AI tells you; and when a task ends and the floating badge rests on your desktop, the badge shows you the update info — click it to see how to update. You can turn this off (not recommended: you might miss versions that fix bugs): tell the AI to "turn update check off", or run `python3 -m seeu set update-check off`.
- **Kilo Code** (Mac, Windows, Linux): `python3 -m seeu install kilo`, then in VS Code run "Kilo Code: Reload Config and Skills" once. Tested on all three systems.
- **Safety gaps closed** (all three systems): on Windows, Settings is off limits as a whole (its window title doesn't show whether the privacy or account page is open); on Linux, terminals embedded in apps like VS Code get no typing; in browsers, after Return moves to another page SeeU no longer types blindly into "the field from before" (it may now be a password field); on the Mac, more terminal apps (Termius, Wave and others) are on the hands-off list, System Settings is off limits as a whole when the system language is neither Chinese nor English, and Return on a dangerous button is blocked too.
- **Less in your way** (Windows, Linux): background key presses with Ctrl / Alt wait for you to stop if you're typing in the same app; when SeeU borrows your keyboard for a long piece of text and you switch away, it stops and tells the AI how much it typed.
- **Steadier floating badge** (Mac): fixed an occasional second screen stream when opening the floating window (the recording icon stayed on in the menu bar); positions are more accurate with several displays or after a resolution change; the multi-task island now shows over full-screen apps too.
- **Small improvements**: on Windows, Chrome / Edge is found even when a system variable is missing; fewer false "a password field may be open" warnings in apps built with web tech; clickable text on web pages (that only has a click effect) is in the numbered list; results for the AI no longer mix Chinese and English; no more spinning cursor when you click the floating badge; on the Mac, when the window the AI picked is covered by another window of the same app, buttons can still be pressed and text can be written straight into fields (no key presses, and the window isn't brought forward); on Linux the check says plainly that GNOME below 45 and X11 sessions aren't supported; on newer GNOME (48 and later) the cursor changes to a resize arrow again when you drag the floating window's edge.
- **What you need to do**: after updating, quit your AI client completely and reopen it. On the Mac this release rebuilds the SeeU helper app, so after updating, turn its permissions (Accessibility, Screen Recording) on again as prompted; on Linux the GNOME extension has a new version, so log out and back in once after updating.

## v1.7.0 (2026-11-27)

This release is mainly about connecting more AI clients: DeepSeek, Kimi and Zhipu ZCode are all tested and connected; along the way, the AI presses the wrong thing less often and borrows your mouse less.

- **DeepSeek, Kimi and Zhipu ZCode connected** (Mac / Windows; Kimi Code only tested on Mac so far): send them the "Install SeeU for me" line and they install it themselves. When SeeU can't tell which client it's in, it tells the AI directly to add SeeU to its own MCP settings, instead of having it come back to ask you which client to connect.
- **"Open apps in the background" in more clients** (Mac, Windows): it used to be Qwen only; now in DeepSeek, Kimi, Zhipu ZCode, Doubao and WorkBuddy / CodeBuddy, SeeU can also open apps in the background without switching away from the app you're using. It goes by brand, so other editions from the same maker (Work / Code and the like) count too. Tested with DeepSeek, Kimi Code (Mac) and ZCode.
- **Tells the AI what it pressed** (Mac, Windows, Linux): the result has one more line naming the control it hit (for example "minus"), so when the AI misreads a number it notices right away.
- **A click on a button presses that button** (Mac, Windows): when a click by position lands right on a button, it's treated as pressing that button. If the screen barely changes after the press (for example pressing Clear when the calculator shows 0), SeeU goes by the button's response and no longer borrows your mouse to press it again, so nothing gets pressed twice; clicking a button by number works the same way. On the Mac it presses in the background; on Windows it first clicks once in the background, and if that has no effect, borrows the foreground for one press, and stops there.
- **Opens the settings page during the check** (Mac): once connected, when the AI runs the check, SeeU opens the System Settings page for any missing permission (when you check in a terminal yourself, add `--open`); the instructions name the actual program that needs the permission (for example DeepSeek Harness) instead of a vague "Terminal / Claude". You still flip the switch yourself.
- **Recognizes the program running SeeU more reliably** (Mac): some clients (ZCode, for example) rename their own process, so SeeU didn't recognize it as the program running SeeU, and the AI could see its own window; now it's blocked as it should be. Clicking or long-pressing it is blocked up front too, and a blocked result no longer says "where the click landed".
- **More polite when borrowing your things** (Mac, Windows): before Windows borrows the foreground for one press, it waits until you've stopped (about 3 seconds at most); while borrowing the foreground, the cursor keeps its color and gets " · borrowing focus" added to its name, and orange is kept for when it borrows your real mouse or keyboard. On the Mac, when it borrows your keyboard to type, the badge says "Using your keyboard".
- **A few small improvements**: on Windows without Chrome, the web tools use Edge instead (with a separate profile, so installing Chrome later won't interfere; SeeU's Edge no longer signs in to your Microsoft account automatically or turns on sync); in the island, DeepSeek, Kimi, ZCode and Claude show up under their own names (instead of things like dshmcp, KimiCo, zcodec, locala); whether each step was done in the background, by borrowing the foreground or by borrowing your mouse is written to the local log, so problems are easier to track down.
- **What you need to do**: after updating, fully quit your AI client and open it again.

**Thanks** : ＠WangJL ＠ZhangM ＠DengXG ＠HaoZSL ＠Pigeon ＠A股匿名韭菜一枚 (contributors to this release · in no particular order)

## v1.6.3 (2026-11-26)

A small update: AI clients are now told which tools only look and which can change things, and SeeU is listed on the ModelScope MCP Plaza and the official MCP Registry.

- **Tools say whether they only look or can change things** (Mac, Windows, Linux): the tools that only look (check, see the screen, read a page) and the ones that may change content (click, type, press keys, click menus) are now marked for your AI client. Some clients will ask you first before the second kind.
- **Listed on the ModelScope MCP Plaza and the official MCP Registry**: SeeU can now be found on ModelScope and in the official MCP Registry. The README has a standard config block for clients that only accept that form (Mac / Windows).
- **No more internal markers in messages**: a few check results and messages to the AI carried dates and codes from development; they're gone now, and the meaning is unchanged.
- **What you need to do**: after updating, fully quit your AI client and open it again.

## v1.6.2 (2026-11-26)

A safety fix release: password fields in Safari are caught while Safari is in the background, apps like VS Code no longer get text typed into another window or typed twice, and the iPhone Mirroring window no longer drifts with your mouse.

- **Safari password fields are caught in the background** (Mac): when Safari wasn't in front, SeeU couldn't tell the cursor was in a password field and typed or pressed keys into it anyway. Now it recognizes the field and refuses to type or press keys there, asking you to do it yourself. Chrome was already covered; it gets the same extra check too.
- **Apps like VS Code don't get text in another window** (Mac): right after VS Code opened with two windows, text could go into the window you didn't name. SeeU now checks first and doesn't type if it's the wrong one, asking the AI to tap there first.
- **Apps like VS Code don't get text twice** (Mac): their text boxes can't be read, so text that did go in looked like it didn't, and SeeU typed it again with your keyboard, leaving it twice. Now it checks the text on screen instead; if it can't tell, the AI looks first instead of retyping. Apps whose text boxes can be read, like Slack, work as before.
- **No typing into password prompts in VS Code-style editors** (Mac): when VS Code, Cursor or Trae showed a password or token prompt in the background, SeeU didn't recognize it and typed into it anyway. Now it recognizes it from the text on screen and won't type or press keys there, asking you to do it yourself. In other apps, seeing words like "password" makes SeeU remind the AI to look first.
- **One more password check right before typing** (Mac): if SeeU has to wait for another task to finish typing, or for you to stop typing, the cursor may move into a password field meanwhile; now it checks again right before it starts.
- **The iPhone Mirroring window doesn't follow your mouse** (Mac): after a background tap in Mirroring, the window sometimes moved along with your mouse. Not anymore.
- **Windows without a name can take keys and text** (Mac): some apps' windows have no readable title, and SeeU used to refuse them all. Now it goes ahead when it can tell which window it is, and still refuses when unsure.
- **Stops sooner when an app hangs** (Mac): pressing a key in a named window of a hung app used to take ten-odd seconds to report an error. Now it says "the app may be hung" in two or three seconds, and no longer suggests the AI force it through another way.
- **The floating window's hour only restarts when you touch it** (Windows, Linux): when the floating window was expanded because of a stuck step, the program changing what it shows also restarted the 1-hour countdown. Now only your mouse does, same as on the Mac.
- **Linux updates no longer turn on the Extensions master switch**: if you turned off the master switch in the Extensions app, updating SeeU used to turn it back on, enabling your other extensions too. Now updates leave it alone and just remind you. To use SeeU, turn the switch on yourself or run check --fix (that does turn it on, and tells you your other extensions will be enabled too).
- **What you need to do**: quit the AI app completely and reopen it after updating.

## v1.6.1 (2026-11-26)

Small fixes: key presses are no longer misreported as "no effect", SeeU tells you what to do when it needs your mouse and keyboard, touching a stuck floating window restarts its timer, the Linux helper can be turned back on after being disabled, and several hints are more accurate.

- **Key presses aren't misreported** (Mac): pressing one letter or Return in a large window changes too little of the picture, so SeeU reported no effect and the AI might press again (typing it twice, sending twice). SeeU now also compares the text, cursor and window: a change means success; when it can't tell, it says so and the AI looks first.
- **Keys don't land in another window** (Mac): with several windows of one app open, a key meant for one window could go to another. SeeU now checks that the focus is in that window and otherwise doesn't press, asking the AI to tap there first (typing already had this check). Browsers too, so ⌘W doesn't close the wrong window. It also doesn't press when the app is frozen and its windows can't be read; when two windows have exactly the same size and position, it tells them apart by title.
- **More careful Return after typing** (Mac): before pressing Return after typing, SeeU checks that the cursor hasn't jumped to a password field and, when a window was specified, that it's still in that window; otherwise it only types, doesn't press Return, and tells the AI so.
- **Clear words when it can't borrow the mouse and keyboard**: when the window is on another desktop or you're using the computer, the AI used to get only "refused". Now it gets a sentence it can pass on to you: move the window or let go first, then reply "ready".
- **Touching a stuck window restarts the hour**: hovering, moving, clicking or dragging on the expanded floating window restarts the 1-hour countdown on all three systems; a mouse left still on it doesn't count.
- **Safari setting directions fixed** (Mac): "Allow JavaScript from Apple Events" is under Settings → Developer in newer Safari, not the Develop menu.
- **The Linux helper can be turned back on**: if the helper had been turned off in Extensions, reinstalling didn't enable it, and SeeU wrongly said the screen was locked. Now check --fix turns it back on without logging in again. Right after a first install, it says you need to log in again instead of saying the screen is locked.
- **More accurate hints on Linux**: in the Activities overview it now says to press Esc, separate from password prompts; the English hints about the helper no longer mix in Chinese.
- **BlueStacks isn't mistaken** (Mac): with only its disk cleanup helper running, that used to be taken for BlueStacks.
- **Tested devices**: the docs now say how far a physical Intel Mac and a physical Windows 11 x64 PC have been tested.
- **What you need to do**: quit the AI app completely and reopen it after updating. No need to reinstall the Linux helper.

## v1.6.0 (2026-11-24)

SeeU can now be installed as a plugin: one command in Claude Code or Codex, and it fetches what it needs the first time you use it. We also went through the code for all three systems and fixed a batch of places where it could click or type in the wrong spot or click twice, and filled a few gaps in the safety rules.

- **Plugin**: in Claude Code type `/plugin install seeu --marketplace Mr-Bingoo/seeu-computeruse`; in Codex add the marketplace and install from a terminal (commands under "Install" in the README). Start a new conversation and it works — no download or connect step. The first time you use it, SeeU installs its Python libraries in the background (Mac / Windows); during those minute or two the tools answer "getting ready". Settings now live in your own user folder, so plugin updates won't wipe them; settings from an older git install are carried over automatically.
- **Finds apps on a Mac set to Chinese**: with the system language set to Chinese, names like 「文本编辑」「Safari浏览器」「iPhone镜像」weren't recognized, and the English names didn't work either; now both are recognized.
- **Steadier library install on the Mac**: the system's Python 3.9 picked a newer pyobjc that won't install; the install now pins versions that do and only uses prebuilt packages (no compiling on your Mac), and the check no longer says "all set" when libraries are missing. If you have another Python (Homebrew, pyenv, conda…), connecting now uses the system one automatically, and the check tells you if you ran it with the wrong one.
- **Typing no longer crashes SeeU on Mac**: on an Intel Mac virtual machine running macOS 14, the first background typing made SeeU quit unexpectedly and the AI lost all its tools. The cause is found and fixed, and it works on that virtual machine now.
- **I See only turns on with your own click** (Mac): a simulated click from another program could turn on I See on the floating badge; now only a real mouse click counts (Windows and Linux already worked this way; one gap there is closed too).
- **Multi-line text isn't sent early**: line breaks in the text were typed as Return, so in chat boxes where Return sends (WeChat, Slack…) the first line went out on its own. Line breaks are now Shift+Return, which still starts a new line in editors; in VS Code, Jupyter and spreadsheets (Excel, Numbers…), where Shift+Return means something else (run code, move up a cell), they stay Return.
- **No more double clicks**: for radio buttons and checkboxes, where the screen barely changes, SeeU couldn't tell the click worked and clicked again with the real mouse (a checkbox ended up checked and unchecked). It now reads whether the control is selected. And when the action went through but checking it afterwards failed, it no longer does it again (Windows).
- **Won't click into another window of the same program** (Windows): with two windows of one program open, if the AI looked at one and you then clicked the other, clicking by number went into yours. Now it asks to look again first.
- **Correct screenshots with display scaling on Linux**: at 125%, 200% and similar scaling, the window screenshot given to the AI only covered a corner and mixed in other windows, and clicking by screenshot position was off. It now captures the whole window, and sharper.
- **A few wrong clicks and keys fixed on Linux**: clicking by number after the window moved now follows the new position; before pressing Return with the real keyboard after typing, SeeU checks the cursor is still in that field; clicking by screenshot position no longer drifts when part of the window is off screen.
- **Safety rules filled in**: buttons and menu items named "Empty Trash / Recycle Bin", "Shut Down" or "Log Out" aren't clicked (before, only the shortcuts and the menu bar were blocked); on Windows the Start menu and taskbar search box are off-limits, only the path of an existing folder is typed into the File Explorer address bar, and nothing happens while the screen is locked; on Linux an extra modifier key no longer slips a dangerous shortcut through; no dragging in browsers; text from a web page's error isn't passed to the AI as if SeeU said it; and if the page moved to a site outside the allow list after the AI looked at it, clicking or typing by number checks again first.
- **The floating window no longer closes by itself when SeeU is stuck**: when SeeU gets stuck on a web page, the window opens and says why. It used to go away after a minute or two, so you missed it if you weren't at the computer. Now it stays open until you collapse it or the AI carries on, for up to 1 hour.
- **The floating badge no longer gets stuck on screen** (Linux): if the program drawing it quit unexpectedly, its last frame stayed on screen; it now hides itself within ten seconds.
- **The floating window starts on older macOS too**: it used the Liquid Glass look that only exists from macOS 26, so on older systems it didn't start at all; without it, it now uses a dark background.
- **What you need to do**: for the plugin, follow "Install" in the README. If you installed with git, fully quit your AI client after updating and reopen it. On Linux the update installs a new GNOME extension, so log out and back in once.

## v1.5.1 (2026-11-22)

The Linux preview has now been tested on Fedora and Debian, the floating badge works on the newest GNOME again, and the docs spell out what Linux needs and which AI clients it supports.

- **Tested on Fedora and Debian**: a fresh install and the full test run on Fedora 40, 43 and 45 and Debian 13 (GNOME 46, 49, 51 and 48). The minimum is now stated: GNOME 45 or later (roughly Ubuntu 24.04+, Fedora 39+, Debian 13+).
- **Works on the newest GNOME (51, used by Fedora 45)**: SeeU's GNOME extension didn't work there — no floating badge or glow, and after borrowing the mouse the pointer wasn't put back. It now works on both older and newer GNOME.
- **The screenshot permission sticks on the first check**: the check used to wait only 6 seconds, so if you didn't click "Allow" in time the dialog stayed open, the click didn't count, and it popped up again next time; now the first check tells you first and waits for you (up to 2 minutes).
- **The light icon matches the Mac** (Windows, Linux): the four corners of the light icon on the floating badge used to be square; they're now rounded, as on the Mac.
- **The floating badge follows light / dark mode on older GNOME (45, 46)**: on these versions it was always dark, even with the system in light mode; it now matches the system setting.
- **Install hints match your system**: the install commands shown by the check, text recognition and the "no browser found" message used to be Ubuntu's; Fedora now gets dnf and Debian gets apt.
- **The check also looks for the Pillow image library**: Debian doesn't install it by default, and without it the AI gets no screenshot when it looks at a window; the check now tells you it's missing and how to install it.
- **App names in your system's language**: some app names used to show up in another language (on Fedora, Text Editor appeared in Kabyle).
- **Clean removal on Linux**: once every AI client connected with the one-step install is removed, the GNOME extension is removed too (if you connected another client by hand, run check --fix to put it back).
- **Docs**: they now say which AI clients Linux supports (Claude Code, Codex, Cursor, VS Code; the others have no Linux version), which system packages to install (apt on Ubuntu / Debian, dnf on Fedora), and that web pages need Chromium or Chrome first.
- **What you need to do**: on the Mac and Windows, as before, quit the AI client completely and reopen it after updating. On Linux the new extension is installed for you during the update; log out and back in once. On Debian without Pillow, install it with the command the check gives you.

## v1.5.0 (2026-11-21)

The Linux preview is here: on GNOME desktops such as Ubuntu, the AI can now look at windows, press buttons and type into fields in the background, without getting in your way.

- **Linux preview**: for the GNOME desktop (Wayland, Ubuntu's default) with Python 3.10 or newer; tested on Ubuntu 26.04, both x64 and ARM. It can look at windows (screenshot + numbered list), press buttons by number in the background, type Chinese and English into fields, scroll, pick menu items, long-press, drag and read text from screenshots; web pages go through SeeU's own background browser (Chromium or Chrome). What can't be done in the background (clicking by screen position, input fields in VS Code, emulators) borrows your mouse and keyboard for a few seconds, under the same "borrow mouse" setting as on the Mac and Windows. If the computer doesn't meet these requirements, the connect step says so up front.
- **Visible on Linux too**: the proxy cursor, the floating badge (opens into a card and the island, with I See and the live view), the glow around the screen while borrowing, and toasts look the same as on the Mac; several conversations still queue, each with its own cursor.
- **Extra care on Linux**: nothing happens while the screen is locked; your mouse and keyboard aren't borrowed while a system dialog (password, authorization) is open; with several same-named windows of one app open, text never goes into a window the AI didn't look at; an editor's "Run" menu, which runs the file as a program, is never clicked; terminals embedded in apps aren't touched; your own browser is look-only (web pages always go through the background browser, so the allow list can't be bypassed).
- **Hand the link to an AI to install**: works on Linux too; tested with Codex in the ChatGPT desktop app, which downloaded, installed and connected SeeU by itself following the README. One-step setup covers Claude Code, Codex, Cursor and VS Code.
- **Understands a miscopied window name** (Windows, Linux): with several windows of one app open, an AI sometimes copied the instructions' "App「window title」" literally as "App" and the window wasn't found; now SeeU just matches the title, and the instructions use real names as examples.
- **Docs**: the README, "What is SeeU" and the diagrams now cover Linux; "What is SeeU" has a new "Splits itself · several tasks in parallel" section.
- **What you need to do**: on the Mac and Windows, after updating, quit the AI client completely and open it again. On Linux, install it the first time as the README's "Install" section says, then log out and back in once.

## v1.4.2 (2026-11-18)

On Windows, windows on another virtual desktop can now be read and typed into; the docs now fully explain how several sessions share SeeU.

- **Windows on another virtual desktop can be read and filled in**: once a window was on another virtual desktop, SeeU could only read its frame controls, not the text or the input fields, so the AI had to ask you to switch over. Now SeeU also asks the parts inside the window directly. Tested with the classic Notepad on Windows 10 and the new Notepad on Windows 11: the text can be read and typed into a field by its number, and you aren't switched over. If an app still can't be read fully, the AI is told, as before, to ask you to switch over or move the window here.
- **Docs cover several sessions**: "What is SeeU" has a new "Several conversations in parallel" section explaining how sessions take turns; the business diagram's "Several tasks at once" part is filled in too.
- **What you need to do**: after updating, quit the AI client completely and open it again.

## v1.4.1 (2026-11-17)

A few improvements: browsers work on another desktop too, and several sessions sharing SeeU take turns more smoothly and reliably.

- **Browsers can be read and filled in on another desktop** (Mac): without the browser switch or the extension, a Safari or Chrome window used to vanish from SeeU's view once it was on another desktop, and if another window of the same browser was open on the current desktop, SeeU could read that one instead. Now it goes straight to the window you're using, so it can read and fill in pages on another desktop too. (A minimized window can be read, but typing doesn't go in.)
- **A blocked step lets go right away** (Mac and Windows): when SeeU blocks a session's step and nothing was done, that session no longer keeps the app, so the next session in line doesn't wait a few seconds for nothing.
- **Long typing isn't cut into** (Mac and Windows): a step that took more than two minutes used to be treated as stuck, and another session could cut in; now it keeps reporting "still working" while it works (up to 10 minutes).
- **SeeU's own browser on Windows queues typing and keys too**: as on the Mac, only one session at a time types or presses Enter in the same browser.
- **Waiting before borrowing the mouse no longer fakes a success** (Mac and Windows): if the step that borrows your mouse first waited for another session or for you to stop, it used to compare against the picture from before the wait, so a screen that changed by itself counted as a successful click; now it takes a fresh picture after the wait.
- **What you need to do**: after updating, quit the AI client completely and open it again.

## v1.4.0 (2026-11-17)

Several sessions in the same AI client can now use SeeU at the same time: one at a time per app, the others wait in line; each session gets its own cursor, and text no longer lands in the wrong window. (Different AI clients open at once queue the same way, tested with Claude + Codex; sub-agents inside one session count as one and don't queue against each other.)

- **Several sessions at once take turns** (Mac and Windows): only one session's AI acts in an app at a time (on Windows, in a window), and it keeps the app for a few seconds for its next step; other sessions wait in line for up to 30 seconds, and if their turn doesn't come they're told "busy, try again shortly" instead of cutting in. Borrowing your mouse and keyboard also takes turns between sessions.
- **One cursor per session**: each cursor shows which session it is (Claude, Claude2…) in its own color; one that's waiting dozes off (Zz) and fades. Open the badge and the island shows who's waiting too.
- **Text no longer lands in the wrong window** (Mac): with two windows of the same app and two sessions typing, text could end up in the other window; now SeeU checks the field is in the target window first and doesn't type if it isn't.
- **No cutting in**: if another session clicked in the same app after an AI's last step and that AI then types or presses keys without naming a field, SeeU skips it and asks the AI to name the field (SeeU then clicks the field and types in one go, with no one cutting in). After waiting several seconds in line, it also won't click at the old position if the window moved or changed.
- **What you need to do**: after updating, quit your AI client completely and reopen it so the new rules take effect. To turn queueing off, set the environment variable `SEEU_NO_SCHED=1`.

## v1.3.0 (2026-11-16)

Only you can turn on I See, and now it's much harder to get around; and when the AI points inside a dialog, SeeU can borrow your mouse to click there.

- **Borrowing the mouse inside a dialog** (Mac): before, whenever the target app showed a dialog or sheet, SeeU never borrowed your mouse to click. Now it does when the AI is pointing inside that dialog and the dialog was already there when the AI last looked at the screen; a popup that appears afterwards, or a click outside the dialog, is still refused.
- **Only you can turn on I See, for real this time** (Mac and Windows):
  - Editing the settings file to say "on" no longer counts; after I See is turned off or expires, copying the old "on" record back doesn't count either.
  - Turning it on from the Mac terminal now also asks you to press the letter shown on screen (same as Windows); the AI's command line can't answer it.
  - On Windows, the I See button on the floating window only accepts a click from your own mouse; simulated clicks from a program can't turn it on.
  - The environment variable `SEEU_ISEE=1` no longer turns it on (`=0` still forces it off).
- **Small fixes**: a mistyped number of hours after `isee on` no longer crashes, and a negative one no longer turns on something already expired; the `isee` commands on the Mac now speak English too; on Windows, adding sites to the allow list or changing settings from a terminal inside an editor or AI app now also needs your own words.
- **What you need to do**: after updating, quit your AI app completely and reopen it; if I See was on, turn it on again.

## v1.2.1 (2026-11-16)

Two small fixes after v1.2.0, plus a few plainer wordings in the README.

- **The floating badge sometimes didn't show** (Mac): after several AIs had used SeeU at once, the badge could stay hidden. Now when it should be showing but isn't on screen, SeeU puts it back and notes what happened, so the cause can be tracked down later.
- **The AI's instructions now say what to do on Windows**: the instructions file at the top of the repository only talked about the Mac, so an AI given the link on Windows might think SeeU can't be installed there. It now says up front that there is a Windows preview and which instructions to follow.
- **What you need to do**: nothing, just update.

## v1.2.0 (2026-11-16)

The Windows preview is here, and the Mac version is steadier too: when SeeU isn't confident about what's on screen it doesn't click blindly, it doesn't pull windows to the front lightly, and it doesn't casually switch you to another desktop.

- **Windows preview**: SeeU now runs on Windows 10 / 11 with the everyday things in place: look at windows, click, type, press keys, scroll, long-press and drag in the background; web pages go through SeeU's background browser (Chrome or Edge); a floating badge, a proxy cursor and small banners show what the AI is doing. One-step setup for Claude, Codex, Cursor, Trae and VS Code (WorkBuddy and Doubao can be added by hand), with the interface in Chinese or English. It has a few things fewer than the Mac version; see the [README](README.en.md) for setup and what's missing.
- **More careful on Windows when the picture can't be trusted** (Windows): when the machine is busy, the window is covered or it sits on another virtual desktop, the screenshot SeeU gets may be out of date. SeeU then won't tap by a position on that screenshot; it taps the control instead, or asks the AI to look again. After pressing an arrow key it checks the cursor really moved; if the text reads back unchanged after typing, it doesn't report success and doesn't press Enter for you; and for apps whose controls can't be read (Trae, Doubao) it falls back to reading text from the screenshot.
- **No more tapping on an old picture on the Mac either** (Mac): for apps like VS Code, when the window is covered, on another desktop, or the Mac is locked, the screenshot is out of date. SeeU then won't tap by a position on that screenshot; it uses another way instead, or asks you to uncover the window.
- **Won't switch you to another desktop** (Mac): when SeeU needs to borrow your mouse but the window is on another desktop, it doesn't borrow it; it asks you to switch there or move the window here.
- **Before tapping by number, SeeU checks the control is still there** (Mac and Windows): after the AI looked at the screen once, tapping by number used the position recorded at that moment, so if a list scrolled or a dialog appeared in between, the tap landed on something else. Now SeeU asks first: if the control is still there it is tapped at its current position; if it is gone nothing is tapped and the AI is told "the screen changed, look again". Picture-only targets with no controls (iPhone Mirroring, emulators) work as before for now.
- **Checkboxes are no longer clicked twice**: with the window in the background, SeeU sometimes couldn't see the screen change after clicking a checkbox or switch, tried another way and clicked again, which unticked it. It now reads the control's own state after the click and counts a change as success.
- **No more pulling a window to the front for nothing when a dialog is open** (Mac): when the target app has a dialog or sheet open, SeeU won't borrow your mouse to click in it. It used to bring that app to the front first and only then find it shouldn't click; now it checks first and leaves your windows alone.
- **Qwen works now, and Chinese app names are understood** (Mac and Windows): add Qwen by hand as the README's "Qwen" paragraph describes; in Qwen, SeeU can also open apps for it in the background, so you no longer click "Allow" each time. The Windows preview works with Qwen too (update Qwen until it has the "Work" page). When the AI writes a Chinese app name such as 「备忘录」 (Notes) or 「访达」 (Finder), SeeU finds the app on an English system too (and English names work on a Chinese system). Newer macOS renamed Accessibility to "Device Control and Data Access" in English; the permission hints now give both names.
- **I See on the command line on Windows too** (Windows): `python -m seeu isee on|off|status|report`. Only you can turn it on, by running it in a Windows cmd / PowerShell window and pressing the letter it shows; it refuses when an AI runs it, or when it runs in a terminal inside an editor or AI app.
- **What you need to do**: after updating, fully quit your AI client and open it again.

## v1.1.5 (2026-11-07)

Updating no longer stops because you changed a setting, and a few leftover edge cases from the last review are closed.

- **You can update after changing settings**: the settings file lives next to the code, so once you changed a setting (or clicked the I See button on the overlay), update stopped with "you have changed these files". When the settings file is the only change, update now goes ahead: your changed settings are kept, and options added by the new version get their defaults. If the update is interrupted (terminal closed, power lost), your settings aren't lost either — they are put back the next time you run update.
- **⚠️ This one update may still need a manual step**: the updater that runs is the old one already on your Mac. If it still says "You have changed these SeeU files" and the only file listed is the settings file (the old updater shows `seeu/设置.json` as `"seeu/\350\256\276\347\275\256.json"`), run `git stash`, `python3 -m seeu update`, `git stash pop` in the SeeU folder, in that order. After this release it's no longer needed.
- **Clicking "Paste" counts as pasting**: with the cursor in a password or verification-code field, only ⌘V and Paste in the menu bar were blocked; clicking an on-screen button named "Paste", or Paste / Cut / Undo in a context menu (by click, long-press or drag), got around it. Those are now refused too.
- **In browsers, no Return or Space while the focus is outside the page**: when the keyboard focus is on a toolbar button, an extension's popup, a browser settings page or a dialog the browser itself shows, those two keys would click the button for you (for example "Allow this site"). They are now refused; Esc and Tab still work. Inside pages and in the address bar nothing changes.
- **Password fields inside embedded frames are recognised**: in SeeU's own hidden Chrome, nothing was checked while the cursor was inside a frame embedded in the page. A frame from the same site is now looked into; one embedded from another site (common for payments and third-party sign-in, and its contents can't be inspected) is judged by its name and address — if it looks like sign-in, payment or verification, SeeU won't type or press keys into it. A frame with a plain name still isn't recognised, so there the rule relies on the AI.
- **Removing the Claude entry is more precise**: with no install record, both the "all projects" and the "this project" entries named seeu used to be deleted. Now only entries confirmed to point at this copy of SeeU are removed (both, if both do); if removal fails you're told so instead of seeing "removed".
- **Small fixes**: the downsized screenshot sent to the AI is no longer left in the system temp folder; Chinese file names in "you have changed these files" are no longer shown as escape sequences.
- **What you need to do**: fully quit your AI client and open it again after updating.

## v1.1.4 (2026-11-07)

Continuing the review from the last release: the remaining safety gaps are closed, and one long-standing problem is fixed — the I See button on the overlay didn't actually work.

- **The I See button works now**: since v1.1.0, to stop the AI from turning on I See for you, SeeU refuses an "on" command that looks like it came from an AI. But the overlay itself is often started by the SeeU inside your AI client, so your own click on the button was refused too — it lit up and went dark again. Now the one command sent by the overlay itself is accepted; the AI still can't turn it on from the command line.
- **No key presses or paste in password and verification-code fields**: only "type" was blocked before, so pressing keys one at a time, ⌘V, or Paste from the menu got around it. While the cursor is in such a field, character keys, Space, Return, Delete, cut, undo and paste are now refused; Tab, Esc, arrows and other shortcuts still work, so the field can be left. SeeU's own hidden Chrome used to refuse even Tab inside a password field; it now behaves the same way. In iPhone Mirroring and emulators SeeU can't tell what kind of field it is, so there this still relies on the AI.
- **Password fields on Chrome pages are really recognised now**: with your own Chrome in the background, SeeU couldn't read which field the cursor was in, so "never types into password or verification-code fields" didn't actually hold on Chrome pages. SeeU now asks Chrome to expose the page structure before checking; the first check takes about 2 seconds (same for Edge, Brave and other browsers on that engine). Inside apps built with Electron it still can't tell, so there the rule relies on the AI.
- **No long-press in browsers**: a long-press clicks by screen position, so it could act on pages outside the allow list and reach the extension icon in the toolbar. Things on a page are clicked by number anyway; long-press is now refused in browsers. iPhone Mirroring, emulators and ordinary apps are unaffected.
- **Script Editor, Automator and Shortcuts are off limits**: they can run scripts directly, same reasoning as terminals.
- **Uninstall only removes the entry SeeU added**: `python3 -m seeu remove <client>` used to delete any entry named seeu, which could be one you configured by hand or one added by another copy of SeeU. An entry with no install record that doesn't point at this copy is now left alone, and you're told how to remove it yourself.
- **What you need to do**: fully quit your AI client and open it again after updating.

## v1.1.3 (2026-11-06)

After v1.1.2 went out we reviewed everything once more. This release closes the safety gaps that review found, and corrects a few places where the docs promised too much.

- **Web tools no longer read other apps**: "read page" and "list tabs" didn't check their target, so they would also read the AI client running SeeU, or a password app built with web technology. They now accept browsers only, and go through the safety rules like every other action.
- **A browser under another name still follows the web rules**: writing Chrome with a window title, a bundle id or a process id used to bypass the allow list and the typing limits. It is now recognised as the browser first.
- **The Empty Trash menu item is blocked in more languages**: Simplified Chinese macOS uses a different wording from the one SeeU blocked, so it slipped through. Traditional Chinese and British English ("Empty Bin") are covered too.
- **Half an emoji no longer stops the service**: a truncated emoji in a page title or text made the SeeU service exit, after which every tool failed. It is now replaced with � and the reply goes through.
- **Scrolling in web pages goes the right way**: the tool description says negative means down, but pages scrolled up. Without the Apple-events switch or the extension, page scrolling used to simply fail; it now falls back to the background scroll wheel.
- **Long-press has a limit**: at most 10 seconds. A very large value used to hang the whole service.
- **OpenCV and numpy added to the install instructions**: screenshots and result checks need them, and they were missing. `python3 -m seeu check` now checks for both.
- **Docs made accurate**: the safety rules now separate what is hard-coded from the rules written for the AI. Not submitting, paying or sending messages for you belongs to the second kind; the code doesn't block it. In iPhone Mirroring and emulators SeeU can't recognise password fields, so that also relies on the AI there. The retry described in v1.1.1 ("taps the search box first") passed the wrong coordinates; that is fixed here and has been verified on a real device.
- **What you need to do**: fully quit your AI client and open it again after updating. Run `python3 -m seeu check` once; if it says the image libraries are missing, install them with the command it shows.

## v1.1.2 (2026-11-06)

This release mostly closes safety gaps, and fixes a few things that could go wrong.

- **Sites not on the allow list: ask first, then open**: SeeU used to open the page and then ask whether to add the site, by which time the page had already been visited with your login. It now asks first and opens only after you agree. With I See mode on it still opens directly.
- **Stricter allow list in the hidden Chrome**: in SeeU's own Chrome, pages that aren't on the list are not read, and no keys or text are sent to them. Your own browser is unchanged.
- **Dangerous shortcuts are blocked under any name**: shortcuts like Empty Trash used to slip through when delete was written as backspace or alt as option. They are all blocked now.
- **"Don't look, don't touch" filled in**: terminals, password apps and the privacy pages of System Settings are no longer even looked at; System Settings is blocked on another desktop too; nothing is typed while the cursor is in a verification-code field.
- **"Open a web page" only opens web pages**: browsers only, http / https URLs only. Local files (file://) can no longer be added to the allow list.
- **Return is pressed only after the text is verified**: if SeeU can't confirm the text went in, it doesn't press Return and tells the AI to look first.
- **More robust**: a text-recognition failure no longer takes the whole SeeU server down; a misspelled modifier key no longer leaves ⌘ held; typing more than 200 characters on a web page no longer falsely reports no effect; after starting a hidden browser the frontmost app is handed back to you; quitting the hidden Chrome only quits SeeU's own copy, not your Chrome or other apps.
- **Command line**: when an AI adds a site or changes borrow-mouse from the command line it must pass your reply (`--user-said`); typing the commands yourself is unaffected.
- **What you need to do**: after updating, quit your AI client completely and reopen it. If you used local files (file://) as test pages, serve them from a local address instead (e.g. `http://127.0.0.1:8000`).

## v1.1.1 (2026-11-06)

- **Less mouse-borrowing in iPhone Mirroring**: when tapping a text field only adds a cursor to the screen, SeeU used to treat it as a miss and borrow your mouse to tap again. It now looks for small changes around the tap, so it no longer borrows the mouse for nothing.
- **No more false "only partly typed" on long text**: text recognition sometimes misreads, adds or drops a letter. SeeU only compared the last few characters, so one mistake reported a partial result and skipped Return. It now tolerates a few recognition errors, but the ending must still match, so Return isn't pressed if typing really stopped short.
- **Opening an app in iPhone Mirroring no longer falsely succeeds**: when the search box wasn't focused, the text didn't go in but SeeU still reported success. It now reports a failure when the text doesn't go in. A retry that taps the search box first was also added, but that step hasn't been exercised on a real device yet.
- **Known issue**: ⌘A in iPhone Mirroring was once reported as having no effect even though everything was selected. We couldn't reproduce it; if you see it, have the AI look at the screen again.
- **What you need to do**: after updating, quit your AI client completely and reopen it for the new version to take effect.

## v1.1.0 (2026-11-02)

- **Less Terminal**: when a site isn't on the allow list, the AI asks you in the chat and adds it once you agree. Restarting a hidden browser that got brought to the front, changing borrow-mouse, setting up the Chrome extension, checking permissions and updating can all be done by just telling the AI. The Terminal commands still work as a fallback.
- **The badge tells you when it's waiting for you**: while the AI asks in the chat whether to add a site, the floating window opens a card saying "say yes in the chat"; it goes away once you agree.
- **Safari stays out of the way**: if Safari isn't open, SeeU starts it hidden and works in the background, so its window doesn't cover the one you're using.
- **See what the AI changed for you**: when the AI adds a site, changes a setting or restarts a browser for you, a notice pops up at the top right of the screen.
- **Only you can turn on I See**: only with the I See button on the floating window; the AI can't turn it on for you (it can turn it off).
- **English setting command**: `python3 -m seeu set borrow-mouse on|ask|off`.
- Wording fixes in the privacy note and README.
- **What you need to do**: after updating, quit your AI client completely and reopen it so the new tools show up.

## v1.0.0 (2026-11-01)

First public release.

- **Background control**: native apps, Safari / Chrome pages, apps built with web tech, iPhone Mirroring and Android emulators: see the screen, click, type and scroll in the background without taking your mouse or switching your front window.
- **Visible**: a purple agent cursor plus a floating badge; open it to see the steps and a live view, and stop it any time.
- **Setup**: MCP and Skill support; `python3 -m seeu install auto` connects Claude, Codex, Cursor, Trae and VS Code in one step.
- **Safety rules**: terminals, passwords and privacy settings are hard-coded as off limits; not submitting, paying or sending messages for you is a rule written for the AI.
- **Mouse borrowing, three modes**: on (default, with a notice) / ask me / off.
- **macOS only**: Windows and Linux versions are being researched.
