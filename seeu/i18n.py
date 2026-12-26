# -*- coding: utf-8 -*-
"""SeeU 中英文对照表(开源做中文 + 英文两版,按钮、提示、悬浮标都要两套)。

用法:
    from seeu.i18n import T, step
    T("btn.collapse")                  # 收起 / Hide
    T("overlay.wait", what="Siri", secs=15)
    step("打字")                        # 步骤名(代码里流转的是中文名)→ 当前语言
语言:seeu/设置.json「语言」= 自动(跟系统)| 中文 | English;环境变量 SEEU_LANG=zh|en 优先。
新写给用户看的文字都加到 TEXT 里,别再写死;没收录的 key 原样返回(不会报错)。
"""
import json
import os
import sys
import time

from seeu.common import settings as _cfg     # A3:设置文件的读写三个系统共用一份

TEXT = {
    # 悬浮标 / 卡片按钮(英文要短:卡片 300 宽一排四个)
    "btn.isee": ("I See", "I See"),
    "btn.why": ("原因", "Why"),          # AI 每一步的原因开关(只在 AI 任务出现)
    "btn.halo_real": ("抢占", "Takeover"),
    "btn.halo_bg": ("被控", "Controlled"),
    "btn.light": ("灯光", "Glow"),          # 光圈开关叫「灯光」,关着时显示「灭灯泡 + 灯光」
    "btn.light_off": ("关", "Off"),
    "btn.collapse": ("收起", "Hide"),
    "btn.view_screen": ("看画面", "Screen"),
    "btn.view_steps": ("看操作", "Steps"),
    "card.doing": ("正在{step}", "{step}…"),
    "card.idle": ("等下一步", "Waiting"),
    "upd.cap": ("有新版", "NEW"),            # 悬浮标伸长后「SeeU 有新版 / SeeU NEW」
    "upd.title": ("发现新版 v{new} (当前为 v{cur})", "New version v{new} (current v{cur})"),
    "upd.how": ("跟 AI 说 「更新 SeeU」即可自动完成！", "Tell the AI \"update SeeU\" and it does the rest!"),
    "card.no_screen": ("后台标签页没有画面可看", "Background tab, nothing to show"),
    "card.isee_note": ("我已知风险，授权 AI 执行 · 卡住时请立即报告！", "I accept the risks and authorize AI to act · report if stuck right away!"),
    "island.cap": ("SeeU · {n} 个任务", "SeeU · {n} tasks"),
    "island.cap_q": ("SeeU · {n} 个任务 · 排队 {q}", "SeeU · {n} tasks · {q} queued"),
    "island.queued": ("排队中", "Queued"),
    "island.queue_at": ("第 {n} · 等 {app}", "#{n} · waiting for {app}"),
    "island.queue_more": ("还有 {n} 个在排队", "{n} more queued"),
    "card.queued": ("排队中 · 第 {n} · 等 {app}", "Queued · #{n} · waiting for {app}"),
    "island.cap_borrow": (" · 借鼠标中", " · using mouse"),
    "island.cap_stuck": (" · 有卡住", " · stuck"),
    "island.cap_skip": (" · 跳过 {n} 项", " · {n} skipped"),
    "island.borrow": ("借用鼠标 · ", "Using mouse · "),
    "island.stuck": ("卡住了 · ", "Stuck · "),
    "island.now": ("刚刚", "just now"),
    "island.sec": ("{n} 秒前", "{n}s ago"),
    "island.min": ("{n} 分钟前", "{n}m ago"),
    "island.note_borrow": ("正在用你的鼠标,别动它,马上还你", "Using your mouse, hands off for a moment"),
    "island.skipped": ("已跳过 {n} 项,做完一起告诉你", "{n} skipped, will report at the end"),
    "island.doing": ("正在", "Now: "),
    "island.fold": ("折叠 ⌃", "Fold ⌃"),
    "island.operating": ("操作 {app}", "Working in {app}"),
    "card.screen_hidden": ("隐身中,看不了画面", "Working hidden, no screen to show"),
    "card.hidden_note": ("{app} 在后台隐身干活,别点开它", "{app} is working hidden, don't open it"),
    "isee.hand_only.title": ("I See 没有打开", "I See was not turned on"),
    "isee.hand_only.body": ("这次点击不像是你亲手点的。请自己用鼠标点一下,或在终端运行 python3 -m seeu isee on",
                            "That click did not come from your own mouse. Click it yourself, or run python3 -m seeu isee on in a terminal"),
    "card.stuck_at": ("卡在: {step}", "Stuck at: {step}"),
    "card.stuck": ("卡住了 · {step}", "Stuck · {step}"),
    "card.screen_off": ("网页模块操作的可能是后台标签页,不放画面", "May be a background tab, no live view"),
    "card.why": ("原因: {why}", "Why: {why}"),
    "card.todo": ("怎么办: {todo}", "What to do: {todo}"),
    # 自动推「在做什么」、借鼠标 / 卡住自动展开写清楚
    "card.near": ("点「{x}」附近", "Clicking near “{x}”"),
    "card.on": ("点「{x}」", "Clicking “{x}”"),               # 点在字上不写「附近」
    "card.borrow": ("正在借用你的系统鼠标", "Borrowing your mouse"),
    "card.borrow_at": ("正在借用你的系统鼠标(点「{x}」附近)", "Borrowing your mouse (near “{x}”)"),
    "card.borrow_on": ("正在借用你的系统鼠标(点「{x}」)", "Borrowing your mouse (on “{x}”)"),
    "card.borrow_note": ("请别动鼠标,几秒后还你", "Please don't move it, back in a few seconds"),
    "card.borrow_kb": ("正在借用你的系统键盘", "Borrowing your keyboard"),                       # 借真键盘(前台打字)
    "card.borrow_kb_note": ("请别碰键盘,几秒后还你", "Please don't touch it, back in a few seconds"),
    "card.front": ("正在把应用切到最前面", "Bringing the app to the front"),                          # SeeU 的动作让目标程序到了前面
    "card.desk": ("可能切到应用所在桌面", "May switch to the app's desktop"),                    # 连带把人带到另一个桌面
    "card.front_note": ("请稍等一会,做完就还原", "One moment, it goes back when done"),
    "card.stuck_why": ("卡住了: {why}", "Stuck: {why}"),
    # 步骤名(代码里用中文名流转,显示时再翻)
    "step.点击": ("点击", "Clicking"),
    "step.打字": ("打字", "Typing"),
    "step.按键": ("按键", "Pressing keys"),
    "step.选中文字": ("选中文字", "Selecting text"),
    "step.读网页": ("读网页", "Reading page"),
    "step.看画面": ("看画面", "Looking at the screen"),     # 看画面也写原因,卡片标题用
    "step.勾选": ("勾选", "Checking"),
    "step.选下拉框": ("选下拉框", "Choosing option"),
    "step.滚动": ("滚动", "Scrolling"),
    "step.长按": ("长按", "Long-pressing"),           # MCP 告诉悬浮窗这一步是什么动作
    "step.点菜单": ("点菜单", "Using menu"),
    "step.回主屏": ("回主屏", "Going home"),
    "step.打开 App": ("打开 App", "Opening app"),
    "step.插图片": ("插图片", "Inserting image"),
    "step.开标签页": ("开标签页", "Opening tab"),
    "step.列标签页": ("列标签页", "Listing tabs"),
    "step.隐身干活": ("隐身干活", "Working hidden"),       # 隐身浏览器被叫出来时卡片 / 岛上的步骤名
    "step.开网页": ("开网页", "Opening page"),            # Linux 的 web_open
    "stealth.called_out": ("{app} 被叫到桌面上了(藏回去也会抢你的键盘)", "{app} was brought onto the desktop (even hidden again it would grab your keyboard)"),
    "stealth.todo": ("SeeU 已停手。你看完后跟 AI 说一声就能重开{tabs};也可以终端 {cmd}", "SeeU stopped. When you're done looking, tell the AI to restart it{tabs}; or in Terminal: {cmd}"),
    "stealth.tabs": ("(标签照原样开回来)", " (tabs come back as they were)"),
    # 后台点击给系统浮层让路(bgclick.wait_overlays)
    "overlay.wait": ("⏸ SeeU 等你关掉 {what} 再点(最多 {secs} 秒)", "⏸ SeeU waits for you to close {what} (up to {secs}s)"),
    "overlay.timeout": ("⚠️ SeeU 等了 {secs} 秒浮层还开着,照点了(可能把它收起): {what}",
                        "⚠️ {what} still open after {secs}s, clicking anyway (it may close)"),
    # 借用鼠标「问我」档的提示条
    "ask.title": ("SeeU 要借你的鼠标", "SeeU needs your mouse"),
    "ask.body": ("{what}:请回到 AI 对话里选「仅此一次 / 自动使用 / 拒绝」", "{what}: go back to the AI chat and choose \"just this once / allow for this session / refuse\""),
    "ask.tap": ("点一下", "A click"), "ask.type": ("打字", "Typing"), "ask.drag": ("拖动", "A drag"),
    # 网页卡住时卡片上「怎么办」那句(原来写死中文,英文模式也露中文)
    "stuck.todo_self": ("这一步你自己来", "Please do this step yourself"),
    "stuck.todo_ae": ("回对话里答应 AI 把这个网站加进名单;或点上面的「I See」",
                      "Go back to the AI chat and agree to add this site to the allow list, or click \"I See\" above"),
    "stuck.todo_ext": ("在网页上点 SeeU 图标「允许这个网站」;或点上面的「I See」",
                       "Click the SeeU icon on the page and choose \"Allow this site\", or click \"I See\" above"),
    "stuck.todo_isee": ("点上面的「I See」,开了会自动换别的路再试", "Click \"I See\" above and SeeU will try another way"),
    "browser": ("浏览器", "Browser"),
    # 隐身浏览器被叫出来 / I See 到期 / 取证完成的提示条(原来写死中文)
    "toast.stuck": ("SeeU 卡住了 · {app}", "SeeU is stuck · {app}"),
    "toast.isee_off": ("SeeU · I See 已到期关闭", "SeeU · I See expired and turned off"),
    "toast.isee_off_mac": ("Safari / Chrome 的「允许来自 Apple 事件的 JavaScript」还开着的话,不用了记得关",
                           "If \"Allow JavaScript from Apple Events\" is still on in Safari / Chrome, remember to turn it off when you're done"),
    "toast.evidence": ("SeeU 取证完成", "SeeU saved the evidence"),
    "toast.evidence_body": ("记在 {path},告诉 AI 就行", "Saved in {path}; just tell the AI"),
    # 更新命令(python3 -m seeu 更新 / update)
    "upd.not_git": ("这份 SeeU 不是用 git clone 装的(或者是开发用的本机版),没法自动更新。到 {url} 下载新版覆盖,或重新 git clone。",
                    "This copy of SeeU wasn't installed with git clone (or it's a development copy), so it can't update itself. Download the new version from {url}, or git clone it again."),
    "inst.plugin": ("这份 SeeU 是从插件市场装的,装插件时已经接好了(不用再接入,再接一次会多出一份同样的工具)。"
                    "要给别的 AI 客户端用,请用 git clone 装一份,或在那家客户端里装 SeeU 插件。",
                    "This copy of SeeU was installed as a plugin, and installing the plugin already connected it (no need to "
                    "connect it again; doing so would add a second copy of the same tools). To use SeeU in another AI client, "
                    "git clone a copy, or install the SeeU plugin in that client."),
    # 从 PyPI(pip / uv / pipx)装的
    "upd.pip": ("这份 SeeU 是从 PyPI 装的,请照装法更新:AI 客户端里填的是 uvx seeu-computeruse@latest 的,重开客户端就是新版;"
                "填的是 uvx seeu-computeruse(没写 @latest)的,先运行一次 uv cache clean seeu-computeruse 再重开客户端;"
                "用 uv tool / pipx 装的,运行 uv tool upgrade seeu-computeruse 或 pipx upgrade seeu-computeruse。",
                "This copy of SeeU was installed from PyPI. If your AI client runs uvx seeu-computeruse@latest, just restart the client; "
                "if it runs uvx seeu-computeruse (no @latest), run uv cache clean seeu-computeruse once, then restart it; "
                "if you installed it with uv tool or pipx, run uv tool upgrade seeu-computeruse or pipx upgrade seeu-computeruse."),
    "inst.pip": ("这份 SeeU 是从 PyPI 装的,不用 install 命令:在 AI 客户端的 MCP 设置里加一个本机(STDIO)服务,命令填 uvx、参数填 seeu-computeruse@latest"
                 "(要先装 uv:https://docs.astral.sh/uv/;桌面客户端说找不到 uvx 时,命令改填 which uvx 打出来的完整路径)。\n"
                 "  Codex:codex mcp add seeu -- uvx seeu-computeruse@latest\n"
                 "  Mac 上的 Claude(桌面版、Claude Code)请改用插件装:用 uvx 的话权限会记在「uv」这个通用工具上。\n"
                 "  其他客户端:{\"command\": \"uvx\", \"args\": [\"seeu-computeruse@latest\"]}\n"
                 "  只支持 Mac / Windows(Linux 请照 README 用 git clone 装)。Mac 上接好后,在那家客户端里让 AI 调一次 seeu_check,它会说要给哪个程序打开辅助功能(新版 macOS 里叫「设备控制和数据访问」或「系统与App保护覆盖」)和屏幕与系统录音(新版叫「录屏与系统录音」)。",
                 "This copy of SeeU was installed from PyPI, so there is no install command: add a local (STDIO) server in your AI client's "
                 "MCP settings with command uvx and argument seeu-computeruse@latest (install uv first: https://docs.astral.sh/uv/; if a desktop "
                 "client can't find uvx, use the full path that which uvx prints).\n"
                 "  Codex: codex mcp add seeu -- uvx seeu-computeruse@latest\n"
                 "  On a Mac, install SeeU as a plugin for Claude (desktop app and Claude Code) instead: with uvx the permissions would be recorded on “uv”, a general tool.\n"
                 "  Other clients: {\"command\": \"uvx\", \"args\": [\"seeu-computeruse@latest\"]}\n"
                 "  Mac and Windows only (on Linux, install with git clone, see README). On a Mac, ask the AI in that client to run seeu_check: "
                 "it says which app needs Accessibility and Screen & System Audio Recording."),
    "upd.plugin_claude": ("这份 SeeU 是在 Claude Code 里从插件市场装的,更新请在终端里运行:claude plugin update seeu(或在 Claude Code 里输 /plugin 打开插件管理更新),"
                          "装完新开一个会话。你的设置(借用鼠标、语言等)存在用户文件夹里,更新不会丢。",
                          "This copy of SeeU was installed as a Claude Code plugin. To update, run claude plugin update seeu in a terminal "
                          "(or type /plugin in Claude Code to open the plugin manager), then start a new session. Your settings (borrow-mouse, language…) "
                          "live in your user folder and are kept."),
    "upd.plugin_codex": ("这份 SeeU 是在 Codex 里从插件市场装的,更新请运行:codex plugin marketplace upgrade seeu-computeruse,再重开 Codex。"
                         "你的设置(借用鼠标、语言等)存在用户文件夹里,更新不会丢。",
                         "This copy of SeeU was installed as a Codex plugin. To update, run codex plugin marketplace upgrade seeu-computeruse, "
                         "then reopen Codex. Your settings (borrow-mouse, language…) live in your user folder and are kept."),
    "upd.npx": ("这份 SeeU 是用 npx skills 装的,更新请运行:npx skills update seeu(装完把 AI 客户端退出再打开)。",
                "This copy of SeeU was installed with npx skills; to update run: npx skills update seeu (then quit and reopen your AI client)."),
    "upd.no_git": ("没找到 git 命令:先装 Xcode 命令行工具(xcode-select --install),再运行一次。",
                   "git not found: install the Xcode Command Line Tools (xcode-select --install), then run this again."),
    "upd.fetch_fail": ("连不上 GitHub,这次没更新(原因:{err})。等网络好了再运行一次。",
                       "Couldn't reach GitHub, nothing was updated ({err}). Run this again when the network is back."),
    "upd.latest": ("已经是最新版(v{ver},{rev}),不用更新。", "Already up to date (v{ver}, {rev})."),
    "upd.notes": ("有新版 v{new}(你现在是 v{old}),更新说明:\n\n{notes}", "New version v{new} available (you have v{old}). What's new:\n\n{notes}"),
    "ver.line": ("版本 v{v}", "Version v{v}"),
    "upd.dirty": ("你改过 SeeU 的这些文件,为了不覆盖你的改动,这次没更新:\n{files}\n要更新:先把改动挪走(或 git stash),再运行一次。",
                  "You have changed these SeeU files; to avoid overwriting them, nothing was updated:\n{files}\nTo update: move your changes away (or git stash), then run this again."),
    "upd.kept": ("你改过的设置已经放回新版里:{items}", "Your settings were carried over to the new version: {items}"),
    "upd.keep_fail": ("⚠️ 新版装好了,但你的设置没能写回去(磁盘满或文件只读?)。备份在 {path},腾出空间后再运行一次更新就会自动放回。",
                      "⚠️ The new version is installed, but your settings could not be written back (disk full or read-only?). A backup is at {path}; free some space and run update again to restore them."),
    "upd.recovered": ("上次更新中途被打断,你的设置现在已经放回:{items}", "The last update was interrupted; your settings have now been restored: {items}"),
    "upd.kept_whole": ("新版的设置文件没能合并,已把你原来那份设置文件整份放回(设置照旧;新版要是加了新设置项,先用默认值)。",
                       "Could not merge the new settings file, so your old settings file was put back as it was (your settings are unchanged; any new options use their defaults)."),
    "upd.diverged": ("你本地有自己的提交,跟 GitHub 上的新版对不上,这次没更新。请手动 git pull 处理。",
                     "Your copy has its own commits that don't match the new version on GitHub, so nothing was updated. Please run git pull yourself."),
    "upd.new": ("有新版:{n} 个更新\n{log}", "New version available: {n} change(s)\n{log}"),
    "upd.done": ("✅ 更新好了:v{oldv} → v{newv}({old} → {new})", "✅ Updated: v{oldv} → v{newv} ({old} → {new})"),
    "upd.pull_fail": ("拉取新版失败,这次没更新(原因:{err})。", "Pulling the new version failed, nothing was updated ({err})."),
    "upd.launcher": ("SeeU 小程序有改动,已经重新生成。⚠️ 系统会把它当成新程序:请到「系统设置 → 隐私与安全性」的「辅助功能」(新版 macOS 里叫「设备控制和数据访问」或「系统与App保护覆盖」,英文 Device Control and Data Access 或 System & App Protection Override)和「屏幕与系统录音」(新版叫「录屏与系统录音」)里,把 SeeU 关掉再打开一次。",
                     "The SeeU helper app changed and was rebuilt. ⚠️ macOS treats it as a new app: in System Settings → Privacy & Security, turn SeeU off and on again under Accessibility (called “Device Control and Data Access” or “System & App Protection Override” in newer macOS) and Screen & System Audio Recording."),
    "upd.launcher_fail": ("SeeU 小程序有改动,但重新生成失败(原因:{err})。可以手动运行:sh {path}",
                          "The SeeU helper app changed but rebuilding it failed ({err}). You can run it yourself: sh {path}"),
    "upd.restart": ("已经开着的 AI 客户端还在用旧版:把 Claude / Codex / Cursor 这些退出再打开,新版才生效。",
                    "AI clients that are already open still use the old version: quit and reopen Claude / Codex / Cursor etc. to use the new one."),
    "upd.check": ("顺便检查一下授权:", "Checking permissions:"),
    "upd.check_win": ("顺便检查一下:", "Checking the setup:"),
    "upd.check_broke": ("⚠️ 更新已经完成,但更新后的检查没跑完(检查程序自己出错了,见上面的报错)。"
                        "可以再运行一次 {py} -m seeu check;还不行就把报错发给 AI。",
                        "⚠️ The update finished, but the check afterwards didn't complete (the check itself hit an error, see above). "
                        "Run {py} -m seeu check again; if it still fails, send the error to the AI."),
    "upd.no_git_win": ("没找到 git 命令:先到 git-scm.com 装 Git for Windows,再运行一次。",
                       "git was not found: install Git for Windows from git-scm.com, then run this again."),
    # Linux 预览版
    "upd.no_git_linux": ("没找到 git 命令:先装(Ubuntu / Debian:sudo apt install git;Fedora:sudo dnf install git),再运行一次。",
                         "git was not found: install it first (Ubuntu / Debian: sudo apt install git; Fedora: sudo dnf install git), then run this again."),
    "upd.linux_ext": ("SeeU 的 GNOME 小插件有新版,已经装好。🔴 要注销重新登录一次才生效(在那之前悬浮标、代理光标、借鼠标还是旧版)。",
                      "SeeU's GNOME helper has a new version and it's installed. 🔴 Log out and back in once for it to take effect "
                      "(until then the badge, proxy cursor and mouse borrowing stay on the old version)."),
    "upd.linux_ext_fail": ("SeeU 的 GNOME 小插件有新版,但没装上(原因:{err})。可以手动运行:python3 -m seeu 检查 --fix",
                           "SeeU's GNOME helper has a new version but installing it failed ({err}). You can run: python3 -m seeu check --fix"),
}

_C = {"t": 0.0, "lang": "zh"}
try:
    from seeu.where import settings_file as _sf
    _SETTINGS = _sf()  # 插件版存用户文件夹(seeu/where.py)
except Exception:   # noqa: BLE001
    _SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "设置.json")


def _env_lang():
    """环境变量 SEEU_LANG 管事时返回 'zh' | 'en',否则 None。
    v2.0.0 4.6:en-US、zh_CN 这类按前两个字母认;lang() 和「设置」那两处提示共用这一处判断。"""
    env = (os.environ.get("SEEU_LANG") or "").strip().lower()
    if env in ("zh", "en"):
        return env
    if env.startswith(("en-", "en_", "zh-", "zh_")):
        return env[:2]
    return None


def lang():
    """当前语言 'zh' | 'en'。设置文件每 2 秒最多读一次。"""
    env = _env_lang()
    if env:
        return env
    now = time.time()
    if now - _C["t"] > 2.0:
        _C["t"] = now
        try:
            # 定下「改成跟系统」:设置里没写语言 / 设置文件读不到 → 自动(原来兜底中文,跟说明「自动(默认)」对不上)
            v = str(_cfg.load(_SETTINGS).get("语言", "自动")).strip().lower()       # 认记事本存的带 BOM 的
        except Exception:
            v = "自动"
        if v in ("english", "en", "英文") or v.startswith(("en-", "en_")):     # v2.0.0 4.6:en-US、en_GB 这类也当英文
            _C["lang"] = "en"
        elif v in ("自动", "auto"):
            try:
                if os.name == "nt":          # Windows 上问系统的界面语言(语言号低 10 位 = 4 是中文)
                    import ctypes
                    first = "zh" if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x04 else "en"
                elif not sys.platform.startswith("darwin"):
                    # Linux 原来也走下面的 Foundation(Mac 专用)→ 导入失败 → 一律中文。改看语言环境变量
                    #   (LANGUAGE 是「zh_CN:en」这种列表,取第一个;都没有 / C / POSIX 当英文)
                    first = "en"
                    for k in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
                        v = (os.environ.get(k) or "").strip()
                        if v:
                            first = v.split(":")[0].lower()
                            break
                else:
                    from Foundation import NSLocale
                    first = str(NSLocale.preferredLanguages()[0])
            except Exception:
                first = "zh"
            _C["lang"] = "zh" if first.startswith("zh") else "en"
        else:
            _C["lang"] = "zh"
    return _C["lang"]


# 「设置 语言 中文|English|自动」三个系统共用(同 upcheck.settings_set / settings_line);
#   AI 用 seeu_manage action=language 改也走这里
LANG_KEYS = ("语言", "language", "lang")
LANG_VALS = {"中文": "中文", "zh": "中文", "chinese": "中文", "english": "English", "en": "English", "英文": "English",
             "自动": "自动", "auto": "自动"}
LANG_EN = {"中文": "zh", "English": "en", "自动": "auto"}


def _py():
    return "python" if os.name == "nt" else "python3"


def settings_line(en=False):
    """「设置」命令不带参数时列的那一行:设置里写的值 + 现在实际用的语言。"""
    try:
        raw = str(_cfg.load(_SETTINGS).get("语言", "自动")).strip()
    except Exception:   # noqa: BLE001
        raw = "自动"
    v = LANG_VALS.get(raw.lower(), raw)
    now = lang()
    env = _env_lang() is not None
    if en:
        return (f"language: {LANG_EN.get(v, v)}  (zh / en / auto; auto = follow the system, now {now})"
                + ("   (SEEU_LANG overrides it)" if env else ""))
    return (f"语言: {v}  (中文 = zh / English = en / 自动 = auto;自动 = 跟系统,现在是{'中文' if now == 'zh' else '英文'})"
            + ("   (以环境变量 SEEU_LANG 为准)" if env else ""))


def settings_set(args, path=None, en=None):
    """「设置」命令碰到 语言 / language 时调。不是这一项返回 None(调用方照旧处理);是 → 改设置.json,返回退出码。
    改完马上按新语言说一句「已改」(下一次 lang() 立刻重读)。"""
    if not args or str(args[0]).lower() not in LANG_KEYS:
        return None
    path = path or _SETTINGS
    if en is None:
        en = lang() == "en"
    if len(args) != 2 or str(args[1]).strip().lower() not in LANG_VALS:
        print(f"Usage: {_py()} -m seeu set language zh|en|auto" if en else f"用法:{_py()} -m seeu 设置 语言 中文|English|自动")
        return 2
    from collections import OrderedDict
    try:
        d = _cfg.load(path, ordered=True)
    except FileNotFoundError:
        d = OrderedDict()
    except Exception as ex:   # noqa: BLE001
        print(f"Can't read the settings file, not changed: {path} · {ex}" if en else f"设置文件读不出来,没改:{path} · {ex}")
        return 1
    v = LANG_VALS[str(args[1]).strip().lower()]
    d["语言"] = v
    try:
        _cfg.save(path, d, mkdir=True)
    except OSError as ex:
        print(f"Couldn't save: {ex}" if en else f"保存不了:{ex}")
        return 1
    _C["t"] = 0.0                       # 马上按新值重读
    now = lang() if path == _SETTINGS else ("en" if v == "English" else "zh" if v == "中文" else lang())
    env = _env_lang() is not None
    if now == "en":
        print(f"Changed: language → {LANG_EN[v]}" + (" (SEEU_LANG is set and still wins)" if env else ""))
    else:
        print(f"已改:语言 → {v}" + ("(设了环境变量 SEEU_LANG,仍以它为准)" if env else ""))
    return 0


def set_language(val):
    """AI 工具 seeu_manage action=language(三个系统共用):返回 (退出码, (英文值, 中文值) 或失败原因)。不往屏幕打印。"""
    import contextlib
    import io
    v = LANG_VALS.get(str(val or "").strip().lower())
    if not v:
        return 2, "value must be zh / en / auto"
    with contextlib.redirect_stdout(io.StringIO()):
        rc = settings_set(["语言", v])
    return (0, (LANG_EN[v], v)) if not rc else (rc, f"exit code {rc} (couldn't write the settings file)")


def T(key, **kw):
    pair = TEXT.get(key)
    if not pair:
        return key
    s = pair[1 if lang() == "en" else 0]
    try:
        return s.format(**kw) if kw else s
    except Exception:
        return s


# 要借鼠标键盘而借不成时,给 AI 一句能照着转给用户的话。只在「后台做不成、确实要借」时出现
# (后台能做的,窗口在别的桌面也照做,不会走到这里)。两处调用:三个系统的 mcp_server。
TELL = {
    "other_desktop": (
        "接下来这一步要借用一下你的鼠标键盘,但「{app}」的窗口不在当前桌面。请把它挪到当前桌面(或切到它那个桌面),"
        "弄好后回我一句“好了”,然后先别动鼠标键盘,大约 10 秒,我用完就还给你。",
        "The next step needs your mouse and keyboard for a moment, but the {app} window isn't on the current desktop. Please move it here "
        "(or switch to its desktop), reply \"ready\", then keep your hands off the mouse and keyboard for about 10 seconds. I'll give them right back."),
    "user_busy": (
        "接下来这一步要借用一下你的鼠标键盘,你好像正在用,我就先没借。方便的时候回我一句“好了”,"
        "然后先别动鼠标键盘,大约 10 秒,我用完就还给你。",
        "The next step needs your mouse and keyboard for a moment, but you seem to be using them, so I haven't borrowed them. When it suits you, reply \"ready\", "
        "then keep your hands off the mouse and keyboard for about 10 seconds. I'll give them right back."),
}
_DESK_MARKS = ("目标窗口不在当前桌面上", "窗口在另一个虚拟桌面上:后台点不动", "窗口在另一个工作区:借鼠标")


def tell_lines(r, app, mode="on"):
    """结果 r 里要不要附一句转给用户的话 → 给 AI 看的几行(不用就 [])。mode = 借用鼠标设置,off 时不附(借不了,别说要借)。"""
    if r.get("outcome") not in ("refused", "failed") or mode == "off":
        return []
    why = str(r.get("reason") or "")
    if r.get("code") == "user_busy":
        k = "user_busy"
    elif r.get("code") == "other_desktop" or any(m in why for m in _DESK_MARKS):
        k = "other_desktop"
    else:
        return []
    zh, en = TELL[k]
    name = str(app or "").split("「")[0].strip().strip("\"'")
    if not name or name.startswith("#") or name.isdigit():       # 「#窗口号」这种写法用户看不懂
        zh_name, en_name = "要操作的程序", "app"
    else:
        zh_name = en_name = name
    out = ["tell the user (in their language), then wait for their reply; after it, call seeu_see first (the background attempt may already have worked) "
           "and redo this step only if it hasn't taken effect: " + en.format(app=en_name)]
    if lang() == "zh":
        out.append("the same in Chinese: " + zh.format(app=zh_name))
    return out


def step(name):
    """步骤中文名 → 当前语言;没收录的原样返回。"""
    return T("step." + name) if ("step." + name) in TEXT else name
