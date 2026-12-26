# -*- coding: utf-8 -*-
"""Windows / Linux 隐形浏览器里两个系统一样的那部分:读写状态文件、停止 / 显示 / 隐藏、找标签页、允许名单、
跑网页脚本、看页面(see / read / tabs)、点(tap)、打字(type)、按键(key)、滚动(scroll)、关标签页,还有打字和按键的排队。

怎么接:每个函数第一个参数 `P` 是那个系统自己的模块(`seeu.win.web` 或 `seeu.linux.web`)。要用到的别的东西 ——
各平台自己的(`start`、`_state_file`、`_profile_pids`、`_kill_profile`、`_pick`、`_keys_extra`、`safety`、`WebError`、`_last`…)
和这里的兄弟函数 —— 一律从 `P` 上现取。平台模块末尾调 `install(P)`,把这里的函数按原名、原参数接到平台模块上
(`P.tap(3)` = `tap(P, 3)`),所以老调用、老测试(临时换掉 `web._load`、`web.see` 这类)都照旧生效。

各平台自己留着的:找浏览器、配置目录、起进程 `start`、找 / 杀占着配置的进程。
(`open`、`_pick` 原来两边各留一份,v2.0.0 结果约定 5.1 / 5.2 已收进这里:`open_page`(装到两边仍叫 `open`)、`_pick`。)

只用标准库;seeu 里别的模块(cdp、aejs、Mac 的 web、safety)都经 `P` 拿。
"""
import functools
import inspect
import json
import os
import socket
import time

def _free_port(P):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _load(P, browser):
    try:
        with P._fopen(P._state_file(browser), encoding="utf-8") as f:       # 🔴 平台模块里有个 open(网址),文件要用内置的(P._fopen)
            d = json.load(f)
        P.cdp._http(d["port"], "/json/version", timeout=2)
        return d
    except Exception:
        return None


def _save(P, browser, d):
    os.makedirs(os.path.dirname(P._state_file(browser)), exist_ok=True)
    with P._fopen(P._state_file(browser), "w", encoding="utf-8") as f:
        json.dump(d, f)


def stop(P, browser="chrome"):
    d = P._load(browser)
    if not d:
        return False
    try:
        with P.cdp.Session(P.cdp._http(d["port"], "/json/version")["webSocketDebuggerUrl"]) as s:
            s.call("Browser.close", timeout=5)
    except Exception:
        pass
    try:
        os.remove(P._state_file(browser))
    except OSError:
        pass
    t0 = time.time()
    while time.time() - t0 < 8 and P._profile_pids(browser):     # 等它真退出(有上限),退不掉就强关
        time.sleep(0.5)
    P._kill_profile(browser)
    return True


def _unsaved(P, p):
    """问一个标签页:现在关掉会不会丢没保存的内容(同插件的 pageUnsaved)。返回 {unsaved, blind};问不出来 None。"""
    try:
        with P.cdp.Session(p["webSocketDebuggerUrl"]) as s:
            un = s.eval(P._fn_code("pageUnsaved", []), timeout=ASK_CLOSE_S)
    except Exception:   # noqa: BLE001   超时、断线、网页卡着:都算问不出来
        return None
    return un if isinstance(un, dict) and "unsaved" in un else None


ASK_ALL_S = 12         # 重开之前把所有标签页问一遍,最多花几秒;到点还没问到的算问不出来


def _ask_all(P, d):
    """重开浏览器之前逐页问。有没保存的 / 问不出来的 → 抛 WebError(code=unsaved),什么都不关。
    ex.dirty / ex.mute = 那些标签页的标题;不在允许名单的网站不给标题,只写「别的网站」。"""
    end, dirty, mute = time.time() + ASK_ALL_S, [], []
    for p in P._pages(d):
        un = P._unsaved(p) if time.time() < end else None
        if un and not un["unsaved"]:
            continue
        u = str(p.get("url") or "")
        name = (p.get("title") or u)[:60] if not u.lower().startswith(("http://", "https://")) or P._allowed(u) else "别的网站"
        (mute if un is None else dirty).append(name)
    if not dirty and not mute:
        return
    why = []
    if dirty:
        why.append(f"{len(dirty)} 个标签页说还有没保存的内容({'、'.join(dirty[:5])})")
    if mute:
        why.append(f"{len(mute)} 个标签页没回话,问不出有没有没保存的({'、'.join(mute[:5])})")
    ex = P.WebError("没重开专用浏览器,什么都没关:" + ";".join(why) + "。重开会把标签页全关掉;告诉用户,用户说不要了,再带 discard=True", "unsaved")
    ex.dirty, ex.mute = dirty, mute
    raise ex


def unsaved_en(ex, action):
    """两边 MCP 服务用:上面那个错写成给 AI 的英文。"""
    en = lambda xs: ", ".join('"%s"' % ("a site not on the allow list" if x == "别的网站" else x) for x in xs[:5])      # noqa: E731
    why = []
    if getattr(ex, "dirty", None):
        why.append(f"{len(ex.dirty)} tab(s) report unsaved content ({en(ex.dirty)})")
    if getattr(ex, "mute", None):
        why.append(f"{len(ex.mute)} tab(s) didn't answer, so SeeU can't tell ({en(ex.mute)})")
    return ("outcome: refused\ncode: unsaved\nreason: nothing was closed. This step restarts SeeU's browser and closes all its tabs, and "
            + "; ".join(why) + ". Tell the user. Save it first if you can; only if the user agrees to lose it, call seeu_manage again with "
            f"action={action}, value=discard and user_said = their reply.")


def show(P, browser="chrome", discard=False):
    """要登录网站时:把专用那份开成普通窗口(会出现在桌面上,只在要登录时调)。
    无界面那份在跑就得关掉重开,标签页全没 → 先逐页问有没有没保存的,有就不动、抛 unsaved;discard=True 不问。"""
    d = None if discard else P._load(browser)
    if d and not d.get("visible"):
        P._ask_all(d)
    return P.start(browser, visible=True)


def hide(P, browser="chrome", discard=False):
    """登录完:关掉窗口,无界面重开。有没保存的内容就不动、抛 unsaved(同 show);discard=True 不问。"""
    d = None if discard else P._load(browser)
    if d:
        P._ask_all(d)
    P.stop(browser)
    time.sleep(1.0)
    return P.start(browser, visible=False)


def _pages(P, d):
    return [t for t in P.cdp._http(d["port"], "/json/list") if t.get("type") == "page"
            and not str(t.get("url", "")).startswith("devtools://")]


def _page(P, d, tab):
    ps = P._pages(d)
    if tab:
        p = next((t for t in ps if t["id"] == tab), None)
        if not p:
            raise P.WebError("这个标签页已经没了,用 tabs 重新看编号", "stale")
        return p
    if not ps:
        raise P.WebError("专用浏览器里没有页面,先 open 一个网址", "no_page")
    return ps[0]


def _allowed(P, url):
    from seeu import isee
    return isee.active() or P.aejs.is_allowed(url)


def _not_allowed(P, url):
    o = P.aejs.origin(url) or url
    return P.WebError(f"这个网站({o})不在 SeeU 允许名单里,没碰。AI 问你时答应就行,也可以运行 python -m seeu allow {o}", "not_allowed")


def _session(P, d, tab):
    return P.cdp.Session(P._page(d, tab)["webSocketDebuggerUrl"])


def _fn_code(P, fn, args):
    return ("(function(){try{return (" + P.aejs._page_fn(fn) + ").apply(null," + json.dumps(args, ensure_ascii=False) +
            ")}catch(e){return {__err:String(e),code:'page'}}})()")


def _fn(P, d, tab, fn, args):
    code = P._fn_code(fn, args)
    sent = False
    try:
        with P._session(d, tab) as s:
            s.call("Emulation.setFocusEmulationEnabled", {"enabled": True})    # 让页面以为自己有焦点(不然输入框不收字)
            sent = True
            r = s.eval(code)
    except P.cdp.CDPError as ex:             # 同 Mac cdp.page_fn:没发出去 = 没做。🔴 超时 / 断线抛的是 CDPError,平台的 WebError 是它的子类,接不住
        ex.unsent = not sent
        raise
    if r is None:
        raise P.WebError("网页脚本没回话(页面可能正在跳转)", "script")
    if isinstance(r, dict) and r.get("__err"):
        raise P.WebError(*P.aejs.page_err(r))      # 网页说的话不当 SeeU 的提示(见 seeu/web/aejs.page_err)
    return r


def _wait_loaded(P, d, tab, timeout=10.0):
    # 新标签页先是 about:blank(它的 readyState 一上来就是 complete),要等地址换掉再看;
    # 旧 Intel Mac 的 Win10(2 核)上没等到就返回,see 读到 0 项。
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with P._session(d, tab) as s:
                st = s.eval("document.readyState + '|' + location.href") or ""
                state, _, href = st.partition("|")
                if state == "complete" and href != "about:blank":
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def tabs(P, browser="chrome"):
    d = P._load(browser)
    if not d:
        return []
    return [dict(id=p["id"], title=p.get("title", ""), url=p.get("url", "")) for p in P._pages(d)]


def tabs_view(P, browser="chrome"):
    """给 AI 看的标签页清单(照 Mac web.tabs):没进 SeeU 允许名单的网站只给个数(I See 下全给);
    空白页照给。返回 dict(tabs=[…], hidden=几个没给)。tabs() 照旧给全部(取证、老调用方用)。"""
    allt = P.tabs(browser)
    shown = [t for t in allt if not str(t.get("url") or "").lower().startswith(("http://", "https://")) or P._allowed(t["url"])]
    return dict(tabs=shown, hidden=len(allt) - len(shown))


def see(P, tab=None, browser="chrome", max_items=400):
    d = P._load(browser)
    if not d:
        raise P.WebError("专用浏览器没开,先 open 一个网址", "no_app")
    p = P._page(d, tab)
    if not P._allowed(p.get("url")):
        raise P._not_allowed(p.get("url"))
    r = P._fn(d, p["id"], "pageSnapshot", [max_items, 20000])
    v = dict(route="调试端口", items=P._mweb._items(r), text=r["text"], url=r["url"], title=r["title"],
             tab=dict(id=p["id"], title=p.get("title", ""), url=p.get("url", "")))
    if r.get("crossFrames"):            # 同 Mac:别的网站嵌进来的小网页读不到里面
        v["note"] = P._mweb.XFRAME_NOTE.format(n=r["crossFrames"])
    if r.get("clickableCut"):           # 同 Mac:清单没收全要说
        v["note"] = "; ".join(x for x in (v.get("note"), P._mweb.CUT_NOTE) if x)
    P._last[p["id"]] = v
    _RECENT[(P.__name__, browser)] = p["id"]
    return v


def describe(P, items):
    return P._mweb.describe(items)


def read(P, tab=None, browser="chrome"):
    v = P.see(tab, browser)
    return {k: v[k] for k in ("text", "url", "title")}


def _still(P, d, tid):
    """动手前现查一次这个标签页现在的网址还在不在名单里(同 Mac _ae_act;原来只在 see 时查,
    之后页面跳走了照点照写)。回现在的网址。"""
    u = P._page(d, tid).get("url")
    if not P._allowed(u):
        raise P._not_allowed(u)
    return u


def _act(P, d, cur, it, action, value=None, mode="replace"):
    P._still(d, cur["tab"]["id"])
    try:
        r = P._fn(d, cur["tab"]["id"], "pageAct", [it["id"] - 1 if it else -1, action, value, mode])
    except P._mweb.WebError as ex:
        raise P._mweb._sent(ex, action)
    P._mweb._acted(action)
    return r


def _unsure(f):
    """同 Mac web._guard:动作已经发出去、后面才出的错 → unverified,不报失败(AI 会再做一遍)。"""
    @functools.wraps(f)
    def w(P, *a, **k):
        M = getattr(P, "_mweb", None)
        if M is None:
            return f(P, *a, **k)
        did0, M._DID.on = getattr(M._DID, "on", False), False
        try:
            return f(P, *a, **k)
        except M.WebError as ex:
            said = M.sent_note(ex)
            if not said:
                raise
            return P._res("unverified", said, code=getattr(ex, "code", "error"))
        finally:
            M._DID.on = did0 or M._DID.on
    return w


_RECENT = {}         # (平台, 浏览器) → 最近看 / 开的标签(插图片没带 tab 时用)


def _forget(P):
    """点完开了新标签:接下来要弄的是哪一页说不准了,不再按旧的那页算。"""
    for k in [k for k in _RECENT if k[0] == P.__name__]:
        _RECENT.pop(k, None)


def _mut(P, d, tid, url0=None):
    """点完页面有没有反应:True / False / None(读不到)。同 Mac web._reacted。"""
    try:
        m = P._fn(d, tid, "pageAct", [-1, "mut", None, "replace"])
    except Exception:   # noqa: BLE001
        return None
    n = m.get("n")
    if (isinstance(n, (int, float)) and (n > 0 or n == -1)) or (url0 is not None and m.get("url") not in (None, url0)):
        return True
    return False if n == 0 else None


def _pop_open(P, d, cur, it, ids0, r, browser):
    """点完网页想开的新标签被浏览器拦了 → SeeU 直接开那个网址(同 Mac web._pop_open)。真飞书:文件建好了、标签没开,
    原来报点成了、什么都不说,AI 再点就多建一份。没有这回事 → 原样回;有 → 结果里带 _pop。"""
    M, tid = P._mweb, cur["tab"]["id"]
    try:
        P._act(d, cur, it, "probe", "peek")
        gone = False
    except Exception as ex:   # noqa: BLE001 —— 按钮收走了
        gone = getattr(ex, "code", None) in ("stale", "covered")
    quiet = r["outcome"] == "unverified" and P._mut(d, tid) is False
    for w in M.POP_WAIT if gone else M.POP_WAIT[:3] if quiet else (0,):
        time.sleep(w)
        try:
            if _fresh(ids0, P._pages(d)):
                return dict(P._new_tab(d, ids0, r), _pop=True)
            us = (P._act(d, cur, None, "pop_get") or {}).get("urls") or []
        except Exception:   # noqa: BLE001 —— 换了一页 / 跳到名单外:没得看了
            return r
        if not us:
            continue
        u = str(us[0])
        if not P._allowed(u):
            return dict(P._res("unverified", M.POP_OTHER.format(url=M._defang(P.aejs.origin(u) or "", 100))), _pop=True)
        try:
            t = open_page(P, u, browser)
        except Exception:   # noqa: BLE001
            return dict(P._res("unverified", M.POP_FAIL), _pop=True)
        _forget(P)
        return dict(P._res("delivered"), note=M.POP_OPENED.format(id=t), _pop=True)
    return r


def _fresh(before, pages):
    """点之后真多出来的标签页。(Win11 真飞书):后台的旧标签被 Chrome 省内存回收后会换编号,原来被当成「刚点出来的新标签」
    → 报错了标签、真正被拦的新文件也没去开。少掉一个、又多出一个同一网址的 = 还是原来那个。before = {编号: 网址}(只有编号也行)。"""
    new = [p for p in pages if p["id"] not in before]
    if not isinstance(before, dict) or not new:
        return new
    base = lambda u: str(u or "").split("#")[0].split("?")[0]      # noqa: E731
    now = {p["id"] for p in pages}
    lost = [base(u) for i, u in before.items() if i not in now]
    out = []
    for p in new:
        if base(p.get("url")) in lost:
            lost.remove(base(p.get("url")))
        else:
            out.append(p)
    return out


def _new_tab(P, d, before, r):
    """点完多开了标签页 → 算点成了,带上新标签编号(同 Mac;名单外的只说多了一页)。before = 点之前的编号。"""
    if before is None:
        return r
    try:
        new = _fresh(before, P._pages(d))
    except Exception:   # noqa: BLE001
        return r
    if not new or r.get("outcome") not in ("delivered", "unverified", "ineffective"):
        return r
    M = P._mweb
    _forget(P)
    p = new[-1]
    ok = P._allowed(p.get("url"))
    nt = M.NEW_TAB_NOTE.format(title=M._defang(p.get("title") or p.get("url") or "", 60), id=p["id"]) if ok else M.NEW_TAB_HIDDEN
    r = {k: v for k, v in r.items() if k != "reason"}
    return dict(r, outcome="delivered", note="; ".join(x for x in (r.get("note"), nt) if x))


def _res(P, outcome, reason=None, **kw):
    r = dict(outcome=outcome, route="调试端口")
    if reason:
        r["reason"] = reason
    r.update(kw)
    return r


def _keep_numbers(P, cur, browser, it=None, verify=False):
    """同 Mac web._keep_numbers:勾选框点完重读同一页,控件和顺序一点没变就换上新清单(编号接着能用),
    变了 / 读不了 / 网址变了就照旧作废。"""
    tid = cur["tab"]["id"]
    P._last.pop(tid, None)
    time.sleep(P._mweb.KEEP_WAIT_S)          # 先等一下,再隔一会儿连读两次,两次都一样才保留
    try:
        P._wait_loaded(P._load(browser), tid, timeout=3.0)
    except Exception:   # noqa: BLE001
        pass
    last = []
    for k in range(2):
        if k:
            time.sleep(P._mweb.KEEP_GAP_S)
        try:
            new = P.see(tid, browser)
        except Exception:   # noqa: BLE001 —— 读不了就当变了
            P._last.pop(tid, None)
            return False
        rc = P._mweb._recheck(cur["items"], new["items"], it, verify) if new.get("url") == cur.get("url") else "changed"
        if rc in ("changed", "changed_unv"):   # 同 Mac _recheck(长得一样的项、别的项状态变了也作废)
            P._last.pop(tid, None)
            return "unverified" if rc == "changed_unv" else False
        last.append(rc)
    v = P._mweb._keep_verdict(None, last)      # 同 Mac:都没变 = 没勾上;最后一次没变 = 没法确认
    if v == "unverified":
        P._last.pop(tid, None)
    return v


READ_FAIL = "点了,但点完读不到页面,没法核实;先 see 看一眼"
_WEAK = {}              # 点完页面有动静、文字没变的(同 Mac web._weak_react)
_NO_REACT = {}          # 网页脚本点了页面没任何改动的(同 Mac web._no_react)


SEEN_JS = "[document.visibilityState, /HeadlessChrome/.test(navigator.userAgent)]"


def _to_front(P, d, tid):
    """点之前把这一页切成隐形浏览器里「看得见」的那一页(用户什么都看不到)。(Win11 真飞书):网页知道自己在后台时做法会变 ——
    新建文档时不开新标签、只提示「创建成功,点击查看」,文件建好了 SeeU 却不知道,AI 再点就建重。
    叫出来给用户登录的那种普通窗口不切(会跳到用户眼前)。做不成不挡点击。"""
    try:
        with P._session(d, tid) as s:
            v = s.eval(SEEN_JS)
            if isinstance(v, list) and v[:2] == ["hidden", True]:
                s.call("Page.bringToFront")
    except Exception:   # noqa: BLE001
        pass


@_unsure
def tap(P, target, tab=None, browser="chrome", button="left"):
    d = P._load(browser) or P.start(browser)
    cur, it = P._pick(tab, target, browser)
    tid = cur["tab"]["id"]
    _to_front(P, d, tid)
    if button in ("right", "hover"):
        return _context_hover(P, d, cur, it, tid, button)
    if it.get("role") == "placeholder":
        # v2.0.0(同 Mac):「点了才变成正文」的提示行,网页脚本点不动 → 调试端口发真正的鼠标点击,点完看那一点能不能写字
        pr = P._act(d, cur, it, "probe")
        P._last.pop(tid, None)
        st = {}
        for _ in range(P._mweb.PH_CLICKS):            # 没点开就同一点再点一次(同 Mac)
            with P._session(d, tid) as s:
                P.cdp.click_at(s, pr["x"], pr["y"])
                P._mweb._acted("click")
            time.sleep(0.6)
            st = P._fn(d, tid, "pageAct", [-1, "editable_at", {"x": pr["x"], "y": pr["y"]}, "replace"])
            if st.get("editable"):
                break
        if st.get("editable"):
            r = P._res("delivered")
            r["note"] = P._mweb.PH_OPENED_NOTE
            return r
        return P._res("ineffective", P._mweb.PH_NOT_OPENED)
    if it.get("role") == "canvas":
        # 同 Mac:画布正文 = 放光标;调试端口能发真正的鼠标点击,直接用它
        pr = P._act(d, cur, it, "probe", "center")
        P._last.pop(tid, None)
        with P._session(d, tid) as s:
            P.cdp.click_at(s, pr["x"], pr["y"])
            P._mweb._acted("click")
        time.sleep(P._mweb.CANVAS_WAIT_S)
        st = P._fn(d, tid, "pageAct", [-1, "caret", None, "replace"])
        note = P._mweb.CANVAS_OPENED_TL if pr.get("tl") else P._mweb.CANVAS_OPENED_MOVED if pr.get("moved") else P._mweb.CANVAS_OPENED_HIDDEN
        if not st.get("editable"):           # 正中是空白的表 → 左上角第一格附近(同 Mac)
            try:
                pr = P._act(d, cur, it, "probe", "tl")
                with P._session(d, tid) as s:
                    P.cdp.click_at(s, pr["x"], pr["y"])
                    P._mweb._acted("click")
                time.sleep(P._mweb.CANVAS_WAIT_S)
                st, note = P._fn(d, tid, "pageAct", [-1, "caret", None, "replace"]), P._mweb.CANVAS_OPENED_TL
            except P.WebError:
                pass
        if st.get("editable"):
            P._mweb.SEL_STUCK.pop(str(tid), None)
        if st.get("editable") and not st.get("same"):
            r = P._res("delivered")
            r["note"] = note
            return r
        return P._res("unverified", P._mweb.CANVAS_SAME_HIDDEN if st.get("editable") else P._mweb.CANVAS_NO_CARET_HIDDEN)
    # 同 Mac:上次网页脚本点它页面一点改动都没有、AI 又点同一个 → 改用调试端口的鼠标事件(浏览器当真人点击,全程后台)
    key = (browser, tid, cur["tab"].get("url")) + P._mweb.same_item(cur, it)
    field = P._mweb._is_field(it)
    t0 = None if field else _NO_REACT.pop(key, None)
    t1 = None if field else _WEAK.pop(key, None)         # 有反应、只是字没变的:也改真点击,但那一点被挡时退回网页脚本点
    try:
        ids0 = {p["id"]: p.get("url") or "" for p in P._pages(d)}
    except Exception:   # noqa: BLE001 —— 列不出来就不比新标签,不挡点击
        ids0 = None
    pr = None
    if it.get("checked") is None and (t0 or t1) is not None and time.time() - (t0 or t1) < P._mweb.REAL_RETRY_S:
        try:
            pr = P._act(d, cur, it, "probe", "center")
        except P.WebError as ex:
            if t0 or getattr(ex, "code", None) != "covered":
                raise
    if pr:
        P._last.pop(tid, None)
        url0 = cur["tab"].get("url")
        with P._session(d, tid) as s:
            P.cdp.click_at(s, pr["x"], pr["y"])
            P._mweb._acted("click")
        time.sleep(P._mweb.REAL_WAIT_S)
        ok = P._mut(d, tid, url0)
        r = P._res("delivered" if ok else "unverified", P._mweb._real_why(ok))
        r["how"] = "调试端口鼠标事件"
        return P._new_tab(d, ids0, r)
    before = P._fn(d, tid, "pageRead", [20000])
    pop = not field and it.get("checked") is None and ids0 is not None
    if pop:                                  # 同 Mac:网页脚本点的,网页接着开新标签会被浏览器拦掉 → 先接上,记下要开的网址
        try:
            P._act(d, cur, None, "pop_arm")
        except Exception:   # noqa: BLE001
            pop = False
    st = P._act(d, cur, it, "click")
    P._last.pop(tid, None)
    if it.get("checked") is not None:
        ok = st.get("checked") != it["checked"] or it["role"] == "input:radio" and st.get("checked")
        same = it["role"] == "input:radio" and it["checked"] and st.get("checked")   # 单选框本来就选着:结果对,但状态没变
        r = P._res("delivered" if ok else "ineffective", None if ok else "点了但勾选状态没变")
        k = P._keep_numbers(cur, browser, it, not isinstance(st.get("checked"), bool)) if ok else False   # 没勾上不重读
        if k == "untoggled":            # 回执没勾选状态(自定义框),重读发现其实没变
            return P._res("ineffective", "点了但勾选状态没变")
        if k == "unverified":
            return P._res("unverified", P._mweb.UNV_NOTE)
        if k and not same:              # 本来就选着时别说「勾选状态变了」
            r["note"] = P._mweb.KEEP_NOTE
        return r
    time.sleep(0.6)
    P._wait_loaded(d, tid)
    try:
        after = P._fn(d, tid, "pageRead", [20000])
    except Exception:   # noqa: BLE001 —— 读不到不能当「变了」(原来 after = {} 跟点之前一比就报已核实)
        return P._res("unverified", READ_FAIL)
    changed = after.get("url") != before.get("url") or after.get("text") != before.get("text")
    field = field or bool(st.get("field"))
    if not changed and field and st.get("focused"):
        r = P._res("delivered")
        r["note"] = P._mweb.FIELD_FOCUSED
        return r
    r = P._res("delivered" if changed else "unverified", None if changed else P._mweb.TAP_TEXT_SAME)
    r = P._new_tab(d, ids0, r)           # 同 Mac:原页没变、开了新标签(腾讯文档新建表格)原来报「没反应再点一次」→ 建重了
    if pop and not field:
        r = _pop_open(P, d, cur, it, ids0, r, browser)
        if r.pop("_pop", None):
            return r
    if r["outcome"] == "unverified" and not field and P._mut(d, tid) is False:      # 页面一点改动都没有 → 记下来,同一个再点改用真点击
        _NO_REACT[key] = time.time()
        return P._res("unverified", P._mweb.TAP_NO_REACT_HIDDEN)
    if r["outcome"] == "unverified" and not field and r.get("reason") == P._mweb.TAP_TEXT_SAME:      # 同 Mac:只描了个边、字没变 → 再点同一个也改用真点击
        _WEAK[key] = time.time()
    return r


def _context_hover(P, d, cur, it, tid, button):
    """同 Mac web.context / web.hover:右键打开网页自己的右键菜单;悬停让「移上去才出现」的按钮出来。
    调试端口发的鼠标事件浏览器当真人的,全程后台。网页没接住右键(没有自己的菜单)就不发真右键。"""
    M = P._mweb

    def mut():
        return P._mut(d, tid) is True
    if button == "right":
        st = P._act(d, cur, it, "context")
        P._last.pop(tid, None)
        time.sleep(0.4)
        ch = mut()
        if not st.get("prevented"):          # 同 Mac:网页没接住右键,页面的改动不是菜单
            return P._res("unverified", M.CTX_MAYBE) if ch else P._res("ineffective", M.CTX_NONE)
        if ch:
            r = P._res("delivered")
            r["note"], r["how"] = M.CTX_OPENED, "网页脚本右键"
            return r
        pr = P._act(d, cur, it, "probe", "center")
        with P._session(d, tid) as s:
            P.cdp.right_click_at(s, pr["x"], pr["y"])
            P._mweb._acted("click")
        time.sleep(M.REAL_WAIT_S)
        ok = mut()
        r = P._res("delivered" if ok else "unverified", None if ok else M.CTX_NO_REACT)
        if ok:
            r["note"] = M.CTX_OPENED
        r["how"] = "调试端口右键"
        return r
    pr = P._act(d, cur, it, "probe", "center")
    P._last.pop(tid, None)
    with P._session(d, tid) as s:
        P.cdp.move_to(s, pr["x"], pr["y"])
    time.sleep(0.4)
    ok = mut()
    r = P._res("delivered" if ok else "unverified", None if ok else M.HOVER_NO)
    if ok:
        r["note"] = M.HOVER_OK
    r["how"] = "调试端口悬停"
    return r


@_unsure
def type(P, target, text, tab=None, browser="chrome", mode="replace", enter=False):
    """往输入框写字(replace 清空再写 / append 接在后面 / replace_all 明确要整篇替换,见 Mac web.type)。enter=True 写完核对对了再按回车。"""
    if mode not in ("replace", "append", "replace_all"):
        return P._res("failed", f"不认识的 mode:{mode}(只认 replace / append / replace_all)")
    try:
        # 安全对齐:网页里的框一律按「可能执行命令」查(同 Mac / Windows:网页终端、云主机控制台认不准);
        #   原来按框名 / 标题判,普通网页框里写 sudo 放行
        P.safety.check_text(text)
    except P.safety.Refused as ex:
        return P._res("refused", str(ex))
    d = P._load(browser) or P.start(browser)
    cur, it = P._pick(tab, target, browser)
    if it.get("secret"):
        return P._res("refused", f"{P._mweb._secret_name(it)},SeeU 不碰")
    if it.get("role") == "canvas":          # (同 Mac)
        return P._res("ineffective", P._mweb.CANVAS_BY_NUMBER_HIDDEN)
    try:
        st = P._mweb._ed_type(lambda a, v, m: P._act(d, cur, it, a, v, m), text, mode, it)      # 同 Mac:可编辑区先放光标再写
    except P._mweb.WebError as ex:
        if getattr(ex, "code", None) != "has_content":
            raise
        return dict(P._res("refused", str(ex)), code="has_content")       # 同 Mac:没做、说清怎么办(不是出错)
    if it.get("nameBox"):
        _NB_WANT[cur["tab"]["id"]] = str(text).strip()
    if not it.get("nameBox"):               # 表格名称框写完接着要对同一个编号按回车(说明书教的),清单留着(同 Mac)
        P._last.pop(cur["tab"]["id"], None)
    cv = P._mweb._type_result("调试端口", st, text)       # v2.0.0:画布表格 / 看不见的框 → 不算已核实、不按回车
    if cv:
        r = P._res(cv.get("outcome") or "unverified", P._mweb.own_reason(cv) or P._mweb.CANVAS_TYPE_NOTE_HIDDEN)   # 画布页:不算数,给「不带编号打字」的做法
        if enter:
            r["enter"] = "skipped"
        return r
    ok = P._mweb._typed_ok(st, text)
    r = P._mweb._fuzzy_note(P._res("delivered" if ok else "ineffective", None if ok else "写完读回没看到这段字"), st, text)
    if enter and P._mweb._is_select(it):    # 下拉框选完不按回车(可能弹出菜单或提交表单)
        r["enter"] = "skipped"
    elif enter:
        if ok:
            P._mweb.enter_result(r, lambda: P.key("return", tab=cur["tab"]["id"], browser=browser))      # 往名称框里写、带回车 = 跳格子:跳没跳到写在 note
        else:
            r["enter"] = "skipped"
    return r


def _char_key(P, c):
    """一个字对应的按键。要带键码:Linux 的 Chrome 不带就是 0,飞书表格不进编辑状态,字全留在隐藏框里、挤进同一格(Ubuntu 真飞书;Windows 会自己补)。
    中文、表情没有自己的键:当字母 A 报(跟网页里写格子一样,见 background.js grid_put)。"""
    code, vk = ("Space", 32) if c == " " else ("KeyA", 65)
    if c.isascii() and c.isprintable() and c != " ":
        try:
            _, code, vk, _ = P.cdp._key_spec(c)
        except Exception:   # noqa: BLE001 —— 要按 Shift 才打得出的符号
            pass
    return dict(key=c, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)


@_unsure
def type_keys(P, text, tab=None, browser="chrome"):
    """同 Mac 网页上不带编号打字:一个字一个字发按键,进这个标签页现在有光标的地方。画布做的表格、文档用。
    光标在密码框这类框里不打。核对不了,一律 unverified。"""
    try:
        P.safety.check_text(text)
    except P.safety.Refused as ex:
        return P._res("refused", str(ex))
    d = P._load(browser) or P.start(browser)
    p = P._page(d, tab)
    tid = p["id"]
    if not P._allowed(p.get("url")):
        raise P._not_allowed(p.get("url"))
    if P._mweb.sel_stuck(tid):
        return P._res("refused", P._mweb.SEL_STUCK_NOTE)
    chars = list(str(text).replace("\r\n", "\n").replace("\r", "\n"))
    sent, grid = 0, False

    def look(s):
        """现在的网页还在名单里、光标不在密码框类的框里 → None;不行 → (结果, 原因)。顺带认光标是不是在画布编辑器里。"""
        nonlocal grid
        u = s.eval("location.href")
        if not P._allowed(u):
            return "refused", f"页面换成了 {P.aejs.origin(u) or '别的页面'},不在 SeeU 允许名单里"
        # 🔴 用手上这个会话跑:另开一个再关掉,「假装有焦点」可能跟着没了,后面的字就进不去
        k = s.eval(P._fn_code("pageAct", [-1, "focus_kind", None, "replace"]))
        if not isinstance(k, dict) or k.get("__err"):      # 查不出光标在哪:不打(可能在密码框里)
            return "refused", "查不出光标现在在哪个框里"
        grid = bool(k.get("canvas"))
        kind = k.get("kind") or s.eval(P.cdp._SECRET_JS)
        return ("refused", f"光标在{kind}里,SeeU 不碰(这一步请你自己来)") if kind else None
    try:
        with P._session(d, tid) as s:
            s.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
            if "\n" in chars or "\t" in chars:      # 同 Mac:几行几列写进网页表格 → 整片一次写
                bad = look(s)
                if bad:
                    return P._res(*bad)

                def page(a, v=None):
                    g = s.eval(P._fn_code("pageAct", [-1, a, v, "replace"]))
                    if isinstance(g, dict) and g.get("__err"):
                        raise P._mweb.WebError(g["__err"], g.get("code") or "page")
                    return g if isinstance(g, dict) else {}

                def put(t):
                    b = look(s)                # 每一格前都看一眼:页面没跳走、光标不在密码框
                    if b:
                        return dict(outcome=b[0], reason=b[1])
                    for c in t:
                        kc = _char_key(P, c)
                        for x in (dict(kc, type="keyDown", text=c, unmodifiedText=c), dict(kc, type="keyUp")):
                            s.call("Input.dispatchKeyEvent", x)
                    return dict(outcome="unverified")

                def press(name):
                    key_, code, vk, t = P.cdp._key_spec(P.safety.norm_key(name))
                    b = dict(key=key_, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)
                    s.call("Input.dispatchKeyEvent", dict(b, type="keyDown", text=t, unmodifiedText=t) if t == "\r" else dict(b, type="rawKeyDown"))
                    s.call("Input.dispatchKeyEvent", dict(b, type="keyUp"))
                    return dict(outcome="unverified")
                g = P._mweb.grid_type_by(page, "".join(chars), put, press)
                if g is not None:
                    return P._res(g["outcome"], g.get("reason"), **{k: g[k] for k in ("code", "how", "note") if g.get(k)})
            for n, ch in enumerate(chars):
                if n % KEYS_CHECK_EVERY == 0 or (n and chars[n - 1] == "\n"):      # 打字途中页面可能跳走、焦点可能挪进密码框
                    bad = look(s)
                    if bad:
                        return P._res(*bad) if not sent else P._res("partial", KEYS_STOPPED.format(n=sent, total=len(chars), why=bad[1]))
                if ch == "\n":
                    # 画布表格 / 文档:回车就是换格、分段;别的框(聊天框这类)单独回车会发出去 → Shift + 回车(同 Mac,newline.py)
                    k = dict(key="Enter", code="Enter", windowsVirtualKeyCode=13, nativeVirtualKeyCode=13, modifiers=0 if grid else 8)
                    t = "\r"
                else:
                    k, t = _char_key(P, ch), ch
                s.call("Input.dispatchKeyEvent", dict(k, type="keyDown", text=t, unmodifiedText=t))
                s.call("Input.dispatchKeyEvent", dict(k, type="keyUp"))
                sent += 1
    except P.WebError as ex:
        if not sent:
            raise
        return P._res("partial", KEYS_STOPPED.format(n=sent, total=len(chars), why=str(ex)[:80]))
    except Exception as ex:   # noqa: BLE001 —— 连接断了:说清打到哪儿了,不然 AI 整段重打就重复
        if not sent:
            raise
        return P._res("partial", KEYS_STOPPED.format(n=sent, total=len(chars), why=str(ex)[:80]))
    finally:
        P._last.pop(tid, None)
    return P._res("unverified", P._mweb.WEB_KEYS_HIDDEN)


KEYS_CHECK_EVERY = 10
KEYS_STOPPED = "打到第 {n} 个字停了(一共 {total} 个):{why}。先 see 看打进去多少,接着打剩下的,别整段重打"


def read_body(P, tab=None, whole=True, browser="chrome"):
    """同 Mac web.read_body:画布做的表格 / 文档,读整份或选中的那片。"""
    M = P._mweb
    cur = P.see(tab, browser)
    d = P._load(browser)
    tid = cur["tab"]["id"]
    info = dict(listed=any(x.get("role") == "canvas" for x in cur["items"]))
    try:
        t = M._copy_body(lambda a, i, v: P._act(d, cur, None, a, v), whole, info)
    finally:
        P._last.pop(tid, None)
        if info.get("stuck"):
            M.SEL_STUCK[str(tid)] = time.time()
    if whole and t is not None and not info.get("stuck"):      # 同 Mac:真读到、也收回来了才清
        M.SEL_STUCK.pop(str(tid), None)
    txt, note = M._body_text(t, whole, info)
    return dict(text=txt, url=cur["url"], title=cur["title"], note=note)


def insert_image(P, path, target=None, tab=None, browser="chrome"):
    """同 Mac web.insert_image:往网页里插一张图片。"""
    from seeu.web import picture
    try:
        img = picture.load(path)
    except picture.BadImage as ex:
        return P._res("ineffective", str(ex), code=ex.code)
    d = P._load(browser) or P.start(browser)
    if not tab:                              # 没带 tab:最近看 / 开的那一页;认不出就不插(原来插进第一个标签页)
        ps = P._pages(d)
        tab = _RECENT.get((P.__name__, browser))
        if not any(p["id"] == tab for p in ps):
            if len(ps) != 1:
                return P._res("failed", P._mweb.IMG_WHICH, code="bad_args")
            tab = ps[0]["id"]
    pg = P._page(d, tab)
    tid = pg["id"]
    cur = {"tab": {"id": tid}}

    def act(a, v=None):
        return P._act(d, cur, None, a, v)
    if target in (None, ""):
        try:
            act("awake", "keys")
        except Exception:   # noqa: BLE001
            pass
    r = picture.insert(act, img, lambda o, why=None, **kw: P._res(o, why, **kw),
                       tap=None if target in (None, "") else lambda: P.tap(target, tab=tid, browser=browser), not_done=P._mweb.NOT_DONE)
    P._last.pop(tid, None)
    if r.get("outcome") == "unverified":
        r["note"] = "; ".join(x for x in (r.get("note"), P._mweb.img_where(tid, pg.get("title"))) if x)
    return r


_NB_WANT = {}        # 标签 → 最近往名称框里写的地址


def is_name_box(P, target, tab=None, browser="chrome"):
    """按编号 / 名字指的是不是表格的名称框(看这一页最近一次 see)。"""
    cur = P._last.get(str(tab)) or {}
    return any(x.get("nameBox") and (str(x.get("id")) == str(target) or x.get("text") == str(target)) for x in cur.get("items") or [])


@_unsure
def key(P, name, *mods, tab=None, browser="chrome", name_box=False):
    """往页面发一个键(调试端口原生的按键事件,Ctrl 组合也认)。焦点在密码框里时改内容的键不按。"""
    # 用跟 check_keys 同一个整理(去首尾空格、空白不算):原来只转小写,「 ctrl」过得了检查、却按成光秃秃的键
    m = P.safety.norm_mods(mods)
    P.safety.check_keys(name, m, *P._keys_extra(browser))     # 多传什么各平台自己定(Linux 传 comm:网页不是文件管理器,Shift+Delete 不拦)
    d = P._load(browser) or P.start(browser)
    k, code, vk, text = P.cdp._key_spec(P.safety.norm_key(name))
    flag = sum({"alt": 1, "ctrl": 2, "shift": 8}.get(x, 0) for x in m)
    p = P._page(d, tab)
    if not P._allowed(p.get("url")):
        raise P._not_allowed(p.get("url"))
    if getattr(P, "_mweb", None) is not None and P._mweb.stuck_key(str(p["id"]), name, m, safety=P.safety):
        return P._res("refused", P._mweb.SEL_STUCK_NOTE)
    nb = note = None
    with P._session(d, p["id"]) as s:
        s.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        page = lambda a, v=None: s.eval(P._fn_code("pageAct", [-1, a, v, "replace"]))      # noqa: E731
        if k == "Enter" and not m and getattr(P, "_mweb", None) is not None:      # 同 Mac:表格名称框里按回车 = 跳格子
            try:
                nb = page("awake")
                want = _NB_WANT.pop(p["id"], None)
                if name_box and want:        # 光标多半已经被网页拽走了(见 background.js nb_set)
                    st = page("nb_set", want)
                    nb = st if isinstance(st, dict) and not st.get("__err") else nb
            except Exception:   # noqa: BLE001 —— 认不出是不是名称框:照常按键
                nb = None
            if name_box and isinstance(nb, dict) and not nb.get("nb"):      # 先点了名称框、光标却没进去:再按就落到表格里,后面写错格子
                return P._res("ineffective", P._mweb.GRID_NB_LOST, code="not_found")
        if P.safety.key_enters(name, m):
            kind = s.eval(P.cdp._SECRET_JS)
            if kind:
                return P._res("refused", f"光标在{kind}里,SeeU 不碰(这一步请你自己来)")
        base = dict(key=k.upper() if (flag & 8 and len(k) == 1) else k, code=code, windowsVirtualKeyCode=vk,
                    nativeVirtualKeyCode=vk, modifiers=flag)
        # 跟 Mac 版 cdp.key 同一个写法:带字符、没有 Ctrl / Alt 的发 keyDown(带 text);别的发 rawKeyDown
        down = dict(base, type="keyDown", text=text, unmodifiedText=text) if text and not (flag & 3) else dict(base, type="rawKeyDown")
        s.call("Input.dispatchKeyEvent", down)
        s.call("Input.dispatchKeyEvent", dict(base, type="keyUp"))
        if isinstance(nb, dict) and nb.get("nb"):
            try:
                note = P._mweb.grid_back_by(page, nb.get("at"))
            except Exception:   # noqa: BLE001 —— 键已经按出去了
                note = P._mweb.GRID_LOST
    if getattr(P, "_mweb", None) is not None:
        P._mweb.stuck_moved(str(p["id"]), name, m, safety=P.safety)      # 键真发出去了才算选区收回来
    return P._res("unverified", "按了;要确认就 see 一下", **({"note": note} if note else {}))


@_unsure
def scroll(P, dy, tab=None, browser="chrome"):
    """网页里滚(dy 负 = 往下,跟别的工具一样)。"""
    d = P._load(browser) or P.start(browser)
    p = P._page(d, tab)
    if not P._allowed(p.get("url")):
        raise P._not_allowed(p.get("url"))
    cur = P._last.get(p["id"]) or P.see(p["id"], browser)
    P._act(d, cur, None, "scroll", -float(dy) if dy else None)
    P._last.pop(p["id"], None)
    return P._res("delivered")


ASK_CLOSE_S = 3        # 关之前问网页最多等几秒
KEPT = "没关:这个网页说还有没保存的内容,关掉可能会丢。留着没动,告诉用户;用户说不要了,再带 discard=True 关"
KEPT_MUTE = "没关:网页没回话(可能卡住了,或弹了提示框),问不出有没有没保存的内容。留着没动,告诉用户;用户说不要了,再带 discard=True 关"
CLOSED_BLIND = "关了。页面里还嵌着别的网站的小网页,那里面有没有没保存的内容问不了"


def close_tab(P, tab, browser="chrome", discard=False):
    """关掉一个标签页。(照 Mac 插件的 close):/json/close 不弹「离开此网站?」、直接关,没保存的就丢了
    → 先问网页(同插件的 pageUnsaved),有没保存的、或问不出来就不关,抛 WebError(code=unsaved)。
    discard=True:用户说了不要,不问直接关(隐形浏览器用户看不见、没法自己关)。标签页已经没了:不算错。
    关之前问到「嵌着别的网站的小网页、问不了」时返回 dict(id, note),别的返回 None。"""
    d = P._load(browser)
    if d:
        un = None
        if not discard:
            p = next((t for t in P._pages(d) if t["id"] == tab), None)
            if not p:
                return None
            un = P._unsaved(p)
            if un is None:
                raise P.WebError(KEPT_MUTE, "unsaved")
            if un["unsaved"]:
                raise P.WebError(KEPT, "unsaved")
        try:
            P.cdp._http(d["port"], f"/json/close/{tab}")
        except ValueError:                   # 关成了回的是一句话(Target is closing),不是 JSON,原来当出错报
            pass
        if un and un.get("blind"):
            return dict(id=tab, note=CLOSED_BLIND)
    return None


# ---------------------------------------------------------------- 接到平台模块上

NO_LIST = ("这个标签页还没有 see 过的编号清单(或上一步之后页面变了、清单作废了),SeeU 没按编号点"
           "(新清单里同一个编号可能是别的东西)。先 see 一次再按编号操作")


def _pick(P, tab, target, browser):
    """按编号 / 按名字找网页上的那一项。返回 (清单, 那一项)。
    按编号:只认这一页上次 see 的清单(没给 tab 用默认那页),没有就报 stale 请先 see —— 不悄悄重看再按新清单里同一个号点
    (编号是 AI 在旧清单里看到的,新清单里那个号可能是别的按钮;同 Mac)。
    按名字:每次重新看一遍再找,不照着旧清单点(v2.0.0 结果约定 5.1:原来 Windows 给了标签页号又有上次的清单就用旧的,
    Linux 每次重看;统一成重看,「没有清单」的报错句也统一成 NO_LIST)。"""
    num = isinstance(target, int) or str(target).isdigit()
    if num:
        tid = tab
        if not tid:
            d = P._load(browser)
            tid = P._page(d, None)["id"] if d else None
        cur = P._last.get(tid) if tid else None
        if cur is None:
            raise P.WebError(NO_LIST, "stale")
    else:
        cur = P.see(tab, browser)
    items = cur["items"]
    if num:
        it = next((i for i in items if i["id"] == int(target)), None)
        if not it:
            raise P.WebError(f"没有编号 {target},先 see 一次", "not_found")
        return cur, it
    t = str(target)
    hits = [i for i in items if i["text"] == t] or [i for i in items if t in i["text"]] or \
        [i for i in items if t in (i.get("hint") or "")]
    if not hits:
        raise P.WebError(f"页面上没找到「{t}」", "not_found")
    return cur, hits[0]


def open_page(P, url, browser="chrome"):
    """在专用那份里开一个新标签页(无界面,不出窗口)。名单外的网站不开。返回标签页编号。
    已经有一份在跑就用它(包括 show() 开出来给用户登录的可见窗口,不关掉、不重启);没有再起。
    新标签页一律开在后台:用户正看着叫出来的窗口登录时不切走他那页,无界面时带着也没影响。
    (v2.0.0 结果约定 5.2:原来 Windows / Linux 各一份,效果一样;接到平台模块上仍叫 open。)"""
    u = str(url or "").strip()
    if not u.lower().startswith(("http://", "https://")) or P.aejs.origin(u) is None:
        raise P.WebError("只能打开 http / https 网址", "bad_url")
    if not P._allowed(u):
        raise P._not_allowed(u)
    d = P._load(browser) or P.start(browser)
    with P.cdp.Session(P.cdp._http(d["port"], "/json/version")["webSocketDebuggerUrl"]) as s:
        tid = s.call("Target.createTarget", {"url": u, "background": True})["targetId"]
    if not P._wait_loaded(d, tid):     # seeu.web.open 统一写法照实回 loaded:只记没等到的
        P.LAST_LOADED[tid] = False
    _RECENT[(P.__name__, browser)] = tid
    # 第一次开会留着 about:blank 那页,关掉它,省得 tabs 里多一页
    for p in P._pages(d):
        if p["id"] != tid and p.get("url") == "about:blank":
            try:
                P.cdp._http(d["port"], f"/json/close/{p['id']}")
            except Exception:
                pass
    return tid


SHARED = ("_free_port", "_load", "_save", "stop", "_unsaved", "_ask_all", "show", "hide", "_pages", "_page", "_allowed", "_not_allowed",
          "_session", "_fn_code", "_fn", "_wait_loaded", "tabs", "tabs_view", "see", "describe", "read", "_still", "_act", "_mut", "_new_tab", "_res",
          "_keep_numbers", "tap", "type", "type_keys", "read_body", "insert_image", "is_name_box", "key", "scroll", "close_tab", "_pick")


def _bound(P, name, f):
    def w(*a, **k):
        return f(P, *a, **k)
    w.__name__ = w.__qualname__ = name
    w.__module__ = P.__name__            # 算平台模块自己的函数(测试的「闸门」按这个认)
    w.__doc__ = f.__doc__
    sig = inspect.signature(f)
    w.__signature__ = sig.replace(parameters=list(sig.parameters.values())[1:])
    return w


def install(P):
    """把上面的函数接到平台模块 P 上(原名、原参数),再给打字和按键套上排队。平台模块在自己的东西都定义完以后调。"""
    g = globals()
    for name in SHARED:
        setattr(P, name, _bound(P, name, g[name]))
    setattr(P, "open", _bound(P, "open", open_page))      # v2.0.0 5.2:平台模块里叫 open(这里叫 open 会挡住内置的读文件)
    _queue_typing(P)


def _queue_typing(P):
    # 照 Mac web/__init__.py 末尾:专用浏览器里打字(含写完按回车)同一个浏览器一次一个任务,
    # 别的任务的回车 / 打字插进来会落到别的框里。占用键「web:chrome」(没有可找的窗口,见 sched._win_key)。调度模块出问题就不排。
    try:
        from seeu import sched as _sched
        P._sched = _sched
        P._type_raw = P.type
        P._type_s = _sched.scheduled("web_type")(lambda app, *a, **k: P._type_raw(*a, **k))
        P._type_s.__module__ = P.__name__

        def type(target, text, tab=None, browser="chrome", mode="replace", enter=False):      # noqa: A001
            return P._type_s(_sched.WEB_KEY + str(browser), target, text, tab=tab, browser=browser, mode=mode, enter=enter)
        type.__doc__ = P._type_raw.__doc__
        type.__module__ = P.__name__
        P.type = type

        P._read_body_raw = P.read_body
        P._read_body_s = _sched.scheduled("web_type")(lambda app, *a, **k: P._read_body_raw(*a, **k))
        P._read_body_s.__module__ = P.__name__

        def read_body(tab=None, whole=True, browser="chrome"):      # 读整份要全选一下:跟打字同一把
            return P._read_body_s(_sched.WEB_KEY + str(browser), tab=tab, whole=whole, browser=browser)
        read_body.__doc__ = P._read_body_raw.__doc__
        read_body.__module__ = P.__name__
        P.read_body = read_body

        P._insert_image_raw = P.insert_image
        P._insert_image_s = _sched.scheduled("web_type")(lambda app, *a, **k: P._insert_image_raw(*a, **k))
        P._insert_image_s.__module__ = P.__name__

        def insert_image(path, target=None, tab=None, browser="chrome"):      # 图片放在光标处:别的任务这时打字会挪走光标
            return P._insert_image_s(_sched.WEB_KEY + str(browser), path, target=target, tab=tab, browser=browser)
        insert_image.__doc__ = P._insert_image_raw.__doc__
        insert_image.__module__ = P.__name__
        P.insert_image = insert_image

        P._type_keys_raw = P.type_keys
        P._type_keys_s = _sched.scheduled("web_type")(lambda app, *a, **k: P._type_keys_raw(*a, **k))
        P._type_keys_s.__module__ = P.__name__

        def type_keys(text, tab=None, browser="chrome"):
            return P._type_keys_s(_sched.WEB_KEY + str(browser), text, tab=tab, browser=browser)
        type_keys.__doc__ = P._type_keys_raw.__doc__
        type_keys.__module__ = P.__name__
        P.type_keys = type_keys

        # 按键(回车等)也按标签页投给网页里当前的框,别的任务正在打字时插进来会落进它的框 → 同一把(Mac 浏览器按键也跟打字同一个占用键)
        P._key_raw = P.key
        P._key_s = _sched.scheduled("web_press")(lambda app, *a, **k: P._key_raw(*a, **k))
        P._key_s.__module__ = P.__name__

        def key(name, *mods, tab=None, browser="chrome", **kw):
            return P._key_s(_sched.WEB_KEY + str(browser), name, *mods, tab=tab, browser=browser, **kw)
        key.__doc__ = P._key_raw.__doc__
        key.__module__ = P.__name__
        P.key = key
    except Exception:   # noqa: BLE001
        pass
