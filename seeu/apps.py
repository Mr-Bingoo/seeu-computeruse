# -*- coding: utf-8 -*-
"""SeeU 认 App 用的名单,集中在这一张表里(Mac 为主,末尾几张三个系统共用)。

各模块原来的名字照旧能用(`act.CANVAS_APPS` 等就是这里的同一个对象),所以临时替换模块属性的老写法照样生效。
安全相关的名单(终端、启动器、密码 App、系统设置等)留在 `safety.py`,不放这里,方便单独审查。
纯标准库,不引用 SeeU 别的模块。"""

import re


# ═══════════════════════════ 浏览器 ═══════════════════════════
# 哪些算浏览器、各叫什么。几张表用处不同,内容也不全一样。另有两张留在原地 : 浏览器插件那头的 `web/host.py`(由系统 Python 单独起、不认 SeeU 的包)、`web/install.py` 的 `BROWSER_DIRS`(防着被直接按文件跑,那时还找不到 SeeU 的包)。
# ↓ 原在 bgclick.py(名字 BROWSERS)
# 浏览器窗口不弹画面框,弹浏览器卡片写这一步(直接调 bgclick/bgkey 填网页文档时,用户看到的是画面框、没有步骤)
BROWSER_CARD_APPS = {"Safari", "Safari Technology Preview", "Google Chrome", "Microsoft Edge", "Brave Browser", "Arc",
                     "Chromium", "Vivaldi", "Firefox", "Firefox Developer Edition", "Firefox Nightly", "Orion"}

# ↓ 原在 evidence.py(名字 BROWSERS)。出事取证时逐个看开没开、记窗口和标签页;跟上面那张一样是全部 12 个(用列表,报告里顺序固定)
EVIDENCE_BROWSERS = ["Safari", "Google Chrome", "Microsoft Edge", "Brave Browser", "Arc", "Chromium",
                     "Safari Technology Preview", "Vivaldi", "Firefox", "Firefox Developer Edition", "Firefox Nightly", "Orion"]

# ↓ 原在 web/__init__.py(名字 CHROMIUM)
WEB_CHROMIUM = {"Google Chrome": "chrome", "Chrome": "chrome", "Microsoft Edge": "edge", "Brave Browser": "brave",
                "Arc": "arc", "Chromium": "chromium", "Vivaldi": "vivaldi"}

# 不是 Chrome 内核、但也有 SeeU 插件的(火狐)。值 = 中转程序 socket 的名字,同上面那张
WEB_PLUGIN_MORE = {"Firefox": "firefox", "Firefox Developer Edition": "firefox", "Firefox Nightly": "firefox"}

# ↓ 原在 web/__init__.py(名字 OTHERS)
WEB_OTHERS = {"Safari", "Safari Technology Preview", "Firefox", "Firefox Developer Edition", "Firefox Nightly", "Orion"}

# ↓ 原在 web/__init__.py(名字 BUNDLES)
# 浏览器写成「Google Chrome「标题」」、包名、进程号时,原来不算浏览器 → 走原生路线,
# 允许名单、「打字必须给 target」、银行卡框判断全绕开。动手前先归成网页层认的名字。
WEB_BROWSER_BUNDLES = {"com.apple.Safari": "Safari", "com.apple.SafariTechnologyPreview": "Safari Technology Preview",
                       "com.google.Chrome": "Google Chrome", "com.microsoft.edgemac": "Microsoft Edge",
                       "com.brave.Browser": "Brave Browser", "company.thebrowser.Browser": "Arc", "org.chromium.Chromium": "Chromium",
                       "com.vivaldi.Vivaldi": "Vivaldi", "org.mozilla.firefox": "Firefox",
                       "org.mozilla.firefoxdeveloperedition": "Firefox Developer Edition", "org.mozilla.nightly": "Firefox Nightly", "com.kagi.kagimacOS": "Orion"}

# ↓ 原在 web/aejs.py(名字 SAFARI)
AEJS_SAFARI = {"Safari", "Safari Technology Preview"}

# ↓ 原在 web/aejs.py(名字 CHROME_LIKE)
AEJS_CHROME_LIKE = {"Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium", "Vivaldi"}   # Arc 没有这个开关

# ═══════════════════════════ 设备画面(iPhone 镜像、BlueStacks)和系统浮层 ═══════════════════════════
# ↓ 原在 sched.py(名字 DEVICE_APPS)和 act.py(名字 CANVAS_APPS),两张内容一直一样,合成一份
# 设备画面:状态全局、会留下来(排队时按设备分开);画面是视频流、辅助功能看不到里面的按钮,
# 用识字代替控件清单(BlueStacks:安卓画面,同样只能识字)。sched 按顺序挨个比前缀,act 只问在不在
# 加 MuMu(Mac 版每个安卓实例一个窗口,窗口属于「MuMu安卓设备」、标题 = 实例名;主程序「MuMu模拟器」是普通窗口,不算)。
# 在安卓桌面、系统设置、自带浏览器里,截图认字、后台点击(按位置 / 按名字)、后台滚动、后台打中英文都通,窗口在别的桌面也行
DEVICE_APPS = ("iPhone Mirroring", "BlueStacks", "MuMu安卓设备")
CANVAS_APPS = set(DEVICE_APPS)

# ↓ 原在 act.py(名字 NO_FRONT_TYPING)
# 前台打字兜底救不了的 App:BlueStacks 打不进是安卓里输入连接断了,真键盘也进不去;
# 而且窗口在别的桌面时激活它只会"应用到前台、窗口不过来",白抢一次前台。→ 直接报 ineffective,交给项目自己的办法。
# MuMu 没试过前台打字那条退路,先照 BlueStacks 不走(后台打不进就如实报,不抢前台)
NO_FRONT_TYPING = {"BlueStacks", "MuMu安卓设备"}

# 设备程序自带的小窗口(不是安卓画面):没写窗口标题时不挑它们。MuMu 每个实例还带一个藏着的「操作录制」窗口和一个没标题的方窗口,
# 「操作录制」比实例窗口还大,按面积挑会挑中它
AUX_WINDOWS = {"MuMu安卓设备": {"操作录制", ""}}


# ↓ 原在 sched.py(名字 DEVICE_HINTS)
DEVICE_HINTS = {"iPhone Mirroring": re.compile(r"镜像|鏡像|iphone|mirror", re.I),
                # 「模拟器 / 安卓」这类笼统叫法照旧算 BlueStacks;写了 mumu 的归 MuMu(「MuMu安卓设备」里也有「安卓」两个字,要先排掉)
                "BlueStacks": re.compile(r"^(?!.*mumu).*?(?:bluestacks|模拟器|模擬器|emulator|安卓|android)", re.I | re.S),
                "MuMu安卓设备": re.compile(r"mumu", re.I)}

# ↓ 原在 bgkey.py(名字 SHIFT_SKIP_APPS)
SHIFT_SKIP_APPS = {"iPhone Mirroring"}

# ↓ 原在 bgclick.py(名字 PRIME_APPS)
# 要"垫一下"的 App:聚焦后第一下点击会被吃掉(垫在窗口左上角外面,以前垫标题栏)。
# 🔴 普通文档类 App 别垫:「文本编辑」标题栏正中是文档名,点了会弹改名小窗(踩过);它们只聚焦就够。
PRIME_APPS = {"iPhone Mirroring"}   # 只放拖不动尺寸的窗口(垫点在窗口左上角外 1pt,正好是可调尺寸窗口的拉角热区)

# ↓ 原在 bgclick.py(名字 OVERLAY_OWNERS)
OVERLAY_OWNERS = {"Siri", "Spotlight"}   # 只等这些进程的浮层(Apps、Spotlight;老系统 Spotlight 是自己的进程)


# ═══════════════════════════ 个别 App 的特殊走法 ═══════════════════════════
# 按包名(前缀)或显示名认;加新 App 前先在那个 App 里试过再加。
# ↓ 原在 act.py(名字 NO_BG_CLICK_BUNDLES)
# 这几个 AI 客户端收到后台合成点击(SkyLight 发给不在前台的窗口)会出事:反重力,点到要切页面的地方
#   (打开插件页、切对话)界面进程主动中断、整个窗口变黑,真鼠标点、只看画面、往框里打字都没事;ZCode、Kimi 也出现过同样的情况。
#   名单里的 App 跳过后台点击 / 后台长按:能按控件的照旧按,不行就借真鼠标(照「借用鼠标」设置)。按包名前缀认。
# Gemini App(com.google.GeminiMacOS)里带同一个反重力,保守起见一起算(只后台点过一次切页、没黑屏,样本太少)。
# v2.0.0 移出:又后台点开过一次图片查看器的「⋯」菜单、没黑屏;留在名单里时按不动的按钮只能借真鼠标(还点不出菜单)
NO_BG_CLICK_BUNDLES = ("com.google.antigravity", "com.kimi.", "dev.zcode.")

# ↓ 原在 act.py(名字 AX_FOCUS_BUNDLES)
AX_FOCUS_BUNDLES = ("com.deepseek.dsh", "com.minimax.agent", "com.kimi.code", "com.google.antigravity", "com.openai.codex")

# ↓ 原在 act.py(名字 AX_FOCUS_ENHANCED)
# 光写 AXManualAccessibility 不出控件、还要写 AXEnhancedUserInterface 的(ChatGPT 桌面版:只写前一个等 8 秒还是 3 项,
#   两个都写 2 秒长到 56 项,窗口位置不变、没弹提示)。后一个开关在有的 App 上会让窗口动画 / 窗口管理工具异常,只给名单里的写
AX_FOCUS_ENHANCED = ("com.openai.codex",)

# ↓ 原在 act.py(名字 AX_SELECT_ALL_APPS)
# DeepSeek 这类网页壳 App 在后台时 ⌘A 走菜单、直接发键都不全选(菜单的全选只发给「有焦点的窗口」,App 不在前台时没有)。
#   名单里的 App:打开它的辅助功能树(AXManualAccessibility),找有焦点的文本框,直接把选中范围写成全文,读回核对。
#   🔴 名单要逐个在真实 App 上核对再加:这个开关在 VS Code 上会弹「检测到读屏软件」、进读屏模式(这类 App 不开)。
#   DeepSeek Harness 开过:没弹提示、窗口没多。SEEU_NO_AX_SELECT_ALL=1 关掉。
AX_SELECT_ALL_APPS = {"com.deepseek.dsh"}

# 窗口看不见(在别的桌面、整个被盖住)时,读输入框的字会停在旧内容、慢一拍的网页壳 App(包名前缀):
#   字其实打进去了,读回来还是原来的 → 只能报「没法核对」。对那个框做一次「滚到可见」(不改内容),最新的字就读得到。
#   Kimi Code 1.7.2 真机逐个试过:按位置问控件、重写控件树开关都没用。别的 App 没试过,逐个真机核对再加。
AX_REFRESH_BUNDLES = ("com.kimi.code",)

# ↓ 原在 act.py(名字 EDITOR_BUNDLES)
# 编辑器类 App(包名前缀 / 显示名,小写):VS Code 一家(Cursor、Trae、Windsurf、VSCodium)、Zed、JetBrains、Android Studio、Sublime、Nova、Kiro
EDITOR_BUNDLES = ("com.microsoft.vscode", "com.vscodium", "com.todesktop.230313mzl4w4u92", "com.trae.", "com.exafunction.windsurf",
                  "dev.zed.", "com.jetbrains.", "com.google.android.studio", "com.sublimetext.", "com.panic.nova", "dev.kiro.",
                  "com.google.antigravity", "com.qoder.", "com.tencent.codebuddy", "co.posit.positron", "com.voideditor.")

# ↓ 原在 act.py(名字 EDITOR_NAMES)
EDITOR_NAMES = ("visual studio code", "code", "code - insiders", "cursor", "trae", "trae cn", "windsurf", "vscodium", "zed",
                "android studio", "sublime text", "nova", "kiro", "antigravity", "qoder", "codebuddy", "positron", "void")

# ↓ 原在 openapp.py(名字 NEED_OPEN)
# 自己打不开 App 的客户端(包名)。千问 5.2:跑的命令在沙箱里,打开 App 要用户批准。
# DeepSeek Harness / Kimi Code / ZCode 照新用户路子都没有正规工具,只好自己跑 `open -a`
# (Kimi 不带 -g,App 跳到前台;DeepSeek 违反「只用 seeu_」),也给。包名照本机 /Applications 里的 Info.plist。
NEED_OPEN = {"com.alibaba.tongyi": "千问", "com.deepseek.dsh": "DeepSeek", "com.kimi.code.desktop": "Kimi Code",
             "dev.zcode.app": "ZCode"}

# ↓ 原在 probe.py(名字 DEEP_FW)
DEEP_FW = ("Electron Framework.framework", "Chromium Embedded Framework.framework")


# ═══════════════════════════ 三个系统共用 ═══════════════════════════
# Windows / Linux 也读这几张。
# ↓ 原在 newline.py(名字 PLAIN_ENTER)
PLAIN_ENTER = (
    # 包名(Mac)
    "com.microsoft.vscode", "com.vscodium", "com.todesktop.230313mzl4w4u92", "com.trae.app", "com.exafunction.windsurf",
    "org.jupyter.jupyterlab-desktop", "com.microsoft.excel", "com.apple.iwork.numbers", "org.libreoffice.script",
    "com.kingsoft.wpsoffice.mac",
    # 程序名 / 显示名(三个系统)
    "visual studio code", "code", "code.exe", "code-oss", "codium", "vscodium", "vscodium.exe", "cursor", "cursor.exe",
    "trae", "trae.exe", "windsurf", "windsurf.exe", "jupyterlab", "jupyterlab.exe", "jupyter",
    # 同样是 VS Code 底子的编辑器(编辑器名单里早有):Shift+回车同样可能把这行送去终端运行。
    # 反重力不放:新版打开就是 AI 对话页、没有编辑器,对话框里回车 = 发送,多行字会在第一行就发出去
    "kiro", "kiro.exe", "qoder", "qoder.exe", "codebuddy", "codebuddy.exe", "positron", "positron.exe", "void", "void.exe",
    "microsoft excel", "excel", "excel.exe", "numbers", "libreoffice", "soffice", "soffice.bin", "soffice.exe",
    "scalc", "scalc.exe", "libreoffice-calc", "et", "et.exe", "wps", "wps.exe", "wpsoffice",
)

# ↓ 原在 hosts.py(名字 _TERMINAL_APPS)
# 最外层是这些 = 用户自己在终端里跑的,不提示(终端本来就不会把 SeeU 当工具拉起)
TERMINAL_APPS = {"terminal", "iterm", "iterm2", "warp", "ghostty", "wezterm", "wezterm-gui", "alacritty", "kitty", "hyper",
                 "tabby", "windowsterminal", "cmd", "powershell", "pwsh", "conhost", "openconsole", "mintty", "putty",
                 "conemu64", "cmder"}

# ↓ 原在 isee.py(名字 AI_PROCS)
AI_PROCS = ("claude", "codex", "cursor", "trae", "windsurf", "gemini", "workbuddy", "doubao", "copilot", "aider", "opencode",
            # 跟 openapp.AI_OR_REMOTE 里的 AI 客户端对齐(那张表还含远程协助,这里只认 AI,不直接共用)
            "chatgpt", "qianwen", "qwen", "tongyi", "lingma", "qoder", "deepseek", "kimi", "moonshot", "yuanbao", "zcode",
            "chatbox", "codebuddy", "kiro", "antigravity", "zhipu", "chatglm",
            "raycast", "kilo")      # Raycast AI、Kilo Code(自带的 kilo 程序)也是 AI 客户端
