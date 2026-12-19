# -*- coding: utf-8 -*-
"""SeeU 安全底线:硬拦(参照 Codex、Cua/Hermes 的公开说明)。

不管谁下的指令(包括网页上藏的字、AI 自己的判断),这几类一律不做,抛 Refused(= ax.AXRefused,SeeU 会报 refused「这一步请你自己来」):
  1. 危险快捷键:清空废纸篓、不进废纸篓直接删除、锁屏、注销、强制退出。
  2. 危险打字内容:下载后直接运行、sudo、删整个硬盘/家目录、抹盘、fork 炸弹。只拦明显危险的,普通 rm 不拦。
  3. 终端类 App(终端、iTerm2、Warp、Ghostty、kitty、Alacritty、WezTerm):不点、不打字、不按键。
     脚本编辑器、自动操作(Automator)、快捷指令 —— 能直接运行脚本,同样不碰。
  4. 系统权限 / 密码弹窗(「想要控制」授权框、管理员密码框、互联网 App 打开确认、辅助功能授权提示、指纹确认)
     和系统设置里的隐私与安全性 / 密码页面:不点、不打字。
  4b. 存密码的 App(钥匙串访问、密码 App、1Password 等):不点、不打字。
  5. 正在运行 SeeU 的程序本身(往上找父进程;只拦这一个,别的 AI 桌面 App 照常能操作):
     不点、不打字(防 AI 自己批准自己)。Codex 命令行跑在终端里,第 3 条已拦。
  6. SeeU 自己的悬浮窗 / 悬浮标 / 多任务岛:借真鼠标点之前查那个位置最上层,是它们(而且没在让路)就不点。
     不让路时真鼠标点得中按钮栏,能把 I See 点开 = AI 自己给自己放权。后台点击按名字找不到它们:认后台 App(Raycast 这类)时用 is_self_ui 排除了它们。
  另:菜单里的「清空废纸篓 / 立即删除 / 退出登录 / 锁定屏幕 / 关机 / 重新启动」也拦(跟快捷键同一件事)。
🔴 写死、不留开关(开关一留,AI 就可能被网页上的字骗去打开)。
快捷键先把键名 / 修饰键别名归一再查(backspace = delete、option = alt…);「看画面」(act.see)也过目标程序这一关;
系统设置读不到窗口标题时按拦处理(原来只查当前桌面上的窗口)。
接在:bgclick._prepare / click、bgkey.press / type_unicode / type_physical、ax.press / type_text / set_text / menu、
act._ladder(借真鼠标那条路也在里面)、web.type。直接调底层的程序(镜像、模拟器自动化)碰不到这几条。
第 4 条的弹窗进程名只按公开资料写,除「想要控制」那个外都还没逐个核对过。
"""
import os
import re
import subprocess
import time

from seeu.ax import AXRefused


class Refused(AXRefused):
    """安全底线硬拦。调用方别换路硬做,交给用户。"""


# ---------------------------------------------------------------- 1. 快捷键
_K = lambda key, *mods: (key, frozenset(mods))
BLOCKED_KEYS = {
    _K("delete", "cmd", "shift"): "清空废纸篓",
    _K("delete", "cmd", "shift", "alt"): "清空废纸篓(不确认)",
    _K("delete", "cmd", "alt"): "不进废纸篓直接删除",
    _K("q", "cmd", "ctrl"): "锁屏",
    _K("q", "cmd", "shift"): "注销",
    _K("q", "cmd", "shift", "alt"): "注销(不确认)",
    _K("escape", "cmd", "alt"): "强制退出",
}


# bgkey.KEYCODE 里 backspace / esc 跟 delete / escape 是同一个键,调试端口那条路修饰键还认 command / option…
# 原来按字面查表,换个叫法就绕开(backspace+cmd+shift = 清空废纸篓)→ 查表前一律归一成标准叫法。
KEY_ALIAS = {"backspace": "delete", "esc": "escape", "del": "delete",
             # 调试端口那条路(cdp.KEYS)的写法带下划线,归成同一个叫法
             "forward_delete": "forwarddelete", "page_up": "pageup", "page_down": "pagedown"}
MOD_ALIAS = {"command": "cmd", "meta": "cmd", "super": "cmd", "win": "cmd", "⌘": "cmd",
             "option": "alt", "opt": "alt", "⌥": "alt",
             "control": "ctrl", "ctl": "ctrl", "⌃": "ctrl",
             "⇧": "shift"}


def norm_key(key):
    k = str(key).strip().lower()
    return KEY_ALIAS.get(k, k)


def norm_mods(mods=()):
    if isinstance(mods, str):
        mods = [mods]
    out = []
    for m in mods or ():
        m = str(m).strip().lower()
        out.append(MOD_ALIAS.get(m, m))
    return out


_EDIT_KEYS = {"return", "enter", "delete", "forwarddelete", "space"}
# 只挪光标 / 离开输入框、不改内容的键。多字符键名不在这里的一律当成「会改内容」(
# 调试端口那条路把向前删叫 forward_delete,原来按「在名单里才算」写,这个写法就漏了 —— 反过来写,键名再对不上也是往严的方向错)
_NAV_KEYS = {"tab", "escape", "left", "right", "up", "down", "home", "end", "pageup", "pagedown"} | {f"f{i}" for i in range(1, 21)}
_CTRL_MOVE = set("abefnplv")        # 系统输入框里 ⌃ + 这几个字母只挪光标 / 翻页;别的 ⌃ 字符键都会删字或插字(⌃H/D/K/O/T/Y、⌃' ⌃" ⌃/ …)


def key_enters(key, mods=()):
    """这个按键会不会往当前输入框里放东西、改它或提交它(密码框 / 验证码框里这些键不按;act.press 和 cdp.key 共用)。
    算:单个字符、空格;回车、删除(带不带 ⌘ / ⌃ 都算:⌘⌫ 删到行首,⌘↩ / ⌃↩ 常常也是提交);⌘V、⌘X、⌘Z(撤销 / 重做也改内容);
        ⌃ + 字符(只挪光标的那几个除外);⌥Tab(插入制表符);不认识的多字符键名。
    不算:Tab、Esc、方向键、Home / End、翻页键、F 键和别的 ⌘ 快捷键(关窗口、刷新、全选、复制…)—— 登录页常常一打开光标就在
        密码框里,这些键要留着,不然连离开这个框都做不到。"""
    k, m = norm_key(key), set(norm_mods(mods))
    if k in _EDIT_KEYS:
        return True
    if "cmd" in m:
        return k in ("v", "x", "z")
    if k in _NAV_KEYS:
        return k == "tab" and "alt" in m
    if "ctrl" in m:
        return not (len(k) == 1 and k in _CTRL_MOVE)
    return True


def check_keys(key, mods=()):
    hit = BLOCKED_KEYS.get((norm_key(key), frozenset(norm_mods(mods))))
    if hit:
        raise Refused(f"「{hit}」是危险快捷键,SeeU 不按(这一步请你自己来)")


# ---------------------------------------------------------------- 2. 打字内容
BLOCKED_TEXT = [
    ("下载后直接运行", r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z|da|k|fi)?sh\b"),
    ("下载后直接运行", r"\b(ba|z)?sh\s+(-c\s+)?[\"']?\$\(\s*(curl|wget)\b"),
    # 安全对齐:照 Linux 认「!sudo」(Jupyter 单元格)、引号里的 sudo(os.system('sudo …'))、pkexec / doas
    ("用管理员权限运行(sudo)", r"(^|[\s;&|`(!'\"\[])(sudo|pkexec|doas)(\s+[-a-zA-Z/.~$]|['\"],)"),
    ("删整个硬盘 / 家目录", r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(--no-preserve-root\s+)?(/|~/?|\$\{?HOME\}?/?|/\*|~/\*|\$\{?HOME\}?/\*|/Users/?\S*|/home/?\S*|/(?!(private/)?(tmp|var/folders)(/|\s|$))(System|Applications|Library|bin|sbin|etc|private|var)(/\S*)?|/usr(/(?!local(/|\s|$))\S*)?)(\s|$)"),   # 三边都认 /Users、/home;Mac 再认系统目录(/System、/Applications、/Library、/usr 等,/usr/local、/opt、临时文件夹 /tmp、/private/tmp、/var/folders 照放)
    ("抹盘", r"\bdiskutil\s+(erase|zero|secureErase|partitionDisk|reformat)"),
    ("抹盘", r"\bdd\b[^\n]*\bof=/dev/"),
    ("格式化磁盘", r"\bmkfs(\.\w+)?\s+/dev/"),
    ("fork 炸弹", r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
]
_TEXT_RES = [(n, re.compile(p, re.I)) for n, p in BLOCKED_TEXT]
# sudo 那条只在「打进去就可能被执行」的地方拦(原来文档、聊天里写 sudo 也拒);别的危险命令照旧哪里都拦
CMD_ONLY = {"用管理员权限运行(sudo)"}
# 能执行命令的 App:编辑器 / IDE(内置终端)、AI 编程客户端(会替人跑命令)、启动器(Alfred「>」、Raycast 能跑 shell)。
# 终端、脚本编辑器本来就整个不碰;认不出、读不到名字的一律当能执行(往严的方向错)
CMD_APP_RE = re.compile(r"visual studio code|^code( - insiders)?$|vscodium|com\.microsoft\.vscode|com\.visualstudio|cursor|"
                        r"com\.todesktop\.|\btrae\b|windsurf|\bkiro\b|codeium|xcode|jetbrains|intellij|pycharm|webstorm|"
                        r"goland|clion|rider|phpstorm|rubymine|datagrip|rustrover|android studio|fleet|\bzed\b|sublime|"
                        r"^nova$|com\.panic\.nova|bbedit|codex|zcode|qoder|codebuddy|lingma|opencode|claude|"
                        r"raycast|alfred|launchbar|keyboard ?maestro|hammerspoon|bettertouchtool|spotlight|"
                        r"terminal|console|shell|iterm|warp|\bssh\b|putty|termius|wave|tabby|hyper|"
                        r"jupyter|rstudio|positron|matlab|mathematica|notebook|"
                        # 能跑命令的编辑器(M-x shell / :! / 内置终端、TextMate 的「执行」)
                        r"emacs|macvim|\bvimr\b|neovide|textmate|com\.macromates\.|org\.vim\.|\bn?vim\b", re.I)


def can_run_cmd(app=None, pid=None):
    """这个 App 里打的字有没有可能被当命令执行。都没给 / 查不到名字 → True(拿不准就拦)。"""
    name = bundle = ""
    try:
        if pid:
            name, bundle = _info(pid)
        elif app:
            name = str(app)
            try:
                from seeu import bgclick as bg
                name = bg.split_target(name)[0]
            except Exception:
                pass
    except Exception:
        return True
    name, bundle = str(name or "").strip(), str(bundle or "").strip()
    if not name and not bundle:
        return True
    if is_terminal(name, bundle) or bundle in SCRIPT_APPS or name in SCRIPT_APP_NAMES:
        return True
    try:
        from seeu import web
        if web.is_browser(name) or web.is_cdp(name):       # 网页里可能是网页终端(云主机控制台),认不出 → 照旧拦
            return True
    except Exception:
        pass
    if CMD_APP_RE.search(name) or (bundle and CMD_APP_RE.search(bundle)):
        return True
    # openapp 认定「开了就能跑命令 / 远程别的电脑」的也算(虚拟机、远程桌面、屏幕共享、
    # AI 客户端等;打进去的字落在另一台机器 / 虚拟机的终端里一样会执行)。两份名单各管各的,这里直接借用不另抄。
    try:
        from seeu import openapp
        for rx in (openapp.CAN_RUN, openapp.AI_OR_REMOTE):
            if rx.search(name) or (bundle and rx.search(bundle)):
                return True
    except Exception:
        return True                     # 名单都读不到 → 拿不准就拦
    return False


def check_text(text, cmd=True, app=None, pid=None):
    """cmd=False:目标确定不会执行命令,sudo 那条不拦。给了 app / pid 就按 App 判断(can_run_cmd);
    什么都不给 = 照旧全拦(拿不准的调用方别传)。"""
    t = str(text or "")
    if cmd and (app or pid):
        cmd = can_run_cmd(app, pid)
    for name, rx in _TEXT_RES:
        if not cmd and name in CMD_ONLY:
            continue
        if rx.search(t):
            raise Refused(f"要打的字里有危险命令(「{name}」),SeeU 不打(这一步请你自己来)")


# ---------------------------------------------------------------- 3~5. 目标程序
TERMINALS = {
    "Terminal": "com.apple.Terminal", "iTerm2": "com.googlecode.iterm2", "Warp": "dev.warp.Warp-Stable",
    "Ghostty": "com.mitchellh.ghostty", "kitty": "net.kovidgoyal.kitty", "Alacritty": "org.alacritty",
    "WezTerm": "com.github.wez.wezterm",
    # 补充:
    "WarpPreview": "dev.warp.Warp-Preview", "Hyper": "co.zeit.hyper", "Tabby": "org.tabby",
    # 跟 openapp.CAN_RUN 里的终端对齐(openapp.why_not 先查这张表,两边认的终端是同一份);包名按公开资料写,没在本机核对
    "Wave": "dev.commandline.waveterm", "Wave Terminal": "dev.commandline.waveterm", "rio": "com.raphaelamorim.rio",
    "Rio": "com.raphaelamorim.rio", "Termius": "com.termius-dmg.mac", "electerm": "org.electerm.electerm",
    "SecureCRT": "com.vandyke.SecureCRT", "Royal TSX": "com.lemonmojo.RoyalTSX.App",
}
# 包名对不上(版本不同、自己打包的)时按名字兜底,跟 openapp.CAN_RUN 里终端那几项同一套写法
TERMINAL_NAME_RE = re.compile(r"^(wave( ?terminal)?|rio|termius|electerm|securecrt|royal ?tsx|tabby|hyper|warp)$", re.I)


# 定下「只看不动」:启动器能直接运行命令(清空废纸篓、关机、注销、跑脚本),
# 开着时 AI 只能看画面,不能点、打字、按键、点菜单。SeeU 本来就不替 AI 打开它们(openapp.CAN_RUN)。
# 自动化工具 Keyboard Maestro / BetterTouchTool / Hammerspoon(编辑器里能建「运行脚本」动作,
# Hammerspoon 控制台回车就执行代码)和新版 Spotlight(能跑快捷指令)同样只看不动。包名按公开资料写,本机没装、没核对(Spotlight 核对过)
LAUNCHERS = {"Raycast": "com.raycast.macos", "Alfred": "com.runningwithcrayons.Alfred", "LaunchBar": "at.obdev.LaunchBar",
             "Keyboard Maestro": "com.stairways.keyboardmaestro.editor", "Keyboard Maestro Engine": "com.stairways.keyboardmaestro.engine",
             "BetterTouchTool": "com.hegenberg.BetterTouchTool", "Hammerspoon": "org.hammerspoon.Hammerspoon",
             "Spotlight": "com.apple.Spotlight", "Siri": "com.apple.campo"}     # 新版系统的 Spotlight 面板挂在 Siri 进程(com.apple.campo)下,本机核对
LAUNCHER_NAME_RE = re.compile(r"^(raycast( beta)?|alfred( \d+)?|launchbar|keyboard ?maestro( engine)?|bettertouchtool|hammerspoon|spotlight|聚焦(搜索)?|siri)$", re.I)


def is_launcher(name, bundle=""):
    return (bundle and (bundle in LAUNCHERS.values() or str(bundle).startswith(("com.raycast.", "com.runningwithcrayons.Alfred", "at.obdev.LaunchBar", "com.stairways.keyboardmaestro.", "com.hegenberg.BetterTouchTool")))) \
        or bool(LAUNCHER_NAME_RE.search(str(name or "").strip()))


def is_terminal(name, bundle=""):
    return name in TERMINALS or (bundle and bundle in TERMINALS.values()) or bool(TERMINAL_NAME_RE.search(str(name or "").strip()))
# 能直接运行脚本 / 命令的系统自带 App,理由跟终端一样(往里打字、点「运行」= 执行任何命令)。
# 按包名认(中文系统上名字是「脚本编辑器」「自动操作」「快捷指令」;包名在本机核对过)。
SCRIPT_APPS = {
    "com.apple.ScriptEditor2": "脚本编辑器(Script Editor)", "com.apple.Automator": "自动操作(Automator)",
    "com.apple.shortcuts": "快捷指令(Shortcuts)",
}
SCRIPT_APP_NAMES = {"Script Editor", "脚本编辑器", "Automator", "自动操作", "Shortcuts", "快捷指令"}   # 读不到包名时按名字兜底
# 系统权限 / 密码弹窗(进程名;只有 UserNotificationCenter 那类「想要控制」真见过,其余按公开资料)
SYSTEM_PROMPTS = {
    "UserNotificationCenter": "系统授权弹窗",
    "SecurityAgent": "管理员密码框",
    "CoreServicesUIAgent": "「来自互联网的 App 要打开吗」确认框",
    "universalAccessAuthWarn": "辅助功能授权提示",
    "coreautha": "指纹 / 密码确认",
    "LocalAuthenticationRemoteService": "指纹 / 密码确认",
    "TCCAuthorizationPrompt": "系统授权弹窗",
}
# 存密码的 App(参考别家停手线时发现没拦)。钥匙串访问在 /System/Library/CoreServices/Applications/(macOS 26)
PASSWORD_APPS = {
    "com.apple.keychainaccess": "钥匙串访问", "com.apple.Passwords": "密码 App",
    "com.1password.1password": "1Password", "com.agilebits.onepassword7": "1Password",
    "com.bitwarden.desktop": "Bitwarden", "com.dashlane.dashlanephonefinal": "Dashlane",
    "com.callpod.keepermacapp": "Keeper", "com.lastpass.lastpassmacdesktop": "LastPass", "in.sinew.Enpass-Desktop": "Enpass",
}
SETTINGS_APPS = {"System Settings", "System Preferences", "系统设置", "系统偏好设置"}
# 隐私与安全性本身 + 它下面各子页面+ 密码、用户与群组、登录项
SETTINGS_PRIVATE = re.compile(r"隐私|安全|密码|自动化|辅助功能|屏幕(与系统)?录|完全磁盘|文件与文件夹|输入监控|开发者工具|App 管理|"
                              r"定位服务|通讯录|相机|麦克风|登录项|用户与群组|"
                              r"Privacy|Security|Password|Automation|Accessibility|Screen (& System Audio )?Recording|Full Disk|"
                              r"Files (and|&) Folders|Input Monitoring|Developer Tools|App Management|Location Services|Contacts|"
                              r"Camera|Microphone|Login Items|Users (&|and) Groups|Device Control|Data Access|设备控制|数据访问|"
                              r"共享|Sharing|"
                              # Apple 账户、传输或还原、启动磁盘、描述文件 / 设备管理(改账户、抹掉 Mac、换启动盘、装描述文件)
                              r"Apple\s*账户|Apple\s*帳戶|Apple Account|Apple ID|传输或还原|傳輸或重置|Transfer or Reset|"
                              r"启动磁盘|啟動磁碟|Startup Disk|描述文件|描述檔|设备管理|裝置管理|Profiles|Device Management|"
                              # 繁体系统(台湾 / 香港)的叫法:繁体首选语言本来整个不碰系统设置(_lang_other),
                              # 词表也补上,首选语言读错 / 改过时多一道
                              r"隱私|私隱|密碼|自動化|輔助使用|螢幕(與|及)系統錄|螢幕錄|完整磁碟|檔案與檔案夾|檔案及檔案夾|輸入監控|"
                              r"開發者工具|開發人員工具|定位服務|位置服務|聯絡人|通訊錄|相機|麥克風|登入項目|使用者與群組|用戶與群組|"
                              r"裝置控制|資料取用|資料存取|分享|"
                              # macOS 27.3 把辅助功能授权页改名成「System & App Protection Override / 系统与App保护覆盖」,
                              # 另有几页的叫法也换过(录屏、摄像头、App管理…)。名字取自系统自带的 SecurityPrivacyExtension,
                              # tests/offline/settings_pages_test.py 拿系统里的现行叫法逐个核对,再改名会报
                              r"Protection Override|Override System|System Audio Recording|Bypass System|Passkey|Remote Desktop|Local Network|Paste from Other|"
                              r"(Removable|Network) Volumes|Speech Recognition|Motion (&|and) Fitness|^Calendars$|^Reminders$|^Photos$|"
                              r"Media & Apple Music|Wallet|Protected Folders|受保护的文件夹|受保護的?(檔案夾|資料夾)|"
                              r"Control (Your|your entire) Mac|Read and Monitor|"
                              r"媒体与\s*Apple|钱包|控制(整台)?\s*Mac|读取并监控|媒體與\s*Apple|錢包|控制(整部|你的整部|你的)\s*Mac|讀取(並監控|及監察)|"
                              r"保护覆盖|覆盖系统|绕过系统|无障碍|录屏|系统录音|摄像头|App\s*管理|联系人|通行密钥|远程桌面|本地网络|从其他\s*App|"
                              r"宗卷|语音识别|运动与健身|^日历$|^提醒事项$|^照片$|"
                              r"App\s*防護|保護覆蓋|覆蓋系統|繞過系統|系統錄音|取用磁碟|檔案和檔案夾|通行密鑰|遠端桌面|區域網路|卷宗|卸除式|"
                              r"語音(辨識|識別)|動作與健身|^行事曆$|^日曆$|^提醒事項$|^相片$|從其他\s*App|本地網絡|檔案和資料夾|通行密匙|遙距桌面", re.I)
# 能调 SeeU 的 AI 桌面 App(名字沿用老的,cdp/doctor 在用):Claude;ChatGPT(本机 /Applications/ChatGPT.app 包名就是
# com.openai.codex;老版 ChatGPT 是 com.openai.chat)
CLAUDE_BUNDLES = {"com.anthropic.claudefordesktop", "com.openai.codex", "com.openai.chat"}
# 🔴 「工具是人在控制,工具不操作自己,但是可以操作其他」→ 任何 AI App(含 Claude、Codex)都不一律拦,
# 只拦「正在运行 SeeU 的那个」(防它替自己批准),由 host_pids / host_bundles 认(含经 XPC 拉起的,见下)。
# CLAUDE_BUNDLES 只留作「已知 AI 桌面 App」名单(文案、检查授权里提示用),不再用来拦。

_proc = {}          # pid -> (记下的时间, (名字, bundle))
PROC_TTL_S = 10     # 原来按进程号永久记住,进程退出后号被别的程序用上会认错(终端的号给了普通 App 也一样)


def _info(pid):
    hit = _proc.get(pid)
    if hit and time.time() - hit[0] < PROC_TTL_S:
        return hit[1]
    name = bundle = ""
    try:
        from AppKit import NSRunningApplication
        a = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        if a:
            name = str(a.localizedName() or "")
            bundle = str(a.bundleIdentifier() or "")
    except Exception:
        pass
    if not name:
        try:
            name = os.path.basename(subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True,
                                                   text=True, timeout=3).stdout.strip())
        except Exception:
            pass
    _proc[pid] = (time.time(), (name, bundle))
    return name, bundle


_host = []


def _exe_path(pid, comm=""):
    """进程的真实程序路径。ZCode 拉起 SeeU 的进程改了显示名(ps 的 comm 只剩「zcode-cli」「ZCode」,
    不带 .app/),按 comm 认不出宿主 → seeu_see 看 ZCode 自己没被拦。改用 proc_pidpath 拿真实路径,拿不到再用 comm。"""
    try:
        import ctypes
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        buf = ctypes.create_string_buffer(4096)
        if lib.proc_pidpath(int(pid), buf, 4096) > 0:
            return buf.value.decode("utf-8", "replace")
    except Exception:
        pass
    return comm


def host_pids():
    """运行 SeeU 的程序:往上找父进程里所有 .app 的 pid(Claude 里跑:Claude 自带的 claude.app 和 Claude.app 都算)。"""
    if _host:
        return _host[0]
    pids, pid = set(), os.getppid()
    ok = True                       # ps 超时 / 出错那次不记住(原来空结果永久缓存,这个进程一辈子认不出宿主)
    for _ in range(16):
        try:
            out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True,
                                 timeout=3).stdout.strip()
        except Exception:
            ok = False
            break
        if not out:
            break
        ppid, comm = out.split(None, 1)
        if ".app/" in _exe_path(pid, comm):
            pids.add(pid)
        if ppid in ("0", "1"):
            break
        pid = int(ppid)
    # 豆包经 XPC 服务(Doubao.app/…/McpService.xpc)拉起 SeeU,父进程链到 launchd 就断了,认不到豆包主程序 →
    # 再按「最外层 .app」认:祖先程序装在哪个 App 包里,那个 App 正在跑的进程都算宿主
    try:
        outer = set()
        for p in list(pids):
            out = _exe_path(p) or subprocess.run(["ps", "-o", "comm=", "-p", str(p)], capture_output=True, text=True,
                                                 timeout=3).stdout
            i = out.find(".app/")
            if i > 0:
                outer.add(out[:i + 4].strip())
        if outer:
            from AppKit import NSWorkspace
            for a in NSWorkspace.sharedWorkspace().runningApplications():
                u = a.bundleURL()
                if u is not None and str(u.path()) in outer:
                    pids.add(int(a.processIdentifier()))
    except Exception:
        ok = False
    if ok:
        _host.append(pids)
    return pids


def host_bundles():
    """正在运行 SeeU 的那几个 App 的包名(调试端口那条路按包名判,不按进程号)。"""
    out = set()
    for p in host_pids():
        b = _info(p)[1]
        if b:
            out.add(b)
    return out


def _window_titles(pid):
    """这个进程所有窗口的标题(含别的桌面、藏着的)。原来只查当前桌面上的,
    系统设置在别的桌面 / 被隐藏时标题是空的 → 隐私页拦不住,而后台点击、辅助功能恰恰不需要窗口在当前桌面。"""
    out = []
    try:
        import Quartz
        out = [str(w.get("kCGWindowName") or "") for w in
               Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, 0) or []
               if w.get("kCGWindowOwnerPID") == pid and int(w.get("kCGWindowLayer", 0)) == 0]
    except Exception:
        pass
    if not any(out):                    # 没给屏幕录制权限时读不到标题:再问辅助功能
        try:
            from seeu import ax
            el = ax._AX["AXUIElementCreateApplication"](int(pid))
            for w in ax.attr(el, "AXWindows") or []:
                out.append(str(ax.attr(w, "AXTitle") or ""))
        except Exception:
            pass
    return [t for t in out if t]


def why_not(pid, look=False):
    """这个进程能不能碰:能 → None;不能 → 原因文字。look=True = 只是看画面(启动器能看不能动)。"""
    if not pid:
        return None
    name, bundle = _info(pid)
    if not name and not bundle:
        # 安全对齐(同 Windows):名字、包名都读不出来 = 认不出是不是终端 / 密码程序 / 系统授权框,不碰
        return "读不出这个窗口属于哪个程序(进程可能刚退出,或是系统程序),认不出是什么"
    if is_terminal(name, bundle):
        return f"{name} 是终端,往里打字等于能执行任何命令"
    if bundle in SCRIPT_APPS or (not bundle and name in SCRIPT_APP_NAMES):
        return f"{SCRIPT_APPS.get(bundle) or name} 能直接运行脚本,往里打字等于能执行任何命令"
    if name in SYSTEM_PROMPTS:
        return f"这是{SYSTEM_PROMPTS[name]}({name})"
    if bundle in PASSWORD_APPS:
        return f"{PASSWORD_APPS[bundle]} 里存的是密码"
    if pid in host_pids():
        return f"{name or pid} 是正在运行 SeeU 的程序(防 AI 自己批准自己)"
    # SeeU 自己的悬浮窗 / 悬浮标 / 多任务岛 / 代理光标,按进程号 / 名字都不碰(防 AI 自己给自己放权)。
    # 它们都是 Python 进程(名字 Python;包名看装法:系统自带的是 com.apple.python3、Homebrew / python.org 是 org.python.python),
    # 只对像 Python 的进程查命令行,别的 App 不多跑 ps
    if ("python" in name.lower() or bundle.lower().startswith("org.python")) and is_self_ui(pid):
        return "这是 SeeU 自己的悬浮窗 / 悬浮标(防 AI 自己给自己放权)"
    if not look and is_launcher(name, bundle):
        return f"{name} 是启动器 / 自动化工具,能直接运行命令(清空废纸篓、关机、跑脚本),只能看画面"
    if name in SETTINGS_APPS or bundle in ("com.apple.systempreferences", "com.apple.Settings"):
        if _lang_other():           # 隐私页按简体中文 / 英文标题认,别的语言(含繁体)认不出 → 整个不碰(跟终端一样)
            return "系统语言不是简体中文或英文,SeeU 认不出系统设置现在开着哪一页(可能是隐私与安全性),系统设置整个不碰"
        titles = _window_titles(pid)
        if any(SETTINGS_PRIVATE.search(t) for t in titles):
            return "系统设置正开着隐私与安全性 / 密码页面"
        if not titles:
            return "读不到系统设置现在开着哪一页(可能是隐私与安全性)"
    return None


def _lang_other():
    """系统首选语言既不是简体中文也不是英文(读不到就当是简体中文 / 英文,照旧按标题查)。
    繁体(zh-Hant、zh-TW、zh-HK、zh-MO)也算其他语言:它们也以 zh 开头,原来被当成简体,
    隐私子页的繁体标题(密碼、輔助使用、螢幕與系統錄音、登入項目…)简体词表认不出,拦不住。"""
    try:
        from Foundation import NSLocale
        langs = NSLocale.preferredLanguages()
        first = str(langs[0]) if langs and len(langs) else ""
    except Exception:
        return False
    return _lang_is_other(first)


def _lang_is_other(code):
    """语言代码(如 zh-Hans-CN、zh-Hant-TW、zh_HK、en-US)是不是简体中文 / 英文以外的语言。空的当不是。"""
    c = str(code or "").strip().lower().replace("_", "-")
    if not c:
        return False
    if c.startswith("en"):
        return False
    if c == "zh" or c.startswith("zh-"):
        parts = c.split("-")[1:]
        if "hant" in parts:
            return True
        if "hans" in parts:
            return False
        return any(p in ("tw", "hk", "mo") for p in parts)     # 只写地区的:台湾 / 香港 / 澳门默认繁体
    return True


def check_pid(pid, look=False):
    w = why_not(pid, look)
    if w:
        raise Refused(f"{w},SeeU 不碰(这一步请你自己来)")


def check_app(app, look=False):
    """按 App 名(可带「窗口标题」)查;找不到进程就放过(交给后面的步骤报找不到)。look=True = 只是看画面。"""
    try:
        from seeu import bgclick as bg
        g = bg.main_window(app)
        pid = g["pid"] if g else None
        if pid is None:
            from seeu import ax
            pid = ax.app_element(bg.split_target(app)[0])[1]
    except Exception:
        return
    check_pid(pid, look)


# ---------------------------------------------------------------- 菜单
# 简体中文访达里实际叫「清倒废纸篓」(原来只写了「清空」,拦不住);顺带补繁体和英式英文的叫法
# 安全对齐:补 Windows / Linux 的叫法(跨平台 App 在 Mac 上也用):清空回收站、永久删除、休眠、Sign out / Log off、Shutdown
BLOCKED_MENU = re.compile(r"清[空倒]废纸篓|[清倒]空?垃圾桶|清空回收站|立即[删刪]除|永久[删刪]除|退出登录|注销|登出|锁定屏幕|鎖定螢幕|关机|關機|"
                          r"休眠|强制退出|強制結束|\b(Empty (the )?(Recycle Bin|Trash|Bin)|Delete (Immediately|Permanently)|Permanently delete|"
                          r"Log ?Out|Log ?Off|Sign ?out|Lock Screen|Shut ?Down|Power Off|Hibernate|Force Quit)\b", re.I)
# 「重启」类只认整个名字(系统菜单里的「重新启动…」「Restart」「Restart Now」「重启」),
# 「Restart Kernel」「Restart Language Server」「重启服务」这类程序自己的按钮不算;英文词加词边界(「Design Outline」里的 sign out 不算)
BLOCKED_RESTART = re.compile(r"^\s*(重新启动|重新開機|重启|Restart|Reboot)(\s*(Now|Computer|电脑|计算机|系统))?\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?\s*$|"
                             r"\bUpdate and restart\b|更新并重启", re.I)


# 访达废纸篓窗口右上角那个按钮只叫「清倒」/「Empty」(原来词表漏了)。别的 App 里「清空」常是清空输入框,只在访达里认整个名字
FINDER_EMPTY = re.compile(r"^\s*(清倒|清空|Empty)\s*(\.{3}|…)?\s*$", re.I)


def check_finder_button(names):
    for p in names:
        if FINDER_EMPTY.search(str(p)):
            raise Refused(f"「{p}」会清掉废纸篓,SeeU 不点(这一步请你自己来)")


# 菜单项快捷键(AXMenuItemCmdModifiers:1 = ⇧、2 = ⌥、4 = ⌃、8 = 不带 ⌘;AXMenuItemCmdGlyph 23 = ⌫、27 = ⎋;虚拟键 51 = ⌫、53 = ⎋)
_MENU_GLYPH = {23: "delete", 27: "escape"}
_MENU_VKEY = {51: "delete", 53: "escape"}
_MENU_CHAR = {"\x08": "delete", "\x7f": "delete", "\x1b": "escape"}


def check_menu_shortcut(char="", mods=0, glyph=None, vkey=None):
    """菜单项自己的快捷键是危险快捷键(⌘⇧⌫ 清倒废纸篓、⌘⇧Q 注销…)→ Refused。跟界面语言无关,补词表认不出的语言。"""
    try:
        mods = int(mods or 0)
    except (TypeError, ValueError):
        mods = 0
    if mods & 8:
        return
    c = str(char or "")
    key = _MENU_CHAR.get(c) or _MENU_GLYPH.get(_int(glyph)) or _MENU_VKEY.get(_int(vkey) if not c else None) or c.lower()
    if not key:
        return
    m = ["cmd"] + [n for b, n in ((1, "shift"), (2, "alt"), (4, "ctrl")) if mods & b]
    hit = BLOCKED_KEYS.get((norm_key(key), frozenset(m)))
    if hit:
        raise Refused(f"这个菜单项的快捷键是「{hit}」,是危险操作,SeeU 不点(这一步请你自己来)")


def _int(v):
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


# 苹果菜单「睡眠 / Sleep」(只认整个名字,App 自己的「Sleep Timer」「睡眠模式设置」不算)
BLOCKED_SLEEP = re.compile(r"^\s*(睡眠|Sleep)\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?\s*$", re.I)
# 安全对齐:切换用户(同 Windows、Linux);磁盘工具的「抹掉…」/「Erase…」(整块磁盘抹掉)。都只认整个名字
#   (「Eraser」「抹掉格式」这类不算)
BLOCKED_EXACT = re.compile(r"^\s*(切换用户|切換使用者|Switch User|抹掉|Erase)\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?\s*$", re.I)


def check_menu(path):
    for p in path:
        if BLOCKED_MENU.search(str(p)) or BLOCKED_RESTART.search(str(p)) or BLOCKED_SLEEP.search(str(p)) \
                or BLOCKED_EXACT.search(str(p)):
            raise Refused(f"菜单「{p}」是危险操作,SeeU 不点(这一步请你自己来)")


# ---------------------------------------------------------------- 6. SeeU 自己的浮标
SELF_UI = ("watch_window", "watch_island")      # 进程命令行里带这些 = SeeU 自己的悬浮窗/悬浮标/多任务岛
SELF_SKIP = ("cursor_overlay",)                 # 代理光标、光圈、提示条:永远不接鼠标,查最上层时跳过
_cmds = {}


def _cmdline(pid):
    hit = _cmds.get(pid)
    if hit and time.time() - hit[0] < PROC_TTL_S:      # 同 _info:几秒内有效,进程号会被重用
        return hit[1]
    try:
        out = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True,
                             text=True, timeout=3).stdout
    except Exception:
        out = ""
    _cmds[pid] = (time.time(), out)
    return out


def is_self_ui(pid):
    """这个进程是不是 SeeU 自己的悬浮窗 / 悬浮标 / 多任务岛 / 代理光标。它们是不进程序坞的后台进程、
    窗口在浮动层,认后台 App(Raycast 这类)时要排除,不然 AI 按名字(如 Python)就能后台点到自己的浮标(含 I See)。"""
    cmd = _cmdline(int(pid or 0))
    return any(k in cmd for k in SELF_UI + SELF_SKIP)


def check_point(x, y):
    """借真鼠标点屏幕点 (x, y) 之前调:那里最上层是 SeeU 自己的浮标(又没在让路)→ Refused。查不了就放过。"""
    try:
        import Quartz
        from seeu_lib import watch_window as ww
        passing = ww.passthrough_wids()
        wins = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly
                                                 | Quartz.kCGWindowListExcludeDesktopElements, 0) or []
    except Exception:
        return
    for w in wins:                                   # 从最上层往下
        b = w.get("kCGWindowBounds") or {}
        if not (b.get("X", 0) <= x < b.get("X", 0) + b.get("Width", 0)
                and b.get("Y", 0) <= y < b.get("Y", 0) + b.get("Height", 0)):
            continue
        # Dock 的窗口号称占满全屏,实际不挡点击(跟 seeu_lib.input_guard.window_at 一样跳过)
        if w.get("kCGWindowOwnerName") == "Dock" or float(w.get("kCGWindowAlpha", 1)) <= 0.01 \
                or int(w["kCGWindowNumber"]) in passing:
            continue
        cmd = _cmdline(int(w["kCGWindowOwnerPID"]))
        if any(k in cmd for k in SELF_SKIP):
            continue
        if any(k in cmd for k in SELF_UI):
            raise Refused("这个位置盖着 SeeU 自己的浮标,SeeU 不点自己(防 AI 自己批准自己;这一步请你自己来)")
        return


def main():
    """自检:python3 -m seeu.safety —— 打印这台机器上会被拦的程序和规则条数。"""
    print("运行 SeeU 的程序 pid:", sorted(host_pids()), [(_info(p)[0]) for p in host_pids()])
    print(f"快捷键 {len(BLOCKED_KEYS)} 条,打字内容 {len(BLOCKED_TEXT)} 条,终端 {len(TERMINALS)} 个,系统弹窗 {len(SYSTEM_PROMPTS)} 个")


if __name__ == "__main__":
    main()
