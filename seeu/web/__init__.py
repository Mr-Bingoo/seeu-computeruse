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
import threading
import time

from seeu import isee
from seeu.web import aejs
from seeu import apps as _apps     # App 名单集中在一处

DIR = os.path.expanduser("~/.seeu/seeu_web")   # 不跟 SEEU_HOME:中转程序是浏览器拉起的,读不到用户的环境变量,三处要对得上就都写死
CHROMIUM = _apps.WEB_CHROMIUM      # 名单在 seeu/apps.py
OTHERS = _apps.WEB_OTHERS      # 名单在 seeu/apps.py
PLUGIN_MORE = _apps.WEB_PLUGIN_MORE      # 不是 Chrome 内核、也有插件的(火狐)
APP_NAME = {"Chrome": "Google Chrome"}
PRIVACY = "插件不联网,只和本机 SeeU 通信,只碰你允许过的网站,代码公开"
# 插件(extension/manifest.json 的 version)改了就跟着升这里。开发者模式加载的插件不会自己更新,
# 插件发来的版本比这个旧 → 提醒用户去扩展程序页重新载入(插件版 SeeU 启动时已把新文件抄到固定文件夹)
PLUGIN_MIN = "0.3.7"
PLUGIN_NO_CODE = "0.2.4"      # 0.2.5 起插件代码自带编号;没带 = 实际跑的最新也就是这一版(manifest 报得再新也不算)
PLUGIN_HELLO_WAIT_S = 10      # 中转程序起来后等插件报版本号的时间,这之内没报不算旧
OLD_PLUGIN = "插件是旧版({v}),自动换新没成功,请在 chrome://extensions 里点 SeeU 浏览器助手的「重新载入」"
OLD_PLUGIN_FOX = "火狐插件是旧版({v}),请重新装一遍(跟 AI 说「装 SeeU 的火狐插件」)"


def _ver(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return ()


def _real_ver(info):
    """插件实际在跑的版本。浏览器启动时 manifest 是新的、代码还是缓存里旧的,这时报的 version 不可信,看代码自带的编号 code。"""
    v, c = info.get("version"), info.get("code")
    if not v:
        return v
    if c:
        return str(c)
    return PLUGIN_NO_CODE if _ver(v) > _ver(PLUGIN_NO_CODE) else v


def _pkey(app):
    """有 SeeU 插件的浏览器 → 中转程序 socket 的名字;没有插件的 → None。"""
    n = _name(app)
    return CHROMIUM.get(n) or PLUGIN_MORE.get(n)


def plugin_old(info):
    """插件在线但比 PLUGIN_MIN 旧:返回给用户看的一句提醒;不旧 / 不在线返回 None。"""
    if not info:
        return None
    v = info.get("version")
    msg = OLD_PLUGIN_FOX if info.get("browser") == "firefox" else OLD_PLUGIN
    if not v:
        # 没报版本:很老的插件根本不报 → 提醒;但中转程序刚起来、新插件还没来得及报的那几秒不算
        t = info.get("started_at")
        try:
            fresh = t is not None and time.time() - float(t) < PLUGIN_HELLO_WAIT_S
        except (TypeError, ValueError):
            fresh = False
        return None if fresh else msg.format(v="?")
    return msg.format(v=v) if _ver(v) < _ver(PLUGIN_MIN) else None
SUGGEST = "辅助功能做不到这一步。"      # 老名字留着(外面可能引用);怎么办见 unlock()
PLUGIN_GAIN = "能读后台标签页、选网页下拉框、填新式网页表单"
BLOCKED_NOTE = "这一页浏览器不许任何插件碰(扩展商店、浏览器设置页等),已换别的路继续"
FREE_NOTE = "I See:插件没允许这个网站,已换别的路继续"
STEP = {"see": "读网页", "read": "读网页", "tap": "点击", "context": "右键", "hover": "悬停", "type": "打字", "insert_image": "插图片", "check": "勾选", "select": "选下拉框",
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


BUNDLES = _apps.WEB_BROWSER_BUNDLES      # 名单在 seeu/apps.py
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
    return dict(route="调试端口", items=_items(r), _xf=r.get("crossFrames"), text=r["text"], url=r["url"], title=r["title"],
                _cut=bool(r.get("clickableCut")), tab=dict(id=p["id"], title=p.get("title", ""), url=p.get("url", ""), active=tab is None))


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


# 定下「插件也要像主程序一样自动更新」:插件是开发者模式从本机文件夹加载的,主程序更新时那个文件夹里的
#   插件文件已经换成新版,只差 Chrome 重新载入。插件报上来的版本比 PLUGIN_MIN 旧 → 叫它自己重新载入一次(插件一直有
#   reload 命令,线上 0.1.2 也有),等它重连;还是旧的(比如当初是从别的文件夹装的)就不再反复试,照旧提醒用户去点。
PLUGIN_RELOAD_WAIT_S = 12.0      # 叫插件重新载入后,等它带着新版本号重连的上限
PLUGIN_RELOAD_RETRY_S = 6 * 3600  # 同一个旧版本试过一次没换成,这么久之内不再试
RELOAD_STATE = os.path.join(DIR, "plugin_reload.json")


def plugin_ready(app):
    """插件 + 中转程序都在线就返回状态 dict,否则 None。插件旧了先自动重新载入一次(见上)。"""
    info = _plugin_info(app)
    if info and info.get("version") and _ver(info["version"]) < _ver(PLUGIN_MIN) and info.get("browser") != "firefox":      # 火狐重新载入还是原来那一版,换不了新
        info = _auto_reload(app, info)
    return info


def _reload_state():
    try:
        with builtins.open(RELOAD_STATE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:   # noqa: BLE001
        return {}


def _auto_reload(app, info):
    """叫旧插件自己重新载入、等它带新版本重连。返回之后的状态 dict(没连回来 = None);试过没换成的返回原来的(照旧提醒)。"""
    key = CHROMIUM.get(_name(app))
    v0 = str(info.get("version"))
    st = _reload_state()
    last = st.get(key) if isinstance(st.get(key), dict) else {}
    try:
        recent = last.get("from") == v0 and time.time() - float(last.get("t") or 0) < PLUGIN_RELOAD_RETRY_S
    except (TypeError, ValueError):
        recent = False
    if recent:
        return info
    try:
        import fcntl
        os.makedirs(DIR, exist_ok=True)
        with builtins.open(RELOAD_STATE + ".lock", "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)     # 几个 SeeU 进程同时发现旧插件:只让一个去叫重载
            st = _reload_state()
            last = st.get(key) if isinstance(st.get(key), dict) else {}
            try:
                if last.get("from") == v0 and time.time() - float(last.get("t") or 0) < PLUGIN_RELOAD_RETRY_S:
                    return info               # 别的进程刚试过
            except (TypeError, ValueError):
                pass
            st[key] = {"from": v0, "to": PLUGIN_MIN, "t": time.time()}
            with builtins.open(RELOAD_STATE + ".tmp", "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False)
            os.replace(RELOAD_STATE + ".tmp", RELOAD_STATE)
    except OSError:
        return info                       # 记不下「试过了」就不试(免得每次都重载)
    try:
        call(app, "reload", timeout=5)
    except Exception:   # noqa: BLE001 —— 插件没回话 / 连接断了:不换,照旧用(提醒用户)
        return info
    t0 = time.time()
    while time.time() - t0 < PLUGIN_RELOAD_WAIT_S:
        time.sleep(0.5)
        i2 = _plugin_info(app)
        if i2 and i2.get("version") and i2.get("pid") != info.get("pid"):
            if _ver(i2["version"]) >= _ver(PLUGIN_MIN):
                _last.pop(app, None)          # 插件重载后它记的编号没了,旧清单作废(要重新 see)
                st2 = _reload_state()          # 写前重读(别盖掉别的浏览器那一项),原子写
                st2[key] = dict(st[key], ok=i2["version"])
                try:
                    with builtins.open(RELOAD_STATE + ".tmp", "w", encoding="utf-8") as f:
                        json.dump(st2, f, ensure_ascii=False)
                    os.replace(RELOAD_STATE + ".tmp", RELOAD_STATE)
                except OSError:
                    pass
            return i2
    return _plugin_info(app)


def _plugin_info(app):
    """插件 + 中转程序都在线就返回状态 dict,否则 None(不做自动更新)。"""
    key = _pkey(app)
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
    info["version"] = _real_ver(info)
    return info


def call(app, cmd, timeout=30, **args):
    key = _pkey(app)
    if not key:
        raise WebError(f"{app} 不支持插件", "no_plugin")
    act = args.get("action") if cmd == "act" else None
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
        rep = json.loads(buf.decode() or "{}")
    except (OSError, ValueError) as ex:      # 发出去以后没等到回话(原来直接抛系统错误,外面接不住)
        raise _sent(WebError("插件没回话", "timeout" if isinstance(ex, socket.timeout) else "error"), act) from ex
    finally:
        s.close()
    if not rep.get("ok"):
        raise _sent(WebError(_defang(rep.get("error"), 400) or "插件没回话", rep.get("code") or "error"), act)   # 插件报错里可能有网页的字
    _acted(act)
    return rep.get("result")


# 点击 / 打字已经发给网页、回话却没等到(点完弹了提示框、网页卡住、页面跳走)→ 原来报 failed「再试」,AI 就做两遍。
#   会改东西的动作:发出去以后才出的错记上 sent,外面一律报 unverified;已经做成、后面读结果时才出的错同理(_DID)。
DOES = ("click", "check", "select", "type", "ed_commit", "context", "hover", "scroll", "grid_put", "grid_paste", "grid_key", "img_paste")
SENT_CODES = ("timeout", "error", "script", "page")      # 这几种说不准做没做;别的错误码都是动手之前就拦下的
_DID = threading.local()


def _sent(ex, action):
    """出错的这个动作可能已经做了 → 在错误上记 sent。unsent:调试端口那条路自己分得清发没发出去(没发 = True)。"""
    if action in DOES + ("ed_del",):
        un = getattr(ex, "unsent", None)
        ex.sent = not un and getattr(ex, "code", None) in SENT_CODES + (("no_app",) if un is False else ())
    return ex


def _acted(action):
    if action in DOES:
        _DID.on = True


SENT_NOTE = "发给网页了,但没等到回话({why}),不知道做成没有。网页可能弹了提示框在等人点,也可能卡住或换了页面。先 see 看一眼,别直接再做一次(可能会做两遍)"
DID_NOTE = "已经做了,但做完读不到网页({why}),没法核实。先 see 看一眼,别直接再做一次"


def sent_note(ex):
    """这个错出在动作已经发出去 / 做完以后 → 给 AI 的一句话(外面报 unverified);明确没做 → None。三系统共用。"""
    sent, code = getattr(ex, "sent", False), getattr(ex, "code", "error")
    if not (sent or getattr(_DID, "on", False) and code != "cleared"):
        return None
    why = _defang(str(ex), 160)
    if code == "cleared":
        return _defang(str(ex), 300) + "。先 see 核对"
    return (SENT_NOTE if sent else DID_NOTE).format(why=why)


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
    """这一步辅助功能做不到时,开什么能做。返回一句话;Orion 这类没有增强路的照实说。"""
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
    if _pkey(app):
        parts = []
        if not plugin_ready(app):
            parts.append(f"装 SeeU 插件({PRIVACY};跟 AI 说一声它来装,也可以终端 python3 -m seeu.web.install{' firefox' if _pkey(app) == 'firefox' else ''})")
        if aejs.supported(n) and aejs.state(n) != "on":
            parts.append("打开 Chrome 开关:" + aejs.howto(n))
        elif aejs.supported(n) and url and not aejs.is_allowed(url) and not isee.active():
            parts.append(allow_how(aejs.origin(url)))
        return ";或".join(parts) or None   # 只剩一条时别以「或」开头
    return f"{n} 只能走辅助功能;换 Safari 或 Chrome 打开这个网页能做"


def _explain(ex, step, app):
    """失败说清三件事:卡在哪一步、为什么、怎么办。"""
    code = getattr(ex, "code", "error")
    todo = {
        "not_allowed": f"在这个网页上点浏览器右上角的 SeeU 图标,选「允许这个网站」({PRIVACY}),或开 I See 模式"
                       "(用命令加进名单的网站,浏览器也要在这里点一次才放行)",
        "blocked_page": "把这个标签页切到前面,SeeU 会改用辅助功能读",
        "not_found": "先 see 看看页面上现在有什么,换个名字或编号",
        "stale": "页面变了,重新 see 一次再按新编号操作",
        "refused": "这一步请你自己来",
        "timeout": "等页面加载完再试,或者网速慢多等一会",
        "no_app": "先打开这个浏览器",
        "busy": "等那个任务做完再来,或者你自己点",
        "covered": "先处理盖在上面的东西(弹框、菜单),再 see 一次按新编号点",
        "page_stuck": "看看网页是不是弹了提示框在等人点(请用户点掉),或者等它反应过来,再 see 一次",
        "cleared": "先 see 核对;要找回旧字,请用户在网页里按撤销,或把旧字写回去",
        "bad_list": "打开名单文件改好,或删掉它再重新允许网站(SeeU 没动它,原来的名单还在)",
    }.get(code)
    if code == "has_content":            # 话里已经说清怎么办
        return str(ex)
    if todo is None and code == "not_allowed_ae" and _cdp(app):     # SeeU 专用那份(调试端口):只差名单
        import re as _re
        o = _re.search(r"((?:https?|file)://[^)\s)]*)", str(ex))
        todo = allow_how(o.group(1) if o else None) + ",或开 I See 模式"
    if todo is None:     # 读不到 / 做不到 / 不支持:说开什么能做;都不行就只能人来
        u = unlock(app, ((_last.get(app) or {}).get("url")))
        if u:
            todo = u + "。都不开的话,这一步只能你自己来。"
        elif (_last.get(app) or {}).get("note"):
            todo = "浏览器不许插件碰这一页,别的路也做不到,这一步只能你自己点。"
        else:
            todo = "这一步 SeeU 做不了,只能你自己点。"
    why = {"not_allowed": "这个网站还没在 SeeU 插件的允许名单里"}.get(code) or str(ex).split("。建议换成")[0].rstrip("。")
    old = plugin_old(_plugin_info(app)) if _pkey(app) else None
    if old:                              # 插件太旧时先提醒重新载入
        todo = old + ";" + todo
    return f"卡在:{step}。原因:{why}。怎么办:{todo}"


# ---------------------------------------------------------------- 看

CUT_NOTE = "页面上的东西太多,清单没收全(先给看得见的);要点的不在清单里时,先滚到它附近再看一次"


UNDRAWN_NOTE = ("这一页的表格 / 正文画布还没画出来(浏览器藏着,它要真显示出来才画),清单里没有它、也点不到。"
                "请用户把这个浏览器窗口露出来看一眼(露一下就行,之后藏着也能用),再 see 一次;加记录可以先用「添加记录」的卡片")
XFRAME_NOTE = ("页面里还有 {n} 个别的网站嵌进来的小网页(比如广告、登录框),浏览器不让 SeeU 读里面;"
               "要操作里面的东西请用户自己来")


def _items(r):
    items = []
    for it in r["items"]:
        d = dict(id=it["i"] + 1, role=it["role"], text=it.get("name", ""), rect=it["rect"], inView=it["inView"])
        for k in ("value", "checked", "disabled", "href", "options", "secret", "hint", "frame", "pressed", "nameBox"):
            if k in it:
                d[k] = it[k]
        items.append(d)
    return items


def _no_script(ex):
    """浏览器自己不许插件碰这一页(扩展商店、设置页)。最后那句是火狐的说法。"""
    return any(k in str(ex) for k in ("cannot be scripted", "Cannot access", "Missing host permission"))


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
            out = dict(route="插件", items=_items(r), _xf=r.get("crossFrames"), text=r["text"], url=r["url"], title=r["title"], tab=r["tab"])
            out["_undrawn"], out["_cut"] = bool(r.get("undrawn")), bool(r.get("clickableCut"))
        except WebError as ex:
            # Chrome 不许任何插件碰的页面(应用商店、chrome:// 设置页等,应用商店)→ 换下一条路
            blocked = _no_script(ex)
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
                out = dict(route="开关", items=_items(r), _xf=r.get("crossFrames"), text=r["text"], url=r["url"], title=r["title"],
                           tab=dict(id=t["id"], title=t["title"], url=t["url"], active=t["active"]))
                out["_undrawn"], out["_cut"] = bool(r.get("undrawn")), bool(r.get("clickableCut"))       # 原来只有插件那条路告诉 AI
                if tab is not None:
                    out["asked_tab"] = str(tab)     # AI 下一步可能带原编号来(_same_tab 两个都认)
                # 原编号那条也记成现在的网址 / 标签数(网页正常跳转后原编号还找得回)
                aejs.seen_ok(n, t, asked=None if tab is None else str(tab))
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
    xf = out.pop("_xf", None)
    if xf:                          # 别的网站嵌进来的小网页(跨域 iframe)读不到里面
        note = (note + ";" if note else "") + XFRAME_NOTE.format(n=xf)
    if out.pop("_undrawn", False):
        note = (note + ";" if note else "") + UNDRAWN_NOTE
    if out.pop("_cut", False):      # 页面太大,「只是手型的字」那一轮限时没扫完(真控件不受影响)
        note = (note + ";" if note else "") + CUT_NOTE
    if note:
        out["note"] = note
    _last[app] = out
    _recent[app] = (out.get("tab") or {}).get("id")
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


NAME_BOX_HINT = " (跳格子 : 写 B2 或 A1:C3 再对它按 return / write a cell or range, then press return on it to jump)"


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
        if it.get("pressed"):          # 工具栏按钮(加粗这类)现在是按下的状态
            extra += " [已按下 / pressed]"
        if it.get("nameBox"):
            extra += NAME_BOX_HINT
        if it.get("frame"):            # 在同一网站嵌进页面的小网页里(按编号照样能点、能写)
            extra += " [嵌入页]"
        lines.append(f"{it['id']:>3}. {it['role']:<14} {it['text'][:50]}{extra}")
    return "\n".join(lines)


def read(app, tab=None):
    """整页文字(比价、看文案用)。tab 是开关那条路的编号("窗口:序号")就不走插件。"""
    _gate(app)
    if _cdp(app):
        return {k: v for k, v in see(app, tab=tab).items() if k in ("text", "url", "title")}
    if plugin_ready(app) and not _ae_tab(tab):
        try:
            r = call(app, "read", tab=tab)
            if tab not in (None, ""):
                _recent[app] = tab
            return r
        except WebError as ex:
            if not _no_script(ex):
                raise
    return {k: v for k, v in see(app, tab=tab).items() if k in ("text", "url", "title")}


BODY_POLL = (0.3, 0.4, 0.6, 0.8, 1.0)      # 编辑器把内容写进临时容器常慢半拍:隔多久取一次,连着两次一样就算齐了
WHOLE_TAIL = re.compile(r"\n\t+\r?\n?$|(?:\r?\n[\t ]*){3,}$")      # 末尾是空行空格子 = 选的是整张(只选一片不会带上空的),不用再读
BODY_WAIT_MORE = 5                         # 编辑器说「还在选」时最多再等这么多秒
BODY_MAX = 60000
BODY_CUT = "(内容太长,只给了前 {n} 个字,一共 {total} 个)"
BODY_NONE = ("这一页没有能整份读的画布正文(不是画布做的表格 / 文档,或编辑器没打开)。普通网页直接读整页文字就行")
BODY_TAP = "光标不在画布正文里,读不了。先 see 一次,点一下清单里的画布正文(canvas),再读"
BODY_COVERED = "画布正文现在被别的东西盖着(弹框、菜单这类),或光标不在里面,读不了。先处理盖着的东西,点一下画布正文,再读"
BODY_ROUTE = "读画布正文要走浏览器开关(Safari)或插件那条路,现在走的是辅助功能,读不了"
BODY_EMPTY = "读了,但编辑器没给出内容(可能是空的,也可能这个编辑器不让复制)。先 see 看一眼"
BODY_NOT_READY = "没读成:表格一直没选好(可能还在加载)。等几秒再读一次"
BODY_UNSURE = "可能没读全:这个表格没按整张选中,读到的也许只是光标附近那一片。先 see 核对"
BODY_MOVED = "读的时候光标挪过了:接着写之前先重新点一下要写的地方(表格重新选格子)"
BODY_STUCK = "读完没能取消全选,现在打字会盖掉整篇:先点一下正文(或按一下方向键)再做别的"
BODY_USER_BUSY = "先没读:这个浏览器就在最前面,你几秒内还在用键盘鼠标。读整份要全选一下,这时打字会盖掉整篇;等用户停手几秒再读(只读选中的不受影响)"
SEL_NONE = "光标不在画布编辑器里,没有选中的内容可读。先点一下画布正文,或改成读整份(part = body)"


def _trim_grid(t):
    """整张表后面常带一大片空格子:去掉每行末尾的空格子和最后的空行,中间的空行留着(行号要对得上)。"""
    ls = [x.rstrip("\t ") for x in str(t or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while ls and not ls[-1].strip():
        ls.pop()
    return "\n".join(ls)


def _copy_body(act, whole=True, info=None):
    """读画布正文(见 _copy_once)。读整份时多读一遍:表格里数据隔着空行 / 空列时,⌘A 第一下常只选光标所在的那一片,再按一下才是
    整张(谷歌表格是来回切,不能一律按两下)→ 按一下、按两下各读一份(不够再来一份),要内容多的那份(原来只读回一片还不吭声)。"""
    info = {} if info is None else info
    t = _copy_once(act, whole, info)
    if not whole or t is None or info.get("exact") or info.get("wait") or info.get("stuck"):
        return t
    busy = info.get("busy")
    for how in ("again", True):
        # 第二遍比第一遍少 = 这一下切回「一片」了(读完光标会右移一格,起点变了)→ 再按一下读第三遍,三种起点都能碰上整张
        if busy and busy():                  # 读的这几秒里用户回来打字了:不再全选
            info["unsure"] = True
            break
        i2 = {"max_empty": info["at"] + 1 if info.get("at") else None}      # 第一遍第几次取到字的,后几遍最多多等一次(空格子别白等满)
        try:
            t2 = _copy_once(act, how, i2)
        except Exception:   # noqa: BLE001 —— 没读成:前面读到的照给,说可能没读全
            t2 = None
        n, n2 = max(len(t), info.get("total") or 0), max(len(t2 or ""), i2.get("total") or 0)
        if i2.get("exact") or n2 > n:
            info["total"], info["unsure"] = i2.get("total"), bool(i2.get("unsure"))
            t = t2
        elif t2 is None or (t and not t2):   # 没读到东西:不知道前面那份是不是整张
            info["unsure"] = True
        else:
            info["unsure"] = bool(i2.get("unsure"))
        if i2.get("stuck"):
            info["stuck"] = True
            break
        if t2 is None or i2.get("exact") or n2 >= n:
            break
    return t


def _copy_once(act, whole=True, info=None):
    """让画布编辑器把内容「复制」进我们自己的临时容器再读出来(不碰用户的剪贴板)。三系统共用。
    act(动作, 编号或 -1, 值)。回文字;光标不在编辑器里回 None(不自动点画布:点一下可能勾上格子里的勾选框)。
    info(字典)带回:canvas = 页面上有几块画布、total = 原文多长、stuck = 选区没能收回来。"""
    info = {} if info is None else info
    started = False
    last, n = "", 0
    try:
        started = True                       # 回话超时时网页那边可能已经全选了 → 收尾照样要发
        st = act("copy_start", -1, whole if whole == "again" else bool(whole))
        if not st.get("editor"):
            started = False
            info["canvas"] = st.get("canvas") or 0
            if st.get("dialog"):
                info["dialog"] = _defang(str(st["dialog"]), 60)
            return None
        for w in BODY_POLL + (1.0,) * BODY_WAIT_MORE:
            time.sleep(w)
            g = act("copy_get", -1, None)
            info["wait"] = bool(g.get("wait"))
            if g.get("wait"):                # WPS 表格的选中要等它自己选好,还没选好就接着等(有上限)
                continue
            info["unsure"], info["exact"] = bool(g.get("unsure")), bool(g.get("exact"))
            n += 1
            t = g.get("text") or ""
            info["total"] = g.get("total") or len(t)
            if t and not info.get("at"):
                info["at"] = n
            if t and t == last or n >= len(BODY_POLL) or not t and info.get("max_empty") and n >= info["max_empty"]:
                last = t or last
                break
            last = t or last
    finally:
        if started:
            for k in range(2):
                try:
                    if whole and act("copy_end", -1, None).get("collapsed") is False:
                        info["stuck"] = True
                    elif not whole:
                        act("copy_end", -1, None)
                    break
                except Exception:   # noqa: BLE001
                    if k:
                        info["stuck"] = bool(whole)
                    time.sleep(0.5)
    info["exact"] = info.get("exact") or bool(WHOLE_TAIL.search(last))
    return _trim_grid(last)


BODY_DIALOG = "没读:网页上开着一个框(「{text}」),开着时表格不理全选、读出来会不全。先 see,把那个框关掉(点它的关闭或确定),再读"


def _body_text(t, whole, info=None):
    """→ (给 AI 的文字, 说明)。"""
    info = info or {}
    if t is None and info.get("dialog"):
        return "", BODY_DIALOG.format(text=info["dialog"])
    if t is None:
        return "", (BODY_NONE if not info.get("canvas") else BODY_TAP if info.get("listed") else BODY_COVERED) if whole else SEL_NONE
    t = t.replace("\x0b", "\n")              # 文字文档的软换行(腾讯、谷歌是竖向制表符):不换的话几行连成一串
    tail = [BODY_STUCK] if info.get("stuck") else [BODY_MOVED] if whole else []
    if not t:
        return "", ";".join([BODY_NOT_READY if info.get("wait") else BODY_EMPTY] + tail)
    if info.get("unsure"):
        tail.insert(0, BODY_UNSURE)
    if len(t) > BODY_MAX or (info.get("total") or 0) > 400000:
        tail.insert(0, BODY_CUT.format(n=min(len(t), BODY_MAX), total=max(len(t), info.get("total") or 0)))
        t = t[:BODY_MAX]
    return t, ";".join(tail) or None


def user_busy(app, secs=None):
    """浏览器就在最前面、用户几秒内还在动键盘鼠标(Mac)。读不出来当没有。secs:多少秒内算在用(不给 = 打字那一档)。"""
    try:
        from seeu_lib import mac_input as _mi, input_guard as _ig
        from seeu.ax import local_name as _ln
        nm = _name(app)
        return (_mi.frontmost_name() or "") in (nm, _ln(nm)) and bool(_ig.user_active(WEB_KEYS_USER_IDLE_S if secs is None else secs)[0])
    except Exception:   # noqa: BLE001
        return False


def read_body(app, tab=None, whole=True):
    """画布做的表格 / 文档:读整份内容(whole=True,格子之间是制表符)或现在选中的那片(False)。回 {text, url, title, note}。
    用户正在这个浏览器里打字时不读整份(要全选一下)→ 回 outcome = refused、code = user_busy。"""
    if whole and not _cdp(app) and user_busy(app):
        return dict(outcome="refused", code="user_busy", reason=BODY_USER_BUSY, text="")
    cur = see(app, tab=tab)
    rt = cur.get("route")
    base = dict(url=cur.get("url"), title=cur.get("title"))
    if rt not in ("插件", "开关", "调试端口"):
        return dict(base, text="", note=BODY_ROUTE)
    tid = cur["tab"]["id"]
    info = dict(listed=any(x.get("role") == "canvas" for x in cur["items"]), busy=None if _cdp(app) else lambda: user_busy(app))

    def act(a, i, v):
        return call(app, "act", tab=tid, i=i, action=a, value=v) if rt == "插件" else _ae_act(app, cur, None, a, v)
    try:
        t = _copy_body(act, whole, info)
    finally:
        _last.pop(app, None)             # 动过选区:清单作废
        if info.get("stuck"):
            stuck_set(app, cur.get("url"))
    if whole and t is not None and not info.get("stuck"):      # 真读到编辑器、也收回来了才清(没有画布的页面读一次不算)
        stuck_clear(app, url=cur.get("url"))
    txt, note = _body_text(t, whole, info)
    return dict(base, text=txt, note=note)


def _no_hash(url):
    return str(url or "").split("#", 1)[0]


def stuck_set(app, url):
    """记下:这个浏览器的这一页全选着没收回来。按网址记(Safari 的标签编号会随标签挪动变)。"""
    d = SEL_STUCK.get(_name(app))
    d = d if isinstance(d, dict) else {}
    d[_no_hash(url)] = time.time()
    SEL_STUCK[_name(app)] = d


def stuck_clear(app, tab=None, url=None):
    """选区真收回来了:清掉那一页的记录。不给 url = 指定的标签(没给 = 当前显示的);读不出是哪一页 → 全清(按键已经进了当前那页)。"""
    d = SEL_STUCK.get(_name(app))
    if not isinstance(d, dict):
        return
    us = {_no_hash(url)} if url is not None else _stuck_urls(app, tab)
    if us is None:
        d.clear()
    else:
        for u in us:
            d.pop(u, None)
    if not d:
        SEL_STUCK.pop(_name(app), None)


def _stuck_urls(app, tab=None):
    """指定标签(没给 = 各窗口当前显示的标签)现在的网址;读不出 → None。"""
    try:
        if _cdp(app) or plugin_ready(app):
            ts = tabs(app).get("tabs") or []
            hit = [t for t in ts if (str(t.get("id")) == str(tab) if tab not in (None, "") else t.get("active"))]
        elif tab not in (None, ""):
            hit = [aejs.find_tab(_name(app), tab)]
        else:                                # 不走 tabs():那个会把编号重新记成「刚给过 AI 的」
            hit = [t for t in aejs.tabs(_name(app)) if t.get("active")]
        return {_no_hash(t.get("url")) for t in hit if t.get("url")} or None
    except Exception:   # noqa: BLE001
        return None


def sel_stuck(key, tab=None):
    """读整份后选区没收回来 → True(不带编号打字会盖掉整篇)。key:浏览器名(Mac,再看是不是那一页)或标签编号(隐形浏览器)。
    读不出现在是哪一页 → 当还全选着(宁可不打)。"""
    now = time.time()
    v = SEL_STUCK.get(str(key))
    if v is None and isinstance(key, str):
        v = SEL_STUCK.get(_name(key))
    if not isinstance(v, dict):
        return now - (v or 0) < SEL_STUCK_S
    live = {u for u, t in v.items() if now - t < SEL_STUCK_S}
    if not live:
        return False
    us = _stuck_urls(key, tab)
    return us is None or bool(us & live)


def stuck_key(key, name, mods=(), tab=None, safety=None):
    """全选没收回来时按键:会改内容的键(删除、回车、字母、粘贴…)→ True(别按)。safety:各平台自己的规则(Ctrl+V 在 Mac 上只是翻页)。"""
    if not sel_stuck(key, tab):
        return False
    if safety is None:
        from seeu import safety
    return bool(safety.key_enters(name, mods))


def stuck_moved(key, name, mods=(), tab=None, outcome="unverified", safety=None):
    """键真发出去以后叫:方向键这类 → 选区收回来了,清掉记录(没发出去的不清)。"""
    if outcome not in ("delivered", "unverified") or not SEL_STUCK:
        return
    if safety is None:
        from seeu import safety
    if safety.norm_key(name) in ("left", "right", "up", "down", "home", "end", "pageup", "pagedown") and not safety.norm_mods(mods):
        if isinstance(SEL_STUCK.get(str(key)), (int, float)):
            SEL_STUCK.pop(str(key), None)
        elif isinstance(key, str):
            stuck_clear(key, tab)


def focus_secret(app, tab=None):
    """开关那条路:网页里现在有光标的框是不是密码框 / 银行卡框这类(同调试端口那条路的检查)。是 → 叫法;不是 → "";查不出 → None。"""
    try:
        from seeu import cdp
        k = aejs.page(_name(app), "pageAct", [-1, "focus_kind", None, "replace"], tab).get("kind")      # 词表全的那份
        if k:
            return str(k)[:20]
        v = aejs.js(_name(app), cdp._SECRET_JS, tab)      # 别的网站嵌进来的登录 / 支付框
        v = str(v if v is not None else "").strip()
        return "" if v in ("", "null", "undefined", "missing value", "false", "None") else v
    except Exception:   # noqa: BLE001
        return None


def awake(app, tab=None):
    """不带编号打字 / 按键前:页面藏着时先把动画帧接上(见 background.js awake)。只管 Safari 开关那条路;做不到就算了。"""
    try:
        if _cdp(app):                        # 调试端口:只为认出光标在不在表格的名称框里(跳格子用)
            act = _pager(app, tab)
            return _nb_info(act("awake") if act else None)
        if plugin_ready(app):                # 插件那条路:看不见的网页接上动画帧,再补「获得焦点」的通知(见 background.js refocus)
            # 没给 tab 就不自己挑:交给插件用「最近用的那个窗口」的当前页,跟 see 同一页(开着几个窗口时,清单里第一个 active 常是别的窗口)
            tid = None if tab in (None, "") else int(tab)
            st = call(app, "act", tab=tid, i=-1, action="awake", value="keys")
            un = {"unshown": True} if isinstance(st, dict) and st.get("unshown") else {}
            return dict(_nb_info(st) or {}, **un) or True
        if not _ae_on(app):
            return False
        n = _name(app)
        t = aejs.find_tab(n, tab if tab not in (None, "") else None)
        if not isee.active() and not aejs.is_allowed(t.get("url") or ""):
            return False
        st = aejs.page(n, "pageAct", [-1, "awake", None, "replace"], t["id"])
        return _nb_info(st) or True
    except Exception:   # noqa: BLE001
        return False


def _nb_info(st):
    """网页回的 awake:光标在表格的名称框里 → {nb, at(框里写的地址)};不在 → False。"""
    if not (isinstance(st, dict) and st.get("nb")):
        return False
    return dict({"nb": True}, **({"at": str(st["at"])[:40]} if st.get("at") else {}))


# ---------------------------------------------------------------- :网页表格(跳格子、一次写几行几列)

TAB_UNSHOWN = ("没做:这个标签页是浏览器在别的桌面(或被藏着)时新开的,窗口还没真显示过它,按键送不进去。"
               "请用户把浏览器露出来、看一眼这个标签页(露一下就行,之后在后台也能用),再接着做")


def unshown(aw):
    return isinstance(aw, dict) and bool(aw.get("unshown"))


GRID_JUMPED = "已按名称框跳过去,光标也回到表格里了:接着不带编号打字就写在那一格(选了一片就从左上角那格写起)"
GRID_NB_LOST = "没按:光标没进名称框(页面可能刚打开还没准备好,有引导框挡着,或者正选着图片 / 图表),这时按回车会落到表格里、后面写错格子。正选着图片 / 图表的先按一下 escape;再 see 一次,重新往名称框写地址,再按"
GRID_NOT_JUMPED = "回车按了,但光标还在名称框里,可能没跳成。先 see 看名称框里写的是哪一格,别直接打字"
GRID_LOST = "回车按了,但光标没回到表格里,现在打字会丢。先 see 看一眼,再决定点哪里"
GRID_ELSEWHERE = "回车按了,光标也回到表格里了,但名称框里现在是 {at},不是要去的 {want}(地址超出表格范围、或那里是合并的格子)。别直接打字,先 see 看一眼"
GRID_DIALOG = "回车按了,但网页弹了一个框(「{text}」),多半没跳成。先 see,把那个框关掉(点它的关闭或确定),再接着做"
GRID_UNSURE = "回车按了,光标也回到表格里了,但读不出现在选中的是哪一格。先 see 看名称框,对了再打字"
GRID_KEEP_TAB = "这一页不是浏览器现在显示的标签页:接着打字还要带上同一个 tab,不带会打进用户眼前那页"
GRID_PASTED = ("整片交给表格了(从现在选中的那一格起,往右往下铺开;制表符 = 下一列,换行 = 下一行;空着的格子,原来的字一般会被清掉;没动用户的剪贴板),写上没有网页里核对不了。"
               "用读网页的 part = body 读回来核对")
DOC_PASTED = "几行字一次交给编辑器了(从光标的位置起,一行一段;没动用户的剪贴板),写上没有网页里核对不了。用读网页的 part = body 读回来核对"
GRID_CELLS = ("一格一格打进去了(这个表格不收整片粘贴),格数 {n}。最后一行也按过回车了。空着的格子是跳过去的,原来有字的不会清掉。"
              "用读网页的 part = body 读回来核对")
GRID_OUT = "没打:光标现在不在表格的格子里(在名称框或空处),几行字会丢。先点一下画布正文,或用名称框跳到要写的格子,再打"
GRID_TOO_MANY = "没打:这个表格只能一格一格打,一次最多 {max} 格,这次有 {n} 格。分成几次打"
GRID_RANGE = "没打:现在选中的是一片({at}),这个表格只能一格一格打,在选中的一片里回车会绕回开头、盖掉刚写的。先用名称框跳到左上角那一格(只写一格的地址),再打;那里要是合并的格子,就一次只写一格"
GRID_RANGE_CUT = "没打:现在选中的是一片({at}),这个表格选着一片时写不全(多出来的行会丢,或在那一片里绕圈)。先用名称框跳到左上角那一格(只写一格的地址),再打"
GRID_SINGLE = "没打:这种智能表格一次只能写一格(整片写进去它会弹框、自己加列)。一格一格来:不带编号打一格的字,再按 return 往下,或按方向键换格子"
GRID_UNKNOWN = "没打:这一页是网页表格,但认不出它的名称框(左上角写着 A1 的小框),几行字照普通文字打会写乱格子。多半是刚打开、还没选过格子:先点一下画布正文,再 see 看名称框出来没有;还没有就一格一格打"
GRID_LAST = "最后一行按完回车,光标没到下一行(可能是表格的最后一行,也可能有一步没接住),读回来时重点看最后一行"
GRID_WRONG = "光标不在该写的那一格了(现在 {at},应该在 {want}),可能有键没接住,或者用户点了别的格子"
GRID_USER = "用户正在这个浏览器里操作"
GRID_STOPPED = "没打完,停在第 {n} 格(总格数 {total}):{why}。先读一下表格看写到哪了,接着写剩下的,别整片重打"
GRID_MAX = 60
GRID_NO_ENTER = "整片写进去已经算录入了,不用再按回车"
GRID_BACK_WAIT = (0.4, 0.5, 0.8)      # 跳格子后隔多久看一次光标落在哪(最多这几次)


def is_return(key, mods=()):
    from seeu import safety
    return safety.norm_key(key) in ("return", "enter") and not safety.norm_mods(mods)


def _pager(app, tab=None):
    """→ act(动作, 值):在这一页上跑网页动作(插件 / 开关 / 调试端口)。跑不了回 None。"""
    h = _cdp(app)
    if h:
        if tab in (None, ""):
            from seeu import cdp
            tab = cdp.find_page(h)["id"]
        cur = {"route": "调试端口", "tab": {"id": tab}}
    elif plugin_ready(app):
        if tab in (None, "") and not any(x.get("active") for x in call(app, "tabs").get("tabs") or []):
            return None
        tid = None if tab in (None, "") else int(tab)        # 没给 tab:插件自己取 see 看的那一页(见 awake)
        return lambda a, v=None: call(app, "act", tab=tid, i=-1, action=a, value=v)
    elif _ae_on(app):
        n = _name(app)
        cur = {"route": "开关", "tab": {"id": aejs.find_tab(n, tab if tab not in (None, "") else None)["id"]}}
    else:
        return None
    return lambda a, v=None: _ae_act(app, cur, None, a, v)


def grid_back_by(act, want=None):
    """在名称框里按完回车以后叫(三系统共用):光标落在空处就还给表格;want(按之前框里写的地址)有就核对真到了没有。→ 给 AI 的一句话。"""
    st = {}
    for w in GRID_BACK_WAIT:
        time.sleep(w)
        st = act("grid_back") or {}
        if not st.get("still"):
            break
    if st.get("dialog"):
        return GRID_DIALOG.format(text=_defang(str(st["dialog"]), 60))
    if st.get("still"):
        return GRID_NOT_JUMPED
    if not st.get("editable"):
        return GRID_LOST
    to = _cell(want)
    if not to:                               # 整列、自己起的名字:比不了是哪一格
        return GRID_UNSURE
    at = _at(act, lambda c, t: c == to)
    return GRID_JUMPED if _cell(at) == to else GRID_ELSEWHERE.format(at=at, want=str(want)[:40]) if at else GRID_UNSURE


def grid_back(app, tab=None, want=None):
    try:
        act = _pager(app, tab)
        return grid_back_by(act, want) if act else None
    except Exception:   # noqa: BLE001 —— 回车已经按了,别把这一步报成失败;光标在哪不知道要说
        return GRID_LOST


def _at(act, good):
    """名称框现在写的地址(慢半拍才变:等到 good(格子, 原文) 成立,次数有上限)。读不到 → ""。"""
    at = ""
    for w in (0,) + GRID_AT_WAIT:
        if w:
            time.sleep(w)
        at = str((act("grid_at") or {}).get("at") or "")
        if good(_cell(at), at):
            break
    return at


def _name_of(c):
    """(列号, 行号) → 「E5」。"""
    n, t = c[0], ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        t = chr(65 + r) + t
    return t + str(c[1])


def grid_rows(text):
    """「制表符隔列、换行隔行」→ [[格子…]…]。末尾多的一个换行不算一行。
    整段都按表格规则写好(引号成对、包着格子)且有格子里带换行 / 制表符 → 照规则拆,不然会拆错行。"""
    t = str(text).replace("\r\n", "\n").replace("\r", "\n")
    t = t[:-1] if t.endswith("\n") else t
    if '"' in t and re.fullmatch(TSV_OK, t):
        rows, cell = [[]], re.compile(r'("(?:[^"]|"")*"|[^\t\n]*)([\t\n]|$)')
        at = 0
        while True:
            m = cell.match(t, at)
            c = m.group(1)
            rows[-1].append(c[1:-1].replace('""', '"') if c.startswith('"') else c)
            if not m.group(2):
                break
            if m.group(2) == "\n":
                rows.append([])
            at = m.end()
        if any(re.search(r"[\t\n]", c) for r in rows for c in r):
            return rows
    return [r.split("\t") for r in t.split("\n")]


TSV_OK = r'(?:"(?:[^"]|"")*"|[^"\t\n][^\t\n]*|)(?:[\t\n](?:"(?:[^"]|"")*"|[^"\t\n][^\t\n]*|))*'      # 整段是不是按表格规则写的
GRID_CELL_NL = "没打:第 {n} 格里面有换行或制表符,这个表格只能一格一格打、打不进去。把那一格的换行去掉(或分成几格)再打"


def _cell(at):
    """「E5」「E5:G7」→ (列号, 行号),取左上角;认不出 → None。"""
    m = re.match(r"\s*\$?([A-Z]{1,3})\$?(\d{1,7})\s*(?::|$)", str(at or "").upper())
    if not m:
        return None
    c = 0
    for ch in m.group(1):
        c = c * 26 + ord(ch) - 64
    return c, int(m.group(2))


def _grid_home(act, press, col, row, width):
    """一行打完走到下一行以后:回到起始列(飞书只往下走、不回行首;别家会回)。看名称框认现在在哪。→ None = 到位;否则原因。"""
    ends = (col, col + width - 1)            # 回到行首,或停在这一行最后那一列;别的 = 中间有键没接住
    at = _cell(_at(act, lambda c, t: bool(c) and c[1] == row and c[0] in ends))
    if not at or at[1] != row:
        return "按完回车没走到下一行(要是先选了一片:回车会在那一片里绕圈,请用名称框跳到一格再写)"
    if at[0] not in ends:
        return "光标到了别的列"
    n = at[0] - col
    for _ in range(n):
        q = press("left") or {}
        if q.get("outcome") not in ("delivered", "unverified"):
            return q.get("reason") or "往回挪时按键没成"
    if n and _cell(_at(act, lambda c, t: c == (col, row))) != (col, row):
        return "没能回到起始列"
    return None


GRID_AT_WAIT = (0.1, 0.3, 0.5, 0.8)      # 名称框慢半拍才变:隔多久看一次


def grid_type_by(act, text, put, press, route=None, busy=None):
    """不带编号打字、字里带制表符或换行、光标在网页表格里 → 整片写进去(三系统共用)。不是表格 / 用不上 → None(照老路打)。
    act(动作, 值);put(字)、press(键名):一格一格打时用,回 SeeU 的结果。busy():用户是不是正在这个浏览器里操作(是就停)。
    一格一格打:每写一格之前都核对名称框,不在该写的那一格就停(键没接住、用户点了别处都会让后面整片写错)。"""
    if not re.search(r"[\t\r\n]", str(text)):
        return None
    try:
        st = act("grid_paste", paste_text(text)) or {}
    except (WebError, aejs.AEError) as ex:
        if getattr(ex, "code", None) in ("stale", "bad_action"):      # 老插件不认这个动作:照老路
            return None
        if getattr(ex, "code", None) in NOT_DONE or getattr(ex, "sent", None) is False:      # sent = False:一个字都没发出去
            raise
        return _result(route, "unverified", "发了整片粘贴,但没等到网页回话,不知道写上没有。先读一下表格,别直接重打(" + str(ex)[:80] + ")")
    if not st.get("grid"):
        return None
    if st.get("unknown"):
        return _result(route, "ineffective", GRID_UNKNOWN, code="not_found")
    if st.get("single"):
        return _result(route, "ineffective", GRID_SINGLE, code="bad_args")
    if st.get("range"):
        return _result(route, "ineffective", GRID_RANGE_CUT.format(at=str(st["range"])[:30]), code="bad_args")
    if st.get("out"):
        return _result(route, "ineffective", GRID_OUT, code="not_found")
    if st.get("pasted"):
        return _result(route, "unverified", DOC_PASTED if st.get("doc") else GRID_PASTED, how="粘贴事件")
    rows = grid_rows(text)
    total = sum(len(r) for r in rows)
    nl = next((k for k, c in enumerate((c for r in rows for c in r), 1) if re.search(r"[\t\n]", c)), None)
    if nl:
        return _result(route, "ineffective", GRID_CELL_NL.format(n=nl), code="bad_args")
    if total > GRID_MAX:
        return _result(route, "ineffective", GRID_TOO_MANY.format(max=GRID_MAX, n=total), code="bad_args")
    try:
        at = _at(act, lambda c, t: bool(c))
    except Exception:   # noqa: BLE001 —— 还没开始写
        at = ""
    start = _cell(at)
    if not start:
        return _result(route, "ineffective", GRID_OUT, code="not_found")
    if ":" in at:
        return _result(route, "ineffective", GRID_RANGE.format(at=at), code="bad_args")
    n, t0, note = 0, time.time(), None

    def stop(why, code=None, outcome="partial"):
        return _result(route, outcome, GRID_STOPPED.format(n=n, total=total, why=why), **({"code": code} if code else {}))

    def go(f, *a):
        """做一步 → None = 成了;否则 (原因, 代号, 结果)。"""
        try:
            q = f(*a) or {}
        except Exception as ex:   # noqa: BLE001
            q = dict(outcome="partial" if getattr(ex, "sent", False) else "failed", reason=str(ex)[:120])      # 键发出去了、没等到回话:可能写了一点
        return None if q.get("outcome") in ("delivered", "unverified") else (q.get("reason") or q.get("outcome"), q.get("code"), q.get("outcome") or "failed")
    for k, r in enumerate(rows):
        for c, cell in enumerate(r):
            if n and time.time() - t0 > GRID_TIME_S:
                return stop(GRID_LATE)
            if n and busy and busy():
                return stop(GRID_USER, "user_busy")
            bad = go(press, "tab") if c else None
            if bad:
                return stop(bad[0], bad[1])
            want = (start[0] + c, start[1] + k)
            try:
                now = _at(act, lambda x, t: x == want)
            except Exception as ex:   # noqa: BLE001
                return stop(str(ex)[:120], outcome="partial" if n else "failed")
            if _cell(now) != want or ":" in now:
                return stop(GRID_WRONG.format(at=now or "?", want=_name_of(want)), outcome="partial" if n else "ineffective")
            bad = go(put, cell) if cell else None
            if bad:
                return stop(bad[0], bad[1], "partial" if n else bad[2])
            n += 1
        # 最后一格空着(没在编辑)时回车可能是「进去编辑」→ 用 ↓ 往下走
        bad = go(press, "return" if r[-1] else "down")
        if bad:
            return stop(bad[0], bad[1])
        try:
            why = _grid_home(act, press, start[0], start[1] + k + 1, len(r))
        except Exception as ex:   # noqa: BLE001
            why = str(ex)[:120]
        if why and k + 1 < len(rows):
            return stop(why)
        note = GRID_LAST if why else None
    return _result(route, "unverified", GRID_CELLS.format(n=total), how="一格一格打", **({"note": note} if note else {}))


def paste_text(text):
    """整片粘贴的字。没有英文双引号 → 原样;有 → {raw 原样, quoted 照表格规则包好的}(各家认法不同,网页那头按网站挑)。
    格子以双引号开头、又不是成对包起来的(5 寸屏写成 "5)→ 包起来,不然后面的格子会并进来;本来就成对包好的不动。"""
    t = str(text).replace("\r\n", "\n").replace("\r", "\n")
    if '"' not in t:
        return t
    q = t
    if not re.fullmatch(TSV_OK, t):
        q = "\n".join("\t".join('"' + c.replace('"', '""') + '"' if c.startswith('"') else c for c in r.split("\t")) for r in t.split("\n"))
    return {"raw": t, "quoted": q}


GRID_PAGE_NO = "网页没接住在页面里写的字或按键"
GRID_LATE = "写得太久了,先停一下"
GRID_TIME_S = 45.0          # 一格一格打最多打这么久(再长 AI 客户端会等超时),每格前看一次,到点停下、报写到哪了


def page_keys(act):
    """在网页里面直接写字 / 按键(不发系统按键、不碰用户的键盘焦点)→ (put, press)。"""
    def do(a, v):
        ok = (act(a, v) or {}).get("ok")
        time.sleep(GRID_STEP_S)
        return dict(outcome="unverified") if ok else dict(outcome="failed", reason=GRID_PAGE_NO)
    return (lambda t: do("grid_put", t)), (lambda k: do("grid_key", k))


GRID_STEP_S = 0.12          # 两步之间让编辑器喘口气


def is_name_box(app, target):
    """按编号 / 名字指的是不是表格的名称框(看最近一次 see)。"""
    its = (_last.get(app) or {}).get("items") or []
    return any(x.get("nameBox") and (str(x.get("id")) == str(target) or x.get("text") == str(target)) for x in its)


def grid_return(app, tab=None, want=None):
    """光标在名称框里:在网页里面直接按回车跳过去。按出去了 → 结果(跳没跳到写在 note);网页明确没接住 → None(外面照老路按系统回车)。
    🔴 回车已经派出去、后面才出错的不能回 None:再按一下会进入编辑或往下走一格,接着打的字就写错格。"""
    try:
        act = _pager(app, tab)
    except Exception:   # noqa: BLE001
        return None
    if not act:
        return None
    k = None
    try:
        k = act("grid_key", "return") or {}
        if not k.get("ok"):
            return None
        note = grid_back_by(act, want)
    except Exception as ex:   # noqa: BLE001
        if k is None and getattr(ex, "code", None) in NOT_DONE + ("bad_action", "bad_args"):      # 明确没按
            return None
        note = GRID_LOST
    if note == GRID_NOT_JUMPED and not (k or {}).get("took", True):
        return None
    _last.pop(app, None)
    return _result(None, "delivered" if note == GRID_JUMPED else "unverified", None, note=note, how="网页里按键")


def grid_type(app, text, tab, put=None, press=None):
    """put / press 不给 = 在网页里面直接写(Mac 的插件 / 开关两条路)。"""
    if not re.search(r"[\t\r\n]", str(text)):
        return None
    from seeu import safety
    try:
        safety.check_text(text)
    except safety.Refused as ex:
        return _result(None, "refused", str(ex))
    try:
        act = _pager(app, tab)
    except Exception as ex:   # noqa: BLE001 —— 认不出是不是表格:别照老路打(表格里会倒着写、盖掉上面的格子)
        return _result(None, "failed", "没打:读不到网页,认不出光标在不在表格里(" + str(ex)[:80] + ")。先 see 一次再试", code=getattr(ex, "code", None) or "error")
    if act is None:
        return None
    _watch(app, STEP.get("type", "type"))
    if put is None:
        put, press = page_keys(act)
    try:
        r = grid_type_by(act, text, put, press, "调试端口" if _cdp(app) else "插件" if plugin_ready(app) else "开关", busy=None if _cdp(app) else lambda: user_busy(app))      # 专用那份跟用户自己的浏览器同名,分不出是谁在用:不查
    except (WebError, aejs.AEError) as ex:
        code = getattr(ex, "code", "error")
        r = _result(None, "refused" if code in ("refused", "not_allowed", "not_allowed_ae", "called_out") else "failed", str(ex), code=code)
    if r:
        isee.record(_name(app), "打字", r)
    return r


def cell_type(app, text, tab=None):
    """调试端口:光标在网页表格的格子里、打一格的字 → 在网页里面写。不在表格里 → None(照旧直接塞字)。"""
    from seeu import safety
    try:
        safety.check_text(text)
    except safety.Refused as ex:
        return _result("调试端口", "refused", str(ex), code="refused")
    try:
        act = _pager(app, tab)
    except (WebError, aejs.AEError) as ex:
        return _result("调试端口", "failed", "没打:读不到网页(" + _defang(str(ex), 80) + ")。先 see 一次再试", code=getattr(ex, "code", None) or "error")
    if not act:
        return None
    try:
        if not (act("grid_put", str(text)) or {}).get("ok"):
            return None
    except Exception as ex:   # noqa: BLE001 —— 字可能已经进去了就不再塞一遍:只有明确没写(上面 ok 为假)才照旧
        code = getattr(ex, "code", None)
        if code in NOT_DONE or getattr(ex, "sent", None) is False:      # 被拦下 / 明确没写:照实说,别说成「可能写上了」
            return _result("调试端口", "refused" if code in ("refused", "not_allowed", "not_allowed_ae", "called_out") else "failed", str(ex), code=code)
        return _result("调试端口", "unverified", GRID_CELL_MAYBE)
    _last.pop(app, None)
    return _result("调试端口", "unverified", None)


GRID_CELL_MAYBE = "写这一格时出了点问题,不知道写上没有。先读回来看,别直接重打"


# ---------------------------------------------------------------- :浏览器自己弹的权限框

PERM_TITLE = re.compile(r"^(?:https?://)?([\w.\-]+(?::\d+)?)\s*(?:wants to|想要|请求|要求)\s*[::]?$", re.I)
PERM_ASK = ("没做:浏览器弹了一个权限框(网站 {site},要的权限是 {what})。允许还是不允许由用户决定,SeeU 不代点:"
            "把这句话告诉用户,请用户在浏览器里点掉那个框,再接着做")


def perm_prompt(app, wins):
    """窗口里有没有浏览器弹的权限框(标题「某网站 wants to」)。有 → 给 AI 的一句话;没有 → None。"""
    w = next((m for m in (PERM_TITLE.match((x.get("name") or "").strip()) for x in wins) if m), None)
    if not w:
        return None
    return PERM_ASK.format(site=w.group(1), what=_perm_what(app) or "框里写着的那项")


def _perm_what(app):
    """权限框里写的是要什么(如「See text and images copied to the clipboard」)。读不到回空。"""
    try:
        from seeu import act as _act, ax
        for win in ax.attr(ax.app_element(_act._pid(_name(app)))[0], "AXWindows") or []:
            if not PERM_TITLE.match(str(ax.attr(win, "AXTitle") or "").strip()):
                continue
            stack, n = [win], 0
            while stack and n < 200:
                e = stack.pop(0)
                n += 1
                if ax.attr(e, "AXRole") == "AXStaticText":
                    t = str(ax.attr(e, "AXValue") or ax.attr(e, "AXTitle") or ax.attr(e, "AXDescription") or "").strip()
                    if t and not PERM_TITLE.match(t):
                        return "「" + _defang(t, 80) + "」"
                stack.extend(ax.attr(e, "AXChildren") or [])
    except Exception:   # noqa: BLE001
        pass
    return ""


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
        from seeu.common import settings as _cfg   # A3:读设置共用一份
        try:   # v2.0.0 结果约定 4.3:读坏了也按「开」(同 act._watch),认记事本存的带 BOM 的;原来读坏就悄悄不弹
            cfg = _cfg.load(settings_file())
        except Exception:   # noqa: BLE001
            cfg = {}
        if str(cfg.get("监看小窗", "开")).strip() in ("关", "off"):
            return
        from seeu_lib import watch_window as ww
        ww.browser(_name(app), step)
        from seeu import act                        # 屏幕光圈(被控提示开着才亮,规则同 act)
        act._halo("bg")
    except Exception:
        pass


# 这些失败 AI 自己重新看一眼 / 换个写法 / 等几秒就能接着做,不用用户出手 → 不弹「卡住了」(那张卡片要留 1 小时)。
#   AI 按旧编号点了一下(stale)就收工,悬浮标一直挂着「卡住了」
SELF_FIX = ("stale", "not_found", "bad_args", "bad_target", "bad_action", "covered", "canvas", "has_content", "user_busy", "busy", "real_failed")


def _stuck(app, step, r):
    """普通模式卡住:悬浮卡片自动展开说清楚。I See 能解决的(允许名单 / 插件没允许)提示开 I See、按钮闪;
    解决不了的照实写该开什么。密码框这类底线不算卡住,不弹。"""
    reason = r.get("reason") or ""
    if "SeeU 不碰" in reason or r.get("code") in SELF_FIX or os.environ.get("SEEU_NO_WATCH"):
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
        ww.stuck(_name(app), step, why[:120], todo[:160], helps)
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
        did0, _DID.on = getattr(_DID, "on", False), False
        for k in range(tries):
            try:
                r = fn(app, *a, **kw)
            except (WebError, aejs.AEError) as ex:
                code = getattr(ex, "code", "error")
                said = sent_note(ex)
                if said:                     # 可能已经做了:不重试,也不说「失败」
                    cur = _last.pop(app, None) or {}
                    r = _result(cur.get("route") or ("插件" if plugin_ready(app) else "开关"), "unverified", said, code=code)
                    break
                if k + 1 < tries and getattr(ex, "code", "") in ("stale", "script") and not getattr(ex, "nocache", False):
                    _last.pop(app, None)
                    _RESEE.add(app)         # I See 重试这一轮才许 _pick 按编号重看
                    time.sleep(0.5)
                    continue
                cur = _last.get(app) or {}
                route = cur.get("route") or ("插件" if plugin_ready(app) else "辅助功能")
                code = getattr(ex, "code", "error")
                out = "refused" if code in ("refused", "not_allowed", "not_allowed_ae", "called_out", "has_content") else "failed"
                reason = str(ex) if str(ex).startswith("卡在:") else _explain(WebError(str(ex), code), step, app)
                r = _result(route, out, reason, code=code)
            break
        _DID.on = did0 or _DID.on            # 套在别的动作里用时(插图片里点那一下),外面也要知道做过了
        _RESEE.discard(app)
        _step.pop(app, None)
        if r.get("outcome") == "ineffective" and r.get("route") == "辅助功能":
            r["reason"] = _explain(WebError(r.get("reason") or "操作没生效", "ineffective"), step, app)
        if r.get("outcome") not in ("delivered", "unverified") and "unlock" not in r and r.get("code") != "has_content":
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


BACK_TAB = ("这个标签页不在浏览器最前面:按键只会进最前面那个显示着的标签页,点框和按键会落在两处(键会按进用户眼前的网页)。"
            "没点也没按;请用户把这个标签页切到前面,或改用 seeu_type 往框里写字")
SCROLL_NO_TARGET = "这个网页这次只能按屏幕滚,网页清单里的编号对不上屏幕上的位置,所以不能指定在哪一项上滚;没滚。去掉 target 再滚就行"


def tab_in_front(app, tab):
    """按键只进浏览器最前面窗口当前显示的那个标签页(插件 / 开关两条路;调试端口那份能指定标签页)。
    tab 是不是它:True / False / None(查不到)。没给 tab = 本来就是当前的。
    插件那条路只知道「它在自己窗口里是不是显示着的」,开着好几个 Chrome 窗口时后面窗口里显示着的也算(插件拿不到哪个窗口在最前)。"""
    if tab in (None, ""):
        return True
    try:
        if _cdp(app):
            return True
        if plugin_ready(app):
            ts = (call(app, "tabs") or {}).get("tabs") or []
            t = next((x for x in ts if str(x.get("id")) == str(tab)), None)
            return None if t is None else bool(t.get("active"))
        if _ae_on(app):
            n = _name(app)
            return aejs.find_tab(n, tab)["id"] == aejs.current(n)["id"]
    except Exception:   # noqa: BLE001
        return None
    return None


def _tab_title(app, tab):
    """这个标签页现在的标题;认不出是哪一页回 ""。"""
    try:
        if plugin_ready(app):
            ts = (call(app, "tabs") or {}).get("tabs") or []
            hit = [t for t in ts if (t.get("active") if tab in (None, "") else str(t.get("id")) == str(tab))]
            return str(hit[0].get("title") or "") if len(hit) == 1 else ""
        if _ae_on(app):
            return str(aejs.find_tab(_name(app), None if tab in (None, "") else tab).get("title") or "")
    except Exception:   # noqa: BLE001
        pass
    return ""


def windows_unsure(app, wins, tab=None):
    """后台点击 / 按键进得了要操作的那一页所在的窗口吗:开着几个窗口、分不清 → True(不做)。wins = 有标题的窗口。
    只有一个在屏、别的最小化或在别的桌面时,后台动作进在屏的那个 → 它的标题要对得上这一页,别的窗口还不能也对得上。"""
    shown = [w for w in wins if w.get("onscreen")]
    if len(shown or wins) > 1:
        return True
    if not shown or len(wins) == 1:
        return False
    if not plugin_ready(app) and not _ae_on(app):      # 辅助功能那条路没有「哪一页」可比:照旧,进在屏的那个窗口
        return False
    squash = lambda s: re.sub(r"\s+", "", str(s or ""))      # noqa: E731
    t = squash(_tab_title(app, tab))
    return not t or [w for w in wins if t in squash(w.get("name"))] != shown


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
    try:
        r = _page(app, cur["route"], "pageAct", [it["id"] - 1 if it else -1, action, value, mode], tid, expect_url=url)
    except (WebError, aejs.AEError) as ex:
        raise _sent(ex, action)
    _acted(action)
    return r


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


READ_FAIL = "点了,但点完读不到页面,没法核实;先 see 看一眼"    # (同 common/hidden_web.READ_FAIL)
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
    same = bool(it) and it.get("role") == "input:radio" and it.get("checked") and (kw.get("state") or {}).get("checked")
    if k and not same:          # 单选框本来就选着再点,结果对,但别说「勾选状态变了」
        r["note"] = KEEP_NOTE
    return r


# 定下「网页文档这个版本要做」:有的网页按钮只认真人点击(腾讯文档「新建 → 表格」),网页脚本点了页面一点改动都没有。
#   跟原生 App 同一个办法(act._tap 的 PRESS_NO_CHANGE):第一次照实说「没反应」;AI 看过、同一个再点 → 改用真点击:
#   调试端口 = 浏览器认的鼠标事件(全程后台);Mac 的 Safari / Chrome = 后台点击屏幕上那一点 → 还不行按设置借真鼠标(橙色光标、光圈)
TAP_NO_REACT = ("点了,页面一点反应都没有(这个按钮可能只认真人点击)。先 see 看一眼;确实没生效就再点一次同一个编号,"
                "SeeU 会改用真点击(必要时按设置借用鼠标)")
TAP_NO_REACT_HIDDEN = ("点了,页面一点反应都没有(这个按钮可能只认真人点击)。先 see 看一眼;确实没生效就再点一次同一个编号,"
                       "SeeU 会改用浏览器认的真点击(仍在后台)")
TAP_REAL_HIDDEN = "没点:这一页不是浏览器窗口里当前显示的标签页,真点击会落到别的页面上。请用户把这一页切到前面再点"
TAP_REAL_MANY = ("没点:这个浏览器开着好几个窗口,真点击可能落到别的窗口上。"
                 "请用户关掉别的窗口(只留这一页所在的窗口)再点")
TAP_REAL_NONE = "改用真点击点了,页面还是没反应;先 see 看一眼,别再重复点,拿不准就请用户自己点一下"
TAP_REAL_UNKNOWN = "真点击点了,但点完读不到页面(可能正在跳转、已经提交了),不知道有没有生效;先 see 看一眼,别再点"
BG_CANT = "没点:浏览器藏着或被挡着,后台点不到这个按钮;借用鼠标又是关着的。请用户把这一页露出来,或自己点一下"
OUT_OF_PAGE = "算出来的位置不在网页区里(或读不到网页区在哪),没点,免得点到浏览器自己的界面"
REAL_RETRY_S = 300          # 「没反应」记多久:这段时间里 AI 再点同一个才改用真点击
REAL_WAIT_S = 0.8           # 真点击后等页面反应
def _real_why(ok):
    return None if ok else TAP_REAL_UNKNOWN if ok is None else TAP_REAL_NONE


_no_react = {}              # (浏览器, 标签, 网址, 角色, 文字, 位置) → 记下的时间


# 定下「都做」:Safari 后台标签(不是窗口里当前显示的那个)网页的动画帧完全不跑(requestAnimationFrame
#   不回调、定时器照跑),有的网页点了只做一半;真点击也只能点当前显示的那页。
#   浏览器整个藏着(用户看不到)→ 动手前先把这一页切成它窗口当前显示的标签(Safari 藏着时连当前标签也是 hidden、
#   动画帧照样不跑,所以切过去只是让真点击那条路能走,不解决「做一半」);用户开着浏览器在用 → 不动用户的标签,结果里提醒 AI。
BACK_TAB_NOTE = ("这一页是浏览器窗口里的后台标签(不是当前显示的那个);有的网页在后台只把活做一半"
                 "(比如框关了、事没办完),先 see 核对结果;没生效就请用户把这一页切到前面再做")
FRONTED_NOTE = "这一页原来是后台标签,浏览器藏着,SeeU 先把它切成了那个窗口当前显示的标签页(用户看不到)"


def _app_hidden(app):
    """浏览器整个藏着(⌘H / SeeU 的隐身 Safari)= True;露着 = False;查不到 = None。"""
    try:
        import AppKit
        from seeu.ax import same_app
        apps = [a for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications() if same_app(a.localizedName(), _name(app))]
        if not apps:
            return None
        return all(a.isHidden() for a in apps)
    except Exception:   # noqa: BLE001
        return None


def _tab_current_in_window(app, cur):
    """这一页是不是它所在窗口当前显示的标签:True / False / None(查不到)。插件 / 开关两条路。"""
    tid = (cur.get("tab") or {}).get("id")
    if tid in (None, ""):
        return True
    try:
        if cur["route"] == "插件":
            ts = (call(app, "tabs") or {}).get("tabs") or []
            t = next((x for x in ts if str(x.get("id")) == str(tid)), None)
            return None if t is None else bool(t.get("active"))
        if cur["route"] == "开关":
            return bool(aejs.find_tab(_name(app), tid).get("active"))
    except Exception:   # noqa: BLE001
        return None
    return None


def _front_quietly(app, cur):
    """动手前:这一页在后台标签时,浏览器藏着就悄悄切到前面。回 "front"(本来就是)/ "switched" / "behind"(没切)/ None(查不到)。"""
    if cur.get("route") not in ("插件", "开关"):
        return None
    f = _tab_current_in_window(app, cur)
    if f is not False:
        return "front" if f else None
    if _app_hidden(app) is not True:
        return "behind"
    tid = cur["tab"]["id"]
    try:
        if cur["route"] == "插件":
            call(app, "activate", tab=tid)
        else:
            aejs.set_current(_name(app), tid)
    except Exception:   # noqa: BLE001
        return "behind"
    return "switched" if _tab_current_in_window(app, cur) else "behind"


def _back_note(r, fr):
    """把 _front_quietly 的结果写进回执:切了 → 说一声;没切、点了 → 提醒 AI 核对。"""
    if fr == "behind" and r.get("outcome") in ("delivered", "unverified"):
        r["note"] = (r["note"] + ";" if r.get("note") else "") + BACK_TAB_NOTE
    elif fr == "switched" and r.get("outcome") in ("delivered", "unverified", "ineffective"):
        r["note"] = (r["note"] + ";" if r.get("note") else "") + FRONTED_NOTE
    return r


def same_item(cur, it):
    """认「还是同一项」用:角色、文字、大小,再加上它是清单里第几个长这样的。不用位置 —— 第一下点的时候页面会滚,
    再看一次位置就变了,「再点一次改用真点击」永远认不出来(Safari)。"""
    def f(x):
        return (x.get("role"), str(x.get("text") or "")[:60], tuple(round(float(v)) for v in (x.get("rect") or [])[2:4]))
    k, n = f(it), 0
    for x in cur.get("items") or []:
        if x is it or x.get("id") == it.get("id"):
            break
        n += f(x) == k
    return k + (n,)


def _react_key(app, cur, it):
    t = cur.get("tab") or {}
    return (_name(app), t.get("id"), t.get("url")) + same_item(cur, it)


def _page_act(app, cur, it, action, value=None):
    """插件 / 开关 / 调试端口三条路通用的 pageAct(it = None → 不针对某一项,比如 mut)。"""
    if cur["route"] == "插件":
        return call(app, "act", tab=cur["tab"]["id"], i=(it["id"] - 1) if it else -1, action=action, value=value)
    return _ae_act(app, cur, it, action, value)


NEW_TAB_HEAD = "点完开了新标签页"
NEW_TAB_HIDDEN = "点完多开了一个标签页(不在允许名单里,或还没打开好,看不到是哪一页);过一会儿列一下标签页再看"
NEW_TAB_NOTE = "点完开了新标签页「{title}」(tab = {id});要在里面操作就 see 它(带上这个 tab)"


def _tab_snap(app):
    """(看得到的标签页 {编号: 标签}, 一共几个(含名单外只给个数的))。读不到 → (None, None)。"""
    # 不走 tabs():它会顺带记下标签编号、关掉 SeeU 自己的空窗口(换了 AI 手里编号的对应),这里只要数一数
    try:
        h = _cdp(app)
        if h:
            from seeu import cdp
            allt = [dict(id=p["id"], title=p.get("title", ""), url=p.get("url", "")) for p in cdp.pages(h)]
        elif plugin_ready(app):
            t = call(app, "tabs")
            allt = list(t.get("tabs") or [])
            return {x.get("id"): x for x in allt}, len(allt) + int(t.get("hidden") or 0)
        elif _ae_on(app):
            allt = aejs.tabs(_name(app))
        else:
            return None, None
        shown = {x.get("id"): x for x in allt if isee.active() or aejs.is_allowed(x.get("url") or "")}
        return shown, len(allt)
    except Exception:   # noqa: BLE001
        return None, None


def _new_tabs(ids0, ids1):
    """多开的是哪几个标签。开关那条路的编号是「窗口:第几个」,新标签插在中间时后面的编号整体后挪(原来把最后一个旧标签当成新开的)
    → 先按网址对;分不出来(新标签跟旧的同网址)再按编号。插件 / 调试端口的编号是固定的,直接按编号。"""
    if not any(":" in str(k) for k in (ids1 or {})):
        # 后台的旧标签被浏览器省内存回收后会换编号,不算新开的(见 common/hidden_web._fresh)
        from seeu.common.hidden_web import _fresh
        new = {k: t for k, t in (ids1 or {}).items() if k not in (ids0 or {})}
        keep = {p["id"] for p in _fresh({k: (t or {}).get("url") for k, t in (ids0 or {}).items()}, [dict(id=k, url=t.get("url")) for k, t in (ids1 or {}).items()])}
        return [t for k, t in new.items() if k in keep]
    left = [x.get("url") for x in (ids0 or {}).values()]
    new = []
    for t in (ids1 or {}).values():
        if t.get("url") in left:
            left.remove(t.get("url"))
        else:
            new.append(t)
    return new or [t for k, t in (ids1 or {}).items() if k not in (ids0 or {})]


def _new_tab_result(app, rt, before, r):
    """点完页面文字没变,但多开了标签页(腾讯文档「空白表格」在新标签里打开新表)→ 算点成了,告诉 AI 新标签的编号。"""
    ids0, n0 = before
    if n0 is None or r.get("outcome") not in ("unverified", "ineffective"):
        return r
    time.sleep(0.3)
    ids1, n1 = _tab_snap(app)
    if n1 is None or n1 <= n0:
        return r
    new = _new_tabs(ids0, ids1)
    _recent[app] = None                      # 接下来要弄的是哪一页说不准了:不带 tab 时别再按旧的那页算
    r = dict(r, outcome="delivered")
    r.pop("reason", None)
    if new:
        r["note"] = NEW_TAB_NOTE.format(title=_defang(new[-1].get("title") or new[-1].get("url") or "", 60), id=new[-1].get("id"))
    else:
        r["note"] = NEW_TAB_HIDDEN
    return r


def _tab_note(app, before, r):
    """点成了的结果:要是多开了标签页,补上新标签的编号(同 _new_tab_result)。"""
    ids0, n0 = before
    if n0 is None or r.get("outcome") != "delivered":
        return r
    ids1, n1 = _tab_snap(app)
    new = _new_tabs(ids0, ids1)
    if not (n1 and n1 > n0):
        return r
    _recent[app] = None
    nt = NEW_TAB_NOTE.format(title=_defang(new[-1].get("title") or new[-1].get("url") or "", 60), id=new[-1].get("id")) if new else NEW_TAB_HIDDEN
    if NEW_TAB_HEAD not in (r.get("note") or "") and NEW_TAB_HIDDEN not in (r.get("note") or ""):     # _new_tab_result 写过的不重复写
        r["note"] = ";".join(x for x in (r.get("note"), nt) if x)
    return r


def _reacted(app, cur, before_text, before_url, n_tabs):
    """真点击之后页面有没有反应:True = 页面有改动、换了一页、网址变了或多开了标签页;False = 一点改动都没有;
    None = 读不到(不知道)。原来「页面换了(数改动的也跟着没了,n = -1)」「读不到」都当没反应,会在同一位置再点一下。"""
    seen = None
    try:
        m = _page_act(app, cur, None, "mut")
        n = m.get("n")
        if isinstance(n, (int, float)):
            if n > 0 or n == -1:             # 量位置那一步刚开始数,现在没了 = 整页换过(提交后同网址重载)
                return True
            seen = n == 0 or None
        if before_url is not None and m.get("url") not in (None, before_url):
            return True
    except (WebError, aejs.AEError) as ex:
        if getattr(ex, "code", None) == "not_allowed":      # 插件:跳到名单外的网站去了
            return True
        if getattr(ex, "code", None) == "not_allowed_ae":   # 「网址读不出来」报的也是这个码 → 真问到一个名单外的网址才算
            try:
                u = _tab_at(app, cur["route"], (cur.get("tab") or {}).get("id"))[1]
            except Exception:   # noqa: BLE001
                u = None
            if u and not aejs.is_allowed(u):
                return True
    except Exception:   # noqa: BLE001
        pass
    try:
        if n_tabs is not None and (_tab_snap(app)[1] or 0) > n_tabs:
            return True
    except Exception:   # noqa: BLE001
        pass
    return False if seen else None


WEB_RECT_S = 2.0


def _in_web_rect(nm, x, y):
    """屏幕上这一点在不在浏览器的网页区里:True / False / None(读不到)。点之前核对用:网页报的窗口位置网页自己能改,
    不核对的话,坏网页能把真点击引到地址栏、权限提示这些浏览器自己的界面上。"""
    r = _web_rect_once(nm, x, y)
    if r is None:
        chrome = _name(nm) in CHROMIUM
        if chrome:                           # Chrome 的网页结构平时不给读,打开那两个开关、约 2 秒后才有
            try:
                _ax_app(nm)
            except Exception:   # noqa: BLE001
                return None
        t1 = time.time()                     # Safari 第一次读常常还没有网页区,过一会儿再读就有
        while r is None and time.time() - t1 < (AX_WAKE_S if chrome else AX_WAKE_S / 2):
            time.sleep(0.4)
            r = _web_rect_once(nm, x, y)
    return r


AX_WAKE_S = 3.0


def _web_rect_once(nm, x, y):
    from seeu import ax
    try:
        root, _ = ax.app_element(nm)
    except Exception:   # noqa: BLE001
        return None
    t0, n, hit = time.time(), [0], [None]

    def inside(f):
        return bool(f) and f[0] <= x <= f[0] + f[2] and f[1] <= y <= f[1] + f[3]

    def walk(e, up, d=0):
        if d > 40 or n[0] > 6000 or time.time() - t0 > WEB_RECT_S or hit[0]:
            return
        n[0] += 1
        role = ax.attr(e, "AXRole")
        f = ax.frame(e)
        if role == "AXWebArea":              # 长页面的网页区比看得见的大,要同时在包着它的那一层里
            if f:
                hit[0] = inside(f) and (up is None or inside(up)) or hit[0] or False
            return
        if role in ("AXMenuBar", "AXToolbar"):
            return
        for k in ax.attr(e, "AXChildren") or []:
            walk(k, f or up, d + 1)
    try:
        walk(root, None)
    except Exception:   # noqa: BLE001
        return None
    return hit[0]


_ask_pend = {}              # 真点击问过用户、等着答复的那一项:答应了带 allow 再来,直接借鼠标(前面两种点法已经试过)
ASK_PEND_S = 1800
REAL_RETRY = "real_failed"     # 借鼠标这一下没点成(用户正在用电脑等),等一会儿同一个再点一次就行


def _tap_real(app, cur, it, allow=None):
    """真点击(见下)。要问用户 / 排不上队时,这一项的「没反应」记录和清单都留着 —— AI 照回执重来一次就能接上
    (原来先清掉了,「就这一次」永远借不到,一直循环问)。"""
    k = _react_key(app, cur, it)
    t = _ask_pend.pop(k, None)
    r = _tap_real_go(app, cur, it, allow, skip=bool(allow) and t is not None and time.time() - t < ASK_PEND_S)
    if r.get("outcome") in ("ask_user", "busy") or r.get("code") == REAL_RETRY:
        _no_react[k] = time.time() + ASK_PEND_S      # 用户过一会儿才答、才停手:到时同一个再点,接着走真点击
        if r.get("outcome") == "ask_user" or t is not None or r.get("tried"):
            _ask_pend[k] = time.time()               # 前两种点法已经试过,下次直接借鼠标
        _last[app] = cur
    return r


def _swallowed(app, cur, url0, n_tabs):
    """后台点击发出去了,但网页明确没收到(这一页还在、网址没变、没多开标签、没记到真的按下)→ True。读不到 / 拿不准 → False(不再点)。"""
    try:
        m = _page_act(app, cur, None, "mut")
        if not isinstance(m, dict) or "down" not in m or m["down"] or m.get("n") in (None, -1):
            return False
        return (url0 is None or m.get("url") == url0) and _tab_snap(app)[1] == n_tabs
    except Exception:   # noqa: BLE001
        return False


def _not_hidden(nm):
    """这个 App 没被 ⌘H 藏着、有没缩进程序坞的窗口(被盖着、在别的桌面都算没藏)。读不出当藏着。"""
    try:
        import AppKit
        from seeu import act as _act, ax
        pid = _act._pid(nm)
        ra = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        w = _act._key_window(ax.app_element(pid)[0])
        return bool(ra) and not ra.isHidden() and w is not None and not ax.attr(w, "AXMinimized")
    except Exception:   # noqa: BLE001
        return False


def _tap_real_go(app, cur, it, allow=None, skip=False, bg_only=False):
    """bg_only:只用后台点击,点不到(没点出去)回 None,不借鼠标。"""
    rt = cur["route"]
    tid = (cur.get("tab") or {}).get("id")
    before = _tab_snap(app)
    n_tabs = before[1]
    url0 = (cur.get("tab") or {}).get("url")
    if rt == "调试端口":
        pr = _page_act(app, cur, it, "probe", "center")
        from seeu import cdp
        with cdp.session(_cdp(app), tid) as s:
            cdp.click_at(s, float(pr["x"]), float(pr["y"]))
        _last.pop(app, None)
        time.sleep(REAL_WAIT_S)
        ok = _reacted(app, cur, None, url0, n_tabs)
        return _tab_note(app, before, _result(rt, "delivered" if ok else "unverified", _real_why(ok), how="调试端口鼠标事件"))
    # Mac 的 Safari / Chrome:按屏幕位置点,要这一页正显示在它的窗口里、窗口只有一个(有标题的)
    if tab_in_front(app, tid) is not True:
        return None if bg_only else _result(rt, "ineffective", TAP_REAL_HIDDEN, code="background_tab")
    from seeu import bgclick as _bg
    nm = _name(app)
    wins = [w for w in _bg.window_candidates(nm) if w.get("name")]
    pm = perm_prompt(app, wins) if len(wins) > 1 else None
    if pm:
        return None if bg_only else _result(rt, "ineffective", pm, code="permission_prompt")
    if windows_unsure(app, wins, tid):
        return None if bg_only else _result(rt, "ineffective", TAP_REAL_MANY, code="many_windows")
    try:
        pr = _page_act(app, cur, it, "probe", "center")
    except Exception as ex:   # noqa: BLE001
        if bg_only and getattr(ex, "code", None) == "covered":      # 那一点被悬浮条压着:真点击点不了,退回网页脚本点
            return None
        raise
    _last.pop(app, None)
    tried = []
    # Safari 藏着时,辅助功能「按下」网页按钮,网页收到的是真点击(腾讯文档弹出了新建表格框),
    #   不切前台、不动鼠标、弹出菜单也不会因为切前台被收起 → 先走这条
    try:
        sx, sy = _ph_screen_point(pr)
        e = None if it.get("role") == "canvas" or skip or bg_only else _ax_web_at(nm, sx, sy, it.get("text"))    # 画布没有能「按下」的控件
        if e is not None:
            from seeu import ax as _ax0
            _ax0.perform(e, "AXPress")
            tried.append(("辅助功能按下", "sent"))
            time.sleep(REAL_WAIT_S)
            ok = _reacted(app, cur, None, url0, n_tabs)
            if ok:
                return _tab_note(app, before, _result(rt, "delivered", how="辅助功能按下", tried=tried))
            if ok is None:                   # 不知道有没有反应:不再点第二下(可能已经提交了)
                return _result(rt, "unverified", TAP_REAL_UNKNOWN, how="辅助功能按下", tried=tried)
            tried[-1] = ("辅助功能按下", "ineffective")
    except Exception as ex:   # noqa: BLE001
        tried.append(("辅助功能按下", f"error: {ex}"))
    # 窗口藏着 / 最小化时后台点击点不到,直接看能不能借鼠标。Chrome 只是被别的窗口盖着、在别的桌面时网页也报 hidden,但点得到
    if (pr.get("vis") == "visible" or rt == "插件" and _not_hidden(nm)) and not skip:
        pop = False
        try:
            sx, sy = _ph_screen_point(pr)
            inside = _in_web_rect(nm, sx, sy)
            if not (inside is True or inside is None and rt == "插件" and _off_native_ui(nm, sx, sy)):
                raise WebError(OUT_OF_PAGE, "outside_page")
            if not _close_urlbar(nm):
                raise WebError("地址栏的下拉提示还盖在网页上", "outside_page")
            pop = rt == "插件" and _pop_arm(app, cur, take=True)      # 真点击开新标签会把 Chrome 拉到最前面(切走用户的桌面)→ 网址接过来自己开
            _bg.tap(nm, sx, sy)
            tried.append(("后台点击", "sent"))
            time.sleep(REAL_WAIT_S)
            if rt == "插件" and _swallowed(app, cur, url0, n_tabs):
                _bg.tap(nm, sx, sy)          # Chrome 没在用时第一下只算「激活」、网页收不到 → 补一下(确认没收到才补,不会点两下)
                time.sleep(REAL_WAIT_S)
                if _swallowed(app, cur, url0, n_tabs):
                    raise WebError("网页没收到这一下", "swallowed")
            ok = _reacted(app, cur, None, url0, n_tabs)
            if pop:                          # 按钮还在、也有反应 → 看一次;按钮收走了、或看着没反应 → 多等几次(网页常要先建好文件才开新标签)
                nt = _pop_open(app, cur, _result(rt, "delivered", how="后台点击", tried=tried), before,
                               waits=(0,) if ok and not _vanished(app, cur, it) else (0, 0.7, 0.8))
                if nt is not None:
                    return nt
                if not ok:
                    ok = _reacted(app, cur, None, url0, n_tabs)
            if ok:
                return _tab_note(app, before, _result(rt, "delivered", how="后台点击", tried=tried))
            if ok is None:
                return _result(rt, "unverified", TAP_REAL_UNKNOWN, how="后台点击", tried=tried)
            tried[-1] = ("后台点击", "ineffective")
        except Exception as ex:   # noqa: BLE001
            tried.append(("后台点击", f"error: {ex}"))
        finally:
            if pop:                          # 看完马上还原:不然后面借鼠标那一下、用户自己点的也会被接走
                _pop_end(app, cur)
    if bg_only:
        return _result(rt, "unverified", _real_why(False), how="后台点击", tried=tried) if any(x[1] == "ineffective" for x in tried) else None
    from seeu import act as _act, ax as _ax
    base = _result(rt, "ineffective", None, tried=tried)
    if not _act.real_allowed(allow):
        if _act.real_mode() == "ask":
            return _act._ask_user(base, "ask.tap", app)
        # 后台其实一下都没点出去时,别说「后台做了」
        base.update(reason=_act.NO_REAL_NOTE if any(x[1] == "ineffective" for x in tried) else
                    OUT_OF_PAGE + ";借用鼠标又是关着的" if any(OUT_OF_PAGE in x[1] for x in tried) else BG_CANT, code=_act.REAL_OFF)
        return base
    import AppKit
    try:
        ra = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(_act._pid(app))
        was_hidden = bool(ra and ra.isHidden())
    except Exception:   # noqa: BLE001
        ra, was_hidden = None, False

    def fn(ig):
        from seeu_lib import mac_input as mi
        from seeu import safety
        if not _close_urlbar(nm):
            raise _ax.AXRefused("地址栏的下拉提示还盖在网页上")
        p2 = _page_act(app, cur, it, "probe", "center")      # 拉到前面后重量一次位置、核对这一页真显示着
        if p2.get("vis") != "visible":
            raise _ax.AXRefused(TAP_REAL_HIDDEN)
        x, y = _ph_screen_point(p2)
        if _in_web_rect(nm, x, y) is not True:
            raise _ax.AXRefused(OUT_OF_PAGE)
        _act._cursor(app, "click", x, y, mode="real", force=True)
        safety.check_point(x, y)
        ig.guarded(x, y, _ax.local_name(nm), do=lambda: (sent.append(1), mi.qtap(x, y)))
    sent = []                                # 点击发出去没有:发出去之后才出的错(还原前台超时等)不能当「没点成」、叫 AI 再点
    try:
        try:
            _act._real_mouse(app, fn)()
        except Exception:   # noqa: BLE001
            if not sent:
                raise
        tried.append(("真鼠标", "sent"))
    except _ax.AXRetry as ex:
        return _result(rt, "busy", str(ex), tried=tried, code=getattr(ex, "code", None) or "busy")
    except _ax.AXRefused as ex:
        return _result(rt, "refused", str(ex), tried=tried)
    except Exception as ex:   # noqa: BLE001 —— 让路被拦(用户在用)等
        return _result(rt, "ineffective", f"借鼠标没点成:{ex}", tried=tried, code=REAL_RETRY)
    finally:
        if was_hidden and ra is not None:      # 本来藏着的浏览器(隐身 Safari)点完藏回去
            try:
                ra.hide()
            except Exception:   # noqa: BLE001
                pass
    time.sleep(REAL_WAIT_S)
    ok = _reacted(app, cur, None, url0, n_tabs)
    tried[-1] = ("真鼠标", "delivered" if ok else "unverified")
    return _tab_note(app, before, _result(rt, "delivered" if ok else "unverified", _real_why(ok), how="真鼠标", tried=tried))


AX_WEB_BUDGET = 30000      # 找网页控件时最多走多少个辅助功能节点
AX_WEB_BUDGET_S = 4.0      # 最多走多久


def _ax_web_at(nm, x, y, text="", action="AXPress"):
    """在浏览器的辅助功能树里找屏幕上 (x, y) 那一点、能「按下」的最小网页控件(按钮、链接…)。
    浏览器藏着也找得到;写了文字的要对上(防按错)。找不到 / 读不到 → None。"""
    from seeu import ax
    try:
        root, _ = ax.app_element(nm)
    except Exception:   # noqa: BLE001
        return None
    want = re.sub(r"\s+", "", str(text or ""))[:20]
    best, n, t0 = None, [0], time.time()

    def texts(e, d=0):
        out = [str(ax.attr(e, k) or "") for k in ("AXTitle", "AXDescription", "AXValue")]
        if d < 2:
            for k in ax.attr(e, "AXChildren") or []:
                out += texts(k, d + 1)
        return out

    def walk(e, d=0, in_web=False):
        nonlocal best
        if d > 80 or n[0] > AX_WEB_BUDGET or time.time() - t0 > AX_WEB_BUDGET_S:
            return
        n[0] += 1
        # 只认网页区(AXWebArea)里面的控件。原来从整个窗口找,没有文字可核对的项(图标按钮、画布)
        #   就可能按到浏览器自己的按钮 —— 按掉了整个 Safari 窗口(三个标签一起没了)
        in_web = in_web or ax.attr(e, "AXRole") == "AXWebArea"
        f = ax.frame(e)
        here = bool(f) and f[0] - 1 <= x <= f[0] + f[2] + 1 and f[1] - 1 <= y <= f[1] + f[3] + 1
        if f and not here and d > 3:
            return                                   # 这一枝不含那一点(窗口、网页区那几层不剪)
        # 不剪的那几层也得真在那一点上才能当候选(原来没查 → 窗口左上角 16×16 的关闭按钮每次都最小、被选中)
        if in_web and here and action in (ax.action_names(e) or []) and f[2] * f[3] > 0:
            if (best is None or f[2] * f[3] < best[1]) and \
                    (not want or want in re.sub(r"\s+", "", "".join(texts(e)))):
                best = (e, f[2] * f[3])
        for k in ax.attr(e, "AXChildren") or []:
            walk(k, d + 1, in_web)
    walk(root)
    return best[0] if best else None


def _no_react_note(app, cur, it, r):
    """网页脚本点完、页面文字没变 → 再看页面有没有任何改动;一点都没有就记下来(同一个再点改用真点击)、换成 TAP_NO_REACT。"""
    if r.get("outcome") != "unverified" or cur["route"] not in ("插件", "开关", "调试端口"):
        return r
    try:
        m = _page_act(app, cur, None, "mut")
    except Exception:   # noqa: BLE001
        return r
    if m.get("n") == 0:
        _no_react[_react_key(app, cur, it)] = time.time()
        r["reason"] = TAP_NO_REACT
    return r


# 定下「按这个改法做」:右键(网页自己的右键菜单:文档列表的删除、重命名、移动多在这里)、悬停
CTX_OPENED = "右键菜单(或页面对右键的反应)出来了;先 see 一次,再按新编号点里面的项"
CTX_NONE = ("这一页没有自己的右键菜单(网页没接住右键);浏览器自带的那种菜单 SeeU 不打开。"
            "要找的操作可能在「更多」(···)按钮里,先 see 看看")
CTX_MAYBE = "网页没接住右键,只是页面有点变化(可能是那一行高亮、别处在动),多半没有菜单;先 see 看一眼,没有就找「更多」(···)按钮"
CTX_NO_REACT = "发了右键,页面没出菜单;先 see 看一眼,别再重复右键,拿不准就请用户自己右键一下"
HOVER_OK = "移过去了,页面有变化(悬停才出现的东西可能出来了);先 see 一次再按新编号操作"
HOVER_MAC = ("悬停发了,页面没变化:这类「鼠标移上去才出现」的按钮靠浏览器自己的悬停样式,Mac 上藏着的浏览器做不到真的悬停。"
             "改用右键(seeu_tap 带 button=right)打开同一个地方的菜单,或请用户把鼠标移过去")
HOVER_NO = "移过去了,页面没变化;先 see 看一眼"


@_guard
def context(app, target, tab=None, allow=None):
    """右键一个网页控件,打开网页自己的右键菜单。先发网页脚本的右键;网页接住了但只认真人的 → 真右键
    (调试端口 = 浏览器认的右键事件;Mac 的 Safari / Chrome = 辅助功能「打开菜单」,浏览器藏着也行、不动鼠标)。
    网页没接住右键(没有自己的菜单)就不发真右键 —— 那会弹出浏览器自带的菜单。"""
    cur, it = _pick(app, target, tab)
    rt = cur["route"]
    if rt not in ("插件", "开关", "调试端口"):
        return _result(rt, "failed", "这条路(辅助功能)右键不了网页;先打开 SeeU 的浏览器开关或插件", code="unsupported")
    fr = _front_quietly(app, cur)          # 同 tap,先切再右键
    return _back_note(_context(app, cur, it, rt), fr)


def _context(app, cur, it, rt):
    st = _page_act(app, cur, it, "context")
    _last.pop(app, None)
    time.sleep(0.4)
    m = _page_act(app, cur, None, "mut")
    if not st.get("prevented"):             # 网页没接住右键,页面的改动(那一行高亮、时钟在走)不是菜单
        return _result(rt, "unverified", CTX_MAYBE) if (m.get("n") or 0) > 0 else _result(rt, "ineffective", CTX_NONE)
    if (m.get("n") or 0) > 0:
        return _result(rt, "delivered", note=CTX_OPENED, how="网页脚本右键")
    tid = (cur.get("tab") or {}).get("id")
    url0 = (cur.get("tab") or {}).get("url")
    if rt == "调试端口":
        pr = _page_act(app, cur, it, "probe", "center")
        from seeu import cdp
        with cdp.session(_cdp(app), tid) as s:
            cdp.right_click_at(s, float(pr["x"]), float(pr["y"]))
        time.sleep(REAL_WAIT_S)
        ok = _reacted(app, cur, None, url0, None)
        return _result(rt, "delivered" if ok else "unverified", None if ok else CTX_NO_REACT,
                       note=CTX_OPENED if ok else None, how="调试端口右键")
    if tab_in_front(app, tid) is not True:
        return _result(rt, "ineffective", TAP_REAL_HIDDEN, code="background_tab")
    pr = _page_act(app, cur, it, "probe", "center")
    sx, sy = _ph_screen_point(pr)
    e = _ax_web_at(_name(app), sx, sy, it.get("text"), action="AXShowMenu")
    if e is None:
        return _result(rt, "ineffective", CTX_NO_REACT + "(辅助功能里找不到这个控件)")
    from seeu import ax as _ax0
    _ax0.perform(e, "AXShowMenu")
    time.sleep(REAL_WAIT_S)
    ok = _reacted(app, cur, None, url0, None)
    return _result(rt, "delivered" if ok else "unverified", None if ok else CTX_NO_REACT,
                   note=CTX_OPENED if ok else None, how="辅助功能打开菜单")


@_guard
def hover(app, target, tab=None):
    """把鼠标移到网页控件上(不点),让「移上去才出现」的按钮出来。调试端口 = 浏览器认的真悬停;
    Mac 的 Safari / Chrome 只能发网页脚本的悬停(浏览器自己的悬停样式不认)→ 没变化就照实说、让 AI 改用右键。"""
    cur, it = _pick(app, target, tab)
    rt = cur["route"]
    if rt not in ("插件", "开关", "调试端口"):
        return _result(rt, "failed", "这条路(辅助功能)悬停不了网页;先打开 SeeU 的浏览器开关或插件", code="unsupported")
    if rt == "调试端口":
        pr = _page_act(app, cur, it, "probe", "center")
        from seeu import cdp
        with cdp.session(_cdp(app), (cur.get("tab") or {}).get("id")) as s:
            cdp.move_to(s, float(pr["x"]), float(pr["y"]))
    else:
        _page_act(app, cur, it, "hover")
    _last.pop(app, None)
    time.sleep(0.4)
    m = _page_act(app, cur, None, "mut")
    if (m.get("n") or 0) > 0:
        return _result(rt, "delivered", note=HOVER_OK, how="调试端口悬停" if rt == "调试端口" else "网页脚本悬停")
    return _result(rt, "unverified", HOVER_NO if rt == "调试端口" else HOVER_MAC)


@_guard
def tap(app, target, tab=None, allow=None, real=True):
    """real=False:只用网页脚本点,不记「没反应」、不升级成真点击(按键前先点进框那一下用)。"""
    cur, it = _pick(app, target, tab)
    fr = _front_quietly(app, cur)          # 后台标签 + 浏览器藏着 → 先切到前面
    if it.get("role") == "placeholder" and cur["route"] in ("插件", "开关", "调试端口"):
        return _back_note(_tap_placeholder(app, cur, it), fr)
    if it.get("role") == "canvas" and cur["route"] in ("插件", "开关", "调试端口"):
        return _back_note(_tap_canvas(app, cur, it, allow, real), fr)
    field = _is_field(it)
    if real and not field and cur["route"] in ("插件", "开关", "调试端口") and it.get("checked") is None:
        k = _react_key(app, cur, it)
        t = _no_react.pop(k, None)
        if t is not None and time.time() - t < REAL_RETRY_S:
            return _back_note(_tap_real(app, cur, it, allow), fr)
        t = _weak_react.pop(k, None)
        if t is not None and time.time() - t < REAL_RETRY_S and cur["route"] == "插件" and not user_busy(app):
            r = _tap_real_go(app, cur, it, bg_only=True)
            if r is not None:
                return _back_note(r, fr)
            _last[app] = cur                 # 后台点不到(没点出去):照旧网页脚本点
    if cur["route"] not in ("插件", "开关", "调试端口"):
        return _tap_js(app, cur, it)
    before = _tab_snap(app)
    pop = real and not field and cur["route"] in ("插件", "调试端口") and it.get("checked") is None      # Safari 开关那条路不用:脚本点的它自己会开
    if pop:
        _pop_arm(app, cur)
    r = _tab_note(app, before, _new_tab_result(app, cur["route"], before, _tap_js(app, cur, it)))     # 页面文字变了、又多开标签的也说
    field = field or bool((r.get("state") or {}).get("field"))      # 角色写成 combobox 的搜索框、可编辑的标题这类:网页那头认得准
    if field and r.get("outcome") == "unverified" and (r.get("state") or {}).get("focused"):
        r = dict({k: v for k, v in r.items() if k != "reason"}, outcome="delivered", note="; ".join(x for x in (r.get("note"), FIELD_FOCUSED) if x))
    if not real or field:                    # 点输入框页面本来就常常一点不变:看光标进没进去,不算「没反应」、不借鼠标
        return _back_note(r, fr)
    if pop and r.get("outcome") in ("delivered", "unverified") and _tab_snap(app)[1] == before[1]:
        r2 = _no_react_note(app, cur, it, dict(r))      # 先看有没有反应
        none = r2.get("reason") == TAP_NO_REACT
        gone = _vanished(app, cur, it)
        nt = _pop_open(app, cur, r, before, waits=POP_WAIT if gone else POP_WAIT[:3] if none else (0,))
        if nt is not None:
            _no_react.pop(_react_key(app, cur, it), None)
            return _back_note(nt, fr)
        if gone or r2.get("outcome") == "unverified" and r2.get("reason") == TAP_TEXT_SAME:
            _weak_react[_react_key(app, cur, it)] = time.time()
        if none:                             # 等的这会儿可能有反应了:照最后看到的说
            _no_react.pop(_react_key(app, cur, it), None)
            return _back_note(_no_react_note(app, cur, it, r), fr)
        return _back_note(r2, fr)
    return _back_note(_no_react_note(app, cur, it, r), fr)


POP_WAIT = (0, 0.7, 0.8, 0.8)      # 点完隔多久看一次(网页常要先跟服务器建好文件才开新标签);按钮点完消失了、或看着一点反应都没有时才等
POP_OPENED = "网页要开的新标签页被浏览器拦了,SeeU 直接打开了那个网址(tab = {id})。文件可能已经建好,别再点一次(会多建一份);要在里面操作就 see 它(带上这个 tab)"
POP_OTHER = "网页要开的新标签页被浏览器拦了,那个网址不在允许名单里,SeeU 没开:{url}。文件可能已经建好,别再点一次;先问用户要不要把这个网站加进名单"


def _pop_arm(app, cur, take=False):
    try:
        _page_act(app, cur, None, "pop_arm", "take" if take else None)
        return True
    except Exception:   # noqa: BLE001 —— 老插件不认、页面不让跑:照旧
        return False


def _pop_end(app, cur):
    try:
        _page_act(app, cur, None, "pop_get", "end")
    except Exception:   # noqa: BLE001 —— 换了一页、标签没了:钩子跟着没了;别的情况 10 秒后自己还原
        pass


def _pop_open(app, cur, r, before, waits=POP_WAIT):
    """点完网页想开的新标签被拦了 → 直接开那个网址。回新的结果;没有这回事 → None。"""
    for w in waits:
        time.sleep(w)
        n1 = _tab_snap(app)[1]
        if n1 is not None and before[1] is not None and n1 > before[1]:      # 数不出来 / 反而少了(用户关了一个)不算开了新的,接着看有没有被拦的网址
            return _tab_note(app, before, dict({k: v for k, v in r.items() if k != "reason"}, outcome="delivered"))
        try:
            us = _page_act(app, cur, None, "pop_get").get("urls") or []
        except Exception:   # noqa: BLE001
            return None
        if us:
            u = str(us[0])
            if not (isee.active() or aejs.is_allowed(u)):
                return _result(cur["route"], "unverified", POP_OTHER.format(url=_defang(aejs.origin(u) or "", 100)), state=r.get("state"))
            # 网页本来就是要切过去的,开在原来那页的窗口里,不把浏览器拉到前面。先开在后台再切的话,
            #   浏览器在别的桌面时那个标签从没真显示过、按键送不进去 → 直接开在前台标签。用户正在用这个浏览器时不切(正打的字会进新文档)
            front = not user_busy(app, POP_USER_S)
            _recent[app] = None
            ids0 = _tab_snap(app)[0]
            try:
                if cur["route"] == "调试端口":       # SeeU 自己那份浏览器:后台建标签,用户看不见
                    front, t = True, _open(app, u)
                    _recent[app] = t.get("id")
                    return dict(_result("调试端口", "delivered", None, state=r.get("state")), note=POP_OPENED.format(id=t.get("id")))
                w = next((x.get("windowId") for x in call(app, "tabs").get("tabs") or [] if x.get("id") == cur["tab"]["id"]), None)
                t = call(app, "open", url=u, active=front, timeout=25, **({"window": w} if w is not None else {}))
            except Exception as ex:   # noqa: BLE001
                new = _new_tabs(ids0, _tab_snap(app)[0]) if ids0 is not None else []      # 打开前没读到有哪些标签:别把旧的当新开的
                if new:
                    t = new[-1]
                else:
                    return _result(cur["route"], "unverified", POP_SLOW if getattr(ex, "code", None) == "timeout" or isinstance(ex, OSError) else POP_FAIL, state=r.get("state"))
            _recent[app] = t.get("id")       # 知道是哪一页:之后不带 tab 就按它算
            return dict(_result(cur["route"], "delivered", None, state=r.get("state")), note=POP_OPENED.format(id=t.get("id")) + ("" if front else ";" + POP_BEHIND))
    return None


POP_USER_S = 30             # 浏览器在最前面、用户这么多秒内动过键鼠 → 新标签不切到用户眼前
POP_BEHIND = "用户正在用这个浏览器,新标签开在后面、没切过去"
POP_SLOW = "网页要开的新标签页被浏览器拦了,SeeU 替它打开了,但还没加载完。别再点一次(会多建一份);过几秒用 tabs 找到那个新标签再 see"
POP_FAIL = "网页要开的新标签页被浏览器拦了,SeeU 替它打开时出错。文件可能已经建好,别再点一次(会多建一份);先到文件列表里找"


def _vanished(app, cur, it):
    """点完以后这一项不在了 / 被收起来了(按位置够不着)→ True。读不到 → False。"""
    try:
        _page_act(app, cur, it, "probe", "peek")      # 只看够不够得着;量 center 会把改动计数清零,接着就误报「没反应」
        return False
    except WebError as ex:
        return ex.code in ("stale", "covered")
    except Exception:   # noqa: BLE001
        return False


TAP_TEXT_SAME = "点了,页面文字没变化(有的按钮本来就不变,没法核实)"
_weak_react = {}            # 点完文字没变的也记(谷歌表格首页「空白电子表格」只描了个边,脚本点永远不建表)。下面是最早的用处:
                            # 点过、没多开标签页、自己却跟着面板收起来了的那一项 → 时间。Chrome 里再点同一个改用后台真点击(不借鼠标):
                            # 有的「新建」脚本点完只收起面板、新标签开不出来(腾讯文档),一直用脚本点永远不行


FIELD_FOCUSED = "光标进了这个框"


def _is_field(it):
    """能打字的框(按角色认)。"""
    role = str(it.get("role") or "")
    if role.startswith("input:"):
        return role[6:] not in ("button", "submit", "reset", "image", "file", "color", "range", "checkbox", "radio")
    return role in ("textarea", "textbox", "searchbox") or (role == "div" and ("hint" in it or bool(it.get("value"))))


def _tap_js(app, cur, it):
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
        except WebError:        # 读不到不能当「变了」(原来 after = {} 跟点之前一比就报已核实)
            return _result("插件", "unverified", READ_FAIL, state=st)
        changed = after.get("url") != before.get("url") or after.get("text") != before.get("text")
        return _result("插件", "delivered" if changed else "unverified",
                       None if changed else TAP_TEXT_SAME, state=st)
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
        read_ok = False
        t_end = time.time() + TAP_RECHECK_S
        for k in range(TAP_RECHECK_N + 1):
            # 点链接后第一次读得太早(网页还没开始跳)→ 没变化就在约 1.5 秒内再读几次(次数、时间都有上限)
            if k:
                if time.time() >= t_end:
                    break
                time.sleep(TAP_RECHECK_GAP_S)
            try:
                after = _page(app, rt, "pageRead", [20000], tid)
            except (aejs.AEError, WebError):    # 读不到这次不算「变了」,接着读(次数、时间照旧有上限)
                continue
            read_ok = True
            changed = after.get("url") != before.get("url") or after.get("text") != before.get("text")
            if changed:
                break
        if not read_ok:
            return _result(rt, "unverified", READ_FAIL, state=st)
        if rt == "开关" and changed:       # 点链接跳走后编号记成新网址(AI 带原编号或解析后的编号再来都认得)
            aejs.refresh_seen(_name(app), tid, asked=cur.get("asked_tab"))
        return _result(rt, "delivered" if changed else "unverified",
                       None if changed else TAP_TEXT_SAME, state=st)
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


CANVAS_TYPE_NOTE = ("网页里的值改了,但这一页是画布做的表格(飞书表格、腾讯文档这类)或写的是藏起来的输入框,编辑器多半不认,"
                    "没法确认写进去了。这类表格请:先用方向键(seeu_press)选中要写的格子,再不带编号直接打字(发按键),打完按回车;"
                    "读格子:选中格子后看编辑栏里的字(名称框是格子位置,如 A1)")
# 网页代码编辑器(vscode.dev 这类)只从一个透明的小框里取输入,往框里写的值编辑器不一定全收到
GHOST_TYPE_NOTE = ("网页里那个框的值改了,但它是编辑器藏着的收字框(网页代码编辑器这类),编辑器可能只收到一部分(会丢字),"
                   "没法确认写进去了。请先用 seeu_tap 点一下要写的位置,再不带编号直接打字(发按键);写完 see 或读网页核对")
# 定下「这次就是要适配画布做的网页文档」:MCP 网页上不带编号打字 = 按键发进浏览器当前显示的标签页
WEB_KEYS_NOTE = ("不带编号打字:按键发进了浏览器当前显示的那个标签页(画布做的表格、文档这类用这条路;Safari、Chrome、火狐都行),网页里核对不了。"
                 "用读网页的 part = body(整份)或 selection(选中的格子)读回来核对;要提交(比如录入格子)再用 seeu_press 按 return")
WEB_KEYS_HIDDEN = ("不带编号打字:按键发进了这个标签页现在有光标的地方(画布做的表格、文档这类用这条路),网页里核对不了。"
                   "用读网页的 part = body(整份)或 selection(选中的格子)读回来核对;要提交(比如录入格子)再用 seeu_press 按 return")
WEB_KEYS_NO_ENTER = "回车没按:不带编号打字核对不了,确认字对了再用 seeu_press 按 return"
# 网页按编号写字时 enter 原来悄悄不管(谷歌表格改名框写了名字、以为回车提交了,其实没按,后面的字接着打进了名字框)
WEB_TARGET_NO_ENTER = "回车没按:往网页框里按编号写字不带回车;要提交(搜索、改名、发送)再用 seeu_press 按 return"
WEB_KEYS_BACK_TAB = ("没打:要打字的这个标签页不在浏览器最前面(或查不出在不在),按键只会进用户眼前那一页。"
                     "请用户把这个标签页切到前面再试")
WEB_KEYS_NOT_IN_PAGE = ("没打:键盘焦点不在网页里(在地址栏、查找栏这类),字会打进浏览器自己的框,接着按回车就成了搜索 / 打开网址。"
                        "先用 seeu_tap 点一下要写的格子或正文,再不带编号打字")
PRESS_NOT_IN_PAGE = ("没按:键盘焦点不在网页里,键到不了这个网页。先用 seeu_tap 点一下要操作的正文或框,再按")
WEB_KEYS_USER_BUSY = ("先没打:这个浏览器就在最前面,你几秒内还在用键盘鼠标,按键会跟你自己打的字搅在一起。"
                      "等用户停手几秒再试")
WEB_KEYS_USER_IDLE_S = 3.0      # 浏览器在最前面时,用户这么多秒内动过键盘鼠标就先不打
WEB_KEYS_MANY_WINDOWS = ("没打:这个浏览器开着好几个窗口,按键会进面积最大的那个窗口,不一定是要写的这一页。"
                         "请用户关掉别的窗口(只留要写的这一页所在的窗口)再试")
SAFARI_DEAF = "Safari 现在不收后台按键,这一步没做。请用户退出 Safari 再重开,然后再试"
CANVAS_TYPE_NOTE_HIDDEN = CANVAS_TYPE_NOTE      # 隐形浏览器也能不带编号打字了,同一句
@_guard
def insert_image(app, path, target=None, tab=None):
    """往网页里插一张图片(见 web/picture.py)。target 不给 = 放在光标处;给 = 点那一项、网页要选文件时直接给它。"""
    from seeu.web import picture
    try:
        img = picture.load(path)
    except picture.BadImage as ex:
        return _result(None, "ineffective", str(ex), code=ex.code)
    if tab in (None, ""):                # 没给就是最近看 / 操作的那一页,别塞进用户眼前的页;认不出就不插
        tab = recent_tab(app)
        if tab in (None, ""):
            return _result(None, "failed", IMG_WHICH, code="bad_args")
    _recent[app] = tab
    if not _cdp(app) and user_busy(app):
        return _result(None, "refused", IMG_USER_BUSY, code="user_busy")
    act = _pager(app, tab)
    if act is None:
        return _result(None, "failed", IMG_ROUTE, code="unsupported")
    route = "调试端口" if _cdp(app) else "插件" if plugin_ready(app) else "开关"
    if target in (None, ""):
        try:
            act("awake", "keys")             # 藏着的网页接上动画帧、补「获得焦点」
        except Exception:   # noqa: BLE001
            pass
    r = picture.insert(act, img, lambda o, why=None, **kw: _result(route, o, why, **kw),
                       tap=None if target in (None, "") else lambda: tap(app, target, tab=tab, real=False), not_done=NOT_DONE)
    _last.pop(app, None)
    if r.get("outcome") == "unverified":     # 插到了哪一页写清楚,AI 好核对
        r["note"] = "; ".join(x for x in (r.get("note"), img_where(tab, _title_of(app, tab))) if x)
    return r


IMG_WHICH = "没插:不知道要插到哪一页。先 see 那一页,或者带上它的 tab 再插"
IMG_WHERE = "插的是这个标签页:{title}(tab = {id})"


def img_where(tab, title):
    return IMG_WHERE.format(title=f"「\u2068{_defang(title, 60)}\u2069」" if title else "", id=tab)


def _title_of(app, tab):
    t = ((_tab_snap(app)[0] or {}).get(tab) or {})
    return str(t.get("title") or "")


_recent = {}                # {浏览器: 最近看 / 操作的标签}。_last 点完就清,之后不带 tab 会落到用户眼前那页


def recent_tab(app):
    """_recent 当准(每次 see 都会记);值是 None = 刚点开了新标签,说不准是哪页。没记过才看 _last。"""
    return _recent[app] if app in _recent else ((_last.get(app) or {}).get("tab") or {}).get("id")


def enter_result(r, press):
    """字打完接着按回车(Mac 专用浏览器、隐形浏览器共用):press() → 按键的结果;按没按成如实记进 r["enter"]。"""
    try:
        k = press() or {}
    except Exception as ex:   # noqa: BLE001
        k = dict(outcome="unverified", reason=sent_note(ex), code=getattr(ex, "code", "error")) if getattr(ex, "sent", False) else dict(outcome="failed", reason=str(ex)[:160])
    out = k.get("outcome")
    if out in ("delivered", "unverified"):
        r["enter"] = "sent"
        more = [k.get("note")]
        if k.get("code"):                    # 发出去了、没等到回话(按完弹了提示框…)
            r["outcome"] = "unverified"
            more.append(k.get("reason"))
        more = [x for x in more if x]
        if more:
            r["note"] = "; ".join(x for x in [r.get("note")] + more if x)
    else:
        r["enter"] = ("failed" if out == "failed" else "skipped") + (":" + str(k["reason"]) if k.get("reason") else "")
    return r


IMG_USER_BUSY = "没插:用户正在这个浏览器里操作,等用户停手几秒再插"
IMG_ROUTE = "这条路(辅助功能)往网页里插不了图片;先打开 SeeU 的浏览器开关或插件"


# 画布正文(see 里 role = canvas)点完的回执。例如腾讯文字文档网页脚本点画布,光标就落在点的位置,再不带编号打字能进去
CANVAS_OPENED_NOTE = ("光标放进正文了(点的是画布看得见部分的正中,落在离那里最近的字后面;表格是选中那一格)。接着不带编号打字就写在这里;"
                      "要换位置用方向键(seeu_press)")
CANVAS_OPENED_MOVED = ("光标放进去了(正中浮着图表或图片,点的是旁边空处)。接着不带编号打字就写在这里;"
                       "表格里先读一下选中的内容(读网页,part = selection)、或看名称框,核对是不是要写的那一格,再写")
CANVAS_OPENED_TL = ("光标放进去了(正中是空白,点的是左上角第一格附近)。接着不带编号打字就写在这里;要换格子用方向键(seeu_press);"
                    "位置可能差几行,写之前先读一下选中的内容(读网页,part = selection)核对是不是要写的那一格,别盖掉原来的字")
CANVAS_SAME = ("点了,光标还在编辑器的收字框里(点之前就在),看不出这一下换没换位置。可以接着不带编号打字,写完核对位置")
CANVAS_NO_CARET = ("点了画布,但没看到光标进编辑器(可能是图表、地图这类不能写字的画布,也可能编辑器只认真人点击)。先 see 看一眼;"
                   "确实要写字就再点一次同一个编号,SeeU 会改用真点击(后台点不到时按你的设置借一下鼠标)")
CANVAS_NO_FOCUS = ("光标放进正文了,但浏览器还没把键盘焦点交给网页,现在打字、按键进不去。请用户在浏览器里点一下这个网页,"
                   "再不带编号打字")
CANVAS_WAIT_S = 0.6
CANVAS_STUCK = "光标本来就在正文里,刚才读整份时的全选可能还没收回来:先按一下方向键(seeu_press),再打字,别直接打"
CANVAS_BY_NUMBER = "画布正文不能按编号打字:先 seeu_tap 点它放光标,再不带编号打字(发按键)"
# 隐形浏览器(Windows / Linux)也能不带编号打字,跟 Mac 同一套说法
CANVAS_OPENED_HIDDEN = CANVAS_OPENED_NOTE
CANVAS_SAME_HIDDEN = CANVAS_SAME
CANVAS_BY_NUMBER_HIDDEN = CANVAS_BY_NUMBER
CANVAS_NO_CARET_HIDDEN = "点了画布,但没看到光标进编辑器(可能是图表、地图这类不能写字的画布)。先 see 看一眼,别重复点"
PH_CLICKS = 2              # 提示行没点开时最多点几次
PH_OPENED_NOTE = "点开了,这里现在能写字了;先 see 一次,再按新编号往里打字"
PH_NOT_OPENED = ("点了这行提示字,但那里没变成能写字的地方(窗口可能被盖住、藏着或不在当前桌面)。"
                 "请用户自己点一下这行字,再 see 一次往里打字")
PH_HIDDEN = ("没点:这一页不是浏览器窗口里当前显示的标签页,按屏幕位置点会点到别的页面上。"
             "请用户把这一页切到前面,或自己点一下这行字,再 see 一次往里打字")
PH_MISSED = ("没点开,也没再点:第一下落在了离这行字较远的地方(网页缩放、侧边栏或工具条让位置偏了)。"
             "请用户自己点一下这行字,再 see 一次往里打字")
PH_MISS_PX = 12            # 第一下真点击落点离提示行超过这么多(网页像素)就算点偏,不点第二下


def _backing_scale(x=None, y=None):
    """(x, y)(屏幕坐标,左上角为原点)所在那块屏的倍数(Retina = 2)。不给位置 / 找不到那块屏返回 None(外面当没缩放)。
    原来一律拿主屏的,窗口在倍数不同的外接屏上时缩放算错、点偏。"""
    try:
        from AppKit import NSScreen
        scr = list(NSScreen.screens() or [])
        if not scr or x is None or y is None:
            return None
        top = scr[0].frame().size.height           # Cocoa 的 y 从主屏底边往上数,换成从上往下
        for s in scr:
            f = s.frame()
            l, t = f.origin.x, top - (f.origin.y + f.size.height)
            if l <= x < l + f.size.width and t <= y < t + f.size.height:
                return float(s.backingScaleFactor())
    except Exception:   # noqa: BLE001
        pass
    return None


def _ph_screen_point(pr):
    """probe 回的网页坐标 → 屏幕坐标。算上网页缩放(devicePixelRatio ÷ 屏幕倍数;差不到 2% 当没缩放)。
    老插件没回 ow / iw 这些就照原来的 sx / sy 算。"""
    x, y = float(pr["x"]), float(pr["y"])
    z = 1.0
    try:
        bs = _backing_scale(float(pr.get("scx", pr.get("sx"))) + 1, float(pr.get("scy", pr.get("sy"))) + 1)
        z = float(pr.get("dpr") or 0) / bs if bs else 1.0
    except (TypeError, ValueError, ZeroDivisionError):
        z = 1.0
    if abs(z - 1) < 0.02 or not 0.25 <= z <= 5:
        z = 1.0
    if all(k in pr for k in ("ow", "oh", "iw", "ih", "scx", "scy")):
        sx = float(pr["scx"]) + float(pr["ow"]) - float(pr["iw"]) * z
        sy = float(pr["scy"]) + float(pr["oh"]) - float(pr["ih"]) * z
    else:
        sx, sy = float(pr["sx"]), float(pr["sy"])
    return sx + x * z, sy + y * z


SEL_STUCK = {}              # 读整份时选区没能收回来:Mac = {浏览器: {网址: 时间}},隐形浏览器 = {标签编号: 时间}。这时不带编号打字会盖掉整篇,先不打
SEL_STUCK_S = 600
SEL_STUCK_NOTE = "没打:刚才读整份内容时全选没能收回来,现在打字会盖掉整篇。先点一下正文(或按一下方向键)再打"
NL_LOST = ("字写进去了,但这个编辑器把换行去掉了,几行并成了一行。先 see 核对;要分行就点到要断开的地方按 return(seeu_press),"
           "或者一段一段写,别整段重打")
EXTRA_LEFT = "字写进去了,但框里还有别的字(原来的字可能没清掉)。先 see 核对,多出来的自己删,别整段重打"
CARD_NOTE = ("字填进多维表格的记录卡片了,SeeU 也按了一下空白处让它收下;表里有没有要另外核对:"
             "点「提交」或关掉卡片后,用读网页的 part = body 把整张表读出来看")
UNSAVED = "字显示在标题里了,但页面没把它当成改动(浏览器标签的标题没跟着变),可能没存上。先 see 核对;没变就先点一下正文,再往标题写一次"
ED_WAIT_S = 0.3             # 可编辑区:光标放好后等编辑器反应过来再写
ED_SLOW_S = 1.2             # 页面藏着 / 在后台标签里:浏览器把网页的定时器降到约 1 秒一次,等久一点(原来标题偶尔没存上)
NOT_DONE = ("bad_target", "stale", "refused", "covered", "not_allowed", "not_allowed_ae", "bad_list", "no_tab", "no_plugin", "page_stuck")      # 这些 = 这一步明确没做
ED_DEL_S = 0.4              # Notion:清空后等它换好这一段
ED_SETTLE_S = 0.8           # Notion:写完等它落定再核对
ED_REREAD = (0.3, 0.5, 0.8)  # 写完没读到 / 看着没清干净时隔多久再读(编辑器慢半拍才显示);最多这几次
LATE_OLD = "。原来的字已经清掉了(开头是「{old}」):要是新字没写上,把这件事告诉用户"
CLEARED = "原来的字已经清掉了(开头是「{old}」),新字没写上({why})"
CLEARED_MAYBE = "原来的字多半已经清掉了(开头是「{old}」),新字不知道写上没有({why})"
WROTE_DIFF = "框里的内容变了,但跟要写的字对不上(编辑器可能改了样子,比如把符号认成格式)。先 see 核对,别直接重打(会重复)"
ED_REREAD_SLOW = (1.0, 1.5, 2.0)      # 看不见的网页显示得更慢(Notion 在被盖住的 Chrome 里见过 3 秒以上),再多等几次
LATE_EMPTY = "字发进去了,但等了几秒框里还是空的,不确定写上没有。先 see 核对:字在就别重打(会重复),确实没有再打一次"
LATE_NOTE = "字发进去了,但网页在后台显示得慢,等了几秒还没看到(多半写上了)。过几秒再 see 核对,别直接重打(会重复)"
LOST_NOTE = "字发进去了,但写完这一段被编辑器换掉了、没法核对(多半写上了)。先 see 看一眼,别直接重打(会重复)"
CARD_FAIL = "字写进卡片了,但没能在空白处按那一下,卡片可能没收下。先点一下卡片的空白处,再提交;别重打"


def _maybe_err(say):
    """旧字多半清掉了、新字不知道写上没有:报 unverified(见 _guard),不报失败。"""
    ex = WebError(say, "cleared")
    ex.sent = True
    return ex


def _ed_type(act, text, mode="replace", it=None):
    """网页打字的统一顺序(三条网页路线、Windows / Linux 隐形浏览器共用)。act(动作, 值, mode) → 网页回的结果。
    可编辑区:先放光标、停一下、再写(Notion 同一口气写的字不存);写完没读到就隔一会儿再读(语雀慢半拍,原来误报没写进去)。
    普通输入框照旧一步写完。老插件不认 ed_prep → 照旧一步写。
    mode:replace(框里已有长内容时网页那边会拒,见 has_content)/ append / replace_all(明确要整篇替换)。"""
    text = str(text)
    base = "replace" if mode == "replace_all" else mode
    role = str((it or {}).get("role") or "")
    if role.startswith("input:") or role in ("textarea", "select"):      # 普通输入框、下拉框不用多这一趟
        return act("type", text, base)
    try:
        p = act("ed_prep", text, mode) or {}
    except Exception as ex:   # noqa: BLE001
        if getattr(ex, "code", None) != "bad_action":
            raise
        p = {}
        mode = base
    cleared = False
    if p.get("ce"):
        wait = ED_SLOW_S if p.get("slow") else ED_WAIT_S
        time.sleep(wait)
        if p.get("again"):                   # Notion:先补发窗口焦点信号,停一下再放光标
            act("ed_prep", "go", mode)
            time.sleep(wait)
        if p.get("kind") == "notion" and base == "replace":      # 直接盖着写,多行的段落会被它随后清空(当时看着写上了)
            had = bool(str(p.get("old") or "").strip())
            try:
                act("ed_del", None, mode)
            except Exception as ex:   # noqa: BLE001
                if not had or getattr(ex, "code", None) in NOT_DONE:      # 明确没清(页面换了、不许碰…):旧字还在,照原样报
                    raise
                raise _maybe_err(CLEARED_MAYBE.format(old=_defang(p.get("old"), 60), why=str(ex)[:80])) from ex
            cleared = had
            time.sleep(ED_SLOW_S if p.get("slow") else ED_DEL_S)
    try:
        st = act("type", text, mode)
    except Exception as ex:   # noqa: BLE001
        if cleared:                          # 原来只报「字没写」,一句不提旧字已经没了
            sure = getattr(ex, "code", None) in NOT_DONE      # 明确没写;超时这类说不准
            say = (CLEARED if sure else CLEARED_MAYBE).format(old=_defang(p.get("old"), 60), why=str(ex)[:80])
            raise (WebError(say, "cleared") if sure else _maybe_err(say)) from ex
        raise
    if not p.get("ce"):
        return st
    lost = False
    if p.get("kind") == "notion":            # 它可能随后又改一遍:隔一会儿再读,以这次的为准
        time.sleep(ED_SETTLE_S)
        try:
            st = act("reread", text, mode)
        except Exception:   # noqa: BLE001 —— 这一段换掉了、找不回:没法核对,不能说没写上(AI 会重打)
            st, lost = dict(st, has=False), True
    # 真火狐:窗口在别的桌面时网页也慢,却不说自己藏着(slow 为假)→ 读着还是空的就接着等,不看它怎么报
    slow_kind = p.get("kind") in ("notion", "yuque")
    for k, w in enumerate(() if lost else ED_REREAD + (ED_REREAD_SLOW if slow_kind else ())):
        if st.get("has") is True and not st.get("extra") and not st.get("unsaved"):
            break
        if k >= len(ED_REREAD) and not p.get("slow") and re.sub(r"\s+", "", str(st.get("value") or "")):      # 框里有字了、只是对不上:不是慢
            break
        time.sleep(w)
        try:
            st = act("reread", text, mode)
        except Exception:   # noqa: BLE001
            lost = st.get("has") is not True
            break
    if slow_kind and st.get("has") is not True and not st.get("nl") and not re.sub(r"\s+", "", str(st.get("value") or "")):
        st = dict(st, late="slow" if p.get("slow") else "empty")             # 框里还是空的(不是写成了别的字)→ 别说「没写进去」,AI 会重打
    if cleared and st.get("has") is not True:
        st = dict(st, old=_defang(p.get("old"), 60))
    if lost:
        return dict(st, lost=True)
    if p.get("kind") == "notion" and "\n" in text and st.get("has") is True:
        try:                                 # 收下多行后它把这一段换成新的、光标丢了,接着不带编号打的字全丢 → 放回这一段末尾
            act("ed_prep", "go", "append")
        except Exception:   # noqa: BLE001 —— 字已经写上了
            pass
    if p.get("kind") == "bitable" and st.get("has") is True:
        try:
            act("ed_commit", text, mode)
            st = dict(st, card=True)
        except Exception:   # noqa: BLE001 —— 字已经写上了,别整步报失败(AI 会重打)
            st = dict(st, card_fail=True)
    return st


def own_reason(cv):
    """_type_result 给的原因里,不是「画布表格」那句的(隐形浏览器照搬)。"""
    return cv.get("reason")


def _type_result(route, st, text):
    """v2.0.0:打字结果(三条网页路线、Windows / Linux 隐形浏览器共用)。读回对上了但页面是画布表格 / 写的是看不见的框 → 不算已核实。"""
    ok = _typed_ok(st, text)
    if st.get("lost"):
        return _result(route, "unverified", LOST_NOTE, state=st)
    if not ok and st.get("nl"):            # 提到「旧字」前面:字写上了,只是换行没了
        return _result(route, "unverified", NL_LOST, state=st)
    if not ok and st.get("late") and str(text).strip():
        return _result(route, "unverified", (LATE_EMPTY if st["late"] == "empty" else LATE_NOTE) + (LATE_OLD.format(old=st["old"]) if st.get("old") else ""), state=st)
    now = re.sub(r"\s+", "", str(st.get("value") or ""))
    if not ok and st.get("old") and now and not now.startswith(re.sub(r"\s+", "", st["old"])[:20]):      # 框里是别的内容:多半写上了、被编辑器改了样子
        return _result(route, "unverified", WROTE_DIFF, state=st)
    if not ok and st.get("old"):
        return _result(route, "ineffective", CLEARED.format(old=st["old"], why="写完读回没看到") + "。先 see 核对;要找回旧字,请用户在网页里按撤销,或把旧字写回去", state=st)
    if ok and (st.get("card") or st.get("card_fail")):
        return _result(route, "unverified", CARD_NOTE if st.get("card") else CARD_FAIL, state=st)
    # 藏着的收字框(网页代码编辑器这类),读回对上也不算数;不是画布页就给收字框的做法
    #   (vscode.dev 的框有时只有 1 像素宽、同时算 offscreen,原来会给「选格子」那句)
    if ok and st.get("ghost") and not st.get("canvas"):
        return _fuzzy_note(_result(route, "unverified", GHOST_TYPE_NOTE, state=st), st, text)
    if ok and (st.get("canvas") or st.get("offscreen")):
        return _fuzzy_note(_result(route, "unverified", CANVAS_TYPE_NOTE, state=st), st, text)
    if ok and st.get("unsaved"):
        return _result(route, "unverified", UNSAVED, state=st)
    if ok and st.get("extra"):
        return _result(route, "unverified", EXTRA_LEFT, state=st)
    return None


def _tap_placeholder(app, cur, it):
    """v2.0.0:点「点了才变成正文」的提示行(see 里 role = placeholder)。网页脚本合成的点击编辑器不认,
    改用真正的点击:Mac 的 Safari / Chrome(开关、插件)= 后台点击屏幕上那一点;调试端口 = 调试端口的鼠标事件。
    点完看那一点是不是变成了能写字的地方。"""
    rt = cur["route"]
    tid = (cur.get("tab") or {}).get("id")
    if rt == "插件":
        pr = call(app, "act", tab=tid, i=it["id"] - 1, action="probe")
    else:
        pr = _ae_act(app, cur, it, "probe")
    x, y = float(pr["x"]), float(pr["y"])
    pt = {"x": x, "y": y}
    st, how = {}, None
    _last.pop(app, None)
    if rt != "调试端口":
        # 按屏幕位置点之前先确认这一页是它窗口里当前显示的标签页(后面的标签页点下去会落在别的页面上)。
        #   不看网页自己的 visibilityState:浏览器窗口被别的程序整个盖住时也报 hidden,而那正是后台点击该干活的时候
        if tab_in_front(app, tid) is False:
            return _result(rt, "ineffective", PH_HIDDEN)
        from seeu import bgclick as _bg                  # 开着几个窗口时,那一点上可能是别的窗口(同 _tap_real_go)
        wins = [w for w in _bg.window_candidates(_name(app)) if w.get("name")]
        pm = perm_prompt(app, wins) if len(wins) > 1 else None
        if pm:
            return _result(rt, "ineffective", pm, code="permission_prompt")
        if windows_unsure(app, wins, tid):
            return _result(rt, "ineffective", TAP_REAL_MANY, code="many_windows")
        scr = _ph_screen_point(pr)
    # Safari 不在前台时第一下后台点击常常只是让网页区「接住」,第二下才点上 → 没点开就同一点再点一次(最多 PH_CLICKS 次)
    for n in range(PH_CLICKS):
        if n and rt != "调试端口":
            # 点第二下前核对第一下:这一页收到了真点击、但离提示行远 → 位置偏了,不再点
            d = st.get("down")
            if isinstance(d, dict) and abs(float(d.get("x", 0)) - x) + abs(float(d.get("y", 0)) - y) > PH_MISS_PX:
                return _result(rt, "ineffective", PH_MISSED, state=st, how=how)
        try:
            if rt == "调试端口":
                from seeu import cdp
                with cdp.session(_cdp(app), tid) as s:
                    cdp.click_at(s, x, y)
                how = "调试端口鼠标事件"
            else:
                from seeu import bgclick
                if not _close_urlbar(_name(app)):
                    raise WebError("地址栏的下拉提示还盖在网页上")
                bgclick.tap(_name(app), scr[0], scr[1])
                how = "后台点击"
        except Exception as ex:   # noqa: BLE001 —— 窗口藏着 / 不在当前桌面时后台点击点不到:照实说,让用户自己点
            if getattr(ex, "sent", False):   # 点击已经发出去了,只是没等到回话
                raise
            return _result(rt, "ineffective", PH_NOT_OPENED + f"({ex})")
        _DID.on = True
        time.sleep(0.6)
        st = call(app, "act", tab=tid, i=-1, action="editable_at", value=pt) if rt == "插件" else _ae_act(app, cur, None, "editable_at", pt)
        if st.get("editable"):
            return _result(rt, "delivered", None, state=st, note=PH_OPENED_NOTE, how=how)
    return _result(rt, "ineffective", PH_NOT_OPENED, state=st, how=how)


GIVE_FOCUS_S = 0.35
NATIVE_UI = ("AXButton", "AXTextField", "AXPopUpButton", "AXMenuButton", "AXRadioButton", "AXCheckBox", "AXLink", "AXToolbar", "AXTabGroup",
             "AXMenuBar", "AXMenu", "AXScrollBar", "AXSheet")


def _off_native_ui(nm, x, y):
    """网页区读不到时(Chrome 被别的窗口整个盖着就没有网页结构)核对落点:在窗口里、在工具栏和标签条下面、
    不压着浏览器自己的任何控件 → True。读不到 / 有弹框 → False(宁可不点)。"""
    from seeu import act as _act, ax
    try:
        win = _act._key_window(ax.app_element(_act._pid(nm))[0])
        f = ax.frame(win) if win is not None else None
        if not f or not (f[0] + 4 <= x <= f[0] + f[2] - 4 and f[1] + 4 <= y <= f[1] + f[3] - 4):
            return False
        bars, stack, n, t0 = [], [win], 0, time.time()
        while stack:
            e = stack.pop()
            n += 1
            if n > 3000 or time.time() - t0 > WEB_RECT_S:
                return False
            role, g = ax.attr(e, "AXRole"), ax.frame(e)
            if role in NATIVE_UI and g:
                if role in ("AXSheet", "AXMenu") or g[0] - 2 <= x <= g[0] + g[2] + 2 and g[1] - 2 <= y <= g[1] + g[3] + 2:
                    return False
                if role in ("AXToolbar", "AXTabGroup"):
                    bars.append(g[1] + g[3])
            if role != "AXWebArea":
                stack.extend(ax.attr(e, "AXChildren") or [])
        return bool(bars) and y > max(bars) + 2
    except Exception:   # noqa: BLE001
        return False


def _close_urlbar(nm):
    """真火狐:地址栏的下拉提示开着时盖在网页上方,按屏幕位置点网页会点中里面的历史网址、把这一页带走 → 先按 Esc 收起来再点。
    回 False = 还开着、收不起来,别点(读不到焦点在哪时照点:多半没开)。只有火狐的下拉画在自己窗口里;别的浏览器另开小窗口,不归这里。"""
    if _pkey(nm) != "firefox":
        return True
    try:
        from seeu import act as _act, ax as _ax, bgkey as _bk
        pid = _act._pid(nm)
        for k in range(3):
            if _act._focus_in_webarea(nm) is not False:
                return True
            f = _ax.attr(_ax.app_element(nm)[0], "AXFocusedUIElement")
            if f is None or _ax.attr(f, "AXRole") == "AXComboBox" and not _ax.attr(f, "AXExpanded"):      # 没开着:不按,免得动到用户在地址栏里打的字
                return True
            if k == 2 or _ax.attr(f, "AXRole") not in ("AXComboBox", "AXStaticText"):      # 选到下拉里的某一条时焦点是 AXStaticText
                return k < 2
            _bk.press(pid, "escape")         # 只收下拉,不动地址栏里的字
            time.sleep(0.3)
    except Exception:   # noqa: BLE001
        return False
    return False


def give_focus(app, cur, it):
    """Chrome 同内核、火狐(插件那条路):刚切过来的标签,浏览器还没把键盘焦点交给网页,按键会全丢 → 在这一项上后台点一下,
    让它交过去(不切前台、不动鼠标;浏览器被盖着、在别的桌面也行)。回 True = 焦点在网页里了(或本来就在 / 查不出)、False = 没交成。
    🔴 已排除:给网页区写 AXFocused —— 会把浏览器拉到最前面、把用户切走桌面。"""
    if cur.get("route") != "插件":
        return True
    from seeu import act as _act, bgclick as _bg
    if _act._focus_in_webarea(app) is not False:
        return True
    if user_busy(app):                       # 用户正在地址栏、查找栏里打字:点一下会把光标抢走,后面的字进文档
        return False
    tid = (cur.get("tab") or {}).get("id")
    if tab_in_front(app, tid) is not True:
        return False
    nm = _name(app)
    wins = [w for w in _bg.window_candidates(nm) if w.get("name")]
    if windows_unsure(app, wins, tid):
        return False
    try:
        x, y = _ph_screen_point(_page_act(app, cur, it, "probe", "center"))
        r = _web_rect_once(nm, x, y)
        if not (r is True or r is None and _off_native_ui(nm, x, y)) or not _close_urlbar(nm):
            return False
        _bg.tap(nm, x, y)
    except Exception:   # noqa: BLE001
        return False
    time.sleep(GIVE_FOCUS_S)
    return _act._focus_in_webarea(app) is not False


def focus_field(app, target, tab=None, cur=None):
    """按键要先点进某个框时:浏览器还没把键盘焦点交给网页 → 先交过去。只对能打字的框做(按钮点两下会出事)。"""
    try:
        cur = cur or _last.get(app)
        if not cur or cur.get("route") != "插件" or not _same_tab(cur, tab):
            return
        it = next((x for x in cur["items"] if str(x["id"]) == str(target)), None)
        if it and not it.get("secret") and re.match(r"(textbox|searchbox|combobox|textarea|input(:(text|search|email|url|tel|number))?)$", it.get("role") or "") \
                and not _is_select(it):
            give_focus(app, cur, it)
    except Exception:   # noqa: BLE001 —— 交不成后面 keys_lost 会拦
        pass


def keys_lost(app, key, mods=()):
    """Chrome 同内核、火狐(插件那条路):键盘焦点明确不在网页里 → 给网页按的键会丢、或落进地址栏。⌘ 组合键和 Esc 归浏览器自己,不算。"""
    from seeu import safety, act as _act
    if _cdp(app) or not _pkey(app) or not plugin_ready(app):
        return False
    if safety.norm_key(key) == "escape" or "cmd" in (safety.norm_mods(mods) or []):
        return False
    return _act._focus_in_webarea(app) is False


def _tap_canvas(app, cur, it, allow=None, use_real=True):
    """点画布正文 = 放光标。先网页脚本点(后台);光标没进编辑器、AI 又点同一个 → 真点击那条路。"""
    rt = cur["route"]
    tid = (cur.get("tab") or {}).get("id")
    act = (lambda a, i: call(app, "act", tab=tid, i=i, action=a)) if rt == "插件" else \
          (lambda a, i: _ae_act(app, cur, it if i >= 0 else None, a))
    k = _react_key(app, cur, it)
    t = _no_react.pop(k, None)
    real = use_real and t is not None and time.time() - t < REAL_RETRY_S
    r = {}
    if real:
        r = _tap_real(app, cur, it, allow)
        if r.get("outcome") not in ("delivered", "unverified"):
            return r
    else:
        focused = give_focus(app, cur, it)
        r0 = act("click", it["id"] - 1) or {}
        _last.pop(app, None)
    time.sleep(CANVAS_WAIT_S)
    st = act("caret", -1)
    note = CANVAS_OPENED_TL if not real and r0.get("tl") else CANVAS_OPENED_MOVED if not real and r0.get("moved") else CANVAS_OPENED_NOTE
    if not real and not focused:
        note = CANVAS_NO_FOCUS
    if not real and not st.get("editable"):      # 正中是空白的表(行少的多维表格)→ 再点左上角第一格附近
        try:
            (call(app, "act", tab=tid, i=it["id"] - 1, action="click", value="tl") if rt == "插件" else _ae_act(app, cur, it, "click", "tl"))
            time.sleep(CANVAS_WAIT_S)
            st, note = act("caret", -1), CANVAS_OPENED_TL
        except (WebError, aejs.AEError):
            pass
    how = {"how": r["how"]} if r.get("how") else {}
    if st.get("editable") and (not st.get("same") or r.get("outcome") == "delivered"):      # 真点进正文 = 选区收回来了
        stuck_clear(app, url=cur.get("url"))
    elif st.get("editable") and sel_stuck(app, tid):      # 光标本来就在里面:看不出这一下点没点上,全选可能还在
        return _result(rt, "unverified", CANVAS_STUCK, state=st, **how)
    if st.get("editable") and not st.get("same"):
        return _result(rt, "delivered", None, state=st, note=note, **how)
    if st.get("editable"):
        return _result(rt, "unverified", CANVAS_SAME, state=st, **how)
    if real:
        return _result(rt, "unverified", TAP_REAL_NONE, state=st, **how)
    _no_react[k] = time.time()
    return _result(rt, "unverified", CANVAS_NO_CARET, state=st)


def _typed_ok(st, text):
    """打字后核对:网页里比好的 has 优先;老插件没有 has 就照旧拿回传的前 200 字比(超过 200 字的只比前 200)。"""
    if isinstance(st.get("has"), bool):
        return st["has"]
    v, t = st.get("value") or "", str(text)
    return t in v or (len(t) > 200 and len(v) >= 200 and t.startswith(v[:150]))


@_guard
def type(app, target, text, mode="replace", tab=None):
    """往输入框打字。mode=replace 清空再写(整篇是一个框、里面已有内容的编辑器会拒,见 has_content)/ append 接在后面 /
    replace_all 明确要整篇替换。不按回车、不提交。"""
    if mode not in ("replace", "append", "replace_all"):
        return _result(None, "failed", f"不认识的 mode:{mode}(只认 replace / append / replace_all)", code="bad_args")
    from seeu import safety
    try:
        safety.check_text(text)
    except safety.Refused as ex:
        return _result(None, "refused", str(ex))
    cur, it = _pick(app, target, tab)
    if it.get("secret"):
        return _result(cur["route"], "refused", f"{_secret_name(it)},SeeU 不碰")
    if it.get("role") == "canvas":
        return _result(cur["route"], "ineffective", CANVAS_BY_NUMBER, code="canvas")
    if cur["route"] == "插件" and _is_select(it):
        # 老插件(0.1.1,没在扩展程序页重新加载)对下拉框「打字」报浏览器内部错,看不出原因 →
        # 下拉框一律发 select(老插件也认);新插件两种写法走同一个 pickOption
        st = call(app, "act", tab=cur["tab"]["id"], i=it["id"] - 1, action="select", value=str(text))
        if not isinstance(st.get("has"), bool):
            return _result("插件", "unverified", OLD_EXT_NOTE, state=st)
        return _fuzzy_note(_result("插件", "delivered" if st["has"] else "ineffective",
                                   None if st["has"] else "没选上这一项", state=st), st, text)
    if cur["route"] == "插件":
        st = _ed_type(lambda a, v, m: call(app, "act", tab=cur["tab"]["id"], i=it["id"] - 1, action=a, value=v, mode=m), text, mode, it)
        cv = _type_result("插件", st, text)
        if cv:
            return cv
        ok = _typed_ok(st, text)
        return _fuzzy_note(_result("插件", "delivered" if ok else "ineffective",
                                   None if ok else "写完读回没看到这段字", state=st), st, text)
    if cur["route"] in ("开关", "调试端口"):
        st = _ed_type(lambda a, v, m: _ae_act(app, cur, it, a, v, m), text, mode, it)
        cv = _type_result(cur["route"], st, text)
        if cv:
            return cv
        ok = _typed_ok(st, text)
        if ok and cur["route"] == "开关":
            aejs.refresh_seen(_name(app), cur["tab"]["id"], asked=cur.get("asked_tab"))
        return _fuzzy_note(_result(cur["route"], "delivered" if ok else "ineffective",
                                   None if ok else ("没选上这一项" if _is_select(it) else "写完读回没看到这段字"),
                                   state=st), st, text)
    if it.get("ax_role") == "AXPopUpButton" or _is_select(it):
        # 辅助功能选不了网页下拉框(会弹出菜单抢前台);往里写值 / 按键结果没法核实,宁可不做
        # 走到辅助功能不一定是名单的原因(没装插件、没开开关、Firefox 也走这里)→ 不写死「加名单」
        return _result("辅助功能", "failed", "这是下拉框,SeeU 现在走的这条路(辅助功能)选不了网页下拉框;"
                       f"请用户自己选「{text}」,或照 SeeU 给的提示换一条能选的路(装好浏览器插件 / 打开开关 / 把网站加进名单)再试")
    return _ax_type(app, it, str(text), "replace" if mode == "replace_all" else mode)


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
        aejs.sweep_own(_name(app))     # SeeU 自己开的空窗口(0 个标签)顺手关掉
        allt = aejs.tabs(_name(app))
        aejs.remember(_name(app), allt)    # 交给 AI 的编号记下网址(Safari 挪位时找回)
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
        if r.get("id") not in (None, ""):
            _recent[app] = r["id"]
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
        aejs.refresh_seen(n, tid)     # 记成加载完的真实网址(重定向、补 /)
        _last.pop(app, None)
        return dict(id=tid, allowed=isee.active() or aejs.is_allowed(url), loaded=loaded, route="开关")
    aejs.open_bg(n, url)                # 浏览器没开着:冷启动会抢前台,抢了就切回去
    if n in aejs.SAFARI and _ae_on(app):   # 刚拉起来开关才查得到:接着按开关那条路给标签编号
        try:
            cur = aejs.current(n)
            aejs.mark_own(n, cur["id"])   # open -g 新建的窗口记下(空了以后收掉)
            loaded = aejs.wait_loaded(n, cur["id"], timeout)
            aejs.refresh_seen(n, cur["id"])
            return dict(id=cur["id"], allowed=isee.active() or aejs.is_allowed(url), loaded=loaded, route="开关")
        except aejs.AEError:
            pass
    aejs.show(n)                        # 开关走不了:辅助功能要看得见窗口,放出来(不抢前台)
    return dict(id=None, allowed=None, loaded=None, note="没有插件和开关:用系统命令后台打开,读的时候要它在前面那个标签页")


def activate(app, tab):
    r = call(app, "activate", tab=tab)
    _last.pop(app, None)
    _recent[app] = tab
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


# 遍历网页控件树除了深度,再限控件数和时间(网页很大或浏览器卡住时,一遍就可能走很久)
WEBAREA_NODES = 5000          # 找网页区域:每个窗口最多数这么多控件
TABS_NODES, TABS_S = 2000, 2.0  # 列标签页:最多数这么多控件 / 这么多秒


def _ax_webarea(ax, el, wait_s=5.0):
    t0 = time.time()
    while True:
        for w in _ax_windows(ax, el):
            stack, n = [(w, 0)], 0
            while stack and n < WEBAREA_NODES and time.time() - t0 <= wait_s:
                n += 1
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
    try:
        bk.type_to(_name(app), text, enter=False)
    except ax.AXRetry as ex:          # Safari 不收键、垫完窗口不对:没打,先点一下 / 稍后再试
        _last.pop(app, None)
        rec.update(end="键盘补打没做 → " + str(ex.code)); _axtype_log(rec)
        return _result("辅助功能", ex.outcome, str(ex), code=ex.code)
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
    t0 = time.time()
    for w in _ax_windows(ax, el)[:1]:
        stack, n = [(w, 0)], 0
        while stack and n < TABS_NODES and time.time() - t0 <= TABS_S:
            n += 1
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
    insert_image = _sched.scheduled("web_type")(insert_image)
    read_body = _sched.scheduled("web_type")(read_body)  # 读整份要全选一下,别的任务这时打字会盖掉整篇 → 跟打字同一把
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
