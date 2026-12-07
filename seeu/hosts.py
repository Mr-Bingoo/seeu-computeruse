# -*- coding: utf-8 -*-
"""记下「哪个 App 拉起过 SeeU 的服务」,检查时发现「设置写了、但这家从没拉起过 SeeU」。

反重力:AI 把 SeeU 写进了反重力不读的设置文件(2.0 前的老位置),重开后没接上;
它在自己的终端里跑 check,SeeU 只说「权限没开」,把用户带偏了一大圈。有了这份记录,AI 在终端里跑检查时
SeeU 能直说「运行这条检查的 App 还没把 SeeU 当工具拉起过,多半是设置没生效」。

记在 home("seeu_hosts.json"):{App 名: {"last": 时间戳, "client": 客户端报的名字}}。只记 App 名和时间,不记别的。
App 名 = 进程链上最外层那个程序(macOS:路径里 xxx.app 那段;Windows:程序名去掉 .exe)。Linux 先不做(返回 None)。
出错一律安静跳过:这只是个提示,不能耽误服务启动和检查。
"""
import json
import os
import sys
import time

from seeu_lib import home

FILE = home("seeu_hosts.json")
# 进程链走到这些就停(再往上是系统):macOS 的 launchd、Windows 的资源管理器 / 系统服务
_STOP_WIN = {"explorer.exe", "services.exe", "svchost.exe", "wininit.exe", "winlogon.exe", "system", "smss.exe", "csrss.exe",
             "userinit.exe", "sihost.exe", "prl_tools_service.exe", "prl_tools.exe"}
# 最外层是这些 = 用户自己在终端里跑的,不提示(终端本来就不会把 SeeU 当工具拉起)
_TERMINAL_APPS = {"terminal", "iterm", "iterm2", "warp", "ghostty", "wezterm", "wezterm-gui", "alacritty", "kitty", "hyper",
                  "tabby", "windowsterminal", "cmd", "powershell", "pwsh", "conhost", "openconsole", "mintty", "putty",
                  "conemu64", "cmder"}


def _mac_chain():
    """父进程链上的 .app 名(由近到远)。"""
    import subprocess
    names, pid = [], os.getpid()
    for _ in range(25):
        try:
            out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True,
                                 timeout=3).stdout.strip()
        except Exception:   # noqa: BLE001
            break
        if not out:
            break
        ppid, comm = out.split(None, 1)
        if ".app/" in comm:
            n = os.path.basename(comm.split(".app/")[0])
            if n not in names:
                names.append(n)
        if ppid in ("0", "1"):
            break
        pid = int(ppid)
    return names


def _win_chain():
    """父进程链上的程序名(小写、去 .exe,由近到远),走到系统那几层就停。"""
    from seeu.win import safety
    table = safety._process_table()
    names, cur, seen = [], os.getpid(), set()
    while cur and cur not in seen and cur in table:
        seen.add(cur)
        parent, name = table[cur]
        n = name.lower()
        if n in _STOP_WIN:
            break
        n = n[:-4] if n.endswith(".exe") else n
        if n not in names:
            names.append(n)
        cur = parent
    return names


def chain():
    try:
        if sys.platform == "darwin":
            return _mac_chain()
        if sys.platform == "win32":
            return _win_chain()
    except Exception:   # noqa: BLE001
        pass
    return []


def outer_app(names=None):
    """进程链最外层的 App 名;拿不到返回 None。认得出客户端的环境变量时先按它(Windows 上反重力的终端看不到上级进程)。"""
    if os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("ANTIGRAVITY_LS_ADDRESS"):
        return "Antigravity"
    names = chain() if names is None else names
    return names[-1] if names else None


def _load():
    try:
        with open(FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:   # noqa: BLE001
        return {}


# SeeU 自己发起的试连(接入完 probe 一次、冒烟测试):不算「这个 App 拉起过 SeeU」(反重力:接入命令在反重力的终端里跑,
#   试连那一下被记成反重力拉起过,检查就不提示了)
SELF_CLIENTS = {"seeu-install", "smoke"}


def note_started(client=""):
    """MCP 服务被拉起(收到 initialize)时调:记下拉起它的 App。"""
    try:
        if str(client or "") in SELF_CLIENTS:
            return
        app = outer_app()
        if not app or app.lower() in _TERMINAL_APPS:
            return
        d = _load()
        d[app] = {"last": int(time.time()), "client": str(client or "")[:60]}
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        tmp = f"{FILE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, FILE)
    except Exception:   # noqa: BLE001
        pass


def _ai_chain(names):
    """这条命令是不是 AI 客户端在跑(进程链里有 AI 客户端的名字)。Mac 用 isee.from_ai(还认环境变量)。"""
    if os.environ.get("ANTIGRAVITY_AGENT"):
        return True
    if sys.platform == "darwin":
        try:
            from seeu import isee
            return isee.from_ai()
        except Exception:   # noqa: BLE001
            return False
    try:
        from seeu.isee import AI_PROCS
    except Exception:   # noqa: BLE001
        return False
    return any(k in n for n in names for k in AI_PROCS)


NOT_STARTED = ("⚠️ 运行这条检查的是「{app}」,但它还没把 SeeU 当工具拉起过,在终端里查到的授权也不一定准。"
               "刚把 SeeU 加进它的设置的话:完全退出它再打开,新开一个对话,用 SeeU 的 seeu_check 工具再查;"
               "已经重开过还是没有 seeu_ 开头的工具,多半是设置写进了它不读的文件,查它这一版实际读的是哪个设置文件"
               "(Google 反重力是 ~/.gemini/config/mcp_config.json)。")
NOT_STARTED_EN = ("⚠️ This check is being run by “{app}”, but it has never started SeeU as a tool, so permissions checked from "
                  "a terminal may not be accurate either. If SeeU was just added to its settings: quit it completely, reopen it, "
                  "start a new conversation and check again with SeeU's seeu_check tool. If it's been reopened and there are still "
                  "no seeu_ tools, the settings most likely went into a file it doesn't read: check which settings file this "
                  "version actually reads (for Google Antigravity it's ~/.gemini/config/mcp_config.json).")


def not_started_line(en=False):
    """AI 在它自己的终端里跑检查、而这个 App 从没拉起过 SeeU → 返回提示;别的情况返回 None。"""
    try:
        names = chain()
        app = outer_app(names)
        if not app or app.lower() in _TERMINAL_APPS or not _ai_chain(names):
            return None
        if app.lower() in {k.lower() for k in _load()}:     # Windows 上服务那边按进程名记(小写),检查这边可能按环境变量认(首字母大写)
            return None
        return (NOT_STARTED_EN if en else NOT_STARTED).format(app=app)
    except Exception:   # noqa: BLE001
        return None
