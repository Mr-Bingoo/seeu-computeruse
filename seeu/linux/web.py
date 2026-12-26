# -*- coding: utf-8 -*-
"""SeeU Linux 版 · 网页(第 2 段):SeeU 专用的那份 Chrome / Chromium,无界面运行(--headless=new),走调试端口。

为什么要它:Linux 上 Chrome / Electron 的输入框不给 AT-SPI「改文字」接口,用户自己的 Chrome 里写不进字;
专用那份走调试端口,直接读网页结构、按编号点和填、读回核对,完全不碰桌面、不抢前台,也不需要借键盘。
整份照抄 Windows 版 seeu/win/web.py(同一套调试端口 + 网页脚本 + 允许名单),只换了 Linux 的部分:
找浏览器(google-chrome / chromium,snap 版也认)、配置放哪(snap 版只能写 ~/snap/chromium/common)、
找 / 关占着配置的进程(/proc)、脱离启动它的程序(新会话)。改 Windows 那份时记得看这边要不要跟。
"""
import builtins
import json
import os
import signal
import socket
import subprocess
import time

from seeu_lib import home
from seeu import cdp
from seeu.web import aejs
from seeu import web as _mweb     # 🔴 本文件里看着没用到,公共层(seeu/common/hidden_web.py)经 P._mweb 取,别删
from seeu.linux import safety   # 🔴 同上:公共层经 P.safety 取,别删

BROWSERS = {
    "chrome": ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/opt/google/chrome/chrome",
               "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium"],
}
LAUNCH_WAIT = 30
CallErr = cdp.CDPError
_fopen = builtins.open      # 下面定义了 open(网址):读写状态文件要用内置的(Windows 版在这栽过)


class WebError(cdp.CDPError):
    pass


def _exe(browser):
    for p in BROWSERS.get(browser, []):
        if os.path.exists(p):
            return p
    return None


def _snap(exe):
    return bool(exe) and exe.startswith("/snap/")


def _profile(browser):
    """snap 版 Chromium 只能写家目录里不带点的文件夹和它自己的 ~/snap/chromium/(~/.seeu 写不进,起来就退)。"""
    if _snap(_exe(browser)):
        return os.path.expanduser("~/snap/chromium/common/seeu-cdp")
    return os.path.normpath(home("cdp", f"linux-{browser}"))


def _state_file(browser):
    # 名字里的 2 = 启动参数换过一次(不用钥匙环):升级后旧的那个还开着、调试口也连得上,接着用就还是打不开网页
    # → 换个文件名就认不到它,start() 会把它关掉重开。以后启动参数再变、旧的不能接着用时,把数字加一
    return os.path.normpath(home("cdp", f"linux-{browser}-2.json"))


def _profile_pids(browser):
    """还占着专用配置的进程(命令行里带这份配置的路径)。同一份配置只许一个主进程,旧的还在新的就起不来(Windows 版踩过)。"""
    prof = "--user-data-dir=" + _profile(browser)
    out = []
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == os.getpid():
            continue
        try:
            with _fopen(f"/proc/{d}/cmdline", "rb") as f:
                cmd = f.read().split(b"\0")
        except OSError:
            continue
        args = [a.decode("utf-8", "replace") for a in cmd if a]
        # Chromium 会把自己的命令行改写成空格连着的一整串,按一项一项比就永远认不出:旧的关不掉、新的起不来(代码 21)
        if prof in args or len(args) == 1 and (args[0] + " ").find(prof + " ") >= 0:
            out.append(int(d))
    return out


def _kill_profile(browser):
    pids = _profile_pids(browser)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    if pids:
        time.sleep(1.0)


def _keyring_logins(browser):
    """这份配置里有没有用系统钥匙环加过密的登录(Cookie 以 v11 / v12 开头;不用钥匙环的是 v10)。读不了按有算:宁可照旧,别把用户的登录弄丢。"""
    import sqlite3
    for sub in ("Default/Cookies", "Default/Network/Cookies"):
        f = os.path.join(_profile(browser), sub)
        if not os.path.isfile(f):
            continue
        try:
            c = sqlite3.connect("file:" + f.replace("%", "%25").replace("?", "%3f").replace("#", "%23") + "?mode=ro", uri=True, timeout=2)
            try:
                if c.execute("select count(*) from cookies where substr(encrypted_value,1,3) in (x'763131', x'763132')").fetchone()[0]:
                    return True
            finally:
                c.close()
        except sqlite3.Error:
            return True
    return False


def start(browser="chrome", visible=False):
    """起专用那份(已经在跑就接上)。visible=False:无界面,不出窗口、不抢前台。返回 {port, pid, visible}。"""
    d = _load(browser)
    if d and bool(d.get("visible")) == bool(visible):
        return d
    if d:
        stop(browser)
    exe = _exe(browser)
    if not exe:
        from seeu.linux import distro
        raise WebError(f"没找到 Chrome / Chromium(装一个:{distro.browser_cmd()},或装 Google Chrome)", "no_app")
    _kill_profile(browser)
    port = _free_port()
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={_profile(browser)}",
            "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"]
    if not visible:
        args += ["--headless=new", "--window-size=1280,900"]
    else:
        args += ["--ozone-platform-hint=auto"]          # 用户要登录时开成普通窗口:Wayland 下原生显示
    # 电脑设了自动登录时系统钥匙环没解锁,Chromium 一直等它,什么网页都打不开(Debian 13;Ubuntu 的 snap 版自带这个参数)
    # → 不用钥匙环。以前靠钥匙环存过登录的那份照旧,换了会掉登录
    if not _keyring_logins(browser):
        args.append("--password-store=basic")
    args.append("about:blank")
    os.makedirs(_profile(browser), exist_ok=True)
    # 新会话 + 不接输入输出:脱离启动它的程序(MCP 服务、prlctl exec 一结束就收掉整组的),浏览器的日志也不混进协议
    p = subprocess.Popen(args, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True)
    t0 = time.monotonic()          # 不看系统时钟(对时、改时间一跳就会提前报没起来)
    while time.monotonic() - t0 < LAUNCH_WAIT:          # 硬上限
        try:
            cdp._http(port, "/json/version", timeout=1)
            d = dict(port=port, pid=p.pid, visible=bool(visible), browser=browser)
            _save(browser, d)
            return d
        except Exception:
            time.sleep(0.3)
    code = p.poll()
    raise WebError(f"{browser} {LAUNCH_WAIT} 秒没起来" + (f"(进程退出了,代码 {code})"
                                                         if code is not None else ""), "timeout")


LAST_LOADED = {}     # 标签页编号 → open 时等没等到加载完(给 seeu.web.open 的统一写法用;老写法照旧只返回编号)


# ---------------------------------------------------------------- 对外

# open(网址) 在 seeu/common/hidden_web.py 的 open_page(v2.0.0 结果约定 5.2),install 时按原名接过来

_last = {}


# _pick(按编号 / 按名字找网页上的那一项)在 seeu/common/hidden_web.py(v2.0.0 结果约定 5.1),install 时按原名接过来

def _keys_extra(browser):
    """按键安全检查多传什么:Linux 传 comm(网页不是文件管理器,Shift+Delete 不拦)。"""
    return (dict(comm=str(browser)),)


# 两个系统一样的那部分(读写状态、停止 / 显示 / 隐藏、看页面、点、打字、按键、滚动、关标签页,和打字 / 按键的排队)
# 在 seeu/common/hidden_web.py 写了一份(v2 重构 A1),这里按原名、原参数接过来:
#   _free_port, _load, _save, stop, show, hide, _pages, _page, _allowed, _not_allowed, _session, _fn, _wait_loaded,
#   tabs, tabs_view, see, describe, read, _act, _res, _keep_numbers, tap, type, key, scroll, close_tab, open, _pick
# 上面留着的是这个系统自己的:找浏览器、配置目录、起进程、找 / 杀占着配置的进程、_keys_extra。
import sys as _sys                                    # noqa: E402
from seeu.common import hidden_web as _hw            # noqa: E402
_hw.install(_sys.modules[__name__])
