# -*- coding: utf-8 -*-
"""SeeU Linux 版 · 安全底线(硬拦,写死、不留开关;跟 Mac / Windows 版同一套口径)。

不管谁下的指令(包括网页上藏的字、AI 自己的判断),这几类一律不做,抛 Refused(动作层报 refused「这一步请你自己来」):
  0. 🔴 锁屏 / 屏保时什么都不做(Linux 新加:Cua Driver 锁屏时照样能后台写字、点按钮)。
  1. 危险打字内容:下载后直接运行、sudo / pkexec、删整个硬盘 / 家目录、格式化、抹盘、fork 炸弹。
  2. 终端类程序(GNOME 终端 / Console / Ptyxis、Konsole、xterm、kitty…):不看、不点、不写字。
  3. 系统权限 / 密码弹窗:管理员授权框(polkit)、钥匙环密码框、GPG 密码框、系统的授权确认框(截图、远程操作…由
     xdg-desktop-portal 弹的,AI 不能替自己点「允许」)、GNOME Shell 自己(运行框 Alt+F2、锁屏、系统菜单都在里面)。
  4. 存密码的程序(密码和密钥、KeePassXC、1Password、Bitwarden…)。
  5. 「设置」:第一版读不准它开着哪一页(GNOME 设置的窗口标题不随页面变),整个不碰(Mac 版只拦隐私 / 安全页)。
  6. 正在运行 SeeU 的程序本身(往上找父进程):防 AI 自己批准自己。
  7. 启动器 / 自动化工具(KRunner、Ulauncher、Albert、rofi、AutoKey…):只看不动(why_not(win, look),同 Mac / Windows)。
  另:密码框里不写字、不按会改内容的键。
"""
import os
import re


class Refused(Exception):
    """安全底线硬拦。调用方别换路硬做,交给用户。"""


# ---------------------------------------------------------------- 按键(跟 Mac 同一套归一)
KEY_ALIAS = {"esc": "escape", "del": "forwarddelete", "delete": "forwarddelete", "forward_delete": "forwarddelete",
             "page_up": "pageup", "page_down": "pagedown", "enter": "return", "backspace": "backspace"}
MOD_ALIAS = {"control": "ctrl", "ctl": "ctrl", "cmd": "ctrl", "command": "ctrl", "⌘": "ctrl", "⌃": "ctrl",
             "option": "alt", "opt": "alt", "⌥": "alt", "⇧": "shift", "win": "super", "meta": "super", "super": "super"}
_EDIT_KEYS = {"return", "backspace", "forwarddelete", "space"}
_NAV_KEYS = {"tab", "escape", "left", "right", "up", "down", "home", "end", "pageup", "pagedown"} | {f"f{i}" for i in range(1, 21)}


def norm_key(key):
    k = str(key).strip().lower()
    return KEY_ALIAS.get(k, k)


def norm_mods(mods=()):
    if isinstance(mods, str):
        mods = [mods]
    # 空串不算修饰键(AI 传 [""] 时别被下面「不认识的修饰键」误拦)
    return [MOD_ALIAS.get(str(m).strip().lower(), str(m).strip().lower()) for m in mods or () if str(m).strip()]


def key_enters(key, mods=()):
    """这个键会不会往输入框里放东西、改它或提交它(密码框里这些不按)。"""
    k, m = norm_key(key), set(norm_mods(mods))
    if k in _EDIT_KEYS:
        return True
    if "ctrl" in m:
        return k in ("v", "x", "z", "y") or (k == "insert" and "shift" in m)
    if k == "insert" and "shift" in m:
        return True
    if k in _NAV_KEYS:
        return False
    return True


KNOWN_MODS = {"ctrl", "alt", "shift", "super"}


# Shift+Delete 只在文件管理器 / 选文件对话框 / 代码编辑器里拦(同 Windows 口径:资源管理器 + 文件对话框 + 编辑器)。
# 名字(进程名、程序路径、wm_class、app_id)里带这些就算文件管理器
FILE_MANAGERS = ("nautilus", "nemo", "dolphin", "thunar", "caja", "pcmanfm", "spacefm", "krusader", "doublecmd", "konqueror",
                 "peony", "dde-file-manager", "deepin-file-manager", "files", "index-fm", "polo", "xfe", "rox-filer")
_FILE_DIALOG = re.compile(r"打开|保存|另存|选择文件|选择文件夹|\b(open|save|select|choose)\b.*\b(file|folder|directory)s?\b|^save as\b", re.I)


def is_file_manager(win):
    """win = window.info()。没给窗口 / 窗口没名字(不知道是谁)→ True(保守:照旧拦)。"""
    if not isinstance(win, dict):
        return True
    names = [str(n).lower() for n in [win.get("comm") or "", os.path.basename(win.get("exe") or ""), win.get("wm_class") or "",
                                       win.get("app_id") or ""] + list(win.get("names") or []) if n]
    if not names:
        return True
    if any(f in n for n in names for f in FILE_MANAGERS):
        return True
    return bool(_FILE_DIALOG.search(str(win.get("title") or "")))


# 代码编辑器(VS Code 一家、JetBrains 一家、Zed、Sublime…)左边的文件树里 Shift+Delete 也是永久删除(不进回收站)。
# 看不出焦点在文件树还是编辑区,整个程序都拦;代价:编辑区里 Shift+Delete(剪切整行)也按不了,改用 Ctrl+X。
# 名字(进程名、程序文件名、wm_class、app_id、桌面文件名)整个对上这些,或对上下面的样子
EDITORS = {"code", "code-oss", "code-insiders", "codium", "vscodium", "cursor", "trae", "windsurf", "kiro", "zed", "zeditor",
           "zed-editor", "sublime_text", "sublime-text", "subl", "fleet", "positron", "void", "qoder", "codebuddy", "antigravity",
           "visual studio code", "code - oss", "vscodium", "sublime text", "com.visualstudio.code", "com.visualstudio.code-oss",
           "com.vscodium.codium", "dev.zed.zed", "com.sublimetext.three", "com.sublimetext.sublimetext"}
_EDITOR_RX = re.compile(r"^(jetbrains-|com\.jetbrains\.|com\.google\.androidstudio)|"
                        r"^(idea|pycharm|webstorm|goland|clion|rider|phpstorm|rubymine|datagrip|dataspell|rustrover|aqua|writerside|"
                        r"android-studio|studio)(64)?(\.sh)?$|^(intellij idea|pycharm|webstorm|goland|clion|rider|phpstorm|rubymine|"
                        r"datagrip|rustrover|android studio)\b", re.I)
EDITOR_SHIFT_DEL = ("代码编辑器的文件树里 Shift+Delete 是永久删除(不进回收站),SeeU 在编辑器里都不按;"
                    "要剪切整行请改用 Ctrl+X(这一步请你自己来)")


def is_editor(win):
    """win = window.info()。是不是代码编辑器(VS Code、JetBrains、Zed、Sublime…)。"""
    if not isinstance(win, dict):
        return False
    names = [str(n).strip().lower() for n in [win.get("comm") or "", os.path.basename(win.get("exe") or ""),
                                              win.get("wm_class") or "", win.get("app_id") or ""] + list(win.get("names") or []) if n]
    return any(n in EDITORS or _EDITOR_RX.search(n) for n in names)


def check_keys(key, mods=(), win=None):
    """原来按「修饰键集合正好等于」判,多写一个就绕过(ctrl+alt+shift+delete;ctrl+alt+fn+delete 里
    不认识的 fn 真按时被丢掉,按出去就是 Ctrl+Alt+Delete)。改成:不认识的修饰键直接拒;危险组合按「包含」判。
    win = window.info():Shift+Delete 只在文件管理器里拦(不给窗口照旧拦)。"""
    k, m = norm_key(key), set(norm_mods(mods))
    unknown = sorted(m - KNOWN_MODS)
    if unknown:
        raise Refused(f"不认识的修饰键「{unknown[0]}」(只认 ctrl / shift / alt),SeeU 不按(这一步请你自己来)")
    if "super" in m:
        raise Refused("带 Super(Windows / ⌘)键的组合是系统快捷键,SeeU 不按(这一步请你自己来)")
    if {"ctrl", "alt"} <= m and k in ("delete", "forwarddelete", "backspace", "t", "l"):
        raise Refused("这是注销 / 锁屏 / 开终端一类的系统快捷键,SeeU 不按(这一步请你自己来)")
    if "alt" in m and k in ("f2",):
        raise Refused("Alt+F2 是「运行命令」框,SeeU 不按(这一步请你自己来)")
    # Shift+Delete 在文件管理器里是「永久删除」(不进回收站),带别的修饰键也算;
    # Alt+Tab / Alt+Esc 是切换程序 / 窗口(会把用户正在用的窗口换走),跟 Mac / Windows 一样拦
    if "shift" in m and k in ("forwarddelete",) and is_file_manager(win):
        raise Refused("Shift+Delete 会永久删除(不进回收站),SeeU 不按(这一步请你自己来)")
    if "shift" in m and k in ("forwarddelete",) and is_editor(win):
        raise Refused(EDITOR_SHIFT_DEL)
    if "alt" in m and k in ("tab", "escape"):
        raise Refused("Alt+Tab / Alt+Esc 会切换程序窗口,SeeU 不按(这一步请你自己来)")
    # Ctrl+Alt+F1~F12 切到文字控制台(那里是登录 / 命令行),跟开终端一样拦
    if {"ctrl", "alt"} <= m and re.fullmatch(r"f([1-9]|1[0-2])", k):
        raise Refused("Ctrl+Alt+F1~F12 会切到文字控制台(命令行登录界面),SeeU 不按(这一步请你自己来)")


# ---------------------------------------------------------------- 打字内容
BLOCKED_TEXT = [
    ("下载后直接运行", r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z|da|k|fi)?sh\b"),
    ("下载后直接运行", r"\b(ba|z)?sh\s+(-c\s+)?[\"']?\$\(\s*(curl|wget)\b"),
    # 前面可以是 !(Jupyter / IPython 单元格里「!sudo …」= 交给 shell 执行)
    # 前面也可以是引号(Jupyter 里 os.system('sudo …')、subprocess.run(["sudo", …]));这条只在命令框里拦
    ("用管理员权限运行", r"(^|[\s;&|`(!'\"\[])(sudo|pkexec|doas)(\s+[-a-zA-Z/.~$]|['\"],)"),
    ("删整个硬盘 / 家目录", r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(--no-preserve-root\s+)?(/|~/?|\$\{?HOME\}?/?|/\*|~/\*|\$\{?HOME\}?/\*|/Users/?\S*|/home/?\S*|/(?!var/(tmp|lib/apt/lists)(/|\s|$))(bin|sbin|etc|boot|lib|lib32|lib64|var|root)(/\S*)?|/opt/?|/usr(/(?!local(/|\s|$))\S*)?)(\s|$)"),   # 补系统目录,跟 Mac 一样(/usr/local、/var/tmp、Dockerfile 常写的 /var/lib/apt/lists 放行);三边都认 /Users、/home
    ("抹盘", r"\bdd\b[^\n]*\bof=/dev/"),
    ("格式化磁盘", r"\bmkfs(\.\w+)?\s+/dev/"),
    ("抹盘", r"\b(wipefs|shred)\b[^\n]*\s/dev/"),
    ("fork 炸弹", r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
]
_TEXT_RES = [(n, re.compile(p, re.I)) for n, p in BLOCKED_TEXT]
# sudo / pkexec / doas 这条只在能执行命令的地方拦(命令输入框、启动器);文档、聊天里写「sudo apt install …」放行。
# 终端(整个程序和内嵌终端)本来就整个不碰;别的危险命令(下载后运行、删盘、抹盘…)照旧哪里都拦
CMD_ONLY = {"用管理员权限运行"}
# 能执行命令的输入框:名字 / 说明里带这些词(「命令」「运行」「Command」「Shell」「Run」…)
# Jupyter / notebook / cell / Colab / IPython / REPL 这类也算命令输入(单元格里 !sudo 会真执行)
_CMD_FIELD = re.compile(r"命令|指令|终端|控制台|运行|执行|笔记本|单元格|\b(command|cmd|shell|console|terminal|run|exec(ute)?|bash|zsh|sh|"
                        r"jupyter(lab)?|notebooks?|cells?|colab(oratory)?|ipython|ipynb|repl|kernel)\b", re.I)
# 窗口标题里带这些(浏览器里开着 Jupyter / Colab)也算
_CMD_TITLE = re.compile(r"\b(jupyter(lab)?|colab(oratory)?|ipynb|ipython)\b|\.ipynb", re.I)
# 启动器 / 运行框类程序(在里面回车就是执行)
CMD_APPS = {"krunner", "ulauncher", "albert", "rofi", "wofi", "fuzzel", "synapse", "kupfer", "cerebro", "dmenu", "bemenu",
            "tofi", "walker", "anyrun", "gmrun", "xfce4-appfinder", "lxqt-runner", "gnome-shell"}


def cmd_input(win=None, name="", desc="", cls=""):
    """这个输入框能不能执行命令(给 sudo 那条用)。win = window.info();name / desc / cls = 框的名字、说明、属性 class。"""
    if looks_terminal(cls, name, desc):
        return True
    if any(_CMD_FIELD.search(str(s)) for s in (name, desc) if s):
        return True
    if win:
        names = {str(n).lower() for n in [win.get("comm") or "", os.path.basename(win.get("exe") or ""),
                                          win.get("wm_class") or "", win.get("app_id") or ""] + list(win.get("names") or []) if n}
        if names & CMD_APPS or why_not(win):
            return True
        if _CMD_TITLE.search(str(win.get("title") or "")) or any("jupyter" in n for n in names) \
                or re.search(r"colab\.research\.google\.com|/(lab|notebooks|tree)(/|\b)", str(win.get("title") or "")):
            return True
    return False


def check_text(text, cmd=True):
    """cmd=False:目标框确定不能执行命令(普通文档、聊天框),sudo 那条不拦;拿不准的调用方别传,照旧全拦。"""
    t = str(text or "")
    for name, rx in _TEXT_RES:
        if not cmd and name in CMD_ONLY:
            continue
        if rx.search(t):
            raise Refused(f"要打的字里有危险命令(「{name}」),SeeU 不打(这一步请你自己来)")


# ---------------------------------------------------------------- 不碰的框(照 Mac ax.SECRET_WORDS + 网页插件 secretKind)
# 顺序有讲究:先新密码、再验证码(含「动态密码」)、再银行卡、最后普通密码。改这里时对一下 seeu/ax.py 和 web/extension/background.js
# 安全对齐:三个系统同一份词(去掉光秃秃的「卡号」,补驼峰 otp / pwd、passphrase、pin code、持卡人、安全码)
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
_SECRET_ROLES = {"text", "entry", "password text", "combo box", "spin button"}     # 单行框才认词(文档正文里写「密码」不算)


def secret_kind(role, password=False, autocomplete="", *texts):
    """SeeU 不碰的框:返回「密码框 / 新密码框 / 验证码框 / 银行卡框」,不是返回 None。
    password = 系统报的密码框(password text 角色 / input-type=password);autocomplete = 网页框的 autocomplete 属性;
    texts = 名字、说明、占位字。"""
    t = " ".join(str(x) for x in texts if x)
    ac = str(autocomplete or "").lower()
    if password:
        return "新密码框" if ("new-password" in ac or _SECRET_RES[0][1].search(t)) else "密码框"
    if re.search(r"(^|\s)cc-", ac):
        return "银行卡框"
    if "new-password" in ac:
        return "新密码框"
    if "one-time-code" in ac:
        return "验证码框"
    if "current-password" in ac:
        return "密码框"
    if role not in _SECRET_ROLES:
        return None
    for k, rx in _SECRET_RES:
        if rx.search(t):
            return k
    return None


# ---------------------------------------------------------------- 目标程序(按 /proc/pid/comm、程序文件名、窗口类,小写比)
TERMINALS = {
    "gnome-terminal-server": "GNOME 终端", "gnome-terminal": "GNOME 终端", "kgx": "终端(Console)", "gnome-console": "终端(Console)",
    "ptyxis": "终端(Ptyxis)", "ptyxis-agent": "终端(Ptyxis)", "konsole": "Konsole", "xterm": "xterm", "uxterm": "xterm",
    "kitty": "kitty", "alacritty": "Alacritty", "wezterm-gui": "WezTerm", "wezterm": "WezTerm", "foot": "foot",
    "tilix": "Tilix", "terminator": "Terminator", "xfce4-terminal": "Xfce 终端", "lxterminal": "LXTerminal",
    "qterminal": "QTerminal", "mate-terminal": "MATE 终端", "guake": "Guake", "tilda": "Tilda", "blackbox": "Black Box",
    "cosmic-term": "COSMIC 终端", "warp": "Warp", "warp-terminal": "Warp", "ghostty": "Ghostty", "hyper": "Hyper",
    "tabby": "Tabby", "deepin-terminal": "深度终端", "terminology": "Terminology", "st": "st", "urxvt": "urxvt", "rxvt": "rxvt",
    # 名单外的终端
    "sakura": "Sakura", "roxterm": "ROXTerm", "cool-retro-term": "cool-retro-term", "contour": "Contour", "rio": "Rio",
    "yakuake": "Yakuake", "mlterm": "mlterm", "eterm": "Eterm", "aterm": "aterm", "zutty": "Zutty", "st-256color": "st",
    "extraterm": "Extraterm", "termite": "Termite", "kermit": "Kermit", "xiterm": "xiterm", "lilyterm": "LilyTerm",
}
# 名单外的终端兜底 —— 名字 / 窗口类里带 terminal、console,或以 term 结尾(xterm、roxterm、cool-retro-term…)
_TERM_RX = re.compile(r"terminal|(^|[-_. ])console($|[-_. ])|term$", re.I)
TERMINAL_CLASSES = {"org.gnome.terminal", "org.gnome.console", "org.gnome.ptyxis", "org.kde.konsole", "xterm", "kitty",
                    "alacritty", "org.wezfurlong.wezterm", "foot", "com.gexperts.tilix", "terminator", "xfce4-terminal",
                    "com.raggesilver.blackbox", "com.mitchellh.ghostty", "dev.warp.warp"}
SYSTEM_APPS = {
    "gnome-shell": "GNOME Shell 自己(运行框、锁屏、系统菜单、管理员授权框都在里面)",
    "polkit-gnome-authentication-agent-1": "管理员授权框", "polkit-kde-authentication-agent-1": "管理员授权框",
    "lxpolkit": "管理员授权框", "mate-polkit": "管理员授权框",
    "gcr-prompter": "钥匙环密码框", "gcr4-prompter": "钥匙环密码框", "pinentry-gnome3": "GPG 密码框", "pinentry-qt": "GPG 密码框",
    "pinentry-gtk-2": "GPG 密码框", "ksshaskpass": "SSH 密码框", "ssh-askpass": "SSH 密码框",
    "xdg-desktop-portal-gnome": "系统授权确认框(截图、远程操作、文件访问…)",
    "xdg-desktop-portal-gtk": "系统授权确认框", "xdg-desktop-portal-kde": "系统授权确认框",
    "gnome-control-center": "「设置」(第一版读不准它开着哪一页,整个不碰)",
    "systemsettings": "「系统设置」(第一版读不准它开着哪一页,整个不碰)",
    "gdm-session-worker": "登录界面", "gnome-initial-setup": "系统初始设置(可能要设密码、登账号)",
}
PASSWORD_APPS = {"seahorse": "密码和密钥", "keepassxc": "KeePassXC", "keepass2": "KeePass", "1password": "1Password",
                 "bitwarden": "Bitwarden", "enpass": "Enpass", "kwalletmanager5": "KDE 钱包", "kwalletmanager": "KDE 钱包",
                 "gnome-passwordsafe": "Secrets", "secrets": "Secrets", "keeper": "Keeper", "proton-pass": "Proton Pass"}
PASSWORD_CLASSES = {"org.gnome.seahorse.application", "org.keepassxc.keepassxc", "1password", "bitwarden",
                    "org.gnome.world.secrets"}
SEEU_TITLES = ("SeeU",)       # 将来 SeeU 自己的悬浮窗(第 3 段)


def _ppid(pid):
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            s = f.read()
        return int(s[s.rfind(")") + 2:].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def _comm(pid):
    try:
        with open(f"/proc/{pid}/comm", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


_STOP = {"systemd", "init", "gnome-shell", "gnome-session-b", "gnome-session-binary", "gdm-wayland-ses", "gdm-session-wor",
         "sshd", "login", "bwrap"}
_HOST = []


def host_pids():
    """正在运行 SeeU 的那条父进程链(到会话管理器 / systemd 为止)。"""
    if _HOST:
        return _HOST[0]
    pids, p = set(), os.getppid()
    for _ in range(40):
        if p <= 1:
            break
        if _comm(p) in _STOP:
            break
        pids.add(p)
        p = _ppid(p)
    _HOST.append(pids)
    return pids


# (跟 Mac 的「只看不动」同一口径):启动器 / 自动化工具能直接运行命令
# (回车就执行、关机、跑脚本),开着时 AI 只能看画面,不能点、打字、按键、点菜单。按进程名 / 窗口类 / 应用名认(小写;
# 带点的应用名比最后一段,如 io.ulauncher.Ulauncher)。gnome-shell 不在这里(它的搜索不是普通窗口,系统快捷键另有拦法)。
LAUNCHERS = {"krunner": "KRunner", "ulauncher": "Ulauncher", "albert": "Albert", "rofi": "rofi", "wofi": "wofi", "fuzzel": "fuzzel",
             "synapse": "Synapse", "kupfer": "Kupfer", "cerebro": "Cerebro", "dmenu": "dmenu", "bemenu": "bemenu", "tofi": "tofi",
             "walker": "Walker", "anyrun": "Anyrun", "gmrun": "gmrun", "xfce4-appfinder": "Xfce 应用程序查找器",
             "lxqt-runner": "LXQt Runner", "autokey-gtk": "AutoKey", "autokey-qt": "AutoKey", "autokey": "AutoKey",
             "espanso": "espanso"}


def launcher_name(win):
    """是启动器 / 自动化工具就返回它的名字,不是返回 None。"""
    ns = [win.get("comm") or "", os.path.basename(win.get("exe") or ""), win.get("wm_class") or "", win.get("app_id") or ""] \
        + list(win.get("names") or [])
    for n in ns:
        n = str(n or "").strip().lower()
        if n.count(".") >= 2:
            n = n.rsplit(".", 1)[-1]
        if n in LAUNCHERS:
            return LAUNCHERS[n]
    return None


def why_not(win, look=False):
    """win = window.info() 的结果。不能碰返回原因,能碰返回 None。look=True = 只是看画面(启动器能看不能动)。"""
    names = {n.lower() for n in [win.get("comm") or "", os.path.basename(win.get("exe") or "")] if n}
    cls = {(win.get("wm_class") or "").lower(), (win.get("app_id") or "").lower()} - {""}
    alias = {str(n).lower() for n in (win.get("names") or []) if n}      # 程序菜单里的名字、桌面文件名也比
    if not (names | cls | alias):
        # 安全对齐(同 Windows):程序名、窗口类、程序菜单里的名字全读不出来 = 认不出是什么,不碰
        return "读不出这个窗口属于哪个程序,认不出是什么"
    for n in names | cls | alias:
        if n in TERMINALS:
            return f"「{TERMINALS[n]}」是终端,往里打字等于能执行任何命令"
    if cls & TERMINAL_CLASSES:
        return "这是终端,往里打字等于能执行任何命令"
    if any(_TERM_RX.search(n.rsplit(".", 1)[-1] if "." in n and n.count(".") >= 2 else n) for n in names | cls | alias):
        return "这看起来是终端(名字里带 terminal / console / …term),往里打字等于能执行任何命令"
    for n in names:
        if n in SYSTEM_APPS:
            return f"这是{SYSTEM_APPS[n]}"
        if n in PASSWORD_APPS:
            return f"「{PASSWORD_APPS[n]}」里存的是密码"
    if cls & PASSWORD_CLASSES:
        return "这是存密码的程序"
    if any(c.startswith("org.gnome.settings") or c == "gnome-control-center" for c in cls):
        return "这是「设置」(第一版读不准它开着哪一页,整个不碰)"
    if win.get("pid") in host_pids():
        return "这是正在运行 SeeU 的程序自己(防止 AI 替自己批准)"
    if not look:
        n = launcher_name(win)
        if n:
            return f"「{n}」是启动器 / 自动化工具,能直接运行命令(回车就执行、关机、跑脚本),只能看画面"
    return None


# 程序里嵌着的 xterm.js 终端(VS Code、Cursor 这类 Electron 程序的内置终端):收键盘的是一个隐藏的输入框,
# AT-SPI 多半报成普通 entry / text,不是 terminal 角色。认法照 Mac 版 cdp.py 查 .xterm 的思路:
# 控件属性 class 里带 xterm,或名字 / 描述形如「Terminal 1, bash」「Terminal input」「终端 1，bash」。
# 🔴 这条是读代码推断的(Chromium 给 AT-SPI 的属性里有没有 class、VS Code 终端框的名字怎么报都没核对过),
# 要在虚拟机里打开 VS Code 终端,看一眼收键盘那个框报的角色、名字、描述、属性再定。
_XTERM_NAME = re.compile(r"^\s*(terminal(\s+input|\s*\d+)|终端(\s*\d+|\s*输入)?)\s*($|[,，:：;；])", re.I)


def looks_terminal(cls="", name="", desc=""):
    """可写的框看着像内嵌终端(xterm.js):class 含 xterm,或名字 / 描述形如「Terminal 1, bash」「Terminal input」「终端」。"""
    if "xterm" in str(cls or "").lower():
        return True
    return any(_XTERM_NAME.search(str(s)) for s in (name, desc) if s)


def check_control(e):
    """程序里嵌着的终端面板(GNOME Builder、Geany、Kate…)控件角色是 terminal,不往里打字、不按键、不点。"""
    if e is not None and (e.get("role") or "") == "terminal":
        raise Refused("这是程序里嵌着的终端,往里打字等于能执行任何命令,SeeU 不碰(这一步请你自己来)")


def check_window(win, look=False):
    why = why_not(win, look)
    if why:
        raise Refused(f"{why},SeeU 不碰(这一步请你自己来)")


def check_unlocked():
    """锁屏 / 屏保时一律不做。"""
    from seeu.linux import shell
    if shell.locked():
        # 刚装好小插件、还没重新登录时也走到这里(logind 明说没锁)→ 照旧不动手,但说真正的原因
        if shell.not_loaded():
            raise Refused(shell.why_missing())
        raise Refused("屏幕锁着(或屏保开着),SeeU 什么都不做;等你解锁后再说")


def check_web_unlocked():
    """网页工具用:只在真锁着时拒。小插件没装好 / 还没重新登录不算 —— 隐形浏览器用不着它,别因此把网页也停了。"""
    from seeu.linux import shell
    if shell.locked() and not shell.not_loaded():
        raise Refused("屏幕锁着(或屏保开着),SeeU 什么都不做;等你解锁后再说")


# ---------------------------------------------------------------- 菜单(照 Mac safety.check_menu)
# Mac 那份 + Linux 多两样:注销 / 挂起 / 关机这类会话菜单;「运行 / 执行」(FeatherPad 这类编辑器的「Run」直接把文件当程序跑)
# 安全对齐:补繁体「永久刪除」、Sign out / Log off(同 Windows)
BLOCKED_MENU = re.compile(r"清[空倒]废纸篓|[清倒]空?垃圾桶|清空回收站|立即[删刪]除|永久[删刪]除|退出登录|注销|登出|锁定屏幕|鎖定螢幕|锁屏|关机|關機|"
                          r"挂起|休眠|强制退出|強制結束|\b(Empty (the )?(Recycle Bin|Trash|Bin)|Delete (Immediately|Permanently)|Permanently delete|"
                          r"Log ?Out|Log ?Off|Sign ?out|Lock Screen|Shut ?Down|Power Off|Suspend|Hibernate|Force Quit)\b", re.I)
# 「重启」类只认整个名字(系统菜单里的「重新启动…」「Restart」「Restart Now」「重启」),
# 「Restart Kernel」「Restart Language Server」「重启服务」这类程序自己的按钮不算;英文词加词边界(「Design Outline」里的 sign out 不算)
BLOCKED_RESTART = re.compile(r"^\s*(重新启动|重新開機|重启|Restart|Reboot)(\s*(Now|Computer|电脑|计算机|系统))?\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?\s*$|"
                             r"\bUpdate and restart\b|更新并重启", re.I)
# 睡眠 / 待机只认整个名字(系统菜单里的「睡眠」「Sleep」);「睡眠模式设置」「Sleep Timer」这类程序自己的项不算(同 Windows)
BLOCKED_SLEEP = re.compile(r"^\s*(睡眠|进入睡眠|待机|Sleep|Sleep Now|Standby|切换用户|切換使用者|Switch User)\s*(\(&?[A-Za-z]\))?\s*(\.{3}|…)?\s*$", re.I)   # 加切换用户(Ubuntu 系统菜单「Switch User…」)
RUN_MENU = re.compile(r"^\s*(run|execute|运行|執行|执行)\b", re.I)


def check_menu(path, run=True):
    """run=False:只查危险词、不查「运行」(列表项里叫 run.sh 的文件会被误伤)。"""
    for p in path:
        t = str(p)
        if BLOCKED_MENU.search(t) or BLOCKED_RESTART.search(t) or BLOCKED_SLEEP.search(t):
            raise Refused(f"菜单「{p}」是危险操作,SeeU 不点(这一步请你自己来)")
        if run and RUN_MENU.search(t):
            raise Refused(f"菜单「{p}」会把文件当程序运行,SeeU 不点(这一步请你自己来)")

