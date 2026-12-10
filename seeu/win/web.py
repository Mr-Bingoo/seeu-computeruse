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
from seeu import web as _mweb
from seeu.win import safety

BROWSERS = {
    "chrome": [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramW6432%\Google\Chrome\Application\chrome.exe",
               r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
               r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"],
    "edge": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"],
}
LAUNCH_WAIT = 30
CallErr = cdp.CDPError
_fopen = builtins.open      # 下面定义了 open(网址):真机就栽在这,读写状态文件调到了它,报错被当成「还没起来」一直等到超时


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


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _load(browser):
    try:
        with _fopen(_state_file(browser), encoding="utf-8") as f:       # 🔴 本文件有个 open(网址),文件要用内置的
            d = json.load(f)
        cdp._http(d["port"], "/json/version", timeout=2)
        return d
    except Exception:
        return None


def _save(browser, d):
    os.makedirs(os.path.dirname(_state_file(browser)), exist_ok=True)
    with _fopen(_state_file(browser), "w", encoding="utf-8") as f:
        json.dump(d, f)


def _sys32(*parts):
    """System32 里系统程序的全路径(裸写程序名会先找当前目录,同名程序能顶替;照 ocr.py / openapp.py 的写法)。找不到退回程序名。"""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    p = os.path.join(root, "System32", *parts)
    return p if os.path.exists(p) else parts[-1]


def _profile_pids(browser):
    """还占着专用配置的进程(命令行里带这份配置的路径)。Chrome 同一份配置只许一个主进程:旧的还在,新起的会把活交给它、自己退出,
    端口就永远等不到(真机:上一次没起成功留下的进程把后面全堵了)。"""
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
    t0 = time.time()
    while time.time() - t0 < LAUNCH_WAIT:          # 硬上限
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


def stop(browser="chrome"):
    d = _load(browser)
    if not d:
        return False
    try:
        with cdp.Session(cdp._http(d["port"], "/json/version")["webSocketDebuggerUrl"]) as s:
            s.call("Browser.close", timeout=5)
    except Exception:
        pass
    try:
        os.remove(_state_file(browser))
    except OSError:
        pass
    t0 = time.time()
    while time.time() - t0 < 8 and _profile_pids(browser):     # 等它真退出(有上限),退不掉就强关
        time.sleep(0.5)
    _kill_profile(browser)
    return True


def show(browser="chrome"):
    """要登录网站时:把专用那份开成普通窗口(会出现在桌面上,只在要登录时调)。"""
    return start(browser, visible=True)


def hide(browser="chrome"):
    """登录完:关掉窗口,无界面重开。"""
    stop(browser)
    time.sleep(1.0)
    return start(browser, visible=False)


def _pages(d):
    return [t for t in cdp._http(d["port"], "/json/list") if t.get("type") == "page"
            and not str(t.get("url", "")).startswith("devtools://")]


def _page(d, tab):
    ps = _pages(d)
    if tab:
        p = next((t for t in ps if t["id"] == tab), None)
        if not p:
            raise WebError("这个标签页已经没了,用 tabs 重新看编号", "stale")
        return p
    if not ps:
        raise WebError("专用浏览器里没有页面,先 open 一个网址", "no_page")
    return ps[0]


def _allowed(url):
    from seeu import isee
    return isee.active() or aejs.is_allowed(url)


def _not_allowed(url):
    o = aejs.origin(url) or url
    return WebError(f"这个网站({o})不在 SeeU 允许名单里,没碰。AI 问你时答应就行,也可以运行 python -m seeu allow {o}", "not_allowed")


def _session(d, tab):
    return cdp.Session(_page(d, tab)["webSocketDebuggerUrl"])


def _fn(d, tab, fn, args):
    code = ("(function(){try{return (" + aejs._page_fn(fn) + ").apply(null," + json.dumps(args, ensure_ascii=False) +
            ")}catch(e){return {__err:String(e),code:'page'}}})()")
    with _session(d, tab) as s:
        s.call("Emulation.setFocusEmulationEnabled", {"enabled": True})    # 让页面以为自己有焦点(不然输入框不收字)
        r = s.eval(code)
    if r is None:
        raise WebError("网页脚本没回话(页面可能正在跳转)", "script")
    if isinstance(r, dict) and r.get("__err"):
        raise WebError(*aejs.page_err(r))      # 网页说的话不当 SeeU 的提示(见 seeu/web/aejs.page_err)
    return r


LAST_LOADED = {}     # 标签页编号 → open 时等没等到加载完(给 seeu.web.open 的统一写法用;老写法照旧只返回编号)

def _wait_loaded(d, tab, timeout=10.0):
    # 新标签页先是 about:blank(它的 readyState 一上来就是 complete),要等地址换掉再看;
    # 旧 Intel Mac 的 Win10(2 核)上没等到就返回,see 读到 0 项。
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with _session(d, tab) as s:
                st = s.eval("document.readyState + '|' + location.href") or ""
                state, _, href = st.partition("|")
                if state == "complete" and href != "about:blank":
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


# ---------------------------------------------------------------- 对外

def open(url, browser="chrome"):
    """在专用那份里开一个新标签页(无界面,不出窗口)。名单外的网站不开。返回标签页编号。"""
    u = str(url or "").strip()
    if not u.lower().startswith(("http://", "https://")) or aejs.origin(u) is None:
        raise WebError("只能打开 http / https 网址", "bad_url")
    if not _allowed(u):
        raise _not_allowed(u)
    # 已经有一份在跑就用它(包括 show() 开出来给用户登录的可见窗口)。原来这里一律 start(无界面):
    # 用户正看着登录窗口时 AI 一开网页,窗口被关掉、换成无界面重开。可见那份里新标签页开在后台,不切走用户正看的那页。
    d = _load(browser) or start(browser)
    args = {"url": u}
    if d.get("visible"):
        args["background"] = True
    with cdp.Session(cdp._http(d["port"], "/json/version")["webSocketDebuggerUrl"]) as s:
        tid = s.call("Target.createTarget", args)["targetId"]
    if not _wait_loaded(d, tid):     # seeu.web.open 统一写法照实回 loaded(超时没加载完原来一律说好了);只记没等到的,老写法不越攒越多
        LAST_LOADED[tid] = False
    # 第一次开会留着 about:blank 那页,关掉它,省得 tabs 里多一页
    for p in _pages(d):
        if p["id"] != tid and p.get("url") == "about:blank":
            try:
                cdp._http(d["port"], f"/json/close/{p['id']}")
            except Exception:
                pass
    return tid


def tabs(browser="chrome"):
    d = _load(browser)
    if not d:
        return []
    return [dict(id=p["id"], title=p.get("title", ""), url=p.get("url", "")) for p in _pages(d)]


def tabs_view(browser="chrome"):
    """给 AI 看的标签页清单(照 Mac web.tabs):没进 SeeU 允许名单的网站只给个数(I See 下全给);
    空白页照给。返回 dict(tabs=[…], hidden=几个没给)。tabs() 照旧给全部(取证、老调用方用)。"""
    allt = tabs(browser)
    shown = [t for t in allt if not str(t.get("url") or "").lower().startswith(("http://", "https://")) or _allowed(t["url"])]
    return dict(tabs=shown, hidden=len(allt) - len(shown))


_last = {}


def see(tab=None, browser="chrome", max_items=400):
    d = _load(browser)
    if not d:
        raise WebError("专用浏览器没开,先 open 一个网址", "no_app")
    p = _page(d, tab)
    if not _allowed(p.get("url")):
        raise _not_allowed(p.get("url"))
    r = _fn(d, p["id"], "pageSnapshot", [max_items, 20000])
    v = dict(route="调试端口", items=_mweb._items(r), text=r["text"], url=r["url"], title=r["title"],
             tab=dict(id=p["id"], title=p.get("title", ""), url=p.get("url", "")))
    _last[p["id"]] = v
    return v


def describe(items):
    return _mweb.describe(items)


def read(tab=None, browser="chrome"):
    v = see(tab, browser)
    return {k: v[k] for k in ("text", "url", "title")}


NO_LIST = "这个标签页还没有 see 过的编号清单(或上一步之后页面变了、清单作废了),SeeU 没按编号点(新清单里同一个编号可能是别的东西)。先 see 一次再按编号操作"


def _pick(tab, target, browser):
    num = isinstance(target, int) or str(target).isdigit()
    tid = tab
    if num and not tid:             # 没写 tab 时按 see 那时一样取第一个标签页,再找它的清单(原来直接当没清单)
        d = _load(browser)
        tid = _page(d, None)["id"] if d else None
    cur = _last.get(tid) if tid else None
    if num and cur is None:
        # 同 Mac:原来没缓存就悄悄重新 see、在新清单里按同一个编号点 —— 编号是 AI 在旧清单里看到的,
        # 新清单里那个号可能是别的按钮。改成不点,报 stale 让 AI 先 see
        raise WebError(NO_LIST, "stale")
    if cur is None:
        cur = see(tab, browser)
    items = cur["items"]
    if num:
        it = next((i for i in items if i["id"] == int(target)), None)
        if not it:
            raise WebError(f"没有编号 {target},先 see 一次", "not_found")
        return cur, it
    t = str(target)
    hits = [i for i in items if i["text"] == t] or [i for i in items if t in i["text"]] or \
        [i for i in items if t in (i.get("hint") or "")]
    if not hits:
        raise WebError(f"页面上没找到「{t}」", "not_found")
    return cur, hits[0]


def _act(d, cur, it, action, value=None, mode="replace"):
    return _fn(d, cur["tab"]["id"], "pageAct", [it["id"] - 1 if it else -1, action, value, mode])


def _res(outcome, reason=None, **kw):
    r = dict(outcome=outcome, route="调试端口")
    if reason:
        r["reason"] = reason
    r.update(kw)
    return r


def _keep_numbers(cur, browser, it=None, verify=False):
    """同 Mac web._keep_numbers:勾选框点完重读同一页,控件和顺序一点没变就换上新清单(编号接着能用),
    变了 / 读不了 / 网址变了就照旧作废。"""
    tid = cur["tab"]["id"]
    _last.pop(tid, None)
    time.sleep(_mweb.KEEP_WAIT_S)          # 先等一下,再隔一会儿连读两次,两次都一样才保留
    try:
        _wait_loaded(_load(browser), tid, timeout=3.0)
    except Exception:   # noqa: BLE001
        pass
    last = []
    for k in range(2):
        if k:
            time.sleep(_mweb.KEEP_GAP_S)
        try:
            new = see(tid, browser)
        except Exception:   # noqa: BLE001 —— 读不了就当变了
            _last.pop(tid, None)
            return False
        rc = _mweb._recheck(cur["items"], new["items"], it, verify) if new.get("url") == cur.get("url") else "changed"
        if rc in ("changed", "changed_unv"):   # 同 Mac _recheck(长得一样的项、别的项状态变了也作废)
            _last.pop(tid, None)
            return "unverified" if rc == "changed_unv" else False
        last.append(rc)
    v = _mweb._keep_verdict(None, last)      # 同 Mac:都没变 = 没勾上;最后一次没变 = 没法确认
    if v == "unverified":
        _last.pop(tid, None)
    return v


def tap(target, tab=None, browser="chrome"):
    d = _load(browser) or start(browser)
    cur, it = _pick(tab, target, browser)
    tid = cur["tab"]["id"]
    before = _fn(d, tid, "pageRead", [20000])
    st = _act(d, cur, it, "click")
    _last.pop(tid, None)
    if it.get("checked") is not None:
        ok = st.get("checked") != it["checked"] or it["role"] == "input:radio" and st.get("checked")
        r = _res("delivered" if ok else "ineffective", None if ok else "点了但勾选状态没变")
        k = _keep_numbers(cur, browser, it, not isinstance(st.get("checked"), bool)) if ok else False   # 没勾上不重读
        if k == "untoggled":            # 回执没勾选状态(自定义框),重读发现其实没变
            return _res("ineffective", "点了但勾选状态没变")
        if k == "unverified":
            return _res("unverified", _mweb.UNV_NOTE)
        if k:
            r["note"] = _mweb.KEEP_NOTE
        return r
    time.sleep(0.6)
    _wait_loaded(d, tid)
    try:
        after = _fn(d, tid, "pageRead", [20000])
    except Exception:
        after = {}
    changed = after.get("url") != before.get("url") or after.get("text") != before.get("text")
    return _res("delivered" if changed else "unverified", None if changed else "点了,页面文字没变化(有的按钮本来就不变,没法核实)")


def type(target, text, tab=None, browser="chrome", mode="replace", enter=False):
    """往输入框写字(replace 清空再写 / append 接在后面)。enter=True 写完核对对了再按回车。"""
    try:
        safety.check_text(text)
    except safety.Refused as ex:
        return _res("refused", str(ex))
    d = _load(browser) or start(browser)
    cur, it = _pick(tab, target, browser)
    if it.get("secret"):
        return _res("refused", f"{_mweb._secret_name(it)},SeeU 不碰")
    st = _act(d, cur, it, "type", str(text), mode)
    _last.pop(cur["tab"]["id"], None)
    ok = _mweb._typed_ok(st, text)
    r = _mweb._fuzzy_note(_res("delivered" if ok else "ineffective", None if ok else "写完读回没看到这段字"), st, text)
    if enter and _mweb._is_select(it):    # 下拉框选完不按回车(可能弹出菜单或提交表单)
        r["enter"] = "skipped"
    elif enter:
        if ok:
            key("return", tab=cur["tab"]["id"], browser=browser)
            r["enter"] = "sent"
        else:
            r["enter"] = "skipped"
    return r


def key(name, *mods, tab=None, browser="chrome"):
    """往页面发一个键(调试端口原生的按键事件,Ctrl 组合也认)。焦点在密码框里时改内容的键不按。"""
    m = [safety.MOD_ALIAS.get(str(x).lower(), str(x).lower()) for x in mods]
    safety.check_keys(name, m)
    d = _load(browser) or start(browser)
    k, code, vk, text = cdp._key_spec(safety.norm_key(name))
    flag = sum({"alt": 1, "ctrl": 2, "shift": 8}.get(x, 0) for x in m)
    p = _page(d, tab)
    if not _allowed(p.get("url")):
        raise _not_allowed(p.get("url"))
    with _session(d, p["id"]) as s:
        s.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        if safety.key_enters(name, m):
            kind = s.eval(cdp._SECRET_JS)
            if kind:
                return _res("refused", f"光标在{kind}里,SeeU 不碰(这一步请你自己来)")
        base = dict(key=k.upper() if (flag & 8 and len(k) == 1) else k, code=code, windowsVirtualKeyCode=vk,
                    nativeVirtualKeyCode=vk, modifiers=flag)
        # 跟 Mac 版 cdp.key 同一个写法:带字符、没有 Ctrl / Alt 的发 keyDown(带 text);别的发 rawKeyDown
        down = dict(base, type="keyDown", text=text, unmodifiedText=text) if text and not (flag & 3) else dict(base, type="rawKeyDown")
        s.call("Input.dispatchKeyEvent", down)
        s.call("Input.dispatchKeyEvent", dict(base, type="keyUp"))
    return _res("unverified", "按了;要确认就 see 一下")


def scroll(dy, tab=None, browser="chrome"):
    """网页里滚(dy 负 = 往下,跟别的工具一样)。"""
    d = _load(browser) or start(browser)
    p = _page(d, tab)
    if not _allowed(p.get("url")):
        raise _not_allowed(p.get("url"))
    cur = _last.get(p["id"]) or see(p["id"], browser)
    _act(d, cur, None, "scroll", -float(dy) if dy else None)
    _last.pop(p["id"], None)
    return _res("delivered")


def close_tab(tab, browser="chrome"):
    d = _load(browser)
    if d:
        cdp._http(d["port"], f"/json/close/{tab}")


# 照 Mac web/__init__.py 末尾:专用浏览器里打字(含写完按回车)同一个浏览器一次一个任务,
# 别的任务的回车 / 打字插进来会落到别的框里。占用键「web:chrome」(没有可找的窗口,见 sched._win_key)。调度模块出问题就不排。
try:
    from seeu import sched as _sched
    _type_raw = type
    _type_s = _sched.scheduled("web_type")(lambda app, *a, **k: _type_raw(*a, **k))

    def type(target, text, tab=None, browser="chrome", mode="replace", enter=False):      # noqa: A001
        return _type_s(_sched.WEB_KEY + str(browser), target, text, tab=tab, browser=browser, mode=mode, enter=enter)
    type.__doc__ = _type_raw.__doc__

    # 按键(回车等)也按标签页投给网页里当前的框,别的任务正在打字时插进来会落进它的框 → 同一把(Mac 浏览器按键也跟打字同一个占用键)
    _key_raw = key
    _key_s = _sched.scheduled("web_press")(lambda app, *a, **k: _key_raw(*a, **k))

    def key(name, *mods, tab=None, browser="chrome"):
        return _key_s(_sched.WEB_KEY + str(browser), name, *mods, tab=tab, browser=browser)
    key.__doc__ = _key_raw.__doc__
except Exception:   # noqa: BLE001
    pass
