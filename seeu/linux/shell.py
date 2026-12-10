# -*- coding: utf-8 -*-
"""SeeU Linux 版 · 跟 GNOME 小插件(seeu@seeu-computeruse)打交道:窗口位置、鼠标位置、锁屏、提示条 / 代理点、安装。

小插件只在 GNOME 上有(Wayland 下普通程序拿不到别的窗口在哪,只能靠它)。没装 / 没加载 / 锁屏时 available() 是 False。
锁屏判断两道:① 小插件的名字不在(GNOME 锁屏时自动停用小插件);② logind 的 LockedHint。任何一道说锁着就当锁着。
"""
import json
import os
import shutil
import subprocess
import time

UUID = "seeu@seeu-computeruse"
NAME, PATH, IFACE = "org.seeu.SeeU", "/org/seeu_lib/SeeU", "org.seeu.SeeU"
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ext", UUID)
CALL_MS = 2000


class NoHelper(RuntimeError):
    """小插件不在(没装、装了还没重新登录、锁屏、不是 GNOME)。"""


def _bus():
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio
    return Gio, Gio.bus_get_sync(Gio.BusType.SESSION)


# 只读的问话:GNOME 一时卡住(没显卡加速的机器上,新窗口刚打开那一两秒;旧 Intel Mac)超时了就再问,
# 最多再问 2 次(合计最多约 6 秒)。会动东西的(挪指针、拉前台、写剪贴板…)不重发,免得做两遍。
READ_ONLY = {"Ping", "GetRects", "GetPointer", "GetFocus", "GetClipboard"}
RETRY = 2
# 小插件不在时(锁屏、被停用)org.seeu.SeeU 这个名字谁都能占:占了就能回假的「没锁屏」「窗口在这儿」、读走剪贴板、拿到挪指针的指令。
# 所以第一次调用先核对名字的主人是 gnome-shell(核对方法跟悬浮标认「手按」同一个:floatwin.sender_is_shell),
# 核对通过就记下它的唯一名(:1.x),之后所有调用直接发给这个唯一名,不再按公共名发(公共名中途换了主人也发不到别人那里)。
# 唯一名发不到(gnome-shell 重启了)或那边没有这个对象(小插件被停用,比如锁屏)时清掉记下的唯一名,重新核对一次。
_OWNER = [None]


def _gone(ex):
    """这次调用发不到小插件:唯一名没了,或那边没有 /org/seeu_lib/SeeU 这个对象(GDBus 对没导出的对象回 UnknownMethod「No such interface」)。
    老版本小插件没有某个方法(UnknownMethod「No such method」)不算,照旧往外抛,调用方自己退回老方法。"""
    m = str(ex)
    return (any(k in m for k in ("ServiceUnknown", "NameHasNoOwner", "UnknownObject", "UnknownInterface"))
            or ("UnknownMethod" in m and "No such interface" in m))


def _owner_changed(Gio, bus, dest):
    """回了 UnknownMethod:报错文字随 GLib 版本和系统语言变,不靠它认。公共名没人占了 / 换了主人 → 小插件不在了(停用、锁屏);
    主人还是 dest → 是老版小插件缺这个方法,照旧往外抛。"""
    try:
        return str(_dbus_ask(Gio, bus, "GetNameOwner", NAME)) != dest
    except Exception:   # noqa: BLE001   NameHasNoOwner 等
        return True


def _dbus_ask(Gio, bus, method, arg):
    from gi.repository import GLib
    r = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", method,
                      GLib.Variant("(s)", (arg,)), None, Gio.DBusCallFlags.NONE, 500, None)
    return r.unpack()[0]


def _shell_owner(Gio, bus):
    """公共名现在的主人(唯一名),核对过是 gnome-shell 才返回;名字没人占 / 主人不是 gnome-shell → NoHelper。"""
    from gi.repository import GLib
    from seeu.linux import floatwin
    try:
        owner = str(_dbus_ask(Gio, bus, "GetNameOwner", NAME))
    except GLib.Error as ex:
        if "NameHasNoOwner" in str(ex):
            raise NoHelper(why_missing()) from None
        raise RuntimeError(f"问不到 GNOME 小插件在总线上是谁:{ex}") from None
    if not floatwin.sender_is_shell(owner, lambda snd: int(_dbus_ask(Gio, bus, "GetConnectionUnixProcessID", snd)),
                                    lambda nm: str(_dbus_ask(Gio, bus, "GetNameOwner", nm))):
        raise NoHelper(why_missing())
    return owner


def _call(method, args=None, sig=None):
    Gio, bus = _bus()
    from gi.repository import GLib
    params = GLib.Variant(sig, args) if sig else None
    tries = 1 + (RETRY if method in READ_ONLY else 0)
    rechecked = False
    i = 0
    while True:
        dest = _OWNER[0]
        if not dest:
            dest = _OWNER[0] = _shell_owner(Gio, bus)
            rechecked = True
        try:
            r = bus.call_sync(dest, PATH, IFACE, method, params, None, Gio.DBusCallFlags.NO_AUTO_START, CALL_MS, None)
            break
        except GLib.Error as ex:
            if _gone(ex) or ("UnknownMethod" in str(ex) and _owner_changed(Gio, bus, dest)):
                _OWNER[0] = None
                if rechecked:
                    raise NoHelper(why_missing()) from None
                continue                            # 记下的唯一名不灵了:重新核对一次再发(这次没发出去,不算重发)
            i += 1
            if "Timeout" in str(ex) and i < tries:
                continue
            if "Timeout" in str(ex):
                raise RuntimeError(f"GNOME 一直没回话(问了 {tries} 次、每次等 {CALL_MS // 1000} 秒):桌面可能正卡着,等几秒再试") from None
            raise
    return r.unpack() if r is not None else ()


def available():
    try:
        _call("Ping")
        return True
    except Exception:   # noqa: BLE001
        return False


def ping():
    return json.loads(_call("Ping")[0])


def rects():
    """所有窗口,从下到上(z 越大越靠上)。坐标是屏幕逻辑像素;x/y/w/h 是窗口外框(不含阴影),buf_x/buf_y 含阴影的画布原点。"""
    return json.loads(_call("GetRects")[0])


def pointer():
    return tuple(_call("GetPointer"))


def toast(text, ms=3000):
    try:
        from seeu.linux.lang import tx
        _call("Toast", (tx(str(text)), int(ms)), "(su)")
    except Exception:   # noqa: BLE001   提示条只是显示,出错不影响动作
        pass


NEED_API = 2          # 第 3 段(借真鼠标、代理光标、悬浮标)要小插件第 2 版


def api():
    try:
        return int(ping().get("api") or 1)
    except Exception:   # noqa: BLE001
        return 0


def need_v2():
    """借真鼠标前查:小插件得是第 2 版(第 1 版没有挪指针 / 拉前台)。旧版抛 NoHelper。"""
    a = api()
    if a and a < NEED_API:
        raise NoHelper("SeeU 的 GNOME 小插件是旧版(没有借鼠标要用的功能):运行 python3 -m seeu 检查 --fix 换新版,然后注销重新登录一次")
    if not a:
        raise NoHelper(why_missing())


def warp(x, y):
    _call("Warp", (int(round(x)), int(round(y))), "(ii)")


def focus():
    return int(_call("GetFocus")[0])


def activate(wid):
    return bool(_call("Activate", (int(wid),), "(u)")[0])


def clipboard():
    """(剪贴板里有没有不是文字的东西, 文字)。"""
    other, text = _call("GetClipboard")
    return bool(other), text


def set_clipboard(text):
    _call("SetClipboard", (str(text),), "(s)")


def cursor(x, y, name="SeeU", color="#7F77DD", ms=60000, kind="move", key=None, auto=False):
    """代理光标(跟 Mac / Windows 同一套样子):kind = move | click(到点缩一下 + 波纹);ms = 停下多久淡出,0 = 收起。
    key = 哪个任务的光标(一个任务一只;不带 = 跟老调用共用一只);auto = 名牌按规则(只剩一只写 SeeU,多只写 name)。
    返回走到位要几秒(调用方可以等这么久再动手)。只是显示,出错返回 0。小插件老版本不认 key 就退回共用一只。"""
    try:
        if key:
            try:
                return float(_call("CursorK", (str(kind), int(round(x)), int(round(y)), str(name), str(color), int(ms), str(key), bool(auto)),
                                   "(siissusb)")[0])
            except NoHelper:
                raise
            except Exception:   # noqa: BLE001     老版本小插件没有 CursorK
                pass
        return float(_call("Cursor", (str(kind), int(round(x)), int(round(y)), str(name), str(color), int(ms)), "(siissu)")[0])
    except Exception:   # noqa: BLE001
        return 0.0


def cursor_wait(key, on=True):
    """排队中:这个任务的光标打瞌睡(飘 z + 变淡);on=False 轮到了收。只是显示。"""
    try:
        _call("CursorWait", (str(key), bool(on)), "(sb)")
    except Exception:   # noqa: BLE001
        pass


def cursor_hide(key=""):
    """藏光标:带 key 只藏那个任务的,不带全藏。"""
    try:
        _call("CursorHide", (str(key or ""),), "(s)")
    except Exception:   # noqa: BLE001
        pass


def badge(title, text="", color="#7F77DD", ms=8000, raw=False):
    """raw=True:text 调用方已经按语言处理好(里面有 AI 写的原话,别再按片段换)。"""
    try:
        from seeu.linux.lang import tx
        _call("Badge", (tx(str(title)), str(text) if raw else tx(str(text)), str(color), int(ms)), "(sssu)")
    except Exception:   # noqa: BLE001
        pass


def halo(color="#FF9F0A", show=True):
    try:
        _call("Halo", (str(color), bool(show)), "(sb)")
    except Exception:   # noqa: BLE001
        pass


def dot(x, y, show=True):
    try:
        _call("Dot", (int(x), int(y), bool(show)), "(iib)")
    except Exception:   # noqa: BLE001
        pass


# ---------------------------------------------------------------- 锁屏
def _logind_locked():
    """logind 的 LockedHint(找当前用户的图形会话)。读不到返回 None。"""
    try:
        Gio, _ = _bus()
        from gi.repository import GLib
        sysbus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        sid = os.environ.get("XDG_SESSION_ID")
        if sid:
            path = sysbus.call_sync("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager",
                                    "GetSession", GLib.Variant("(s)", (sid,)), None, 0, CALL_MS, None).unpack()[0]
        else:
            path = sysbus.call_sync("org.freedesktop.login1", "/org/freedesktop/login1/user/self",
                                    "org.freedesktop.DBus.Properties", "Get",
                                    GLib.Variant("(ss)", ("org.freedesktop.login1.User", "Display")),
                                    None, 0, CALL_MS, None).unpack()[0][1]
        v = sysbus.call_sync("org.freedesktop.login1", path, "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", ("org.freedesktop.login1.Session", "LockedHint")),
                             None, 0, CALL_MS, None).unpack()[0]
        return bool(v)
    except Exception:   # noqa: BLE001
        return None


def locked():
    """锁屏 / 屏保开着就是 True。小插件在就信它(GNOME 锁屏时它会被停用,能回话就说明没锁),再拿 logind 核一遍。"""
    lg = _logind_locked()
    if lg:
        return True
    if is_gnome():
        try:
            return bool(ping().get("locked"))
        except NoHelper:
            # 小插件装了、启用了却不在:多半是锁屏(GNOME 锁屏时自动停用它)
            # 装了但被停用:小插件说不了话,全靠 logind;logind 读不到 → 当锁着
            return installed() and (enabled() or lg is None)
        except Exception:   # noqa: BLE001
            # GNOME 没回话(超时等)时原来一律当没锁。logind 明说没锁(lg 是 False)才当没锁;
            # logind 也读不到(lg 是 None)= 两头都问不到 → 当锁着,不动手
            return lg is None
    return False


def not_loaded():
    """logind 明说没锁、小插件却不在(多半是装好后还没重新登录)。只用来把话说对,放不放行照旧看 locked()。"""
    if not is_gnome() or _logind_locked() is not False:
        return False
    try:
        ping()
    except NoHelper:
        return True
    except Exception:   # noqa: BLE001
        pass
    return False


# ---------------------------------------------------------------- 安装
def is_gnome():
    return "GNOME" in (os.environ.get("XDG_CURRENT_DESKTOP") or "").upper().split(":") or \
        "gnome" in (os.environ.get("DESKTOP_SESSION") or "").lower()


GNOME_MIN = 45          # 小插件是新写法(ES 模块),GNOME 45 起才认;metadata.json 里 shell-version 也从 45 写起
GNOME_OLD = ",SeeU 的 GNOME 小插件要 GNOME 45 以上(如 Ubuntu 24.04、Fedora 39、Debian 13 起),这个版本上用不了;请先升级系统"
_GVER = []


def gnome_version():
    """gnome-shell --version 读出的大版本号(如 46);读不到(没装、超时、认不出)返回 None,调用方跳过版本检查。"""
    if _GVER:
        return _GVER[0]
    v = None
    try:
        import re
        out = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"(\d+)(?:\.\d+)*", out or "")
        v = int(m.group(1)) if m else None
    except Exception:   # noqa: BLE001
        v = None
    _GVER.append(v)
    return v


def gnome_too_old():
    """GNOME 低于 45 返回提示句(中文,打印 / 给 AI 时转英文),否则 None。"""
    v = gnome_version() if is_gnome() else None
    if v is not None and v < GNOME_MIN:
        return f"GNOME 版本是 {v}" + GNOME_OLD
    return None


def dest_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "gnome-shell", "extensions", UUID)


def installed():
    return os.path.isfile(os.path.join(dest_dir(), "extension.js"))


def _parse_list(out):
    """gsettings 打出来的列表(['a', 'b'] 或 @as [])→ list;解析不出返回 None。"""
    import ast
    try:
        v = ast.literal_eval(str(out).strip().replace("@as ", ""))
    except Exception:   # noqa: BLE001
        return None
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else None


def _enabled_list(strict=False):
    """已启用的扩展。strict=True:读不出 / 解析不出返回 None(要往回写的地方用:不知道原来有哪些就不能写,
    原来解析失败当成空列表,装 / 卸时写回去会把用户别的扩展全抹掉)。"""
    out = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                         capture_output=True, text=True, timeout=10).stdout.strip()
    v = _parse_list(out)
    if v is None:
        return None if strict else []
    return v


def _disabled_list():
    """「已停用」名单:在「扩展」App 里关过的会记在这里,比启用名单优先。读不出返回 None(不往回写)。"""
    return _parse_list(subprocess.run(["gsettings", "get", "org.gnome.shell", "disabled-extensions"],
                                      capture_output=True, text=True, timeout=10).stdout.strip())


def _all_off():
    """「扩展」总开关明确关着才 True;读不出当没关。"""
    try:
        return subprocess.run(["gsettings", "get", "org.gnome.shell", "disable-user-extensions"],
                              capture_output=True, text=True, timeout=10).stdout.strip() == "true"
    except Exception:   # noqa: BLE001
        return False


ALL_ON_NOTE = "「扩展」总开关原来关着,已经打开(你装的其他扩展也会跟着启用;不想要的在「扩展」App 里单独关)"
ALL_OFF_NOTE = "「扩展」总开关关着,更新没替你打开(免得把你停掉的其他扩展也启用);要用 SeeU:在「扩展」App 里打开总开关,或运行 python3 -m seeu 检查 --fix"


def _turned_off():
    """明确读到「被关掉」才 True(在已停用名单里,或「扩展」总开关关着);读不出当没关。
    原来只看启用名单,被停用时 enabled() 还是 True → 装了不启用,SeeU 还误报「屏幕锁着」。"""
    try:
        if UUID in (_disabled_list() or []):
            return True
        return subprocess.run(["gsettings", "get", "org.gnome.shell", "disable-user-extensions"],
                              capture_output=True, text=True, timeout=10).stdout.strip() == "true"
    except Exception:   # noqa: BLE001
        return False


def enabled():
    try:
        return UUID in _enabled_list() and not _turned_off()
    except Exception:   # noqa: BLE001
        return False


META_COPY = "metadata.skills.json"


def _src(n):
    """源文件夹里 n 的实际位置。`npx skills add` 装技能时一律不拷名叫 metadata.json 的文件
    (vercel-labs/skills 的 EXCLUDE_FILES),这样装的 Linux 版小插件就缺它、装不上 → 源文件夹另放一份同内容的
    metadata.skills.json,原名那份不在时用它(装进扩展目录时仍叫 metadata.json)。原名那份照留:老版本更新时内存里
    跑的旧代码只认原名。两份要一样(第一条核对)。"""
    p = os.path.join(SRC, n)
    if n == "metadata.json" and not os.path.exists(p):
        return os.path.join(SRC, META_COPY)
    return p


def _version(d):
    try:
        with open(_src("metadata.json") if d == SRC else os.path.join(d, "metadata.json"), encoding="utf-8") as f:
            return int(json.load(f).get("version") or 0)
    except Exception:   # noqa: BLE001
        return 0


def _files():
    """小插件的文件:metadata.json + 所有 .js(第 2 版起代理光标单放 cursor.js)。"""
    return ["metadata.json"] + sorted(n for n in os.listdir(SRC) if n.endswith(".js"))


def install(touch_master=False):
    """装进用户自己的扩展目录并加进启用列表(不要管理员密码)。返回 {copied, enabled, relogin, all_on, all_off}。
    touch_master:要不要打开「扩展」总开关。只有检查 --fix(用户主动修)才传 True;更新是顺带的,不替用户打开。
    默认 False:从旧版更新上来时,内存里跑的是旧的 update.py(不带这个参数),也不会去开总开关。
    GNOME 只在登录时扫一遍扩展 → 第一次装 / 换了新版要注销重新登录一次才生效(Wayland 下没法只重启 Shell)。"""
    d = dest_dir()
    same = installed() and _version(d) == _version(SRC) and all(
        os.path.exists(os.path.join(d, n)) and open(os.path.join(d, n), encoding="utf-8").read() ==
        open(_src(n), encoding="utf-8").read() for n in _files())
    if not same:
        os.makedirs(d, exist_ok=True)
        for n in _files():
            shutil.copyfile(_src(n), os.path.join(d, n))
    cur = _enabled_list(strict=True)
    if cur is not None and UUID not in cur:     # 读不出原来的列表就不写(免得抹掉用户别的扩展);用户可以在「扩展」App 里手动打开
        subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(cur + [UUID])],
                       capture_output=True, timeout=10, check=True)
    all_off = _all_off()
    was_off = _turned_off()
    off = _disabled_list()
    if off and UUID in off:                     # 在已停用名单里的话启用名单不管用,要移走(名单里别的扩展照旧)
        subprocess.run(["gsettings", "set", "org.gnome.shell", "disabled-extensions", str([x for x in off if x != UUID])],
                       capture_output=True, timeout=10, check=True)
    if touch_master:   # 用户在「扩展」App 里关过全部扩展的话,这个开关也要打开
        try:
            subprocess.run(["gsettings", "set", "org.gnome.shell", "disable-user-extensions", "false"],
                           capture_output=True, timeout=10)
        except Exception:   # noqa: BLE001
            pass
    if same and was_off:                        # 只是重新打开:GNOME 一两秒内自己启用,不用重新登录
        for _ in range(6):
            if available():
                break
            time.sleep(0.5)
    return {"copied": not same, "enabled": cur is not None, "relogin": (not same) or not available(),
            "all_on": all_off and not _all_off(), "all_off": bool(_all_off())}


def uninstall():
    cur = _enabled_list(strict=True)
    if cur is not None and UUID in cur:         # 读不出列表就不写回(同 install);文件照删,名字留在列表里不碍事
        cur.remove(UUID)
        subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(cur)], capture_output=True, timeout=10)
    if os.path.isdir(dest_dir()):
        shutil.rmtree(dest_dir())


SELF_OFF_NOTE = "另外 SeeU 自己在「扩展」App 里也是关着的,打开总开关后还要把 SeeU 打开(检查 --fix 会两样一起打开)"


def why_missing():
    if not is_gnome():
        return ("现在的桌面不是 GNOME;SeeU Linux 版第一版只支持 GNOME(Ubuntu 默认桌面),"
                "别的桌面拿不到窗口位置")
    old = gnome_too_old()
    if old:
        return old
    if not installed():
        return "SeeU 的 GNOME 小插件还没装:运行 python3 -m seeu 检查 --fix 装上,然后注销重新登录一次"
    if not enabled():
        if _all_off():
            msg = ("「扩展」总开关关着,SeeU 的 GNOME 小插件没启用:在「扩展」App 里打开总开关(或运行 python3 -m seeu 检查 --fix;"
                   "打开后你装的其他扩展也会跟着启用)")
            # 原来只提总开关;SeeU 自己也被关了(在停用名单里 / 不在启用名单里)时,打开总开关它也起不来 → 一起说
            try:
                self_off = UUID in (_disabled_list() or []) or UUID not in _enabled_list()
            except Exception:   # noqa: BLE001
                self_off = False
            if self_off:
                msg += ";" + SELF_OFF_NOTE
            return msg
        return "SeeU 的 GNOME 小插件被关掉了:在「扩展」App 里把 SeeU 打开(或运行 python3 -m seeu 检查 --fix)"
    if _logind_locked():
        return "屏幕锁着(锁屏时 GNOME 会停用小插件)"
    return "SeeU 的 GNOME 小插件还没加载:装好后要注销重新登录一次;已经重新登录过的话,看「扩展」App 里它有没有报错"
