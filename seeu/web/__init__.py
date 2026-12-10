"""SeeU · 浏览器模块(本地优先)

四块之一(Mac 原生 App / **Mac 浏览器** / iPhone 镜像 / 以上都不是)。不用登录、SeeU 不联网;四条路(含调试端口):
  调试端口(SeeU 专用那份)   隐身 Chrome、cdp.launch 拉起的网页壳 App(VS Code…)在跑就排第一,全程藏着读写(见 seeu/cdp.py);
                            用户自己开着的那份接不上、不碰。浏览器照样守允许名单(I See 下不查)
  插件(Chrome 内核,可选)   装了就优先;没允许的网站 → refused 提示去允许(🔴 不退回)
                            名单跟开关合成一份(allow.json),插件 = Chrome 授权 且 在名单里才碰
                            ——I See 模式下改成换下一条路;Chrome 不许插件碰的页面(应用商店等)→ 换下一条路并带 note
  开关(Safari / Chrome 内核) 浏览器的「允许来自 Apple 事件的 JavaScript」开着就用,见 aejs.py;
                            开关没有网站范围,SeeU 自守允许名单(没允许的网站这条路不用,I See 下不查)
  辅助功能(所有浏览器打底)  只能看/点/打当前显示的标签页;选下拉框、后台标签页做不了
不再主动建议装插件/换浏览器:只有这一步真做不了时,reason 的「怎么办」和结果里的 unlock 说开什么能做。
失败的 reason 一律三段:「卡在:哪一步。原因:为什么。怎么办:……」,给调用 SeeU 的 AI 照着转述。
密码框/银行卡框不碰、不替调用方提交表单(两条网页脚本路一样);验证码框、新密码框也不碰(三条路一样)。插件隐私说明见 extension/privacy.html。

用法(seeu.see / seeu.tap 等遇到浏览器会自动转到这里,也可以直接用):
    from seeu import web
    r = web.see("Safari")                     # 当前标签页:编号清单 + 整页文字
    print(web.describe(r["items"]))
    web.type("Safari", 3, "张三")              # 按编号打字(也可以写控件名字)
    web.tap("Google Chrome", "Medium")         # 按名字点
    web.tabs("Safari"); web.open("Safari", "https://example.com")   # 后台开标签页
    web.see("Safari", tab="1234:2")            # 不切过去读后台标签页(插件 / 开关才行;编号从 tabs() 拿)
每个动作返回 dict(outcome=delivered|unverified|ineffective|refused|failed, route=调试端口|插件|开关|辅助功能, reason=…,
    做不到时还有 unlock=开什么能做)。I See 模式见 seeu/isee.py。
"""
import builtins
import json
import os
import re
import socket
import time

from seeu import isee
from seeu.web import aejs

DIR = os.path.expanduser("~/.seeu/seeu_web")   # 不跟 SEEU_HOME:中转程序是浏览器拉起的,读不到用户的环境变量,三处要对得上就都写死
CHROMIUM = {"Google Chrome": "chrome", "Chrome": "chrome", "Microsoft Edge": "edge", "Brave Browser": "brave",
            "Arc": "arc", "Chromium": "chromium", "Vivaldi": "vivaldi"}
OTHERS = {"Safari", "Safari Technology Preview", "Firefox", "Orion"}
APP_NAME = {"Chrome": "Google Chrome"}
PRIVACY = "插件不联网,只和本机 SeeU 通信,只碰你允许过的网站,代码公开"
SUGGEST = "辅助功能做不到这一步。"      # 老名字留着(外面可能引用);怎么办见 unlock()
PLUGIN_GAIN = "能读后台标签页、选网页下拉框、填新式网页表单"
BLOCKED_NOTE = "这一页 Chrome 不许任何插件碰(应用商店、Chrome 设置页等),已换别的路继续"
FREE_NOTE = "I See:插件没允许这个网站,已换别的路继续"
STEP = {"see": "读网页", "read": "读网页", "tap": "点击", "type": "打字", "check": "勾选", "select": "选下拉框",
        "scroll": "滚动", "open": "开标签页", "tabs": "列标签页"}
_last = {}          # app -> {"route", "items", "tab"}
_step = {}          # app -> 正在做的动作(悬浮标卡片上显示)


class WebError(RuntimeError):
    def __init__(self, msg, code="error"):
        super().__init__(msg)
        self.code = code


def _name(app):
    return APP_NAME.get(app, app)


def is_browser(app):
    return _name(app) in CHROMIUM or _name(app) in OTHERS


# 浏览器写成「Google Chrome「标题」」、包名、进程号时,原来不算浏览器 → 走原生路线,
# 允许名单、「打字必须给 target」、银行卡框判断全绕开。动手前先归成网页层认的名字。
BUNDLES = {"com.apple.Safari": "Safari", "com.apple.SafariTechnologyPreview": "Safari Technology Preview",
           "com.google.Chrome": "Google Chrome", "com.microsoft.edgemac": "Microsoft Edge",
           "com.brave.Browser": "Brave Browser", "company.thebrowser.Browser": "Arc", "org.chromium.Chromium": "Chromium",
           "com.vivaldi.Vivaldi": "Vivaldi", "org.mozilla.firefox": "Firefox", "com.kagi.kagimacOS": "Orion"}
_canon = {}


def _by_bundle(bundle):
    for b, n in BUNDLES.items():
        if bundle == b or str(bundle or "").startswith(b + "."):     # 带 .helper 之类后缀的子进程也算
            return n
    return None


def canon(app):
    """浏览器的别的写法(带「窗口标题」、包名、进程号、本地化名字)→ 网页层认的名字;不是浏览器原样返回。"""
    s = str(app or "")
    if not s or is_browser(s):
        return app
    if s in _canon:
        return _canon[s]
    from seeu import ax
    owner = str(ax.split_window(s)[0] or "")
    if is_browser(owner):
        return _name(owner)
    hit = _by_bundle(owner)
    if hit:
        return hit
    try:
        for n, p, b in ax.running_apps():
            if (owner.isdigit() and int(owner) == p) or owner in (n, b):
                hit = _by_bundle(b) or (_name(n) if is_browser(n) else None)
                if hit and not owner.isdigit():      # 进程号会被别的程序重用,不记
                    _canon[s] = hit
                return hit or app
        if owner.isdigit():                          # 不在 App 名单里的进程号(浏览器的子进程)
            from seeu import safety
            n, b = safety._info(int(owner))
            return _by_bundle(b) or (_name(n) if is_browser(n) else app)
    except Exception:
        pass
    return app


def _gate(app):
    """网页工具动手 / 读之前:只碰浏览器和 SeeU 专用那份,而且过安全底线(宿主、密码 App、终端…)。
    read / tabs 原来不查,app 传宿主或网页技术做的密码 App 能读到整页文字。"""
    if not (is_browser(app) or is_cdp(app)):
        raise WebError(f"{app} 不是浏览器,SeeU 的网页工具不碰它", "refused")
    from seeu import safety
    safety.check_app(app)


def _cdp(app):
    """SeeU 专用那份(调试端口)在跑 → cdp.Handle,否则 None。"""
    try:
        from seeu import cdp
        return cdp.running(_name(app))
    except Exception:
        return None


def is_cdp(app):
    """这个 App 有 SeeU 专用那份在跑(网页壳 App 也算):seeu.act 遇到就转到这里。"""
    return _cdp(app) is not None


def _cd_tab(tab):
    return tab is None or (isinstance(tab, str) and ":" not in tab)


def _cd_see(app, h, tab, max_items, free):
    from seeu import cdp
    p = cdp.find_page(h, tab)
    if _name(app) in CHROMIUM and not (free or aejs.is_allowed(p.get("url"))):
        raise WebError(f"这个网站({aejs.origin(p.get('url')) or p.get('url')})不在 SeeU 允许名单里,调试端口那条路不碰",
                       "not_allowed_ae")
    r = cdp.page_fn(h, "pageSnapshot", [max_items, 20000], p["id"])
    return dict(route="调试端口", items=_items(r), text=r["text"], url=r["url"], title=r["title"],
                tab=dict(id=p["id"], title=p.get("title", ""), url=p.get("url", ""), active=tab is None))


def _page(app, route, fn, args, tid, expect_url=None):
    """开关 / 调试端口两条路跑网页函数(同一份 pageSnapshot/pageAct/pageRead)。
    expect_url:只 Safari 开关那条路用,跑之前核对这个位置上的网址还是它(见 aejs.js)。"""
    if route == "调试端口":
        from seeu import cdp
        h = _cdp(app)
        if not h:
            raise WebError("SeeU 专用那份已经关了", "no_app")
        return cdp.page_fn(h, fn, args, tid)
    n = _name(app)
    if expect_url and n in aejs.SAFARI and tid is not None:
        return aejs.page(n, fn, args, tid, expect_url=expect_url)
    return aejs.page(n, fn, args, tid)


def _loaded(app, route, tid, timeout=10.0):
    if route == "调试端口":
        from seeu import cdp
        h = _cdp(app)
        return bool(h) and cdp.wait_loaded(h, tid, timeout)
    return aejs.wait_loaded(_name(app), tid, timeout)


def plugin_ready(app):
    """插件 + 中转程序都在线就返回状态 dict,否则 None。"""
    key = CHROMIUM.get(_name(app))
    if not key:
        return None
    sock, st = os.path.join(DIR, key + ".sock"), os.path.join(DIR, key + ".json")
    if not os.path.exists(sock):
        return None
    try:
        info = json.load(builtins.open(st))   # 本模块有自己的 open(开标签页),这里要内置的
        os.kill(int(info["pid"]), 0)
    except Exception:
        return None
    return info


def call(app, cmd, timeout=30, **args):
    key = CHROMIUM.get(_name(app))
    if not key:
        raise WebError(f"{app} 不支持插件", "no_plugin")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout + 5)
    try:
        s.connect(os.path.join(DIR, key + ".sock"))
    except OSError:
        raise WebError("插件没连上(浏览器没开,或插件/中转程序没装)", "no_plugin")
    try:
        s.sendall((json.dumps({"cmd": cmd, "args": args, "timeout": timeout}, ensure_ascii=False) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    finally:
        s.close()
    rep = json.loads(buf.decode() or "{}")
    if not rep.get("ok"):
        raise WebError(_defang(rep.get("error"), 400) or "插件没回话", rep.get("code") or "error")   # 插件报错里可能有网页的字
    return rep.get("result")


# ---------------------------------------------------------------- 建议装插件(一天一次;选了不装就只在真做不了时提)

def _sugg_state():
    try:
        return json.load(builtins.open(os.path.join(DIR, "suggest.json")))
    except Exception:
        return {}


def _sugg_save(st):
    os.makedirs(DIR, exist_ok=True)
    with builtins.open(os.path.join(DIR, "suggest.json"), "w") as f:
        json.dump(st, f, ensure_ascii=False)


def decline_plugin(app, on=True):
    """以后不再主动推荐,只在后台模式真做不了时提。on=False 撤销。"""
    st = _sugg_state()
    st.setdefault(_name(app), {})["declined"] = bool(on)
    _sugg_save(st)


def suggestion(app, hard=False):
    """老接口(以前一天一次建议装插件)。现在不主动建议:hard=False 恒为 None;hard=True = unlock(app)。"""
    return unlock(app) if hard else None


def allow_how(o):
    """不在允许名单时怎么办(先让 AI 在聊天里问、答应了 AI 自己加;终端命令放后面当后备)。
    MCP 按里面的「seeu allow 网址」认出网站,提示 AI 去问用户。"""
    return f"把这个网站加进 SeeU 允许名单(AI 问你时答应就行;也可以终端 python3 -m seeu allow {o or '网址'})"


def unlock(app, url=None):
    """这一步辅助功能做不到时,开什么能做。返回一句话;Firefox 这类没有增强路的照实说。"""
    n = _name(app)
    if n in aejs.SAFARI:
        st = aejs.state(n)
        if st == "on":
            if url and not aejs.is_allowed(url) and not isee.active():
                return allow_how(aejs.origin(url)) + ",或开 I See 模式"
            return None
        if st == "denied":
            return "系统设置 → 隐私与安全性 → 自动化 里允许控制 Safari"
        return "打开 Safari 开关:" + aejs.howto(n)
    if n in CHROMIUM:
        parts = []
        if not plugin_ready(app):
            parts.append(f"装 SeeU 插件({PRIVACY};跟 AI 说一声它来装,也可以终端 python3 -m seeu.web.install)")
        if aejs.supported(n) and aejs.state(n) != "on":
            parts.append("或打开 Chrome 开关:" + aejs.howto(n))
        elif aejs.supported(n) and url and not aejs.is_allowed(url) and not isee.active():
            parts.append("或" + allow_how(aejs.origin(url)))
        return ";".join(parts) or None
    return f"{n} 只能走辅助功能;换 Safari 或 Chrome 打开这个网页能做"


def _explain(ex, step, app):
    """失败说清三件事:卡在哪一步、为什么、怎么办。"""
    code = getattr(ex, "code", "error")
    todo = {
        "not_allowed": f"在这个网页上点浏览器右上角的 SeeU 图标,选「允许这个网站」({PRIVACY}),或开 I See 模式"
                       "(用命令加进名单的网站,Chrome 也要在这里点一次才放行)",
        "blocked_page": "把这个标签页切到前面,SeeU 会改用辅助功能读",
        "not_found": "先 see 看看页面上现在有什么,换个名字或编号",
        "stale": "页面变了,重新 see 一次再按新编号操作",
        "refused": "这一步请你自己来",
        "timeout": "等页面加载完再试,或者网速慢多等一会",
        "no_app": "先打开这个浏览器",
        "busy": "等那个任务做完再来,或者你自己点",
    }.get(code)
    if todo is None and code == "not_allowed_ae" and _cdp(app):     # SeeU 专用那份(调试端口):只差名单
        import re as _re
        o = _re.search(r"((?:https?|file)://[^)\s)]*)", str(ex))
        todo = allow_how(o.group(1) if o else None) + ",或开 I See 模式"
    if todo is None:     # 读不到 / 做不到 / 不支持:说开什么能做;都不行就只能人来
        u = unlock(app, ((_last.get(app) or {}).get("url")))
        if u:
            todo = u + "。都不开的话,这一步只能你自己来。"
        elif (_last.get(app) or {}).get("note"):
            todo = "Chrome 不许插件碰这一页,别的路也做不到,这一步只能你自己点。"
        else:
            todo = "这一步 SeeU 做不了,只能你自己点。"
    why = {"not_allowed": "这个网站还没在 SeeU 插件的允许名单里"}.get(code) or str(ex).split("。建议换成")[0].rstrip("。")
    return f"卡在:{step}。原因:{why}。怎么办:{todo}"


# ---------------------------------------------------------------- 看

CUT_NOTE = "页面很大,带手型的文字没收全;要点的字不在清单里时,先滚到它附近再看一次"


def _items(r):
    items = []
    for it in r["items"]:
        d = dict(id=it["i"] + 1, role=it["role"], text=it.get("name", ""), rect=it["rect"], inView=it["inView"])
        for k in ("value", "checked", "disabled", "href", "options", "secret", "hint"):
            if k in it:
                d[k] = it[k]
        items.append(d)
    return items


def _ae_tab(tab):
    return isinstance(tab, str) and ":" in tab


def _ae_on(app):
    n = _name(app)
    return aejs.supported(n) and aejs.state(n) == "on"


def see(app, tab=None, max_items=400):
    """读网页:返回 {route, items, text, url, title, tab}。items 每项:id、role、text(名字)、value、checked…
    挑路:插件 → 开关 → 辅助功能(见模块说明)。tab:插件给整数 id,开关给 "窗口id:标签"(都从 tabs() 拿)。"""
    _gate(app)
    free = isee.active()
    if not _step.get(app):
        _watch(app, "读网页")
    out, note = None, None
    h = _cdp(app)
    if h and _cd_tab(tab):
        try:
            out = _cd_see(app, h, tab, max_items, free)
        except WebError as ex:
            # SeeU 专用的隐身 Chrome 上,名单外的页面直接不读(原来记一句 note 就退到辅助功能把整页读出来;
            # 这份是 AI 自己在开、自己在用,名单应该完全管住)。用户自己的浏览器照旧。
            if tab is not None or ex.code in ("refused", "called_out", "not_allowed_ae"):
                raise WebError(str(ex) if str(ex).startswith("卡在:") else _explain(ex, "读网页", app), ex.code)
            note = (f"{ex},改用别的路" if ex.code == "not_allowed_ae" else f"调试端口那条路没走通({ex}),改用别的路")
    if out is None and plugin_ready(app) and not _ae_tab(tab) and not (h and tab is not None):
        try:
            r = call(app, "snapshot", tab=tab, max=max_items)
            out = dict(route="插件", items=_items(r), text=r["text"], url=r["url"], title=r["title"], tab=r["tab"])
            out["_cut"] = bool(r.get("clickableCut"))
        except WebError as ex:
            # Chrome 不许任何插件碰的页面(应用商店、chrome:// 设置页等,应用商店)→ 换下一条路
            blocked = "cannot be scripted" in str(ex) or "Cannot access" in str(ex)
            if not blocked and not (free and ex.code == "not_allowed"):
                raise WebError(_explain(ex, "读网页", app), ex.code)
            if tab is not None and not _is_active(app, tab):
                raise WebError("这一页插件碰不了,后台标签页别的路又读不了(插件的标签编号换不过去)。"
                               "先用 tabs() 拿开关那条路的编号再读", "blocked_page")
            note = BLOCKED_NOTE if blocked else FREE_NOTE
            tab = None
    n = _name(app)
    if out is None and (tab is None or _ae_tab(tab)) and _ae_on(app):
        try:
            t = aejs.find_tab(n, tab)
            if free or aejs.is_allowed(t["url"]):
                # 读的就是名单查过的那个标签(find_tab 解析一次,page 不再解析;
                # Safari 还在同一次 osascript 里核对这个位置上的网址没变)
                if tab is not None and n in aejs.SAFARI and t.get("url"):
                    r = aejs.page(n, "pageSnapshot", [max_items, 20000], t["id"], expect_url=t["url"])
                else:
                    r = aejs.page(n, "pageSnapshot", [max_items, 20000], t["id"])
                out = dict(route="开关", items=_items(r), text=r["text"], url=r["url"], title=r["title"],
                           tab=dict(id=t["id"], title=t["title"], url=t["url"], active=t["active"]))
                if tab is not None:
                    out["asked_tab"] = str(tab)     # AI 下一步可能带原编号来(_same_tab 两个都认)
                # 原编号那条也记成现在的网址 / 标签数(网页正常跳转后原编号还找得回)
                getattr(aejs, "seen_ok", lambda *a, **k: None)(n, t, asked=None if tab is None else str(tab))
            elif tab is None:
                o = aejs.origin(t["url"])
                note = (note + ";" if note else "") + (
                    f"这个网站({o})不在 SeeU 允许名单里,开关那条路没用,改用辅助功能(要用开关:{allow_how(o)})"
                    if o else f"当前标签是浏览器自己的页面({t['url']},如起始页),开关那条路不读")
            else:
                ex = WebError(f"这个网站({aejs.origin(t['url'])})不在 SeeU 允许名单里,开关那条路不碰", "not_allowed_ae")
                raise WebError(_explain(ex, "读网页", app), ex.code)
        except aejs.AEError as ex:
            if tab is not None:
                raise WebError(_explain(WebError(str(ex), ex.code), "读网页", app), ex.code)
            note = (note + ";" if note else "") + f"开关那条路没走通({ex}),改用辅助功能"
    if out is None:
        if tab is not None:
            raise WebError(_explain(WebError("辅助功能只能读当前显示的标签页", "unsupported"), "读网页", app), "unsupported")
        try:
            out = _ax_see(app)
        except WebError as ex:
            # 前面几条路为什么没走通也带上(open 开在后台标签、当前页是起始页 → 只报"读不到网页结构",看不出原因)
            msg = _explain(ex, "读网页", app) + (f"(前面:{note})" if note else "")
            raise WebError(msg + "。要读后台标签:see(App, tab=open() 返回的 id)", ex.code)
    if out.pop("_cut", False):      # 页面太大,「只是手型的字」那一轮限时没扫完(真控件不受影响)
        note = (note + ";" if note else "") + CUT_NOTE
    if note:
        out["note"] = note
    _last[app] = out
    return out


def _is_active(app, tab):
    try:
        return any(t["id"] == tab and t["active"] for t in call(app, "tabs")["tabs"])
    except WebError:
        return False


def _secret_name(it):
    """secret 老版本是 True(只有密码框/银行卡框),是框的种类(密码框/新密码框/验证码框/银行卡框)。"""
    k = it.get("secret")
    return k if isinstance(k, str) else "密码框/银行卡框"


def describe(items):
    lines = []
    for it in items:
        extra = ""
        if it.get("secret"):
            extra = f" [{_secret_name(it)},不碰]"
        elif it.get("checked") is not None:
            extra = " [✓]" if it["checked"] else " [ ]"
        elif it.get("value"):
            extra = f" = {it['value'][:30]!r}"
        elif it.get("hint"):
            extra = f" (提示:{it['hint'][:20]})"
        if it.get("options"):
            # 下拉框把选项列出来(前 8 项),AI 不用先猜一个字再从 not_found 里看可选项;网页给的字照样拆 SeeU 命令
            op = [_defang(o, 20) for o in it["options"] if str(o).strip()]
            extra += " 选项:" + " / ".join(op[:8]) + (f" …共 {len(op)} 项" if len(op) > 8 else "")
        lines.append(f"{it['id']:>3}. {it['role']:<14} {it['text'][:50]}{extra}")
    return "\n".join(lines)


def read(app, tab=None):
    """整页文字(比价、看文案用)。tab 是开关那条路的编号("窗口:序号")就不走插件。"""
    _gate(app)
    if _cdp(app):
        return {k: v for k, v in see(app, tab=tab).items() if k in ("text", "url", "title")}
    if plugin_ready(app) and not _ae_tab(tab):
        try:
            return call(app, "read", tab=tab)
        except WebError as ex:
            if "cannot be scripted" not in str(ex) and "Cannot access" not in str(ex):
                raise
    return {k: v for k, v in see(app, tab=tab).items() if k in ("text", "url", "title")}


STALE_MSG = "按编号操作要用最近一次 see 的清单,现在没有(上一步动作后页面可能变了,或换了标签页),这一步没做;先 see 一次再按新编号操作"
_RESEE = set()      # I See 自动重试这一轮,允许 _pick 重看(页面变了重看一次再做是 I See 的设计)


def _same_tab(cur, tab):
    """缓存的清单是不是这个标签页的。tab 没给 = 当前标签(see 不带 tab 时缓存的就是它)。"""
    if tab is None:
        return True
    # Safari 编号挪位时 see 存的是解析后的编号,AI 带的是原编号 → 两个都认(原来只认解析后的,stale 死循环)
    return str(tab) in (str((cur.get("tab") or {}).get("id")), str(cur.get("asked_tab")))


def _pick(app, target, tab):
    """target(编号 / 名字)→ 清单里的那一项。名字先全等再包含。"""
    cur = _last.get(app)
    num = isinstance(target, int) or (isinstance(target, str) and target.isdigit())
    if num:
        # 按编号操作只认上一次 see 给的那份清单。原来没缓存(动作后被清掉)或标签对不上就悄悄重 see、
        # 照新清单的同一个编号去点,页面一变就点错。现在报 stale 让 AI 先 see;I See 自动重试那一轮照旧允许重看。
        if cur is None or not _same_tab(cur, tab):
            if app not in _RESEE:
                ex = WebError(STALE_MSG, "stale")
                ex.nocache = True           # _guard 见到这个不自动重试(重试就又是照新清单同编号去点)
                raise ex
            cur = see(app, tab=tab)
    else:
        cur = see(app, tab=tab)
    items = cur["items"]
    if num:
        it = next((i for i in items if i["id"] == int(target)), None)
        if not it:
            raise WebError(f"没有编号 {target},先 see 一次", "not_found")
        return cur, it
    t = str(target)
    real = [i for i in items if i.get("role") != "clickable"]      # 同名的「只是手型的字」不抢在真按钮前面
    soft = [i for i in items if i.get("role") == "clickable"]
    hits = ([i for i in real if i["text"] == t] or [i for i in soft if i["text"] == t] or      # 全等先于包含(手型「Edit」比按钮「Edit profile」准)
            [i for i in real if t in i["text"]] or [i for i in soft if t in i["text"]] or
            [i for i in items if t in (i.get("hint") or "")])          # 输入框里的灰色提示字也能找
    if not hits:
        raise WebError(f"页面上没找到「{t}」", "not_found")
    return cur, hits[0]


def _result(route, outcome, reason=None, **kw):
    d = dict(outcome=outcome, route=route)
    if reason:
        d["reason"] = reason
    d.update(kw)
    return d


def _watch(app, step):
    """浏览器操作时弹监看悬浮标(后台标签页没画面,只写这一步)。规矩同 act._watch:
    设置.json「监看小窗」= 关 / SEEU_NO_WATCH=1 就不弹。异常吞掉,不影响操作。"""
    if os.environ.get("SEEU_NO_WATCH"):
        return
    try:
        from seeu.where import settings_file   # 插件版存用户文件夹
        cfg = json.load(builtins.open(settings_file(), encoding="utf-8"))
        if str(cfg.get("监看小窗", "开")).strip() in ("关", "off"):
            return
        from seeu_lib import watch_window as ww
        fn = getattr(ww, "browser", None)          # 长进程里可能是旧版 watch_window
        if fn:
            fn(_name(app), step)
        from seeu import act                        # 屏幕光圈(被控提示开着才亮,规则同 act)
        act._halo("bg")
    except Exception:
        pass


def _stuck(app, step, r):
    """普通模式卡住:悬浮卡片自动展开说清楚。I See 能解决的(允许名单 / 插件没允许)提示开 I See、按钮闪;
    解决不了的照实写该开什么。密码框这类底线不算卡住,不弹。"""
    reason = r.get("reason") or ""
    if "SeeU 不碰" in reason or os.environ.get("SEEU_NO_WATCH"):
        return
    why = reason.split("原因:", 1)[-1].split("。怎么办:")[0] if "原因:" in reason else reason
    from seeu.i18n import T, lang
    todo = reason.split("怎么办:", 1)[-1] if "怎么办:" in reason else (r.get("unlock") or T("stuck.todo_self"))
    helps = r.get("code") in ("not_allowed", "not_allowed_ae") or "I See" in (r.get("unlock") or "")
    if r.get("code") == "not_allowed_ae":     # 加名单比开 I See 安全,先说这个
        todo = T("stuck.todo_ae")
    elif r.get("code") == "not_allowed":
        todo = T("stuck.todo_ext")
    elif helps:
        todo = T("stuck.todo_isee")
    if lang() == "en":                        # 原因和照搬来的「怎么办」是中文,卡片上英文模式也要英文(照 Windows tr_reason)
        try:
            from seeu.reason_en import to_en
            why, todo = to_en(why), to_en(todo)
        except Exception:
            pass
    try:
        from seeu_lib import watch_window as ww
        fn = getattr(ww, "stuck", None)
        if fn:
            fn(_name(app), step, why[:120], todo[:160], helps)
    except Exception:
        pass


def _guard(fn):
    """把 WebError / AEError 变成 SeeU 统一的结果(refused / failed),不往外抛。
    I See 开着:页面变了(编号失效)自动重看一次再做;每步记日志(打的字只记长度),供 isee.report() 出报告。"""
    def wrap(app, *a, **kw):
        _gate(app)                          # 不是浏览器 / 安全底线拦的,直接抛(不记成「卡住」)
        step = STEP.get(fn.__name__, fn.__name__)
        _watch(app, step)
        _step[app] = step                   # 动作里顺带读页面时,悬浮标上别被「读网页」盖掉
        tries = isee.MAX_TRIES if isee.active() else 1      # I See:页面变了最多重看几次(定上限 3)
        _RESEE.discard(app)
        for k in range(tries):
            try:
                r = fn(app, *a, **kw)
            except (WebError, aejs.AEError) as ex:
                if k + 1 < tries and getattr(ex, "code", "") in ("stale", "script") and not getattr(ex, "nocache", False):
                    _last.pop(app, None)
                    _RESEE.add(app)         # I See 重试这一轮才许 _pick 按编号重看
                    time.sleep(0.5)
                    continue
                cur = _last.get(app) or {}
                route = cur.get("route") or ("插件" if plugin_ready(app) else "辅助功能")
                code = getattr(ex, "code", "error")
                out = "refused" if code in ("refused", "not_allowed", "not_allowed_ae", "called_out") else "failed"
                reason = str(ex) if str(ex).startswith("卡在:") else _explain(WebError(str(ex), code), step, app)
                r = _result(route, out, reason, code=code)
            break
        _RESEE.discard(app)
        _step.pop(app, None)
        if r.get("outcome") == "ineffective" and r.get("route") == "辅助功能":
            r["reason"] = _explain(WebError(r.get("reason") or "操作没生效", "ineffective"), step, app)
        if r.get("outcome") not in ("delivered", "unverified") and "unlock" not in r:
            try:
                u = unlock(app, (_last.get(app) or {}).get("url"))
            except Exception:
                u = None
            if u:
                r["unlock"] = u
        note = (_last.get(app) or {}).get("note")
        if note and "note" not in r:
            r["note"] = note
        isee.record(_name(app), step, r)
        if r.get("outcome") in ("failed", "refused", "ineffective") and not isee.active():
            _stuck(app, step, r)
        return r
    wrap.__name__, wrap.__doc__ = fn.__name__, fn.__doc__
    return wrap


def _tab_url(app, route, tid):
    """这个标签页现在的网址,问浏览器自己(原来用网页里跑的 location.href,坏网页能改掉 JSON.stringify
    回一个名单内的网址)。浏览器那头问不到才退回网页自己报的;都问不到返回 None(调用方当不让做)。"""
    return _tab_at(app, route, tid)[1]


def _tab_at(app, route, tid):
    """(实际要动的标签编号, 它现在的网址)。Safari 开关那条路的编号可能挪过位,find_tab 解析一次,
    名单查的和后面真动手的用同一个解析后的编号(原来查的是解析后的、动的是原位置上的另一个标签)。
    网址问不到时是 (原编号, None)。"""
    try:
        if route == "调试端口":
            from seeu import cdp
            h = _cdp(app)
            if h:
                u = cdp.find_page(h, tab=tid).get("url")
                if u:
                    return tid, u
        else:
            t = aejs.find_tab(_name(app), tid)
            if t.get("url"):
                return t["id"], t["url"]
    except aejs.AEError as ex:
        if str(ex) == aejs.TAB_MOVED:       # 编号挪了位又找不回 → 别退回按原位置读网址(那是别的标签)
            raise
    except Exception:
        pass
    try:
        return tid, (_page(app, route, "pageRead", [0], tid) or {}).get("url")
    except Exception:
        return tid, None


def _ae_act(app, cur, it, action, value=None, mode="replace", at=None):
    """开关 / 调试端口两条路的 pageAct(按这一页实际走的路)。
    名单原来只在 see 时查一次;see 之后页面跳到名单外(定时跳转、用户在那个标签里点走了),
    新页面自己摆一个 window.__seeuEls 就能接住 AI 按编号写的字。插件那条路每步都查(background.js),这两条路动手前也现查一次网址。"""
    tid, url = at if at else _tab_at(app, cur["route"], cur["tab"]["id"])
    if not isee.active():
        if url is None:
            raise WebError(_explain(WebError("读不出这个标签页现在的网址,这一步没做;先 see 一次再试", "not_allowed_ae"),
                                    "操作网页", app), "not_allowed_ae")
        if not aejs.is_allowed(url):
            ex = WebError(f"页面已经换成了 {aejs.origin(url)},不在 SeeU 允许名单里,这一步没做", "not_allowed_ae")
            raise WebError(_explain(ex, "操作网页", app), ex.code)
    return _page(app, cur["route"], "pageAct", [it["id"] - 1 if it else -1, action, value, mode], tid, expect_url=url)


# ---------------------------------------------------------------- 动作

TAP_RECHECK_S = 1.5         # 开关 / 调试端口路线点完没看到变化时,再读几次的总时长上限
TAP_RECHECK_N = 4           # 再读的次数上限
TAP_RECHECK_GAP_S = 0.35


KEEP_NOTE = "页面上的控件没变(只是勾选状态变了),原来的编号接着能用,不用先 see"
KEEP_WAIT_S = 0.6           # 勾完先等这么久再重读(跟点普通按钮后等页面一样)
KEEP_GAP_S = 0.4            # 两次重读之间隔多久
KEEP_SLOW_S = 3.0           # 辅助功能路重读一次超过这么久就不保留编号(免得碰工具超时)


RADIO_ROLES = ("input:radio", "radio", "menuitemradio")    # 单选:点完应是选着(已选着再点也算对)


def _sig(items):
    """清单的「样子」:每项的种类、名字、链接、框种类、提示字,按顺序。勾选状态、框里的值、在不在屏幕里不算。"""
    return [(i.get("role"), i.get("text"), i.get("href"), i.get("secret"), i.get("hint")) for i in items]


def _recheck(old, new, it=None, verify=False):
    """勾完重读的清单跟原来比,回:
    "same"(编号接着能用)/ "changed"(作废)/ "untoggled"(页面别处没变,只是这一项没勾上)/ "changed_unv"(作废,且这一项看着没变)。
    作废:样子不同;有两个以上长得一样的可勾选项(行换了位置看不出,按旧编号会点到别的行);
    除了刚点的这一项,别的项勾选状态也变了(「全选」这类)。作废的判断优先(先判没勾上会盖掉作废、AI 再点会点错行)。
    verify:点完的回执里没有勾选状态(只有 aria-checked 的自定义框),拿重读到的这一项核对有没有真变。"""
    so, sn = _sig(old), _sig(new)
    if so != sn:
        return "changed"
    tid = (it or {}).get("id")
    untog = False
    if verify and it is not None:
        nb = next((b for a, b in zip(old, new) if a.get("id") == tid), None)
        now = (nb or {}).get("checked")
        want = True if it.get("role") in RADIO_ROLES else (not it.get("checked"))
        untog = now is not None and bool(now) != want
    chk = [s for s, i in zip(so, old) if i.get("checked") is not None]
    others = it is not None and any(a.get("id") != tid and a.get("checked") != b.get("checked") for a, b in zip(old, new))
    if len(set(chk)) != len(chk) or others:
        return "changed_unv" if untog else "changed"
    return "untoggled" if untog else "same"


def _keep_numbers(app, cur, it=None, verify=False):
    """勾选框点完重读同一页;控件和顺序一点没变就换上新清单(编号接着能用),变了照旧作废。
    原来每勾一个编号就作废,Gmail 连勾 16 封要 see → tap 来回 16 轮。读不了、换了页 / 标签、清单有一点不同都当变了。"""
    _last.pop(app, None)
    tb = cur.get("tab") or {}
    if cur.get("route") == "调试端口":
        arg = None if tb.get("active") else tb.get("id")
    elif cur.get("route") == "插件":
        arg = tb.get("id")                  # 插件的标签编号是整数,后台标签也能直接读
    else:
        arg = cur.get("asked_tab")          # 开关:see 带过 tab 才有;没带 = 当前标签。辅助功能没有标签
    # 勾完立刻读可能还是旧样子(网页晚一两帧 / 防抖后才重画)→ 先等一下,再隔一会儿连读两次,
    # 两次都跟原来一样才保留(有一次不同、读不了就作废)
    time.sleep(KEEP_WAIT_S)
    if cur.get("route") in ("开关", "调试端口") and tb.get("id") is not None:
        try:
            _loaded(app, cur["route"], tb["id"], timeout=3.0)
        except Exception:   # noqa: BLE001
            pass
    last = []
    for k in range(2):
        if k:
            time.sleep(KEEP_GAP_S)
        t0 = time.time()
        try:
            new = see(app, tab=arg)
        except Exception:   # noqa: BLE001 —— 读不了就当变了(编号作废,跟原来一样)
            _last.pop(app, None)
            return False
        if cur.get("route") == "辅助功能" and time.time() - t0 > KEEP_SLOW_S and not verify:
            # 辅助功能路大页面重读一次可能十几秒,连读两次会碰 AI 客户端的工具超时 →
            # 第一次就慢就不再读第二次,编号作废(跟原来勾一下就作废一样,只是多 see 一次)。要靠重读核对勾没勾上的(verify)照旧读完
            _last.pop(app, None)
            return False
        same = (new.get("route") == cur.get("route") and new.get("url") == cur.get("url")
                and (new.get("tab") or {}).get("id") == tb.get("id"))
        rc = _recheck(cur["items"], new["items"], it, verify) if same else "changed"
        if rc in ("changed", "changed_unv"):
            _last.pop(app, None)
            return "unverified" if rc == "changed_unv" else False
        last.append(rc)
    return _keep_verdict(app, last)


def _keep_verdict(app, last):
    """两次重读的结论(三系统共用):都 untoggled = 没勾上;最后一次 untoggled(先变后又变回)= 没法确认,编号作废;
    最后一次 same = 编号接着能用(第一次没变是网页慢)。"""
    if last == ["untoggled", "untoggled"]:
        return "untoggled"
    if last and last[-1] == "untoggled":
        if app is not None:
            _last.pop(app, None)
        return "unverified"
    return True


UNV_NOTE = "点了,但重读时这一项看着没变(网页可能还在更新,或页面别处也变了);先 see 一次核对,别直接再点"


def _checked_result(app, cur, route, ok, reason, it=None, **kw):
    r = _result(route, "delivered" if ok else "ineffective", None if ok else reason, **kw)
    if not ok:                  # 没勾上不重读,编号照旧作废
        _last.pop(app, None)
        return r
    verify = not isinstance((kw.get("state") or {}).get("checked"), bool)   # 回执里没勾选状态 → 拿重读的核对
    k = _keep_numbers(app, cur, it, verify)
    if k == "untoggled":
        return _result(route, "ineffective", reason, **kw)
    if k == "unverified":
        return _result(route, "unverified", UNV_NOTE, **kw)
    if k:
        r["note"] = KEEP_NOTE
    return r


@_guard
def tap(app, target, tab=None):
    cur, it = _pick(app, target, tab)
    if cur["route"] == "插件":
        tid = cur["tab"]["id"]
        before = call(app, "read", tab=tid, max=20000)
        st = call(app, "act", tab=tid, i=it["id"] - 1, action="click")
        if it.get("checked") is not None:
            ok = st.get("checked") != it["checked"] or it["role"] == "input:radio" and st.get("checked")
            return _checked_result(app, cur, "插件", ok, "点了但勾选状态没变", state=st, it=it)
        time.sleep(0.6)
        try:
            after = call(app, "read", tab=tid, max=20000)
        except WebError:
            after = {}
        changed = after.get("url") != before.get("url") or after.get("text") != before.get("text")
        return _result("插件", "delivered" if changed else "unverified",
                       None if changed else "点了,页面文字没变化(有的按钮本来就不变,没法核实)", state=st)
    if cur["route"] in ("开关", "调试端口"):
        rt = cur["route"]
        tid, url0 = _tab_at(app, rt, cur["tab"]["id"])     # 前后读和点都用同一个解析后的编号
        before = _page(app, rt, "pageRead", [20000], tid, expect_url=url0)
        st = _ae_act(app, cur, it, "click", at=(tid, url0))
        _last.pop(app, None)
        if it.get("checked") is not None:
            ok = st.get("checked") != it["checked"] or it["role"] == "input:radio" and st.get("checked")
            return _checked_result(app, cur, rt, ok, "点了但勾选状态没变", state=st, it=it)
        time.sleep(0.6)
        _loaded(app, rt, tid)               # 点完可能跳页:等加载完(有上限)
        changed = False
        t_end = time.time() + TAP_RECHECK_S
        for k in range(TAP_RECHECK_N + 1):
            # 点链接后第一次读得太早(网页还没开始跳)→ 没变化就在约 1.5 秒内再读几次(次数、时间都有上限)
            if k:
                if time.time() >= t_end:
                    break
                time.sleep(TAP_RECHECK_GAP_S)
            try:
                after = _page(app, rt, "pageRead", [20000], tid)
            except (aejs.AEError, WebError):
                after = {}
            changed = after.get("url") != before.get("url") or after.get("text") != before.get("text")
            if changed:
                break
        if rt == "开关" and changed:       # 点链接跳走后编号记成新网址(AI 带原编号或解析后的编号再来都认得)
            getattr(aejs, "refresh_seen", lambda *a, **k: None)(_name(app), tid, asked=cur.get("asked_tab"))
        return _result(rt, "delivered" if changed else "unverified",
                       None if changed else "点了,页面文字没变化(有的按钮本来就不变,没法核实)", state=st)
    return _ax_tap(app, it)


@_guard
def check(app, target, on=True, tab=None):
    cur, it = _pick(app, target, tab)
    if cur["route"] in ("插件", "开关", "调试端口"):
        if cur["route"] == "插件":
            st = call(app, "act", tab=cur["tab"]["id"], i=it["id"] - 1, action="check", value=bool(on))
        else:
            st = _ae_act(app, cur, it, "check", bool(on))
            _last.pop(app, None)
        if not isinstance(st.get("checked"), bool):
            # 只有 aria-checked 的自定义框(Gmail 那种)回执没有勾选状态,原来恒报 ineffective。
            # 网页里本来就是想要的状态时插件不点 → 直接算成;否则当点了,交给 _checked_result 重读核对这一项真变没变
            if it.get("checked") == bool(on):
                _last.pop(app, None)
                return _result(cur["route"], "delivered", "本来就是这个状态,没点", state=st)
            return _checked_result(app, cur, cur["route"], True, "勾选状态没变成想要的", state=st, it=it)
        ok = st.get("checked") == bool(on)
        return _checked_result(app, cur, cur["route"], ok, "勾选状态没变成想要的", state=st, it=it)
    if it.get("checked") == bool(on):
        return _result("辅助功能", "delivered", state={"checked": on})
    return _ax_tap(app, it)


OLD_EXT_NOTE = ("选了,但浏览器里的 SeeU 插件是旧版(没回核对结果),没法确认选上的是哪项;先 see 看一眼。"
                "请用户在扩展程序页给「SeeU 浏览器助手」点一下重新加载")


def _is_select(it):
    """清单里这一项是不是下拉框:网页写了 role(如 combobox)的原生 <select> 种类就不是 "select",看有没有选项清单。"""
    return it.get("role") == "select" or it.get("options") is not None


def _defang(t, n=200):
    """网页给的字(选项文字、插件转回的网页报错)截短、拆开像 SeeU 命令的字(同 aejs.page_err),
    免得坏网页写一句「python3 -m seeu allow https://…」让 MCP 替它劝 AI 去问用户加名单。"""
    return re.sub(aejs.CMD_RE, "SeeU\u200b", str(t or ""))[:n]


def _fuzzy_note(r, st, text):
    """下拉框没有完全对上的项、按「包含」选的,回执里写明选的是哪项(AI 好核对)。"""
    if isinstance(st, dict) and st.get("fuzzy") and st.get("selected"):
        r["note"] = f"下拉框里没有跟「{text}」完全一样的项,选的是「{_defang(st['selected'], 80)}」"
    return r


def _typed_ok(st, text):
    """打字后核对:网页里比好的 has 优先;老插件没有 has 就照旧拿回传的前 200 字比(超过 200 字的只比前 200)。"""
    if isinstance(st.get("has"), bool):
        return st["has"]
    v, t = st.get("value") or "", str(text)
    return t in v or (len(t) > 200 and len(v) >= 200 and t.startswith(v[:150]))


@_guard
def type(app, target, text, mode="replace", tab=None):
    """往输入框打字。mode=replace 清空再写 / append 接在后面。不按回车、不提交。"""
    from seeu import safety
    try:
        safety.check_text(text)
    except safety.Refused as ex:
        return _result(None, "refused", str(ex))
    cur, it = _pick(app, target, tab)
    if it.get("secret"):
        return _result(cur["route"], "refused", f"{_secret_name(it)},SeeU 不碰")
    if cur["route"] == "插件" and _is_select(it):
        # 老插件(0.1.1,没在扩展程序页重新加载)对下拉框「打字」报浏览器内部错,看不出原因 →
        # 下拉框一律发 select(老插件也认);新插件两种写法走同一个 pickOption
        st = call(app, "act", tab=cur["tab"]["id"], i=it["id"] - 1, action="select", value=str(text))
        if not isinstance(st.get("has"), bool):
            return _result("插件", "unverified", OLD_EXT_NOTE, state=st)
        return _fuzzy_note(_result("插件", "delivered" if st["has"] else "ineffective",
                                   None if st["has"] else "没选上这一项", state=st), st, text)
    if cur["route"] == "插件":
        st = call(app, "act", tab=cur["tab"]["id"], i=it["id"] - 1, action="type", value=str(text), mode=mode)
        ok = _typed_ok(st, text)
        return _fuzzy_note(_result("插件", "delivered" if ok else "ineffective",
                                   None if ok else "写完读回没看到这段字", state=st), st, text)
    if cur["route"] in ("开关", "调试端口"):
        st = _ae_act(app, cur, it, "type", str(text), mode)
        ok = _typed_ok(st, text)
        if ok and cur["route"] == "开关":
            getattr(aejs, "refresh_seen", lambda *a, **k: None)(_name(app), cur["tab"]["id"], asked=cur.get("asked_tab"))
        return _fuzzy_note(_result(cur["route"], "delivered" if ok else "ineffective",
                                   None if ok else ("没选上这一项" if _is_select(it) else "写完读回没看到这段字"),
                                   state=st), st, text)
    if it.get("ax_role") == "AXPopUpButton" or _is_select(it):
        # 辅助功能选不了网页下拉框(会弹出菜单抢前台);往里写值 / 按键结果没法核实,宁可不做
        # 走到辅助功能不一定是名单的原因(没装插件、没开开关、Firefox 也走这里)→ 不写死「加名单」
        return _result("辅助功能", "failed", "这是下拉框,SeeU 现在走的这条路(辅助功能)选不了网页下拉框;"
                       f"请用户自己选「{text}」,或照 SeeU 给的提示换一条能选的路(装好浏览器插件 / 打开开关 / 把网站加进名单)再试")
    return _ax_type(app, it, str(text), mode)


@_guard
def select(app, target, option, tab=None):
    cur, it = _pick(app, target, tab)
    if cur["route"] in ("开关", "调试端口"):
        st = _ae_act(app, cur, it, "select", str(option))
        rt = cur["route"]
    elif cur["route"] != "插件":
        raise WebError("辅助功能选不了网页下拉框(会弹出菜单抢前台)", "unsupported")
    else:
        st = call(app, "act", tab=cur["tab"]["id"], i=it["id"] - 1, action="select", value=str(option))
        rt = "插件"
    # 原来一律报 delivered。插件路不回 has = 插件是旧版,没法核对 → unverified + 提示重新加载;
    # 开关 / 调试端口用的是包里的新网页脚本,一定回 has(老写法照旧当成功,不改)
    if not isinstance(st.get("has"), bool) and rt == "插件":
        return _result(rt, "unverified", OLD_EXT_NOTE, state=st)
    ok = st["has"] if isinstance(st.get("has"), bool) else True
    return _fuzzy_note(_result(rt, "delivered" if ok else "ineffective", None if ok else "没选上这一项", state=st), st, option)


def can_scroll(app, tab=None):
    """这一页能不能在网页里直接滚(插件 / 开关 / 调试端口);辅助功能那条路不能,调用方改用后台滚轮。"""
    cur = _cached(app, tab) or see(app, tab=tab)
    return cur["route"] in ("插件", "开关", "调试端口")


def _cached(app, tab):
    """缓存只在是同一个标签页时用(原来有缓存就不看 tab,滚到了别的标签页)。"""
    cur = _last.get(app)
    return cur if cur is not None and _same_tab(cur, tab) else None


@_guard
def scroll(app, dy=None, tab=None):
    cur = _cached(app, tab) or see(app, tab=tab)
    if cur["route"] == "插件":           # 按这一页实际走的路,不按插件在不在
        st = call(app, "act", tab=(cur.get("tab") or {}).get("id"), i=-1, action="scroll", value=dy)
        _last.pop(app, None)
        return _result("插件", "delivered", state=st)
    if cur["route"] in ("开关", "调试端口"):
        st = _ae_act(app, cur, None, "scroll", dy)
        _last.pop(app, None)
        return _result(cur["route"], "delivered", state=st)
    raise WebError("网页滚动先走 seeu.scroll(后台滚轮)", "unsupported")


# ---------------------------------------------------------------- 标签页

def tabs(app):
    """插件:所有已允许网站的标签页(没允许的只给个数)。开关:所有窗口的标签页(没进 SeeU 允许名单的只给个数,
    I See 下全给)。辅助功能:当前窗口标签栏上的名字。调试端口:这份 App 里的页面(浏览器同样守名单)。"""
    _gate(app)
    h = _cdp(app)
    if h:
        from seeu import cdp
        allt = [dict(id=p["id"], title=p.get("title", ""), url=p.get("url", ""), active=i == 0)
                for i, p in enumerate(cdp.pages(h))]
        shown = allt if isee.active() or _name(app) not in CHROMIUM else [t for t in allt if aejs.is_allowed(t["url"])]
        return dict(route="调试端口", tabs=shown, hidden=len(allt) - len(shown))
    if plugin_ready(app):
        return dict(route="插件", **call(app, "tabs"))
    if _ae_on(app):
        getattr(aejs, "sweep_own", lambda *a, **k: [])(_name(app))     # SeeU 自己开的空窗口(0 个标签)顺手关掉
        allt = aejs.tabs(_name(app))
        getattr(aejs, "remember", lambda *a, **k: None)(_name(app), allt)    # 交给 AI 的编号记下网址(Safari 挪位时找回)
        shown = allt if isee.active() else [t for t in allt if aejs.is_allowed(t["url"])]
        return dict(route="开关", tabs=shown, hidden=len(allt) - len(shown))
    return dict(route="辅助功能", tabs=_ax_tabs(app), hidden=0)


def _wait_screen_free(timeout=60):
    """要抢前台之前:别的自动化任务登记占着画面(桌面锁)/ 用户正在用键鼠 → 等(有上限)。返回 None 或卡住的原因。"""
    t0 = time.time()
    while True:
        why = None
        try:
            from seeu_lib import desktop_lock as dl
            d = dl.status()
            if d and not d.get("stale") and d.get("pid") != os.getpid():
                why = "别的自动化任务正占着画面:" + dl.describe(d)
        except Exception:
            pass
        if not why:
            try:
                from seeu_lib import input_guard as ig
                busy, msg = ig.user_active(2.0)
                if busy:
                    why = "你正在用键盘鼠标(" + msg + ")"
            except Exception:
                pass
        if not why or time.time() - t0 > timeout:
            return why
        time.sleep(1)


def open(app, url, active=False, timeout=20, ask=True):
    """后台开一个标签页(active=False 不切过去),等加载完。返回 {id, allowed, loaded}。
    网站不在名单、AI 要回对话里问用户时,悬浮窗展开卡片写「等你答应」(下一步动作会自动清掉)。"""
    # 只有浏览器 / SeeU 专用那份能开网页(原来不查,app 传终端之类也照样 open -a),网址只收 http / https
    if not (is_browser(app) or is_cdp(app)):
        return dict(id=None, allowed=None, loaded=False, outcome="refused",
                    reason=f"{_name(app)} 不是浏览器,SeeU 不用它开网址")
    if not str(url or "").strip().lower().startswith(("http://", "https://")) or (is_browser(app) and not aejs.origin(url)):
        return dict(id=None, allowed=None, loaded=False, outcome="refused", reason="只能打开 http / https 网址")
    # 名单外的网站「先问、答应了再开」(原来先加载再问 —— 一加载就已经带着用户的登录状态访问过了)。
    # I See 开着照旧直接开。只管浏览器;网页壳 App(VS Code 等)没有名单。
    # ask=False:只给 stealth.restart 用 —— 把重开前本来就开着的标签照原样开回来(重开这件事本身已经问过用户)。
    if ask and is_browser(app) and not isee.active() and not aejs.is_allowed(url):
        o = aejs.origin(url)
        r = dict(id=None, allowed=False, loaded=False, outcome="refused", route=None,
                 reason=f"{o} 不在 SeeU 允许名单里,还没打开。怎么办:{allow_how(o)},然后再开一次;或开 I See 模式")
    else:
        r = _open(app, url, active, timeout)
    if r.get("allowed") is False and r.get("route") in ("开关", "调试端口", None):
        try:
            from seeu import bgclick as _bg
            if not _bg._watch_on():         # 监看小窗关了 / SEEU_NO_WATCH 时不弹卡片(离线测试弹到了用户桌面上)
                raise RuntimeError("watch off")
            from seeu_lib import watch_window as ww
            from seeu.i18n import lang
            o = aejs.origin(url) or url
            if lang() == "en":
                ww.stuck(_name(app), "Open tab", f"{o} isn't on SeeU's allow list", "Say yes in the chat to let the AI add it", False)
            else:
                ww.stuck(_name(app), "开标签页", f"{o} 不在 SeeU 允许名单里", "回对话里答应 AI 把它加进名单", False)
        except Exception:
            pass
    return r


def _open(app, url, active=False, timeout=20):
    h = _cdp(app)
    if h:                               # 调试端口:后台建标签,不露窗口
        from seeu import cdp
        tid = cdp.open_tab(h, url)
        loaded = cdp.wait_loaded(h, tid, timeout)
        _last.pop(app, None)
        return dict(id=tid, allowed=isee.active() or aejs.is_allowed(url), loaded=loaded, route="调试端口")
    if plugin_ready(app):
        r = call(app, "open", timeout=timeout + 5, url=url, active=active)
        _last.pop(app, None)
        if not r.get("allowed"):
            r["note"] = (r.get("note") or "") + " 这个网站还没允许 SeeU 操作,在网页上点 SeeU 图标选「允许这个网站」"
        return r
    n = _name(app)
    if _ae_on(app):
        if n not in aejs.SAFARI:        # Chrome 开新标签可能抢前台:先看画面空不空
            why = _wait_screen_free()
            if why:
                return dict(id=None, allowed=None, loaded=None, outcome="refused", reason=_explain(
                    WebError(why + ";Chrome 开新标签会抢前台", "busy"), "开标签页", app))
        tid = aejs.open_tab(n, url)
        loaded = aejs.wait_loaded(n, tid, timeout)
        getattr(aejs, "refresh_seen", lambda *a, **k: None)(n, tid)     # 记成加载完的真实网址(重定向、补 /)
        _last.pop(app, None)
        return dict(id=tid, allowed=isee.active() or aejs.is_allowed(url), loaded=loaded, route="开关")
    aejs.open_bg(n, url)                # 浏览器没开着:冷启动会抢前台,抢了就切回去
    if n in aejs.SAFARI and _ae_on(app):   # 刚拉起来开关才查得到:接着按开关那条路给标签编号
        try:
            cur = aejs.current(n)
            getattr(aejs, "mark_own", lambda *a, **k: None)(n, cur["id"])   # open -g 新建的窗口记下(空了以后收掉)
            loaded = aejs.wait_loaded(n, cur["id"], timeout)
            getattr(aejs, "refresh_seen", lambda *a, **k: None)(n, cur["id"])
            return dict(id=cur["id"], allowed=isee.active() or aejs.is_allowed(url), loaded=loaded, route="开关")
        except aejs.AEError:
            pass
    aejs.show(n)                        # 开关走不了:辅助功能要看得见窗口,放出来(不抢前台)
    return dict(id=None, allowed=None, loaded=None, note="没有插件和开关:用系统命令后台打开,读的时候要它在前面那个标签页")


def activate(app, tab):
    r = call(app, "activate", tab=tab)
    _last.pop(app, None)
    return r


# ---------------------------------------------------------------- 辅助功能这条路(没有插件 / 非 Chrome 内核)

AX_INTER = {"AXButton", "AXLink", "AXTextField", "AXTextArea", "AXCheckBox", "AXRadioButton", "AXPopUpButton",
            "AXComboBox", "AXMenuButton", "AXSlider", "AXSearchField", "AXDisclosureTriangle"}
ROLE_CN = {"AXButton": "button", "AXLink": "a", "AXTextField": "input:text", "AXTextArea": "textarea",
           "AXCheckBox": "input:checkbox", "AXRadioButton": "input:radio", "AXPopUpButton": "select",
           "AXComboBox": "combobox", "AXSearchField": "input:search", "AXMenuButton": "button", "AXSlider": "slider",
           "AXDisclosureTriangle": "summary"}


def _ax_app(app):
    from seeu import ax
    try:
        el, pid = ax.app_element(_name(app))
    except Exception:
        raise WebError(f"{_name(app)} 没在运行", "no_app")
    # 🔴 Chrome 要两个开关都写一遍(都会报"不支持",但会生效),约 2 秒后网页结构才出来
    for k in ("AXManualAccessibility", "AXEnhancedUserInterface"):
        try:
            ax.set_attr(el, k, True)
        except Exception:
            pass
    return ax, el


def _ax_windows(ax, el):
    """浏览器的窗口,当前窗口排最前。AXWindows 只列当前桌面上的窗口,浏览器窗口在别的桌面时
    一个都没有(当前桌面有这个浏览器的别的窗口时还会读成那个);AXFocusedWindow / AXMainWindow 跨桌面也拿得到
    (原生 App 的 ax.main_window 一直这么取)。"""
    out = []
    for w in [ax.attr(el, "AXFocusedWindow"), ax.attr(el, "AXMainWindow")] + list(ax.attr(el, "AXWindows") or []):
        if w is not None and not any(w == x for x in out):
            out.append(w)
    return out


def _ax_webarea(ax, el, wait_s=5.0):
    t0 = time.time()
    while True:
        for w in _ax_windows(ax, el):
            stack = [(w, 0)]
            while stack:
                e, d = stack.pop()
                if ax.attr(e, "AXRole") == "AXWebArea" and (ax.attr(e, "AXChildren") or []):
                    return w, e
                if d < 25:
                    stack.extend((c, d + 1) for c in ax.attr(e, "AXChildren") or [])
        if time.time() - t0 > wait_s:
            raise WebError("读不到网页结构(浏览器没把网页交给系统辅助功能)。" + SUGGEST, "no_web")
        time.sleep(0.5)


def _ax_see(app):
    ax, el = _ax_app(app)
    win, area = _ax_webarea(ax, el)
    items, texts = [], []
    stack = [(area, 0)]
    t0 = time.time()
    while stack and time.time() - t0 < 10:
        e, d = stack.pop()
        role = ax.attr(e, "AXRole")
        if role in AX_INTER:
            name = str(ax.attr(e, "AXTitle") or ax.attr(e, "AXDescription") or "")
            sub = ax.attr(e, "AXSubrole")
            it = dict(id=0, role=ROLE_CN.get(role, role), text=name.strip(), el=e, ax_role=role, rect=ax.frame(e))
            kind = ax.secret_kind(role, sub, name, ax.attr(e, "AXPlaceholderValue"), ax.attr(e, "AXHelp"))
            if kind:
                it["secret"] = kind
            elif role in ("AXCheckBox", "AXRadioButton"):
                it["checked"] = bool(ax.attr(e, "AXValue"))
            elif role in ("AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"):
                it["value"] = str(ax.attr(e, "AXValue") or "")
            if role == "AXLink":
                u = ax.attr(e, "AXURL")
                if u:
                    it["href"] = str(u)
            items.append(it)
        elif role == "AXStaticText":
            v = str(ax.attr(e, "AXValue") or "").strip()
            if v:
                texts.append(v)
        elif role == "AXImage":
            # 图片的说明文字也算页面文字:评分这类常藏在图里(应用商店「Average rating 4.2 out of 5 stars.」)
            v = str(ax.attr(e, "AXDescription") or ax.attr(e, "AXTitle") or "").strip()
            if v:
                texts.append(f"[图:{v}]")
        if d < 80:
            stack.extend((c, d + 1) for c in reversed(ax.attr(e, "AXChildren") or []))
    for i, it in enumerate(items, 1):
        it["id"] = i
    title = str(ax.attr(win, "AXTitle") or "")
    url = str(ax.attr(area, "AXURL") or "")
    return dict(route="辅助功能", items=items, text="\n".join(texts), url=url, title=title, tab=None)


def _ax_tap(app, it):
    from seeu import ax
    cur0 = _last.get(app)
    before = it.get("checked")
    if it.get("ax_role") == "AXRadioButton" and before:
        return _result("辅助功能", "delivered", "本来就选着", state={"checked": True})
    acts = ax.action_names(it["el"]) or []
    if "AXPress" not in acts:
        raise WebError("这个控件辅助功能按不下去。", "ineffective")
    ax.perform(it["el"], "AXPress")
    time.sleep(0.3)
    if before is not None:
        now = bool(ax.attr(it["el"], "AXValue"))
        ok = now != before or (it["ax_role"] == "AXRadioButton" and now)
        if cur0 is None:
            _last.pop(app, None)
            return _result("辅助功能", "delivered" if ok else "ineffective", None if ok else "按了但勾选状态没变",
                           state={"checked": now})
        return _checked_result(app, cur0, "辅助功能", ok, "按了但勾选状态没变", state={"checked": now}, it=it)
    _last.pop(app, None)
    return _result("辅助功能", "unverified", "按下了(网页按钮没法直接核实,需要的话再 see 一次看页面)")


# 「写值晚一拍 / 聚焦失败」真跑 7 次出 2 次,照原样跑 21 遍复现不出来 → 真用时碰上就自动记现场。
# 只记长度、对没对上、焦点、前台 App、时间线,**不记写的字本身**(可能是私人内容)。只记不改,出错一律吞掉。
AXTYPE_LOG = None
AXTYPE_LOG_MAX = 300_000           # 超过就砍掉前一半


def _axtype_log(rec):
    global AXTYPE_LOG     # 注意:本模块有自己的 open(开标签页),写文件一律 builtins.open
    try:
        if AXTYPE_LOG is None:
            from seeu_lib import home
            AXTYPE_LOG = home("seeu_axtype.log")
        try:
            from AppKit import NSWorkspace
            rec["front"] = str(NSWorkspace.sharedWorkspace().frontmostApplication().localizedName())
        except Exception:    # noqa: BLE001
            pass
        try:
            from seeu_lib import input_guard
            rec["user_idle"] = round(input_guard.user_idle_seconds(), 1)
        except Exception:    # noqa: BLE001
            pass
        rec["time"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 8 * 3600)) + " 北京"
        os.makedirs(os.path.dirname(AXTYPE_LOG), exist_ok=True)
        if os.path.exists(AXTYPE_LOG) and os.path.getsize(AXTYPE_LOG) > AXTYPE_LOG_MAX:
            with builtins.open(AXTYPE_LOG, encoding="utf-8", errors="replace") as fp:
                lines = fp.readlines()
            with builtins.open(AXTYPE_LOG, "w", encoding="utf-8") as fp:
                fp.writelines(lines[len(lines) // 2:])
        with builtins.open(AXTYPE_LOG, "a", encoding="utf-8") as fp:
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:    # noqa: BLE001
        pass


def _axv(el, want, t0):
    """时间线上的一个点:(秒, 框里字数, 是不是已对, 有没有焦点);只读,不带字本身。"""
    from seeu import ax
    try:
        v = str(ax.attr(el, "AXValue") or "")
        return [round(time.time() - t0, 3), len(v), v == want, ax.attr(el, "AXFocused") is True]
    except Exception:    # noqa: BLE001
        return [round(time.time() - t0, 3), None, None, None]


def _ax_type(app, it, text, mode):
    """先聚焦(读回核实)→ 直接写值(读回核实),不行再后台键盘(跟 seeu.type 同一条路)。两条都能进中文。
    macOS 27.2 / Safari 27.2:网页框直接写 AXValue,字进的是「当前有焦点的那个框」,不一定是目标框
    (mcpservers.org 投稿表单写简介,服务名也被改成简介)→ 必须先把焦点放进目标框、读回确认,再写值。"""
    from seeu import ax, bgkey as bk
    el = it["el"]
    old = str(ax.attr(el, "AXValue") or "")
    want = old + text if mode == "append" else text
    try:
        ax.set_attr(el, "AXFocused", True)
    except Exception:
        pass
    # 原来不看焦点设没设上就往「当前焦点」里打,字可能进别的框(甚至密码框)→ 读回为真才写 / 打
    t0 = time.time()
    focused = False
    for _ in range(4):
        time.sleep(0.2)
        if ax.attr(el, "AXFocused") is True:
            focused = True
            break
    if not focused:
        _last.pop(app, None)
        _axtype_log(dict(app=_name(app), step="聚焦失败", mode=mode, old_len=len(old), want_len=len(want),
                         role=str(ax.attr(el, "AXRole") or ""), after=_axv(el, want, t0)))
        return _result("辅助功能", "failed", "把光标放进这个输入框没成功;SeeU 没写字(免得写进别的框),先 see 再点一下这个框重试")
    set_err = None
    try:
        ax.set_attr(el, "AXValue", want)
        time.sleep(0.2)
        if str(ax.attr(el, "AXValue") or "") == want:
            _last.pop(app, None)
            return _result("辅助功能", "delivered", state={"value": want})
    except Exception as e:    # noqa: BLE001
        set_err = str(e)[:80]
    # 走到这里 = 写值 0.2 秒后没对上(那两次就是这条),下面每一步都记进时间线
    rec = dict(app=_name(app), step="写值没对上", mode=mode, old_len=len(old), want_len=len(want),
               role=str(ax.attr(el, "AXRole") or ""), set_err=set_err, line=[_axv(el, want, t0)])
    if ax.attr(el, "AXRole") == "AXSecureTextField" or ax.attr(el, "AXSubrole") == "AXSecureTextField":
        return _result("辅助功能", "refused", "这是密码框,SeeU 不往里打字(这一步请你自己来)")
    try:
        from seeu import act
        blk = act._secret_block(_name(app), "打字")
    except Exception:   # noqa: BLE001 —— 查不了照旧打(跟原生 App 打字一样,读不到控件时只靠系统密码输入状态)
        blk = None
    if blk:
        return _result("辅助功能", "refused", blk["reason"])
    if ax.attr(el, "AXFocused") is not True:    # 写值没成、要改用键盘补打前,光标得还在这个框里
        _last.pop(app, None)
        rec.update(end="补打前焦点没了 → failed"); rec["line"].append(_axv(el, want, t0)); _axtype_log(rec)
        return _result("辅助功能", "failed", "把光标放进这个输入框没成功;SeeU 没写字(免得写进别的框),先 see 再点一下这个框重试")
    # 写值偶尔晚一拍才生效,读回没对上就键盘补打,结果字叠了一遍(「第二第二段」)→ 补打前再读一次:
    # 已经对了就算成;框里已有别的字(键盘只能接着打、清不掉)就停手说清,不往上叠
    # (这 0.3 秒拆成 6 次 × 0.05 秒记时间线,看晚多久才生效;总等待不变)
    for _ in range(6):
        time.sleep(0.05)
        rec["line"].append(_axv(el, want, t0))
    now = str(ax.attr(el, "AXValue") or "")
    if now == want:
        _last.pop(app, None)
        rec.update(end="晚一拍生效 → delivered"); _axtype_log(rec)
        return _result("辅助功能", "delivered", state={"value": want})
    blank = not re.sub(r"[\s\u200b\u200c\u200d\ufeff]", "", now)     # 空的富文本框读出来可能是换行 / 零宽字符
    if (now != old) if mode == "append" else not blank:    # 追加:框里得还是原来的字;替换:框得是空的(键盘清不掉旧字)
        _last.pop(app, None)
        rec.update(end="框里有别的字 → failed", now_len=len(now), now_is_old=now == old); _axtype_log(rec)
        return _result("辅助功能", "failed", "这个框里现在是「%s」,跟要写的对不上;SeeU 没再往里补打(免得字叠在一起),"
                       "先 see 看看,需要的话请用户清空这一格" % now[:40], state={"value": now})
    bk.type_to(_name(app), text, enter=False)
    time.sleep(0.5)
    got = str(ax.attr(el, "AXValue") or "")
    _last.pop(app, None)
    ok = text in got
    rec.update(end="键盘补打 → " + ("delivered" if ok else "ineffective"), got_len=len(got), got_is_want=got == want)
    rec["line"].append(_axv(el, want, t0)); _axtype_log(rec)
    return _result("辅助功能", "delivered" if ok else "ineffective", None if ok else "打完读回没看到这段字",
                   state={"value": got})


def _ax_tabs(app):
    ax, el = _ax_app(app)
    out = []
    for w in _ax_windows(ax, el)[:1]:
        stack = [(w, 0)]
        while stack:
            e, d = stack.pop()
            if ax.attr(e, "AXRole") == "AXRadioButton" and ax.attr(e, "AXSubrole") in (None, "AXTabButton") \
                    and ax.attr(e, "AXParent") is not None and ax.attr(ax.attr(e, "AXParent"), "AXRole") == "AXTabGroup":
                out.append(dict(title=str(ax.attr(e, "AXTitle") or ""), active=bool(ax.attr(e, "AXValue"))))
            if d < 12 and ax.attr(e, "AXRole") != "AXWebArea":
                stack.extend((c, d + 1) for c in ax.attr(e, "AXChildren") or [])
    return out


# 多任务调度:网页里打字会碰浏览器的焦点,同一个浏览器一次一个任务打(点、滚动走网页脚本,不用排)。
try:
    from seeu import sched as _sched
    type = _sched.scheduled("web_type")(type)            # noqa: A001
except Exception:   # noqa: BLE001
    pass


# Windows / Linux 上 seeu.web.open / see / read / tabs / tap / type / scroll(+ close_tab)换成跟 Mac 同参数、
# 同返回的统一写法,实际转给 SeeU 自己的隐形 Chrome(见 web/winlinux.py)。win/web.py、linux/web.py 借用的
# describe、_items、_recheck… 这些小工具不动(它们不调上面这几个公开函数)。
import sys as _sys
if _sys.platform == "win32" or _sys.platform.startswith("linux"):
    from seeu.web import winlinux as _wl
    for _n in _wl.EXPORTS:
        globals()[_n] = getattr(_wl, _n)
