# -*- coding: utf-8 -*-
"""SeeU Windows 版 · 网页(第 2 段):SeeU 专用的那份 Chrome / Edge,无界面运行(--headless=new),走调试端口。

为什么这样:Windows 上给用户自己的 Chrome 发消息能用(第 1 段),但核实靠截图 / UIA,
窗口被挡住时 Chrome 不重画;专用那份走调试端口,直接读网页结构、按编号点和填、读回核对,完全不碰桌面、不抢前台。
- 单独配置(<SEEU_HOME>\\cdp\\win-chrome)、随机端口、只连 127.0.0.1;用户自己的 Chrome 不受影响(配置不同,互不相干)。
- 只碰允许名单里的网站(跟 Mac 版同一份名单 ~/.seeu/seeu_web/allow.json;I See 开着不限);密码 / 验证码 / 银行卡框不打字。
- 要登录的网站:show() 把同一份配置开成普通窗口让用户自己登录,hide() 关掉再无界面重开(登录状态留在配置里)。

复用 Mac 版的:cdp.WS / Session(自己实现的 WebSocket)、网页脚本 pageSnapshot / pageAct / pageRead、允许名单、清单格式。
"""
import builtins
import json
import os
import socket
import subprocess
import time

from seeu_lib import home
from seeu import cdp
from seeu.web import aejs
from seeu import web as _mweb     # 🔴 本文件里看着没用到,公共层(seeu/common/hidden_web.py)经 P._mweb 取,别删
from seeu.win import safety     # 🔴 同上:公共层经 P.safety 取,别删

BROWSERS = {
    "chrome": [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramW6432%\Google\Chrome\Application\chrome.exe",
               r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
               r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"],
    "edge": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"],
}
LAUNCH_WAIT = 30
CallErr = cdp.CDPError
_fopen = builtins.open      # 下面定义了 open(网址):曾栽在这,读写状态文件调到了它,报错被当成「还没起来」一直等到超时


class WebError(cdp.CDPError):
    pass


def _env_dirs():
    """朋友 Win11 上系统变量 ProgramFiles / ProgramFiles(x86) 没了,expandvars 原样留下「%ProgramFiles(x86)%」
    → Chrome / Edge 都找不到(检查也报没有)。变量缺了就用系统盘的默认位置顶上。"""
    drive = os.environ.get("SystemDrive") or "C:"
    local = os.environ.get("LOCALAPPDATA") or (os.environ.get("USERPROFILE") or os.path.expanduser("~")) + "\\AppData\\Local"
    return {"ProgramFiles": os.environ.get("ProgramFiles") or drive + "\\Program Files",
            "ProgramFiles(x86)": os.environ.get("ProgramFiles(x86)") or drive + "\\Program Files (x86)",
            # 32 位 Python 里 ProgramFiles 指到 x86 目录,64 位的 Chrome 在 ProgramW6432 下
            "ProgramW6432": os.environ.get("ProgramW6432") or drive + "\\Program Files",
            "LOCALAPPDATA": local}


def _expand(p):
    for k, v in _env_dirs().items():
        p = p.replace("%" + k + "%", v)
    return p


def _app_path(name):
    """系统登记的安装位置(注册表 App Paths,装 Chrome / Edge 时都会写);装在别的盘时靠它找到。拿不到就算了。"""
    if not name:
        return None
    try:
        import winreg
    except ImportError:
        return None
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + name) as k:
                p = (winreg.QueryValue(k, None) or "").strip().strip('"')
            if p and os.path.exists(p) and os.path.basename(p).lower() == name.lower():   # 登记的得真是这个程序
                return p
        except OSError:
            continue
    return None


def _exe(browser):
    for p in BROWSERS.get(browser, []):
        p = _expand(p)
        if os.path.exists(p):
            return p
    return _app_path({"chrome": "chrome.exe", "edge": "msedge.exe"}.get(browser, ""))


def _via_edge(browser):
    """要的是 Chrome、可本机没装 Chrome、有 Edge → 实际用 Edge 顶上。"""
    return browser == "chrome" and not _exe("chrome") and bool(_exe("edge"))


def _profile(browser):
    # Edge 顶替 Chrome 时用自己的配置文件夹(win-chrome-edge);原来共用 win-chrome,
    # 以后装上 Chrome 会去开 Edge 写过的配置(版本可能对不上,起不来)。
    return os.path.normpath(home("cdp", f"win-{browser}" + ("-edge" if _via_edge(browser) else "")))


def _state_file(browser):
    return os.path.normpath(home("cdp", f"win-{browser}.json"))


def _extra_args(exe):
    """Edge 第一次起专用配置时会自动登录这台 Windows 的微软账号、开同步(「隐式登录」),
    SeeU 的隐藏浏览器就带上了用户的账号 → Edge 加 msImplicitSignin 关掉 + --disable-sync(Win11:加了账号 0 条)。
    只管 SeeU 自己这份;用户自己开的浏览器不受影响。Chrome 照旧。"""
    if (exe or "").replace("\\", "/").rsplit("/", 1)[-1].lower() == "msedge.exe":
        return ["--disable-features=Translate,msImplicitSignin", "--disable-sync"]
    return ["--disable-features=Translate"]


def _sys32(*parts):
    """System32 里系统程序的全路径(裸写程序名会先找当前目录,同名程序能顶替;照 ocr.py / openapp.py 的写法)。找不到退回程序名。"""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    p = os.path.join(root, "System32", *parts)
    return p if os.path.exists(p) else parts[-1]


def _profile_pids(browser):
    """还占着专用配置的进程(命令行里带这份配置的路径)。Chrome 同一份配置只许一个主进程:旧的还在,新起的会把活交给它、自己退出,
    端口就永远等不到(上一次没起成功留下的进程把后面全堵了)。"""
    prof = _profile(browser).lower()
    try:
        r = subprocess.run([_sys32("WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe' or Name='msedge.exe'\" | "
                            "ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }"],
                           capture_output=True, text=True, timeout=20, creationflags=0x08000000)
    except Exception:
        return []
    out = []
    for line in r.stdout.splitlines():
        pid, _, cmd = line.partition("\t")
        if prof in cmd.lower() and pid.strip().isdigit():
            out.append(int(pid))
    return out


def _kill_profile(browser):
    pids = _profile_pids(browser)
    for pid in pids:
        subprocess.run([_sys32("taskkill.exe"), "/pid", str(pid), "/t", "/f"], capture_output=True, timeout=10, creationflags=0x08000000)
    if pids:
        time.sleep(1.0)


def start(browser="chrome", visible=False):
    """起专用那份(已经在跑就接上)。visible=False:无界面,不出窗口、不抢前台。返回 {port, pid, visible}。"""
    d = _load(browser)
    # 以前没装 Chrome 时用 Edge 顶上、现在装了 Chrome(或反过来)→ 状态里记的程序跟这次要用的不一样,先停掉老的
    want = _exe(browser) or (_exe("edge") if _via_edge(browser) else None)
    if d and d.get("exe") and want and d["exe"].lower() != os.path.basename(want).lower():
        stop(browser)     # _profile_pids 按配置路径子串找:win-chrome 也碰得到 win-chrome-edge,老的 Edge 一起收
        d = None
    if d and bool(d.get("visible")) == bool(visible):
        return d
    if d:
        stop(browser)
    exe = _exe(browser) or (_exe("edge") if _via_edge(browser) else None)   # 没装 Chrome 退用 Edge(朋友 Win11 只有 Edge,web_open 报「没找到 chrome」;检查早就说「Chrome 或 Edge 都行」)。配置文件夹见 _profile
    if not exe:
        raise WebError(f"没找到 {browser}(Chrome / Edge 没装?)", "no_app")
    _kill_profile(browser)
    port = _free_port()
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={_profile(browser)}",
            "--no-first-run", "--no-default-browser-check"] + _extra_args(exe)
    if not visible:
        args += ["--headless=new", "--window-size=1280,900"]
    args.append("about:blank")
    # DETACHED | BREAKAWAY_FROM_JOB | NEW_PROCESS_GROUP:脱离启动它的程序,prlctl exec 那种一结束就收掉整组的才活得下来。
    # Codex 拉起的 SeeU 在一个不许脱离的作业里,带 BREAKAWAY 直接「拒绝访问」(WinError 5)
    # → 被拒就不带它再起一次(浏览器跟着 Codex 走,Codex 关掉时一起没,下次用再起)。
    try:
        p = subprocess.Popen(args, creationflags=0x00000008 | 0x01000000 | 0x00000200, close_fds=True)
    except PermissionError:
        p = subprocess.Popen(args, creationflags=0x00000008 | 0x00000200, close_fds=True)
    t0 = time.monotonic()          # 不看系统时钟(对时、改时间一跳就会提前报没起来)
    while time.monotonic() - t0 < LAUNCH_WAIT:          # 硬上限
        try:
            cdp._http(port, "/json/version", timeout=1)
            d = dict(port=port, pid=p.pid, visible=bool(visible), browser=browser, exe=os.path.basename(exe))   # exe:诊断里写实际是哪个
            _save(browser, d)
            return d
        except Exception:
            time.sleep(0.3)
    code = p.poll()
    raise WebError(f"{browser} {LAUNCH_WAIT} 秒没起来" + (f"(进程退出了,代码 {code};21 = 这份配置被别的 {browser} 进程占着)"
                                                         if code is not None else ""), "timeout")


LAST_LOADED = {}     # 标签页编号 → open 时等没等到加载完(给 seeu.web.open 的统一写法用;老写法照旧只返回编号)


# ---------------------------------------------------------------- 对外

# open(网址) 在 seeu/common/hidden_web.py 的 open_page(v2.0.0 结果约定 5.2),install 时按原名接过来

_last = {}




# _pick(按编号 / 按名字找网页上的那一项)在 seeu/common/hidden_web.py(v2.0.0 结果约定 5.1),install 时按原名接过来

def _keys_extra(browser):
    """按键安全检查多传什么:Windows 不多传。"""
    return ()


# 两个系统一样的那部分(读写状态、停止 / 显示 / 隐藏、看页面、点、打字、按键、滚动、关标签页,和打字 / 按键的排队)
# 在 seeu/common/hidden_web.py 写了一份(v2 重构 A1),这里按原名、原参数接过来:
#   _free_port, _load, _save, stop, show, hide, _pages, _page, _allowed, _not_allowed, _session, _fn, _wait_loaded,
#   tabs, tabs_view, see, describe, read, _act, _res, _keep_numbers, tap, type, key, scroll, close_tab, open, _pick
# 上面留着的是这个系统自己的:找浏览器、配置目录、起进程、找 / 杀占着配置的进程、_keys_extra。
import sys as _sys                                    # noqa: E402
from seeu.common import hidden_web as _hw            # noqa: E402
_hw.install(_sys.modules[__name__])
NO_LIST = _hw.NO_LIST                     # noqa: E402  搬到共用模块(Windows / Linux 共用一句),老名字照旧能用
