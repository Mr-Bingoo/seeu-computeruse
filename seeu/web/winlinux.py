"""Windows / Linux 上的 `seeu.web.*` —— 参数和返回跟 Mac 版一样,
实际都转给 SeeU 自己的隐形 Chrome(seeu.win.web / seeu.linux.web)。

写程序的人三个系统用同一套:
    r = seeu.web.open("Chrome", "https://example.com")      # → {id, allowed, loaded, route} / 名单外 {outcome: refused, reason}
    v = seeu.web.see("Chrome", tab=r["id"])                  # → {route, items, text, url, title, tab}
    seeu.web.tap("Chrome", 3, tab=r["id"]); seeu.web.type("Chrome", 5, "文字", tab=r["id"])
    seeu.web.read("Chrome", tab=…); seeu.web.tabs("Chrome"); seeu.web.scroll("Chrome", 600, tab=…)
App 名照收但不看(Windows / Linux 只操作 SeeU 自己的隐形浏览器,不碰用户的浏览器);也可以不写 App 名。
老写法 `from seeu.win import web` / `from seeu.linux import web` 不变。
出错照 Mac:see / read / tap / type / scroll 抛 seeu.web.WebError(带 code);open 不抛:名单外 / 网址不对回 outcome=refused,
浏览器起不来、连不上这类回 outcome=failed。"""
import sys

_B = []


def _b():
    if not _B:
        if sys.platform == "win32":
            from seeu.win import web as b
        else:
            from seeu.linux import web as b
        _B.append(b)
    return _B[0]


def _err(ex):
    """后台那份的 WebError → Mac 版的 seeu.web.WebError(程序 except seeu.web.WebError 两边都接得住)。"""
    from seeu import web as _m
    return _m.WebError(str(ex), getattr(ex, "code", "error"))


BROWSERS = ("chrome", "google chrome", "chromium", "edge", "microsoft edge", "msedge", "safari", "firefox", "brave", "opera")


def _not_browser(x, what):
    """补位(没写 App 名)后,该是编号 / 文字的位置正好是浏览器名 = 多半漏写了参数(tap("Chrome") 漏了编号),
    别把它当成「点写着 Chrome 的那项」去做。"""
    if isinstance(x, str) and x.strip().lower() in BROWSERS:
        from seeu import web as _m
        raise _m.WebError(f"参数少了:{what}(写法:seeu.web.{what.split('(')[0]}…,App 名后面要跟编号)", "bad_args")


def _looks_url(s):
    return isinstance(s, str) and s.strip().lower().startswith(("http://", "https://"))


def open(app, url=None, active=False, timeout=20, ask=True):        # noqa: A001   跟 Mac 版同名同参数
    """开一个后台标签页并等加载完。返回 {id, allowed, loaded, route};名单外 / 网址不对 → {id: None, outcome: refused, reason}。
    也可以只写网址:open(url)。active / timeout / ask 照收(隐形浏览器没有前台标签可切,一律在后台开)。"""
    if url is None and _looks_url(app):
        url = app
    from seeu import web as _m
    try:
        tid = _b().open(url)
    except _m.WebError as ex:        # 后台那份的 WebError、调试端口那层的错都是它的子类
        code = getattr(ex, "code", "error")
        refused = code in ("not_allowed", "refused", "bad_url")
        return dict(id=None, allowed=False if code in ("not_allowed", "refused") else None, loaded=False,
                    outcome="refused" if refused else "failed", route="调试端口", reason=str(ex), code=code)
    except Exception as ex:          # noqa: BLE001 浏览器退了、端口连不上(URLError / OSError…)同样回 failed,不抛
        return dict(id=None, allowed=None, loaded=False, outcome="failed", route="调试端口", reason=str(ex), code="error")
    loaded = getattr(_b(), "LAST_LOADED", {}).pop(tid, True)
    r = dict(id=tid, allowed=True, loaded=bool(loaded), route="调试端口")
    if not loaded:
        r["note"] = "10 秒内没等到页面加载完,先 see 一次看看;读到 0 项就等一会儿再 see"
    return r


def _call(fn, *a, **k):
    b = _b()
    try:
        return fn(*a, **k)
    except b.WebError as ex:
        raise _err(ex) from ex


def see(app=None, tab=None, max_items=400):
    """读网页:{route, items, text, url, title, tab}(同 Mac)。"""
    return _call(_b().see, tab, max_items=max_items)


def read(app=None, tab=None):
    """整页文字:{text, url, title}(同 Mac)。"""
    return _call(_b().read, tab)


def read_body(app=None, tab=None, whole=True):
    """画布做的表格 / 文档:读整份(whole=True)或选中的那片(同 Mac)。"""
    return _call(_b().read_body, tab, whole=whole)


def insert_image(app=None, path=None, target=None, tab=None):
    """往网页里插一张图片(同 Mac)。"""
    return _call(_b().insert_image, path, target=target, tab=tab)


def tabs(app=None):
    """标签页清单:{route, tabs: [{id, title, url}], hidden}(名单外的只给个数,同 Mac)。"""
    return dict(route="调试端口", **_call(_b().tabs_view))


def tap(app, target=None, tab=None, allow=None, real=True):
    """按编号(或文字)点。也可以不写 App 名:tap(编号, tab=…)。allow / real 照收(隐形浏览器不借用户的鼠标,用不上)。"""
    if target is None:
        app, target = None, app
        _not_browser(target, "tap(App, 编号, tab=…)")
    return _call(_b().tap, target, tab=tab)


def context(app, target=None, tab=None, allow=None):
    """右键(同 Mac)。"""
    if target is None:
        app, target = None, app
        _not_browser(target, "context(App, 编号, tab=…)")
    return _call(_b().tap, target, tab=tab, button="right")


def hover(app, target=None, tab=None):
    """悬停(同 Mac)。"""
    if target is None:
        app, target = None, app
        _not_browser(target, "hover(App, 编号, tab=…)")
    return _call(_b().tap, target, tab=tab, button="hover")


def type(app, target, text=None, mode="replace", tab=None, enter=False):   # noqa: A001
    """按编号往框里写字(下拉框按选项文字选)。也可以不写 App 名:type(编号, 文字, tab=…)。
    enter=True 写完按回车(Mac 版没有这个参数,Windows / Linux 多给的)。"""
    if text is None:
        app, target, text = None, app, target
        _not_browser(target, "type(App, 编号, 文字, tab=…)")
    return _call(_b().type, target, text, tab=tab, mode=mode, enter=enter)


def scroll(app=None, dy=None, tab=None):
    """网页里滚,跟 Mac 版同方向:dy 正 = 往下(Windows / Linux 底层是负 = 往下,这里换过去)。不写 dy 滚一屏左右。"""
    if isinstance(app, (int, float)) and dy is None:      # scroll(600, tab=…) 不写 App 名
        app, dy = None, app
    return _call(_b().scroll, -float(dy) if dy else None, tab=tab)


def close_tab(app, tab=None, discard=False):
    """关掉 SeeU 自己开的标签页(Windows / Linux 才有;Mac 上用户的浏览器 SeeU 不替你关)。也可以只写 tab:close_tab(tab)。
    网页有没保存的内容(或问不出来)就不关,抛 WebError(code=unsaved);用户说不要了,再带 discard=True 关。"""
    if tab is None:
        app, tab = None, app
    return _call(_b().close_tab, tab, discard=discard)


def select(app, target, option=None, tab=None):
    """下拉框按选项文字选(同 Mac 版 select)。Windows / Linux 上 type 本来就会选下拉框,这里转给它。
    🔴 编号要指着下拉框:指着普通输入框时会像 type 一样把框里的字换成选项文字(Mac 版是选不上)。"""
    if option is None:
        app, target, option = None, app, target
        _not_browser(target, "select(App, 编号, 选项, tab=…)")
    return _call(_b().type, target, option, tab=tab, mode="replace", enter=False)


def _unsupported(name, how):
    def f(*a, **k):
        from seeu import web as _m
        raise _m.WebError(f"Windows / Linux 上没有 seeu.web.{name}:{how}", "unsupported")
    f.__name__ = name
    return f


# Mac 版还有这几个,原来在 Windows / Linux 上会掉进 Mac 那份的代码、报莫名的错 → 明确说不支持、该怎么做
check = _unsupported("check", "勾选框用 tap 点一下,再 see 看勾没勾上")
can_scroll = _unsupported("can_scroll", "直接 scroll,再 see 看有没有变")
activate = _unsupported("activate", "SeeU 自己的后台浏览器没有前台标签页可切,按 tab 编号操作就行")
unlock = _unsupported("unlock", "要登录的网站让用户在叫出来的浏览器窗口里自己登")

EXPORTS = ("open", "see", "read", "read_body", "insert_image", "tabs", "tap", "context", "hover", "type", "scroll", "close_tab", "select", "check", "can_scroll", "activate", "unlock")
