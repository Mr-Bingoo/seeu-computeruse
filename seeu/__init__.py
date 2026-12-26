"""SeeU —— 我们自己的 Computer Use(名字取「CU」的谐音,别处一律只叫 SeeU)。说明见同目录 README.md。"""

import os
import sys

# 只支持 macOS。别的系统一进来就说清楚,别等到缺 pyobjc 报一大段英文。
# 还没加载设置、认不了语言,中英文一起写。python3 -m seeu 直接退出;被别的程序 import 就抛 ImportError 带这段话。
MAC_ONLY = ("SeeU 目前支持 macOS、Windows 和 Linux（GNOME 桌面），当前设备（{os}）暂时用不了，欢迎关注后续版本！\n"
            "SeeU currently supports macOS, Windows and Linux (GNOME desktop); it can't run on this device ({os}) yet. Stay tuned!")
# Windows 预览版,实现在 seeu/win/(Mac 版代码不动)。包里没有 win/ 时(以前的开源导出)Windows 上照旧给「只支持 macOS」的话
WINDOWS = sys.platform == "win32" and os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "win"))
# Linux 预览版(第 1 段,只支持 GNOME + Wayland),实现在 seeu/linux/。包里没有 linux/ 时照旧给「只支持 macOS」的话
LINUX = sys.platform.startswith("linux") and os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "linux"))
if sys.platform != "darwin" and not WINDOWS and not LINUX:
    import platform as _pf
    _msg = MAC_ONLY.format(os=_pf.system() or sys.platform)
    # PyPI 装的命令入口(seeu / seeu-computeruse)启动时也直接说清楚,不抛一大段 ImportError
    if sys.argv[:1] == ["-m"] or os.path.basename(sys.argv[0] if sys.argv else "").lower().startswith("seeu"):
        print(_msg, file=sys.stderr)
        sys.exit(1)
    raise ImportError(_msg)

# "每次点击小火箭都跳一次":bgclick.focus_without_raise(SLPSPostEventRecordTo)会把调用它的
# Python 登记成前台应用,Dock 冒图标。凡是 import seeu 的进程先标成后台程序(lsappinfo 出生即 BackgroundOnly,
# 聚焦照常成功)。要在任何 AppKit/SkyLight 调用之前设,所以放包入口。
try:
    from Foundation import NSBundle
    NSBundle.mainBundle().infoDictionary()["LSBackgroundOnly"] = "1"
except Exception:
    pass


# 动作统一挂在包上(import seeu; seeu.tap(...)),实现在 seeu/act.py。
# 用到才加载:bgclick 等子模块 import seeu 时不连带拉起 act(act 反过来要 import 它们,提前拉会循环导入)。
ACTIONS = ("see", "tap", "select_text", "type", "scroll", "press", "menu", "drag", "long_press", "describe",
           "mirror_home", "mirror_open_app", "mirror_baseline")


SUBMODULES = ("web", "stealth", "cdp", "isee", "safety", "act")   # Skill 里写 seeu.web.type(...),用到再加载;
# Windows / Linux 上 seeu.web 也有了(同 Mac 写法,转给隐形浏览器,见 web/winlinux.py)


# 长按、拖动(Linux 还有菜单栏)act 里早就有,命令行 / MCP 能用,这里补上,程序里也能 seeu.long_press(...)
WIN_ACTIONS = ("see", "tap", "select_text", "type", "scroll", "press", "long_press", "drag", "describe")


LINUX_ACTIONS = ("see", "tap", "select_text", "type", "scroll", "press", "menu", "long_press", "drag", "describe")


def __getattr__(name):
    if LINUX:
        if name in LINUX_ACTIONS:
            from seeu.linux import act as _lact
            return getattr(_lact, name)
        mods = {"linux": "seeu.linux", "act": "seeu.linux.act", "safety": "seeu.linux.safety", "web": "seeu.web"}
        if name in mods:
            import importlib
            return importlib.import_module(mods[name])
        raise AttributeError(f"module 'seeu' has no attribute {name!r}(Linux 预览版还没有这一项)")
    if WINDOWS:
        if name in WIN_ACTIONS:
            from seeu.win import act as _wact
            return getattr(_wact, name)
        mods = {"win": "seeu.win", "act": "seeu.win.act", "safety": "seeu.win.safety", "web": "seeu.web"}
        if name in mods:
            import importlib
            return importlib.import_module(mods[name])
        raise AttributeError(f"module 'seeu' has no attribute {name!r}(Windows 预览版还没有这一项)")
    if name in ACTIONS:
        from seeu import act
        return getattr(act, name)
    if name in SUBMODULES:
        import importlib
        return importlib.import_module(f"seeu.{name}")
    raise AttributeError(f"module 'seeu' has no attribute {name!r}")
