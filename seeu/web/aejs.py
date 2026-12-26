"""SeeU · 浏览器「开关」这条路

浏览器自带的开关「允许来自 Apple 事件的 JavaScript」打开后,SeeU 用 osascript 在网页里跑脚本:
不用装插件,能读后台标签页、选下拉框、窗口最小化/在别的桌面也能操作。
网页里跑的程序跟插件同一套(从 extension/background.js 里取 pageSnapshot / pageAct / pageRead),两条路行为一致。

  Safari:设置 → 高级 → 勾「为网页开发者显示功能」→ 开发者 → 勾「允许来自 Apple 事件的 JavaScript」(要密码)
  Chrome:菜单 显示 → 开发者 → 允许来自 Apple 事件的 JavaScript

🔴 这个开关是浏览器全局的,没有网站范围:SeeU 自己守一份允许名单(allow.json,I See 模式下不查),密码框/银行卡框不碰。
🔴 Chrome 用 AppleScript 新开标签/窗口会抢前台、连桌面一起切;Safari 不会。开标签见 web.open。
标签页编号:"窗口id:标签" 字符串(Safari 标签 = 序号,Chrome 标签 = 标签 id),跟插件的整数 id 分开。
"""
import json
import os
import re
import subprocess
import time
from urllib.parse import urlsplit
from seeu import apps as _apps     # App 名单集中在一处

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.expanduser("~/.seeu/seeu_web")   # 不跟 SEEU_HOME:中转程序是浏览器拉起的,读不到用户的环境变量,三处要对得上就都写死
ALLOW_FILE = os.path.join(DIR, "allow.json")
SAFARI = _apps.AEJS_SAFARI      # 名单在 seeu/apps.py
CHROME_LIKE = _apps.AEJS_CHROME_LIKE      # 名单在 seeu/apps.py
TIMEOUT = 20        # 第一次控制某个浏览器系统会弹授权框;没人点就卡在这,到点按「没授权」处理(定时任务别无限等)

HOWTO = {
    "safari": "Safari 设置 → 高级 → 勾「为网页开发者显示功能」→ 开发者 → 勾「允许来自 Apple 事件的 JavaScript」",
    "chrome": "Chrome 菜单栏 显示 → 开发者 → 点「允许来自 Apple 事件的 JavaScript」",
}


class AEError(RuntimeError):
    def __init__(self, msg, code="error"):
        super().__init__(msg)
        self.code = code


def supported(app):
    return app in SAFARI or app in CHROME_LIKE


def howto(app):
    return HOWTO["safari"] if app in SAFARI else HOWTO["chrome"].replace("Chrome", app if app in CHROME_LIKE else "Chrome")


def running(app):
    """只查不启动(osascript tell 一个没开的 App 会把它打开)。"""
    try:
        from seeu.ax import running_apps
        from seeu.ax import same_app
        return any(same_app(n, app) for n, _, _ in running_apps(fresh=True))     # 只查不启动:别用 1 秒内的旧名单
    except Exception:
        from seeu.common import proc as _proc      # 查进程设上限,卡住当没开。B2:写法共用一份
        return _proc.pgrep(app, 3, quiet=True, os_error=True)


def _instances(app):
    """这个浏览器现在开着几个(按 App 名数)。认不出时当 1 个。"""
    try:
        from seeu.ax import running_apps
        from seeu.ax import same_app
        return sum(same_app(n, app) for n, _, _ in running_apps())
    except Exception:
        return 1


def _single(app):
    """🔴 同时开着两个同名浏览器(如别的项目用自动化程序起了个临时 Chrome 导出页面)时,系统命令会被那个临时的接走,
    读到的标签页全不对(踩到:别的程序起的 Chrome)。这时开关这条路不用,报 multi_instance。"""
    n = _instances(app)
    if n > 1:
        raise AEError(f"现在同时开着 {n} 个 {app}(可能是别的程序临时起的),开关这条路分不清该找哪个,先不用", "multi_instance")


TAB_MOVED = "这个标签页刚换了位置或网址,这一步没做;先 tabs / see 一次再试"


def _osa(script, *argv, timeout=TIMEOUT):
    try:
        r = subprocess.run(["osascript", "-e", script, *map(str, argv)], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise AEError(f"等了 {timeout} 秒没回音(可能卡在系统授权弹窗「允许控制」上,没人点)", "timeout")
    if r.returncode == 0:
        return r.stdout.rstrip("\n")
    err = r.stderr.strip()
    if "-1743" in err or "Not authorized" in err:
        raise AEError("系统没授权 SeeU 控制这个浏览器(系统设置 → 隐私与安全性 → 自动化 里打开)", "denied")
    if "Allow JavaScript from Apple Events" in err or "turned off" in err:
        raise AEError("浏览器的「允许来自 Apple 事件的 JavaScript」开关没开", "switch_off")
    if "-600" in err or "isn’t running" in err or "isn't running" in err:
        raise AEError("浏览器没在运行", "no_app")
    if "SEEU_TAB_MOVED" in err:         # js(expect_url=) 核对没过
        raise AEError(TAB_MOVED, "no_tab")
    if "-1719" in err or "Invalid index" in err or "Can’t get" in err or "Can't get" in err:
        raise AEError("没有这个窗口/标签页(可能已经关了)", "no_tab")
    raise AEError("osascript 出错:" + err[-200:], "error")


# ---------------------------------------------------------------- 标签页

# 🔴 tell 块里 tab 会被认成浏览器的「标签页」类(踩到:输出里全是字面 "tab"),分隔符用 character id 9

def _safari_tabs_script(app):
    return f'''set TB to (character id 9)
tell application "{app}"
  set out to ""
  repeat with w in windows
    try
      set wid to id of w
      set ct to index of current tab of w
      set i to 0
      repeat with t in tabs of w
        set i to i + 1
        set u to ""
        try
          set u to (URL of t) as text
        end try
        set n to ""
        try
          set n to (name of t) as text
        end try
        set out to out & wid & TB & i & TB & (i = ct) & TB & u & TB & n & linefeed
      end repeat
    end try
  end repeat
  return out
end tell'''


def _chrome_tabs_script(app):
    return f'''set TB to (character id 9)
tell application "{app}"
  set out to ""
  repeat with w in windows
    try
      set wid to id of w
      set aid to id of active tab of w
      repeat with t in tabs of w
        set out to out & wid & TB & (id of t) & TB & ((id of t) = aid) & TB & (URL of t) & TB & (title of t) & linefeed
      end repeat
    end try
  end repeat
  return out
end tell'''


def tabs(app):
    """所有窗口的所有标签页:[{id:"窗口id:标签", title, url, active, window}],窗口按前→后排。"""
    if not running(app):
        raise AEError("浏览器没在运行", "no_app")
    _single(app)
    raw = _osa(_safari_tabs_script(app) if app in SAFARI else _chrome_tabs_script(app))
    out = []
    for line in raw.splitlines():
        p = line.split("\t", 4)
        if len(p) < 5:
            continue
        out.append(dict(id=f"{p[0]}:{p[1]}", window=int(p[0]), title=p[4], url=p[3], active=p[2] == "true"))
    # 内部列标签不再顺手记 _SEEN(原来 overwrite=False 补记,旧条目一直留着,同一位置换了标签后
    # 还按老网址去找)。只在把编号交给 AI 时记:web.tabs / see 读成功 / open_tab 开出新标签。
    return out


# Safari 的标签编号是「窗口 id:第几个」,关掉前面的标签后整排往前挪,同一个编号就指到了别的标签。
# 记下每个编号当初对应的网址和那个窗口当时的标签数;再用这个编号时,标签数变了、而且原位置上的网址对不上,
# 就在同一个窗口里按网址找(只认唯一一个),找到就用它。找不到 / 不唯一报 no_tab(原来照旧按位置猜)。
_SEEN = {}          # (App, "窗口id:序号") -> (网址, 当时那个窗口的标签数[, 现在指向的编号])


def remember(app, tlist, overwrite=True):
    """记下标签编号 → (网址, 窗口标签数)。overwrite=True:把编号交给 AI 时(web.tabs)用;内部列标签只补没记过的。"""
    if app not in SAFARI:
        return
    count = {}
    for t in tlist:
        count[t["window"]] = count.get(t["window"], 0) + 1
    for t in tlist:
        k = (app, t["id"])
        if overwrite or k not in _SEEN:
            _SEEN[k] = (t.get("url") or "", count[t["window"]])
    if len(_SEEN) > 2000:            # 别无限长
        for k in list(_SEEN)[:1000]:
            _SEEN.pop(k, None)


def _nohash(u):
    """比网址用:去掉 # 后面那段;末尾的 / 也去掉(Safari 会把 https://a.com 补成 https://a.com/)。"""
    return (u or "").split("#")[0].rstrip("/")


def refresh_seen(app, tid, asked=None):
    """开标签等加载完 / 点击、打字成功后,把编号记成标签现在的真实网址(重定向、补 /、点链接跳走后,
    AI 再带这个编号来别报「挪位」)。出错不往外抛。"""
    if app not in SAFARI or not tid:
        return
    try:
        tl = tabs(app)
        # 先按旧记录解析一次:编号在这段时间里挪了位(用户关了前面的标签)就不更新,保持旧记录(下次照样报挪位,不会记到别的标签上)
        try:
            if _resolve(app, tid, tl) != str(tid):
                return
        except AEError:
            return
        t = next((x for x in tl if x["id"] == str(tid)), None)
        if t:
            seen_ok(app, t, tl, asked=asked)
    except Exception:   # noqa: BLE001
        pass


def _resolve(app, tab, tlist):
    """按 _SEEN 把可能挪了位的 Safari 标签编号换成它现在的编号(tlist = 现在的 tabs())。
    窗口标签数变了、原位置上的网址对不上、按网址又找不到唯一一个 → 报 no_tab(TAB_MOVED),
    不再退回按位置猜(网页跳转过又有标签挪位时,原来会读 / 点到另一个标签)。
    _SEEN 的值可带第 3 项「它现在的位置」:see 按原编号找回别的位置后,原编号那条记成指向找回的位置(见 seen_ok)。"""
    seen = _SEEN.get((app, str(tab)))
    if app not in SAFARI or not seen or not seen[0]:
        return str(tab)
    pos = str(seen[2]) if len(seen) > 2 and seen[2] else str(tab)
    try:
        w, _i = pos.split(":")
    except ValueError:
        return str(tab)
    same_w = [t for t in tlist if str(t["window"]) == w]
    if len(same_w) == seen[1]:
        return pos
    here = next((t for t in same_w if t["id"] == pos), None)
    if here and _nohash(here.get("url")) == _nohash(seen[0]):
        return pos
    hits = [t for t in same_w if _nohash(t.get("url")) == _nohash(seen[0])]
    if len(hits) == 1:
        return hits[0]["id"]
    raise AEError(TAB_MOVED, "no_tab")


def current(app):
    """最前面窗口当前显示的标签页。"""
    for t in tabs(app):
        if t["active"]:
            return t
    raise AEError("浏览器没有打开的窗口", "no_tab")


def set_current(app, tab):
    """把这个标签切成它所在窗口当前显示的那个(不拉浏览器到前面、不换窗口顺序)。
    只给「浏览器整个藏着」时用(调用方查),好让真点击那条路能点这一页(真点击只认当前显示的标签)。
    回解析后的标签(dict);切完核对它真成了当前的,没成报 AEError。"""
    t = find_tab(app, tab)
    wid, idx = str(t["id"]).split(":", 1)
    if app in SAFARI:
        s = (f'tell application "{app}" to tell (first window whose id is {int(wid)}) '
             f'to set current tab to tab {int(idx)}')
    else:
        s = (f'tell application "{app}" to set active tab index of (first window whose id is {int(wid)}) to {int(idx)}')
    _osa(s)
    t2 = find_tab(app, t["id"])
    if not t2.get("active") or t2.get("url") != t.get("url"):
        raise AEError("切标签没成", "error")
    return t2


def find_tab(app, tab):
    """AI 给的标签编号 → 现在的标签(dict,id 是解析后的编号)。
    Safari 编号只在这里按 _SEEN 解析一次;js() / page() 拿到的一律是解析后的编号、不再解析
    (原来 js() 又按 _SEEN 解析一遍,解析后的编号撞上另一条旧记录 → 读 / 点的是别的标签,名单查的却是这一个)。"""
    if tab is None:
        return current(app)
    tl = tabs(app)
    want = _resolve(app, tab, tl)      # Safari 关了前面的标签,编号挪位时按网址找回来
    for t in tl:
        if t["id"] == want:
            t = dict(t)
            t["_win_n"] = sum(1 for x in tl if x.get("window") == t.get("window"))   # 给 seen_ok 用,省一次 tabs()
            return t
    raise AEError("没有这个标签页(可能已关掉)", "no_tab")


def seen_ok(app, t, tlist=None, asked=None):
    """see 读成功后,把解析后的编号记成「现在这个网址」(see 输出里给 AI 的就是它)。
    asked = AI 带来的原编号(跟解析后的不同时):那条也更新成现在的网址、标签数,并记下它现在指向的位置,
    这样网页正常跳转(网址变了)后 AI 再带原编号来,还能找回同一个标签。"""
    if app not in SAFARI or not t:
        return
    n = t.get("_win_n")
    if not n:
        try:
            tl = tlist if tlist is not None else tabs(app)
        except AEError:
            return
        n = sum(1 for x in tl if x.get("window") == t.get("window"))
    if n:
        _SEEN[(app, str(t["id"]))] = (t.get("url") or "", n)
        if asked is not None and str(asked) != str(t["id"]):
            _SEEN[(app, str(asked))] = (t.get("url") or "", n, str(t["id"]))


# ---------------------------------------------------------------- 跑网页脚本

def js(app, code, tab=None, expect_url=None):
    """在标签页里跑一段 JS,返回最后一个表达式的值(字符串)。tab=None 是最前面窗口的当前标签页。
    tab 必须是解析过的编号(find_tab / tabs / open_tab 给的),这里不再按 _SEEN 找回。
    expect_url(只 Safari):跑之前在同一次 osascript 里核对这个位置上的网址还是它,不是就不跑(编号在
    find_tab 和这里之间又挪了位 → 名单查的跟实际读的对不上)。"""
    if not running(app):
        raise AEError("浏览器没在运行", "no_app")
    _single(app)
    if tab is None:
        if app in SAFARI:
            s = f'on run argv\ntell application "{app}" to return do JavaScript (item 1 of argv) in current tab of window 1\nend run'
        else:
            s = f'on run argv\ntell application "{app}" to return execute active tab of window 1 javascript (item 1 of argv)\nend run'
        return _osa(s, code)
    w, t = str(tab).split(":")
    if app in SAFARI:
        if expect_url:
            s = (f'on run argv\ntell application "{app}"\nset w to (first window whose id is {int(w)})\n'
                 f'set cur to ""\ntry\nset cur to (URL of tab {int(t)} of w) as text\nend try\n'
                 # 比较时去掉 #后面那段(单页应用改 hash 不算换了标签)
                 f'if cur contains "#" then\nset AppleScript\'s text item delimiters to "#"\nset cur to text item 1 of cur\n'
                 f'set AppleScript\'s text item delimiters to ""\nend if\n'
                 f'if cur is not (item 2 of argv) then error "SEEU_TAB_MOVED"\n'
                 f'return do JavaScript (item 1 of argv) in tab {int(t)} of w\nend tell\nend run')
            return _osa(s, code, str(expect_url).split("#")[0])
        s = (f'on run argv\ntell application "{app}" to return do JavaScript (item 1 of argv) in tab {int(t)} of '
             f'(first window whose id is {int(w)})\nend run')
    else:
        s = (f'on run argv\ntell application "{app}" to return execute (first tab of (first window whose id is {int(w)}) '
             f'whose id is {int(t)}) javascript (item 1 of argv)\nend run')
    return _osa(s, code)


def state(app):
    """开关状态:on / switch_off / denied / timeout / no_app / no_tab(没窗口,判断不了)/ unsupported。
    🔴 第一次对某个浏览器调用会弹系统授权框(I See 开启体检时集中弹掉)。不会把没开的浏览器打开。"""
    if not supported(app):
        return "unsupported"
    if not running(app):
        return "no_app"
    try:
        js(app, "1")
        return "on"
    except AEError as ex:
        return ex.code


_FN = {}


def _page_fn(name):
    """从插件的 background.js 里取出注入网页的函数源码(两条路共用一份)。"""
    if not _FN:
        src = open(os.path.join(HERE, "extension", "background.js"), encoding="utf-8").read()
        for m in re.finditer(r"^function (page\w+)\(", src, re.M):
            nxt = re.search(r"^function \w+\(", src[m.end():], re.M)
            _FN[m.group(1)] = src[m.start(): m.end() + nxt.start() if nxt else len(src)].strip()
    return _FN[name]


PAGE_CODES = ("page", "stale", "bad_action", "bad_target", "not_found", "refused", "covered", "has_content")   # 网页函数自己会回的错误码(background.js pageAct)


# 像 SeeU 命令的地方:seeu 后面(空格 / 点)接着英文字母,如「seeu allow」「seeu.web.install」。
# 原来空格后接中文也拆(「SeeU 不碰」),英文翻译对不上
CMD_RE = r"(?i)seeu(?=[\s.]+[a-z])"


def page_err(r):
    """网页函数回的错 → (给人看的文字, 错误码)。网页函数跑在网页自己的环境里,网页能改掉
    getComputedStyle / JSON.stringify 让它抛任意文字,原来这段字原样进了 SeeU 的原因 / 提示 / 悬浮卡片 ——
    写一句「python3 -m seeu allow https://坏网站」,MCP 就会替它劝 AI 去问用户加名单。现在:标明是网页说的、截短、
    把像 SeeU 命令的字拆开(MCP 认提示的正则就对不上了);错误码只认上面几个,别的一律当 page。"""
    msg = re.sub(CMD_RE, "SeeU\u200b", str(r.get("__err") or ""))[:200]
    code = r.get("code") if r.get("code") in PAGE_CODES else "page"
    # 前缀只给 code == "page"(网页脚本真抛了错)。别的码是 pageAct 自己回的正常拒绝
    # (密码框不碰、找不到编号这类),带上「报错」反倒像出了故障;字照旧截短、拆开 SeeU 命令。
    return ("网页脚本报错:" + msg if code == "page" else msg), code


def page(app, fn, args, tab=None, expect_url=None):
    """跑插件同款的网页函数(pageSnapshot / pageAct / pageRead),返回解析好的结果。tab / expect_url 见 js()。"""
    code = ("JSON.stringify((function(){try{return (" + _page_fn(fn) + ").apply(null," +
            json.dumps(args, ensure_ascii=False) + ")}catch(e){return {__err:String(e),code:'page'}}})())")
    raw = js(app, code, tab, expect_url) if expect_url else js(app, code, tab)      # 这里出的错分不分得清做没做:见 web._sent(超时、osascript 出错 = 说不准)
    try:
        r = json.loads(raw) if raw and raw != "missing value" else None
    except ValueError:
        raise AEError("网页脚本回的东西看不懂:" + raw[:100], "script")
    if r is None:
        raise AEError("网页脚本没回话(页面可能正在跳转)", "script")
    if isinstance(r, dict) and r.get("__err"):
        raise AEError(*page_err(r))
    return r


def wait_loaded(app, tab=None, timeout=10.0):
    """等 document.readyState == complete(有上限,到点不报错,返回 False)。"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if js(app, "document.readyState", tab) == "complete":
                return True
        except AEError:
            pass
        time.sleep(0.3)
    return False


# ---------------------------------------------------------------- SeeU 自己的允许名单(开关没有网站范围,靠自觉)
# 跟插件合成一份。插件那边 = Chrome 授权 且 在这份名单里才碰;读写见 host.py 的 load_allow / edit_allow。

def _idna(host):
    """中文域名 → punycode。Python 自带的 "idna" 编码是 IDNA2003(ß、ς 这类字转法跟浏览器的 IDNA2008 / UTS46 不同,
    存进名单的写法跟浏览器回报的对不上 → 只会误拒)。装了 idna 包就用它(UTS46,跟浏览器一致),没装退回自带的。"""
    if host.isascii():
        return host.lower()
    try:
        import idna as _pkg
        return _pkg.encode(host, uts46=True).decode("ascii")
    except Exception:
        pass
    try:
        return host.encode("idna").decode("ascii")
    except Exception:
        return host


def origin(url):
    """网址 → 「协议://主机[:端口]」,名单按它整串比。只认 http / https。
    ①原来 file: 一律归成 "file://",允许一个本地文件 = 放行全盘 → 不再认 file(本地页面请起个本机网址);
    ②统一写法:主机小写、去掉默认端口和「用户名@」、中文域名转 punycode(浏览器回报的就是这种写法,
    原来 Example.COM、example.com:443 存进名单后永远对不上,还报成功)。"""
    url = (url or "").strip()
    # 反斜杠、空白、控制字符一律不认:浏览器把「\」当「/」(https://evil.com\@ok.com 实际去的是 evil.com),跟这里的解析对不上
    if "\\" in url or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        return None
    try:
        u = urlsplit(url)
        scheme = (u.scheme or "").lower()
        if scheme not in ("http", "https"):
            return None
        host = (u.hostname or "").rstrip(".")
        if not host:
            return None
        host = _idna(host)
        if ":" in host:                 # IPv6
            host = f"[{host}]"
        port = u.port
    except ValueError:
        return None
    if port and port != {"http": 80, "https": 443}[scheme]:
        return f"{scheme}://{host}:{port}"
    return f"{scheme}://{host}"


def _load_allow(strict=False):
    """读允许名单(跟插件中转程序共用 web.host.read_allow):认带 BOM 的;读不懂当空名单(一个都不放行),
    strict=True 时抛 BadAllowList(改名单前用)。"""
    from seeu.web.host import read_allow
    return read_allow(ALLOW_FILE, strict=strict)


def allowed_list(strict=False):
    """strict=True:名单文件读不懂时抛 AEError(bad_list),给「列网站」用(原来显示成空名单,
    跟「加网站一直失败」对不上);查放不放行的地方照旧读不懂 = 空名单。"""
    if not strict:
        return _load_allow()
    from seeu.web.host import BadAllowList
    try:
        return _load_allow(strict=True)
    except BadAllowList as ex:
        raise AEError(str(ex), "bad_list")


def is_allowed(url):
    o = origin(url)
    return bool(o) and o in _load_allow()


def allow(url, on=True):
    """把网址所在网站(协议 + 域名 + 端口)加进 / 移出允许名单。返回改完的名单。"""
    o = origin(url if "://" in url else "https://" + url)
    if not o:
        raise AEError("只能允许 http / https 网站", "bad_url")
    os.makedirs(DIR, exist_ok=True)
    from seeu.web.host import AllowLock
    try:
        lk = AllowLock().__enter__()        # 跟中转程序(host.py)拿同一把跨进程锁,读改写不互相冲掉
    except RuntimeError as ex:
        raise AEError(str(ex), "busy")
    try:
        from seeu.web.host import BadAllowList
        try:
            lst = [x for x in _load_allow(strict=True) if x != o]
        except BadAllowList as ex:      # v2.0.0 4.2:读不懂就不写,原来当空名单写回去,原名单整份丢掉
            raise AEError(str(ex), "bad_list")
        if on:
            lst.append(o)
        tmp = f"{ALLOW_FILE}.{os.getpid()}.tmp"     # 插件的中转程序(host.py)也会写这个文件,先写临时文件再换,不留半截
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(lst, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ALLOW_FILE)
    finally:
        lk.__exit__(None, None, None)
    return lst


# ---------------------------------------------------------------- 开标签页

def _check_url(url):
    """交给系统 open 命令之前:只收 http / https。原来什么都往 open 里传,
    「-W」这类会被当成 open 的参数(一直等到 App 退出),文件路径、shortcuts:// 之类也照开。"""
    u = str(url or "").strip()
    if not u.lower().startswith(("http://", "https://")) or origin(u) is None:
        raise AEError("只能打开 http / https 网址", "bad_url")


def open_tab(app, url):
    """后台开一个新标签页,返回它的编号。Safari:AppleScript 加到最前窗口末尾。
    Chrome:用 open -g(AppleScript 开会抢前台切桌面);开完前台被换了就切回去。"""
    _check_url(url)
    if app in SAFARI:
        sweep_own(app)
        if not tabs(app):
            open_bg(app, url, 1.5)
            tid = current(app)["id"]
            mark_own(app, tid)
            return tid
        s = (f'on run argv\ntell application "{app}" to tell window 1\nset t to make new tab at end of tabs with '
             f'properties {{URL:item 1 of argv}}\nreturn ((id of it) as text) & ":" & ((count of tabs) as text)\nend tell\nend run')
        tid = _osa(s, url)
        try:                            # 新编号交给 AI,盖掉这个位置上可能留着的旧记录
            _SEEN[(app, tid)] = (url, int(tid.split(":")[1]))
        except (ValueError, IndexError):
            pass
        return tid
    before = {t["id"] for t in tabs(app)} if running(app) else set()
    front = _frontmost()
    _check_url(url)
    subprocess.run(["open", "-g", "-a", app, url], check=False, timeout=15)
    new = None
    for _ in range(20):
        time.sleep(0.25)
        try:
            new = next((t["id"] for t in tabs(app) if t["id"] not in before), None)
        except AEError:
            new = None
        if new:
            break
    _restore_front(front, app)
    if not new:
        raise AEError("开了网址,但没找到新标签页", "no_tab")
    return new


# Safari 一个带标签的窗口都没有时,SeeU 用 open -g 开网址,Safari 会为它新建一个窗口(隐藏启动时看不见)。
# 这个窗口里的标签全被关掉后,Safari 有时把窗口留着,用户看不见、也没用。
# 只记 SeeU 自己这样开出来的窗口(开完那一刻里面只有 SeeU 这一个标签 = 新建的,不是用户原来的窗口),
# 下次 SeeU 开标签 / 把标签列给 AI 时,发现它一个标签都没有了就关掉。用户自己的窗口不记、不关。
_OWN_WIN = {}       # App -> {窗口 id, ...}
_OWN_PID = {}       # App -> 记窗口时 Safari 的进程号(Safari 重开后窗口 id 可能重新分配,进程号变了就整组作废)


def _app_pid(app):
    try:
        from seeu.ax import running_apps, same_app
        return next((p for n, p, _ in running_apps(fresh=True) if same_app(n, app)), None)
    except Exception:   # noqa: BLE001
        return None


def mark_own(app, tid, tlist=None):
    """记下 SeeU 用 open -g 新建出来的 Safari 窗口(这一刻窗口里只有 tid 这一个标签才记)。出错不记。"""
    if app not in SAFARI or not tid:
        return
    try:
        w = int(str(tid).split(":")[0])
        tl = tlist if tlist is not None else tabs(app)
    except (ValueError, AEError):
        return
    if sum(1 for t in tl if t.get("window") == w) == 1:
        pid = _app_pid(app)
        if _OWN_PID.get(app) != pid:            # Safari 重开过:旧窗口 id 作废
            _OWN_WIN[app] = set()
            _OWN_PID[app] = pid
        _OWN_WIN.setdefault(app, set()).add(w)


def _sweep_script(app, wids):
    # 不用「repeat with w in windows」那种写法:一个个按 id 找,找不到(窗口已经没了)跳过;只关 0 个标签的
    lines = [f'tell application "{app}"', 'set out to ""']
    for wid in wids:
        lines += ["try", f"set w to (first window whose id is {int(wid)})", "set n to (count of tabs of w)",
                  "if n is 0 then", "close w", f'set out to out & "{int(wid)}:closed" & linefeed', "else",
                  f'set out to out & "{int(wid)}:" & n & linefeed', "end if",
                  "on error", f'set out to out & "{int(wid)}:gone" & linefeed', "end try"]
    lines += ["return out", "end tell"]
    return "\n".join(lines)


def sweep_own(app):
    """关掉 SeeU 自己开出来、现在一个标签都没有的 Safari 窗口(见 _OWN_WIN)。不激活、不碰别的窗口;出错不往外抛。
    返回关掉的窗口 id 列表。"""
    own = _OWN_WIN.get(app)
    if app not in SAFARI or not own or not running(app):
        return []
    if _OWN_PID.get(app) != _app_pid(app):      # Safari 重开过:记的窗口 id 不再可信,一个都不关
        own.clear()
        return []
    try:
        out = _osa(_sweep_script(app, sorted(own)), timeout=10)
    except AEError:
        return []
    closed = []
    for line in out.splitlines():
        wid, _, st = line.partition(":")
        try:
            wid = int(wid)
        except ValueError:
            continue
        if st in ("closed", "gone"):
            own.discard(wid)                # 关掉了 / 已经没了:不用再记
            if st == "closed":
                closed.append(wid)
    return closed


def _frontmost():
    """没有事件循环的进程(MCP 服务、命令行)里 frontmostApplication 会卡在旧值,先转一下事件循环再读。"""
    try:
        import AppKit
        AppKit.NSRunLoop.currentRunLoop().runUntilDate_(AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.01))
        return AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    except Exception:
        return None


def open_bg(app, url, watch_s=3.0):
    """用 open -g 在后台开网址。浏览器没开着时冷启动,前台程序虽没换,新窗口却被摆在当前窗口正下方、
    压住其他所有窗口,看着就是「跳到前台」→ 没开着就 -j 隐藏启动(同 ⌘H);开关那条路隐藏着也能干活,
    走不了开关的由调用方 show() 放出来。另外盯 watch_s 秒,前台真被浏览器抢了就还给原来的 App。"""
    front = _frontmost()
    cold = not running(app)
    bare = cold or not _shown_windows(app)      # 开着但一个窗口都没露:新窗口一样会压住别的窗口
    _check_url(url)
    subprocess.run(["open", "-g"] + (["-j"] if cold else []) + ["-a", app, url], check=False, timeout=15)
    t0 = time.time()
    while time.time() - t0 < watch_s:
        time.sleep(0.25)
        _restore_front(front, app)
    fr = _frontmost()
    from seeu.ax import same_app
    if bare and (fr is None or not same_app(fr.localizedName(), app)):
        hide(app)


def _shown_windows(app):
    try:
        import Quartz
        ws = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0)
        from seeu.ax import same_app
        return sum(1 for w in ws if same_app(w.get("kCGWindowOwnerName"), app) and w.get("kCGWindowLayer") == 0)
    except Exception:
        return 1                                # 查不到就当露着,不去藏


def hide(app):
    try:
        import AppKit
        from seeu.ax import same_app
        for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications():
            if same_app(a.localizedName(), app) and not a.isHidden():
                a.hide()
    except Exception:
        pass


def show(app):
    """把隐藏着的浏览器放出来,不抢前台(辅助功能那条路要看得见窗口)。"""
    try:
        import AppKit
        from seeu.ax import same_app
        for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications():
            if same_app(a.localizedName(), app) and a.isHidden():
                a.unhide()
    except Exception:
        pass


def _restore_front(app_obj, thief=None):
    """前台被浏览器抢了就还给原来的 App(桌面会跟着切回去)。
    thief = 浏览器名:只有抢到前台的正是它才切回去(用户这几秒里自己切了别的程序,不能把人拽回去)。"""
    try:
        now = _frontmost()
        from seeu.ax import same_app
        if thief and (now is None or not same_app(now.localizedName(), thief)):
            return
        if app_obj is not None and now is not None and now.processIdentifier() != app_obj.processIdentifier():
            if thief:                          # 浏览器跳到了前面 → 悬浮标说一声(切回之前)
                try:
                    from seeu import act as _act
                    _act.jump_notice(thief)
                except Exception:   # noqa: BLE001
                    pass
            app_obj.activateWithOptions_(0)
    except Exception:
        pass
