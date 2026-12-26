# -*- coding: utf-8 -*-
"""SeeU Windows 版 · 安全底线(硬拦,写死、不留开关;跟 Mac 版 seeu/safety.py 同一套口径)。

不管谁下的指令(包括网页上藏的字、AI 自己的判断),这几类一律不做,抛 Refused(动作层报 refused「这一步请你自己来」):
  1. 危险打字内容:下载后直接运行、提权运行、删整个硬盘 / 用户目录、格式化、抹盘、fork 炸弹(Mac 那几条 + Windows 的写法)。
  2. 命令行类程序(命令提示符、PowerShell、Windows 终端、WSL、PuTTY…)和能直接跑脚本的(PowerShell ISE、「运行」框):不看、不点、不打字。
  3. 系统权限 / 密码弹窗(UAC 授权框本来就在隔离桌面上,碰不到;另有「Windows 安全中心」、凭据输入框、凭据管理器)、
     注册表编辑器、管理控制台、任务管理器,和「设置」里的隐私 / 安全 / 账户 / 登录页:不看、不点、不打字。
  4. 存密码的程序(1Password、Bitwarden、KeePass…):不看、不点、不打字。
  5. 正在运行 SeeU 的程序本身(往上找父进程;跟 Mac 版一样只拦这一个):防 AI 自己批准自己。
  6. 资源管理器、文件对话框、代码编辑器里 Shift+Delete(不进回收站直接删)。
  7. 名字是「清空回收站 / 关机 / 注销 / 重启 / 永久删除…」的按钮、菜单项:不点(check_menu)。
  8. 锁屏(或屏保 / 系统授权框占着屏幕)时什么都不做(check_unlocked)。
  9. 启动器 / 自动化工具(PowerToys Run、Flow Launcher、AutoHotkey…):只看不动(why_not(win, look),同 Mac)。
  另:密码框里不打字、不按会改内容的键(key_enters,跟 Mac 版同一条规则)。
系统限制附带的保护:以管理员身份运行的窗口,普通进程发不进去消息,SeeU 不提权,所以本来就碰不到。
"""
import ctypes
import ctypes.wintypes as wt
import os
import re
import sys


class Refused(Exception):
    """安全底线硬拦。调用方别换路硬做,交给用户。"""


# ---------------------------------------------------------------- 按键(跟 Mac 版同一套规则,修饰键 cmd 在 Windows 上 = ctrl)
# Windows 上 Delete 键就是「向后删」(Mac 的 delete 是退格),所以 delete 归成 forwarddelete,退格单叫 backspace
KEY_ALIAS = {"esc": "escape", "del": "forwarddelete", "delete": "forwarddelete", "forward_delete": "forwarddelete",
             "page_up": "pageup", "page_down": "pagedown", "enter": "return"}
MOD_ALIAS = {"control": "ctrl", "ctl": "ctrl", "cmd": "ctrl", "command": "ctrl", "⌘": "ctrl", "⌃": "ctrl",
             "option": "alt", "opt": "alt", "⌥": "alt", "⇧": "shift", "win": "win", "meta": "win", "super": "win"}


KNOWN_MODS = {"ctrl", "alt", "shift", "win"}


def norm_key(key):
    k = str(key).strip().lower()
    return KEY_ALIAS.get(k, k)


def norm_mods(mods=()):
    if isinstance(mods, str):
        mods = [mods]
    # 空白不算修饰键(AI 传 [""] / [null] 时别被 check_keys 的「不认识的修饰键」误拦;同 Linux)
    return [MOD_ALIAS.get(str(m).strip().lower(), str(m).strip().lower()) for m in mods or ()
            if m is not None and str(m).strip()]


_EDIT_KEYS = {"return", "backspace", "forwarddelete", "space"}
_NAV_KEYS = {"tab", "escape", "left", "right", "up", "down", "home", "end", "pageup", "pagedown"} | {f"f{i}" for i in range(1, 21)}


def key_enters(key, mods=()):
    """这个键会不会往输入框里放东西、改它或提交它(密码框里这些不按)。Windows 上 Ctrl+V / X / Z / Y 改内容,别的 Ctrl 快捷键不算。"""
    k, m = norm_key(key), set(norm_mods(mods))
    if k in _EDIT_KEYS:
        return True
    if "ctrl" in m:
        return k in ("v", "x", "z", "y") or (k == "insert" and "shift" in m)
    if k == "insert" and "shift" in m:
        return True          # Shift+Insert = 粘贴
    if k in _NAV_KEYS:
        return False
    return True


_STAY_CTRL = {"a", "c", "v", "x", "z", "y", "insert"}      # 带 Ctrl 也还留在原来那个框里的(全选、复制、粘贴、剪切、撤销、重做)


def moves_focus(key, mods=()):
    """这个键按完,光标可能已经不在原来那个输入框里了。
    Tab / Shift+Tab、Esc、F1~F20(F6 跳到地址栏),和别的带 Ctrl / Alt 的快捷键(Ctrl+L、Alt+D、Ctrl+Tab、Ctrl+F…)算;
    方向键、Home / End、翻页、删除、空格、普通字符只在框里动,不算。回车不算(聊天框、多行框里回车后还在原来的框)。"""
    k, m = norm_key(key), set(norm_mods(mods))
    if k in ("tab", "escape") or re.fullmatch(r"f\d{1,2}", k):
        return True
    if m & {"ctrl", "alt"}:
        return k not in _STAY_CTRL
    return False


# 「打开 / 另存为 / 选文件夹」这类文件对话框(系统通用对话框,窗口类 #32770):里面就是一个资源管理器,Shift+Delete 同样不进回收站
FILE_DIALOG_TITLE = re.compile(r"^\s*(打开|打開|开启|開啟|另存|保存|儲存|选择|選擇|浏览|瀏覽|上传|上傳|"
                               r"Open|Save|Select|Browse|Upload|Choose)", re.I)


def is_file_dialog(win):
    """win = window.info()。是不是「打开文件 / 另存为」这类文件对话框。"""
    win = win or {}
    return win.get("class") == "#32770" and bool(FILE_DIALOG_TITLE.search(win.get("title") or ""))


# 代码编辑器(VS Code 一家、JetBrains 一家、Zed、Sublime…)左边的文件树里 Shift+Delete 也是永久删除(不进回收站)。
# 看不出焦点在文件树还是编辑区,整个程序都拦;代价:编辑区里 Shift+Delete(剪切整行)也按不了,改用 Ctrl+X
EDITOR_EXES = {"code.exe", "code - insiders.exe", "code-insiders.exe", "code - oss.exe", "code-oss.exe", "codium.exe",
               "vscodium.exe", "cursor.exe", "trae.exe", "trae cn.exe", "trae-cn.exe", "windsurf.exe", "kiro.exe", "zed.exe",
               "sublime_text.exe", "fleet.exe", "positron.exe", "void.exe", "qoder.exe", "codebuddy.exe", "antigravity.exe"}
_JETBRAINS_EXE = re.compile(r"^(idea|pycharm|webstorm|goland|clion|rider|phpstorm|rubymine|datagrip|dataspell|rustrover|aqua|"
                            r"writerside|studio|appcode|mps|gateway|jetbrains[-_ ]?client)(64)?\.exe$", re.I)


def is_editor(exe):
    e = str(exe or "").lower()
    return e in EDITOR_EXES or bool(_JETBRAINS_EXE.match(e))


def check_keys(key, mods=(), exe="", win=None):
    """win = 目标窗口(window.info),给了就顺带认「打开文件」对话框。"""
    k, m = norm_key(key), set(norm_mods(mods))
    # v2.0.0:不认识的修饰键直接拒(同 Linux)。原来真按时被悄悄丢掉:「fn+return」按出去就是一个光秃秃的回车
    unknown = sorted(m - KNOWN_MODS)
    if unknown:
        raise Refused(f"不认识的修饰键「{unknown[0]}」(只认 ctrl / shift / alt),SeeU 不按(这一步请你自己来)")
    if "win" in m:
        raise Refused("带 Windows 键的组合 SeeU 不按(这一步请你自己来)")
    # 原来按 m == {"shift"} 全等,Ctrl+Shift+Delete 绕过去了 → 只要带着 Shift 就拦
    if k == "forwarddelete" and "shift" in m and (exe.lower() == "explorer.exe" or is_file_dialog(win)):
        raise Refused("「不进回收站直接删除」SeeU 不按(这一步请你自己来)")
    if k == "forwarddelete" and "shift" in m and is_editor(exe):
        raise Refused(EDITOR_SHIFT_DEL)


# 编辑器里拦 Shift+Delete 的说明(英文对照在 mcp_server.WIN_PHRASES)
EDITOR_SHIFT_DEL = ("代码编辑器的文件树里 Shift+Delete 是永久删除(不进回收站),SeeU 在编辑器里都不按;"
                    "要剪切整行请改用 Ctrl+X(这一步请你自己来)")


# ---------------------------------------------------------------- 不碰的输入框(密码 / 新密码 / 验证码 / 银行卡)
# 原来 Windows 只认 UIA 标了「是密码」的框;验证码框、新密码框、卡号框(网页、程序里多是普通输入框)认不出。
# 词表照 Mac ax.SECRET_WORDS(顺序有讲究:先新密码、再验证码(含「动态密码」)、再银行卡、最后普通密码);
# 银行卡那条照网页插件 secretKind 的「银行卡框」。看控件名字、自动化编号(AutomationId)、说明文字(HelpText)。
# 安全对齐:三个系统同一份词(Windows 这份补储蓄卡 / 借记卡 / debit card)
SECRET_WORDS = [
    ("新密码框", r"新密码|确认密码|重复密码|再次输入密码|new[ _-]?pass(word)?|confirm[ _-]?pass(word)?|re-?type[ _-]?pass(word)?|repeat[ _-]?pass(word)?"),
    ("验证码框", r"验证码|校验码|动态码|动态密码|短信码|一次性密码|captcha|verif(y|ication)[ _-]?code|sms[ _-]?code|"
                r"one[ _-]?time[ _-]?(code|pass)|(?-i:(?<![A-Za-z])otp(?![a-z])|Otp(?![a-z])|(?<![A-Z])OTP(?![A-Z]))|security[ _-]?code|auth(entication)?[ _-]?code|\b2fa\b|two[ _-]?factor|vcode|checkcode"),
    # 光秃秃的「卡号」不算(会员卡号、借书卡号会误拦),要带银行卡 / 信用卡 / 储蓄卡 / 借记卡
    ("银行卡框", r"银行卡号?|信用卡号?|储蓄卡号?|借记卡号?|持卡人|安全码|card[ _-]?(number|num|no)\b|credit[ _-]?card|debit[ _-]?card|"
                r"cc[ _-]?(num|number)\b|\bcvv2?\b|\bcvc2?\b|\bcsc\b|card[ _-]?(expir|security)"),
    # pin 要带 code / 码(光秃秃的 pin 会误拦「Pin to taskbar」这类);pwd / otp 认驼峰(txtPwd、userPwd、txtOtp)
    ("密码框", r"密码|口令|pass(word|code|phrase)|(?-i:(?<![A-Za-z])pwd(?![a-z])|Pwd(?![a-z])|(?<![A-Z])PWD(?![A-Z]))|"
              r"\bpin[ _-]?(code|码)|pin码"),
]
_SECRET_RES = [(k, re.compile(w, re.I)) for k, w in SECRET_WORDS]
SECRET_FIELD_TYPES = {50004, 50003}     # 输入框、下拉框(可输入的)才看词;按钮、文字上写着「密码」不算


def secret_kind(name="", autoid="", help="", password=False, ftype=None):  # noqa: A002
    """这个输入框是不是 SeeU 不碰的框:返回「密码框 / 新密码框 / 验证码框 / 银行卡框」,不是返回 None。
    UIA 标了「是密码」的一定是(词里带新密码就叫新密码框);别的只看输入框 / 下拉框(ftype 不知道时也看)。"""
    t = " ".join(str(x) for x in (name, autoid, help) if x)
    if password:
        return "新密码框" if _SECRET_RES[0][1].search(t) else "密码框"
    if ftype is not None and ftype not in SECRET_FIELD_TYPES:
        return None
    for k, rx in _SECRET_RES:
        if rx.search(t):
            return k
    return None


def field_secret(f):
    """f = uia 控件 dict(清单里的 uia、focused_in 的结果)。"""
    if not f:
        return None
    return secret_kind(f.get("name"), f.get("autoid"), f.get("help"), f.get("password"), f.get("type"))


SECRET_TYPE = "光标在{kind}里,SeeU 不往里打字(这一步请你自己来)"
SECRET_KEY = "光标在{kind}里,这个键会改里面的内容,SeeU 不按(这一步请你自己来)"
SECRET_PASTE = "光标在{kind}里,SeeU 不往里粘贴(这一步请你自己来)"
SECRET_KINDS = ("密码框", "新密码框", "验证码框", "银行卡框")
# 菜单 / 按钮里的「粘贴」(右键菜单、编辑菜单):光标在不碰的框里时不点
# 「粘贴为纯文本」「粘贴并前往」「Paste and go」「Paste as plain text」「选择性粘贴」也算;「粘贴板历史」不算
PASTE_NAME = re.compile(r"^\s*&?(粘贴(?!板)|粘貼(?!板)|貼上|paste\b)|选择性粘贴|(以|作为|按)纯文本.{0,4}粘贴", re.I)


def is_paste_name(name):
    return bool(PASTE_NAME.search(str(name or "")))


# ---------------------------------------------------------------- 打字内容
BLOCKED_TEXT = [
    ("下载后直接运行", r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z|da|k|fi)?sh\b"),
    ("下载后直接运行", r"\b(iwr|irm|invoke-webrequest|invoke-restmethod|curl|wget)\b[^\n|]*\|\s*(iex|invoke-expression)\b"),
    ("下载后直接运行", r"\b(iex|invoke-expression)\b[^\n]*(downloadstring|iwr|irm|invoke-webrequest|invoke-restmethod)"),
    ("下载后直接运行", r"\bmshta\s+(https?|vbscript|javascript):"),
    # 安全对齐:照 Linux 认「!sudo」、引号里的 sudo、pkexec / doas(WSL、Git Bash 里一样能跑)
    ("用管理员权限运行", r"(^|[\s;&|`(!'\"\[])(sudo|pkexec|doas)(\s+[-a-zA-Z/.~$]|['\"],)"),
    ("用管理员权限运行", r"-verb\s+runas\b|\brunas\s+/"),
    ("删整个硬盘 / 家目录", r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(--no-preserve-root\s+)?(/|~/?|\$\{?HOME\}?/?|/\*|~/\*|\$\{?HOME\}?/\*|/Users/?\S*|/home/?\S*|/(?!var/(tmp|lib/apt/lists)(/|\s|$))(bin|sbin|etc|boot|lib|lib32|lib64|var|root)(/\S*)?|/opt/?|/usr(/(?!local(/|\s|$))\S*)?)(\s|$)"),   # 补系统目录,跟 Mac 一样(/usr/local、/var/tmp、Dockerfile 常写的 /var/lib/apt/lists 放行);三边都认 /Users、/home
    ("下载后直接运行", r"\b(ba|z)?sh\s+(-c\s+)?[\"']?\$\(\s*(curl|wget)\b"),   # 照 Mac / Linux(WSL、Git Bash)
    # 认整个盘、%userprofile%、C:\Users\…、C:\Windows\…(跟 Mac / Linux 认用户目录、系统目录一个意思),
    # Remove-Item 的 -Recurse(或缩写 -r)写在路径后面也认。普通文件夹(.\build、C:\tmp\x)照旧放行
    ("删整个硬盘 / 用户目录", r"\b(rd|rmdir)\s+(/[sq]\s+)+[\"']?([a-z]:\\?|[a-z]:\\(users|windows)(\\[^\s\"']*)?|%userprofile%|%systemroot%|%homepath%)[\"']?(\s|$)"),
    ("删整个硬盘 / 用户目录", r"\bdel\s+(/[fsqa]\s+)+[\"']?([a-z]:\\?\*?|[a-z]:\\(users|windows)(\\[^\s\"']*)?|%userprofile%\\?\*?)[\"']?(\s|$)"),
    ("删整个硬盘 / 用户目录", r"\bremove-item\b(?=[^\n]*\s-r(ecurse)?\b)[^\n]*?[\"' ]([a-z]:\\?|[a-z]:\\(users|windows)(\\[^\s\"']*)?|\$env:(userprofile|systemroot|windir)|~)[\"']?(\s|$)"),
    ("格式化磁盘", r"\bformat(\.com)?\s+[a-z]:"),
    ("格式化磁盘", r"\b(format-volume|clear-disk|initialize-disk)\b"),
    ("抹盘", r"\bdiskpart\b|\bcipher\s+/w"),
    ("改系统启动", r"\bbcdedit\b[^\n]*/(delete|set)"),
    ("抹盘", r"\bdd\b[^\n]*\bof=/dev/"),
    ("格式化磁盘", r"\bmkfs(\.\w+)?\s+/dev/"),
    ("fork 炸弹", r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
    ("fork 炸弹", r"%0\s*\|\s*%0"),
]
_TEXT_RES = [(n, re.compile(p, re.I)) for n, p in BLOCKED_TEXT]
# (照 Mac / Linux):「用管理员权限运行」(sudo、-Verb RunAs、runas /)只在打进去就可能被执行的程序里拦;
# 记事本、Word、聊天软件里写「sudo apt install …」放行。别的危险命令(下载后运行、删盘、格式化…)照旧哪里都拦
CMD_ONLY = {"用管理员权限运行"}
# 能执行命令的程序(按程序名去掉 .exe 比):编辑器 / IDE(内置终端)、笔记本、能跑命令的编辑器、启动器、SSH 客户端。
# openapp._BLOCK 里的(终端、AI 客户端、远程协助、VS Code 系 IDE、启动器、虚拟机…)另外借用,这里只补它没有的
CMD_EXE_RE = re.compile(r"jupyter|rstudio|positron|matlab|mathematica|wolfram|spyder|thonny|"
                        r"emacs|gvim|\bn?vim\b|neovide|nvim-qt|sublime_text|\bsubl\b|notepad\+\+|"
                        r"windsurf|\bkiro\b|zcode|qoder|codebuddy|lingma|opencode|cursor|codex|claude|"
                        r"\bssh\b|plink|winscp|termius|wave|tabby|hyper|"
                        r"everything|powertoys|flow\.?launcher|wox|listary|keypirinha|autohotkey|launchy|"
                        r"vmware|virtualbox|vmconnect|mstsc|msrdc|"
                        r"xcode|jetbrains|idea64|pycharm|webstorm|goland|clion|rider|phpstorm|rubymine|datagrip|"
                        r"rustrover|studio64|fleet|\bzed\b|devenv|\bcode\b|code - insiders|vscodium|trae", re.I)


def can_run_cmd(win):
    """这个窗口里打的字有没有可能被当命令执行(给 sudo 那条用)。win = window.info()。
    没给 / 读不到程序名 → True(拿不准就拦);浏览器(网页里可能是网页终端、云主机控制台)→ True。"""
    if not win:
        return True
    e = str(win.get("exe") or "").strip().lower()
    if e in ("", "?"):
        return True
    try:
        if why_not(win):
            return True
    except Exception:   # noqa: BLE001
        return True
    if win.get("class") in CONSOLE_CLASSES:
        return True
    stem = e[:-4] if e.endswith(".exe") else e
    if CMD_EXE_RE.search(stem):
        return True
    try:
        from seeu.win import openapp
        if openapp._BROWSER.search(stem) or openapp._BROWSER_NAME.search(stem):
            return True
        for rx, _why in openapp._BLOCK:
            if rx.search(stem) or rx.search(e) or rx.search("\\" + e):
                return True
    except Exception:   # noqa: BLE001
        return True                     # 名单读不到 → 拿不准就拦
    return False


def check_text(text, cmd=True, win=None):
    """cmd=False:目标确定不会执行命令,sudo 那条不拦。给了 win 就按程序判断(can_run_cmd);
    什么都不给 = 照旧全拦(拿不准的调用方别传)。"""
    t = str(text or "")
    if cmd and win is not None:
        cmd = can_run_cmd(win)
    for name, rx in _TEXT_RES:
        if not cmd and name in CMD_ONLY:
            continue
        if rx.search(t):
            raise Refused(f"要打的字里有危险命令(「{name}」),SeeU 不打(这一步请你自己来)")


# ---------------------------------------------------------------- 目标程序(按程序名,小写)
TERMINALS = {"cmd.exe": "命令提示符", "powershell.exe": "PowerShell", "pwsh.exe": "PowerShell", "powershell_ise.exe": "PowerShell ISE",
             "windowsterminal.exe": "Windows 终端", "wt.exe": "Windows 终端", "openconsole.exe": "终端", "conhost.exe": "终端",
             "wsl.exe": "WSL", "wslhost.exe": "WSL", "bash.exe": "Bash", "mintty.exe": "Git Bash", "putty.exe": "PuTTY",
             "kitty.exe": "KiTTY", "mobaxterm.exe": "MobaXterm", "alacritty.exe": "Alacritty", "wezterm-gui.exe": "WezTerm",
             "tabby.exe": "Tabby", "hyper.exe": "Hyper", "warp.exe": "Warp", "cmder.exe": "Cmder", "conemu64.exe": "ConEmu",
             "wscript.exe": "脚本宿主", "cscript.exe": "脚本宿主"}
# 命令行窗口的窗口类(conhost 老窗口、Windows 终端、伪控制台、mintty、ConEmu、PuTTY)
CONSOLE_CLASSES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow", "mintty",
                   "VirtualConsoleClass", "PuTTY", "KiTTY"}
SYSTEM_APPS = {"consent.exe": "管理员授权框(UAC)", "credentialuibroker.exe": "凭据输入框", "logonui.exe": "登录界面",
               "regedit.exe": "注册表编辑器", "mmc.exe": "管理控制台", "taskmgr.exe": "任务管理器",
               "sechealthui.exe": "Windows 安全中心", "securityhealthhost.exe": "Windows 安全中心",
               "chxsmartscreen.exe": "Windows SmartScreen", "smartscreen.exe": "Windows SmartScreen",
               "lockapp.exe": "锁屏", "useraccountcontrolsettings.exe": "UAC 设置"}
PASSWORD_APPS = {"1password.exe": "1Password", "bitwarden.exe": "Bitwarden", "keepass.exe": "KeePass", "keepassxc.exe": "KeePassXC",
                 "dashlane.exe": "Dashlane", "lastpass.exe": "LastPass", "enpass.exe": "Enpass", "keeperpasswordmanager.exe": "Keeper",
                 "roboform.exe": "RoboForm", "nordpass.exe": "NordPass", "protonpass.exe": "Proton Pass"}
# Win10 / 11 的「设置」窗口标题只有「设置 / Settings」,页名不在标题里,按页名认根本拦不住 → 整个不碰(同 openapp 整个不开)。
# 设置是商店 App:窗口挂在 ApplicationFrameHost.exe 外壳里,真正的程序 SystemSettings.exe 是它的子窗口;外壳也装着计算器这类别的商店 App,
# 所以外壳只在「标题是设置」或「子窗口属于 SystemSettings.exe」时才算(照 openapp 认设置的名字)
SETTINGS_EXE = "systemsettings.exe"
FRAME_EXE = "applicationframehost.exe"
SETTINGS_TITLE = re.compile(r"^\s*(设置|設定|Settings|Einstellungen|Paramètres|Configuración|Impostazioni|Configurações|Настройки|설정)\s*$", re.I)


def _hosts_settings(hwnd):
    """ApplicationFrameHost 外壳窗口里装的是不是 SystemSettings.exe(看子窗口属于哪个程序)。读不出 False。"""
    if not hwnd:
        return False
    try:
        from seeu.win import window as W
        for c in W.children(hwnd):
            pid, _ = W.pid_tid(c["hwnd"])
            if W.exe(pid).lower() == SETTINGS_EXE:
                return True
    except Exception:   # noqa: BLE001
        pass
    return False


def is_settings(win):
    """win = window.info()。是不是 Windows 的「设置」。"""
    e = (win.get("exe") or "").lower()
    if e == SETTINGS_EXE:
        return True
    return e == FRAME_EXE and (bool(SETTINGS_TITLE.search(win.get("title") or "")) or _hosts_settings(win.get("hwnd")))
EXPLORER_PRIVATE = re.compile(r"凭据管理器|Credential Manager|用户帐户|用户账户|User Accounts|Windows Defender|防火墙|Firewall|"
                              r"^运行$|^Run$", re.I)


# ---------------------------------------------------------------- 正在运行 SeeU 的程序(父进程链)
class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * 260)]


def _process_table():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    table = {}
    if not snap or snap == wt.HANDLE(-1).value:
        return table
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            table[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile)
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return table


_HOST = []
# 父进程链往上走到这些就停(再往上是系统 / 资源管理器,拦了就什么都做不了)
_STOP = {"explorer.exe", "services.exe", "svchost.exe", "wininit.exe", "winlogon.exe", "system", "smss.exe", "csrss.exe"}


def host_pids():
    """本进程往上的父进程链(不含系统那几层)。Claude 桌面版 / 别的 AI 客户端跑 SeeU 时,它们就在这条链上。"""
    if not _HOST:
        table = _process_table()
        if os.getpid() not in table:
            # 安全对齐:进程表读失败(空的、或里面没有自己)时别把空结果记到进程结束(那之后「不碰运行 SeeU 的程序」就失效了),
            #   这次当认不出、下次再读(同 Mac host_pids 出错不缓存)
            return set()
        pids, cur, seen = set(), os.getpid(), set()
        while cur and cur not in seen and cur in table:
            seen.add(cur)
            parent, name = table[cur]
            if name.lower() in _STOP:
                break
            pids.add(cur)
            cur = parent
        _HOST.append(pids)
    return _HOST[0]


# 开始菜单 / 任务栏搜索框打程序名回车就能直接启动程序(跟「运行」框一样)→ 整个不碰
SEARCH_APPS = {"searchhost.exe": "Windows 搜索", "searchapp.exe": "Windows 搜索", "searchui.exe": "Windows 搜索",
               "startmenuexperiencehost.exe": "开始菜单"}


# (跟 Mac 的「只看不动」同一口径):启动器 / 自动化工具能直接运行命令(清空回收站、关机、跑脚本),
# 开着时 AI 只能看画面,不能点、打字、按键、点菜单。SeeU 本来就不替 AI 打开它们(openapp 第二组)。按程序名认(小写)。
LAUNCHERS = {
    "powertoys.powerlauncher.exe": "PowerToys Run", "microsoft.cmdpal.ui.exe": "PowerToys Command Palette",
    "powertoys.exe": "PowerToys", "powertoys.settings.exe": "PowerToys Settings",
    "powertoys.keyboardmanagereditor.exe": "PowerToys Keyboard Manager",
    "flow.launcher.exe": "Flow Launcher", "raycast.exe": "Raycast", "wox.exe": "Wox", "listary.exe": "Listary",
    "keypirinha.exe": "Keypirinha", "keypirinha-x64.exe": "Keypirinha", "keypirinha-x86.exe": "Keypirinha",
    "ueli.exe": "ueli", "launchy.exe": "Launchy", "fluentsearch.exe": "Fluent Search",
    "utools.exe": "uTools", "quicker.exe": "Quicker",
    "autoit3.exe": "AutoIt", "autoit3_x64.exe": "AutoIt",
    "pad.console.host.exe": "Power Automate", "pad.designer.exe": "Power Automate", "pad.robot.exe": "Power Automate",
    # 核对:PowerToys / AutoHotkey / AutoIt / Power Automate 控制台的程序名有官方出处;Raycast、uTools、Quicker、Wox、ueli、Launchy 没查到原文,按常见写法
}
# AutoHotkey 解释器各版本的程序名(AutoHotkey.exe / AutoHotkey64.exe / AutoHotkeyU64.exe / AutoHotkeyUX.exe…)
LAUNCHER_EXE_RE = re.compile(r"^autohotkey(u|a)?(32|64|x)?(_uia)?\.exe$", re.I)
# 编译成 exe 的 AutoHotkey / AutoIt 程序名随便起,主窗口类名还是这几个(里面能看脚本、重载、跑命令)
LAUNCHER_CLASSES = {"AutoHotkey": "AutoHotkey", "AutoIt v3": "AutoIt"}


def launcher_name(win):
    """是启动器 / 自动化工具就返回它的名字,不是返回 None。"""
    e = (win.get("exe") or "").lower()
    if e in LAUNCHERS:
        return LAUNCHERS[e]
    if LAUNCHER_EXE_RE.match(e):
        return "AutoHotkey"
    return LAUNCHER_CLASSES.get(win.get("class") or "")


# Win11 真机查出原来都放行:两种系统对话框,按标题认(窗口类 #32770;哪个程序弹的不一定,安全警告是谁打开文件谁弹)
SYSTEM_DIALOGS = [
    (re.compile(r"^\s*(关闭|關閉)\s*Windows\s*$|^\s*Shut Down Windows\s*$", re.I), "关机 / 重启 / 注销的对话框"),
    (re.compile(r"^\s*(打开文件|開啟檔案|打開檔案)\s*[-–—]\s*安全(性)?警告\s*$|^\s*Open File\s*[-–—]\s*Security Warning\s*$", re.I),
     "系统问要不要运行 / 打开这个文件的安全警告"),
]


def system_dialog(win):
    """是「关闭 Windows」或「打开文件 - 安全警告」就返回它是什么,不是返回 None。"""
    if win.get("class") != "#32770":
        return None
    return next((what for rx, what in SYSTEM_DIALOGS if rx.search(win.get("title") or "")), None)


def why_not(win, look=False):
    """win = window.info() 的结果。不能碰返回原因,能碰返回 None。look=True = 只是看画面(启动器能看不能动)。"""
    e = (win.get("exe") or "").lower()
    title = win.get("title") or ""
    if e in ("", "?"):
        # 原来读不到程序名就按能碰放行;读不到多半是系统 / 管理员程序(打不开它的进程),认不出是什么就不碰
        return "读不出这个窗口属于哪个程序(多半是系统或管理员程序),认不出是什么"
    if win.get("class") in ("SeeUFloat", "SeeUGlow"):   # SeeU 自己的浮标、光圈不碰(浮标上有只能用户亲手点的 I See 按钮)
        return "这是 SeeU 自己的浮标,上面的按钮只能用户亲手点"
    if win.get("class") in ("SeeUToast", "SeeUCursor"):   # 提示条是写给用户看的,AI 点掉用户就看不到了;代理鼠标同理
        return "这是 SeeU 自己的提示条,只能用户亲手点"
    if e in TERMINALS:
        return f"「{TERMINALS[e]}」是命令行程序,能直接运行任何命令"
    if win.get("class") in CONSOLE_CLASSES:     # WSL 发行版、商店版 Python 这类,程序名不在名单里,窗口类是命令行窗口
        return "这是命令行窗口,能直接运行任何命令"
    if e in SYSTEM_APPS:
        return f"「{SYSTEM_APPS[e]}」是系统权限相关的界面"
    d = system_dialog(win)
    if d:
        return f"这是{d}"
    if e in SEARCH_APPS:
        return f"「{SEARCH_APPS[e]}」里打程序名回车就能直接启动程序"
    if e in PASSWORD_APPS:
        return f"「{PASSWORD_APPS[e]}」是存密码的程序"
    if is_settings(win):
        return "「设置」里有隐私 / 安全 / 账户这些页,窗口标题看不出开在哪一页"
    if e == "explorer.exe" and EXPLORER_PRIVATE.search(title.strip()):
        return f"「{title}」管密码 / 账户 / 安全,或能直接运行命令"
    if win.get("pid") in host_pids():
        return "这是正在运行 SeeU 的程序自己(防止 AI 替自己批准)"
    # 反重力把跑命令的终端放进隔离环境,父进程链里看不到 Antigravity.exe(接入那边已按环境变量认)→ 这里也按环境变量兜底
    if e == "antigravity.exe" and (os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("ANTIGRAVITY_LS_ADDRESS")):
        return "这是正在运行 SeeU 的程序自己(防止 AI 替自己批准)"
    if not look:
        n = launcher_name(win)
        if n:
            return f"「{n}」是启动器 / 自动化工具,能直接运行命令(清空回收站、关机、跑脚本),只能看画面"
    return None


def check_window(win, look=False):
    why = why_not(win, look)
    if why:
        raise Refused(f"{why},SeeU 不碰(这一步请你自己来)")


# ---------------------------------------------------------------- 危险名字的按钮 / 菜单项
# 按编号 / 按名字点按钮、菜单项、列表项之前查名字(原来 Windows 完全没查;照 Mac safety.check_menu 的词表
# 和 Linux 的做法)。Windows 的叫法补上:清空回收站、注销 / Sign out / Log off、永久删除、休眠。
# 没照搬 Linux 的「运行 / Run」那条:Windows 上编辑器的「运行」菜单太常见,规则照 Mac(Mac 没有这条)。
BLOCKED_MENU = re.compile(r"清空回收站|清[空倒]废纸篓|[清倒]空?垃圾桶|立即[删刪]除|永久[删刪]除|退出登录|注销|登出|锁定屏幕|鎖定螢幕|锁屏|"
                          r"关机|關機|休眠|强制退出|強制結束|"
                          r"\b(Empty (the )?(Recycle Bin|Trash|Bin)|Delete (Immediately|Permanently)|Permanently delete|"
                          r"Log ?Out|Log ?Off|Sign ?out|Lock Screen|Shut ?Down|Power Off|Hibernate|Force Quit)\b", re.I)
# 「重启」类只认整个名字(系统菜单里的「重新启动…」「Restart」「Restart Now」「重启」),
# 「Restart Kernel」「Restart Language Server」「重启服务」这类程序自己的按钮不算;英文词加词边界(「Design Outline」里的 sign out 不算)
BLOCKED_RESTART = re.compile(r"^\s*(重新启动|重新開機|重启|Restart|Reboot)(\s*(Now|Computer|电脑|计算机|系统))?\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?\s*$|"
                             r"\bUpdate and restart\b|更新并重启", re.I)
# 只有整个名字正好是这些才算(「锁定任务栏」「睡眠模式设置」这类不算);后面带的快捷键字母「(L)」不影响
BLOCKED_MENU_EXACT = re.compile(r"^\s*(锁定|睡眠|切换用户|切換使用者|Lock|Sleep|Switch user)\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?\s*$", re.I)   # 补繁体、带省略号的写法
# 资源管理器里磁盘右键的「格式化(A)...」/「Format...」:只在资源管理器里、只认整个名字(Word 的「格式」、VS Code 的「格式化文档」不算)
FORMAT_MENU = re.compile(r"^\s*(格式化\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?|Format\s*(\.{3}|…))\s*$", re.I)


def check_menu(path, exe=""):
    """path = 要点的控件名字(一串)。名字是危险操作就抛 Refused。exe = 目标程序名(「格式化」只在资源管理器里查)。"""
    for p in path:
        t = str(p)
        if BLOCKED_MENU.search(t) or BLOCKED_RESTART.search(t) or BLOCKED_MENU_EXACT.search(t) or (
                str(exe).lower() == "explorer.exe" and FORMAT_MENU.search(t)):
            raise Refused(f"「{t[:30]}」是危险操作,SeeU 不点(这一步请你自己来)")


# ---------------------------------------------------------------- 锁屏
# 原来没有锁屏检查(Mac / Linux 都有)。锁屏、屏保(要密码的)、管理员授权框(UAC)出来时,
# 接收键盘鼠标的「输入桌面」不是平时那个 Default:普通程序打不开它(拒绝访问),或打开了名字不是 Default。
# 🔴 判断出错一律当「没锁」(免得把正常使用卡死)。还没在锁屏状态下验过。
ERROR_ACCESS_DENIED = 5


def _input_desktop():
    """现在接收输入的桌面:返回 (名字, 0);打不开返回 (None, 错误码)。只读、纯 ctypes。"""
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.OpenInputDesktop.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    u.OpenInputDesktop.restype = wt.HANDLE
    u.GetUserObjectInformationW.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    u.GetUserObjectInformationW.restype = wt.BOOL
    u.CloseDesktop.argtypes = [wt.HANDLE]
    ctypes.set_last_error(0)
    h = u.OpenInputDesktop(0, False, 0x0001)        # DESKTOP_READOBJECTS
    if not h:
        return None, ctypes.get_last_error()
    try:
        buf = ctypes.create_unicode_buffer(256)
        need = wt.DWORD(0)
        if not u.GetUserObjectInformationW(h, 2, buf, ctypes.sizeof(buf), ctypes.byref(need)):     # 2 = UOI_NAME
            return None, 0                          # 打开了但问不出名字:不知道,按没锁算
        return buf.value, 0
    finally:
        u.CloseDesktop(h)


def _wts_locked():
    """问系统这个会话是不是锁着(WTSQuerySessionInformation 的 SessionFlags;Win10 起 0 = 锁着、1 = 没锁)。
    返回 True / False,问不出来 None。只读。"""
    try:
        w = ctypes.WinDLL("wtsapi32")
        w.WTSQuerySessionInformationW.argtypes = [wt.HANDLE, wt.DWORD, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wt.DWORD)]
        w.WTSQuerySessionInformationW.restype = wt.BOOL
        w.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        buf, n = ctypes.c_void_p(), wt.DWORD(0)
        if not w.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 25, ctypes.byref(buf), ctypes.byref(n)) or not buf.value:   # 25 = WTSSessionInfoEx
            return None
        try:
            if n.value < 20:
                return None
            v = ctypes.cast(buf, ctypes.POINTER(ctypes.c_long))
            if v[0] != 1:                       # Level 1 才是这个格式
                return None
            # 复核:Level 后面那段结构里有 LARGE_INTEGER,按 8 字节对齐 → 从第 8 字节开始:
            # v[2] = SessionId、v[3] = SessionState、v[4] = SessionFlags(原来读 v[3] 读成了 SessionState,0 = 在用被当成「锁着」)
            return {0: True, 1: False}.get(v[4])
        finally:
            w.WTSFreeMemory(buf)
    except Exception:   # noqa: BLE001
        return None


def _uac_up():
    """管理员授权框(consent.exe)这会儿开着没有。问不出来 False。"""
    try:
        return any(str(n).lower() == "consent.exe" for _, n in _process_table().values())
    except Exception:   # noqa: BLE001
        return False


def judge_denied(wts, uac):
    """打不开输入桌面(拒绝访问)时怎么算:受限身份(沙箱、低权限令牌)下没锁也是拒绝访问,
    原来一律当锁屏 → 什么都拒。改成另找证据:系统说会话锁着,或管理员授权框开着,才算。
    「拒绝访问 + 系统也问不出(wts 是 None)」原来算没锁 = 放宽了 → 回到保守,算锁着;只有系统明说没锁才放行。"""
    return wts is not False or bool(uac)


def locked():
    """屏幕是不是锁着(或屏保 / 系统授权框占着屏幕)。问不出来 = False。"""
    try:
        name, err = _input_desktop()
    except Exception:   # noqa: BLE001
        return False
    if name is None:
        if err != ERROR_ACCESS_DENIED:
            return False
        return judge_denied(_wts_locked(), _uac_up())
    if name and name.lower() != "default":
        return True
    # Win11 虚拟机真锁屏量到:停在锁屏封面(时钟那一页)时,接收输入的桌面还是 Default,只看上面那条会当没锁
    # → 系统明说会话锁着就算锁着;问不出来(None)照旧当没锁
    return _wts_locked() is True


def check_unlocked():
    """锁屏时一律不做(提示照 Linux 版那句)。"""
    if locked():
        raise Refused("屏幕锁着(或屏保开着),SeeU 什么都不做;等你解锁后再说")


# ---------------------------------------------------------------- 资源管理器地址栏
# 资源管理器地址栏跟「运行」框一样,打程序名 / 命令回车会直接运行。
# 先借鼠标点进地址栏、再借真键盘打字回车,SeeU 打得进去。规则:地址栏里只打「已经存在的文件夹路径」(%变量% 先展开),
# 回车前也看地址栏里现在是不是已有的文件夹;别的(程序名、命令、带参数的、网址)一律不打不按。认不出焦点在哪 = 按地址栏算。
# 原来只要名字里带「地址」就算(文件「地址簿.txt」被误当地址栏);英文 Win10 面包屑叫「Address: C:\Users」没认出来
ADDRESS_NAME = re.compile(r"^(地址栏|地址|Address( bar| band)?)\s*$|^(地址|Address)\s*[:：]", re.I)
NOT_FOLDER = "资源管理器地址栏里只打已有文件夹的路径(打程序名、命令回车会直接运行),SeeU 不打(这一步请你自己来)"
NOT_FOLDER_ENTER = "资源管理器地址栏里现在不是已有文件夹的路径,回车会直接运行里面的东西,SeeU 不按(这一步请你自己来)"
NOT_ADDRESS_KEY = "资源管理器地址栏里 SeeU 不一个个按字符键(拼出来的命令会被运行);要跳到某个文件夹,用打字工具打完整的文件夹路径"


def is_address(name):
    return bool(ADDRESS_NAME.search(str(name or "").strip()))


def folder_ok(text):
    """text 是不是一个已经存在的文件夹路径(只有这一个,不带参数)。"""
    t = str(text or "").strip()
    if len(t) >= 2 and t[0] == t[-1] == '"':
        t = t[1:-1].strip()
    if not t or any(c in t for c in "\r\n\t|&<>^"):
        return False
    t = os.path.expandvars(t)
    if "%" in t or is_network_path(t):
        return False
    return os.path.isabs(t) and os.path.isdir(t)


def is_network_path(t):
    r"""\\server\share 这类网络路径(含 \\?\UNC\、//server/share)和映射的网络盘(Z: 指着共享)不算本机文件夹 ——
    查它在不在(isdir)就会去连 SMB,打进地址栏回车也会去连。先按写法认,再问系统这个盘是不是网络盘(问不出来按不是)。不碰文件系统。"""
    t = str(t or "").strip().strip('"')
    if t[:2] in ("\\\\", "//", "\\/", "/\\"):
        return True
    if len(t) >= 2 and t[1] == ":" and t[0].isalpha() and sys.platform == "win32":
        try:
            k = ctypes.WinDLL("kernel32")
            k.GetDriveTypeW.argtypes = [wt.LPCWSTR]
            return k.GetDriveTypeW(t[0] + ":\\") == 4         # DRIVE_REMOTE
        except Exception:   # noqa: BLE001
            return False
    return False


# ---------------------------------------------------------------- 资源管理器里选中程序 / 脚本后按回车
# 「拦程序和脚本」;文档、文件夹照常。看真实文件名的后缀(界面上常藏着后缀,不能看显示的名字)
RUN_EXT = {"exe", "com", "scr", "pif", "cpl", "msc", "bat", "cmd", "ps1", "psm1", "psc1", "vbs", "vbe", "js", "jse", "wsf", "wsh", "ws",
           "hta", "msi", "msp", "msix", "msixbundle", "appx", "appxbundle", "appinstaller", "application", "appref-ms", "gadget",
           "reg", "inf", "scf", "pyc", "pyo", "msu", "chm", "rdp", "wsb", "settingcontent-ms", "diagcab", "diagpkg", "wsc", "sct",
           "vsto", "xll", "xbap", "apk", "website", "theme", "themepack", "deskthemepack", "jar", "jnlp", "py", "pyw", "pyz", "pyzw", "rb", "pl", "sh", "ahk", "au3", "a3x"}
RUN_FILE = "资源管理器里选中的是程序或脚本,按回车会直接运行它,SeeU 不按(这一步请你自己来)"
DROP_RUN = "拖到程序、脚本或认不出是什么的图标上松手,可能会运行它,SeeU 不拖(这一步请你自己来)"
RUN_FILE_UNKNOWN = "资源管理器里读不出选中的是什么文件,按回车可能会运行程序,SeeU 不按(这一步请你自己来)"


RUN_MENU_ITEM = "资源管理器里选中的是程序或脚本,点「{name}」会运行它,SeeU 不点(这一步请你自己来)"
RUN_MENU_KEY = "资源管理器的菜单开着、选中的是程序或脚本,按这个键可能会运行它,SeeU 不按(先按 Esc 关掉菜单;要运行请你自己来)"
# 右键菜单、工具栏里会把选中的文件打开 / 运行的项(只在选中的是程序或脚本时才拦;「打开文件所在的位置」不算)
OPEN_ITEM = re.compile(r"打开|開啟|运行|執行|安装|安裝|合并|合併|启动|啟動|\b(open|run|install|merge|launch)\b", re.I)
OPEN_ITEM_OK = re.compile(r"所在的?位置|file location|containing folder", re.I)


# 选中的是程序时,这几项也会跑它(.scr 的「测试」「配置」、.msi 的「修复」「卸载」)
OPEN_ITEM_EXTRA = re.compile(r"^(测试|測試|配置|設定|修复|修復|卸载|解除安裝|test|configure|repair|uninstall)\s*(\(.\))?$", re.I)


def opens_item(name):
    n = str(name or "").replace("\u200b", "").strip()
    if OPEN_ITEM_EXTRA.search(n):
        return True
    return bool(OPEN_ITEM.search(n)) and not OPEN_ITEM_OK.search(n)


def runs_program(path, is_folder=False, target=None):
    """打开这个文件是不是等于运行程序 / 脚本。快捷方式看它指着谁(target:路径;读不出 = 当程序)。"""
    if is_folder:
        return False
    if not re.match(r"[A-Za-z]:[\\/]|\\\\", str(path or "").strip()):       # 没有真实路径的(「应用程序」文件夹里的 App、控制面板的项):打开就是启动它
        return True
    name = re.split(r"[\\/]", str(path or ""))[-1].rstrip(" .").lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if ext == "lnk":
        t = str(target or "").strip()
        if not t or t.lower().endswith(".lnk"):
            return True
        return runs_program(t)
    if ext == "url":            # 网址快捷方式:指着网页放行,指着本机文件 / 别的程序的协议当程序
        return not re.match(r"https?://", str(target or "").strip(), re.I)
    # PATHEXT 里系统自己加的(装了 Python、Ruby 会多几个)也算
    extra = {x.strip(". ").lower() for x in os.environ.get("PATHEXT", "").split(";")} - {""}
    return ext in RUN_EXT or ext in extra


def check_address_text(text):
    if not folder_ok(text):
        raise Refused(NOT_FOLDER)
