# -*- coding: utf-8 -*-
"""SeeU Linux 版 · 最后一档退路:借用户的真鼠标 / 真键盘(第 3 段;跟 Mac / Windows 的「借用鼠标」同一个设置管)。

Wayland 不让普通程序给别的窗口发键鼠,只能走系统「远程操作」授权(xdg-desktop-portal RemoteDesktop):
  - 第一次要用户在系统框里打开「允许远程操作」再点共享(python3 -m seeu 检查 --fix 带着做),系统给一个「下次免问」令牌;
    之后带令牌 0.01 秒拿到、不弹框。🔴 令牌每用一次换新,每次都要存(旧的作废)。
  - 借的时候系统右上角亮「远程操作中」,借完关掉会话就灭 —— 用户看得见,SeeU 不长期占着。
流程(照 Windows 版 win/real.py):
  1. 先查:锁屏不借;窗口最小化 / 在别的工作区不借(拉过来会改窗口状态、把用户切走)。
  2. 排队:几个 SeeU 任务同时要借 → sched.real_slot 一次一个。
  3. 让路:用户最近 1 秒内动过鼠标键盘就先等,最多 6 秒;一直在用就不借(user_busy)。空闲时间问 GNOME(Mutter IdleMonitor)。
  4. 亮出来:屏幕四周橙色光圈 + 橙色代理光标(带署名)+ 悬浮标写「借用鼠标」。
  5. 小插件把目标窗口拉到前台,核对那一点最上面确实是它;小插件挪指针(没挪准就用相对挪动一步步对准);点 / 按 / 滚 / 打字。
  6. 还原:指针放回原处、前台还给原来的窗口、光圈灭、关掉远程操作会话。
打字:英文、数字、符号按键;中文等按键打不出的字 → 借剪贴板贴(先存用户原来剪贴板里的字、贴完还回去;剪贴板里是图片 / 文件时不动,报做不到)。
"""
import contextlib
import json
import os
import time

from seeu.linux import safety, shell, window as W

IDLE_NEED = 1.0       # 用户停手多久才借(秒)
WAIT_MAX = 6.0        # 最多等用户停手这么久
START_WAIT = 20.0     # 带令牌拿授权最多等几秒。原来 5 秒,慢机器(虚拟机)上令牌有效也可能超时,连两次就把好令牌当失效删了;
#   令牌真失效时系统会弹框,这 20 秒里用户点了允许也能接上;到点照旧收框报 NeedGrant(有硬上限)
GRANT_WAIT = 180.0    # 检查 --fix 时等用户在弹框里点允许
ORANGE, PURPLE = "#FF9F0A", "#7F77DD"
PORTAL, OBJ, IF = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.RemoteDesktop"
BTN = {"left": 0x110, "right": 0x111, "middle": 0x112}


class UserBusy(RuntimeError):
    """用户正在用电脑,SeeU 不借。"""


class SeeUBusy(UserBusy):
    """别的 SeeU 任务正在借鼠标键盘,排队等到上限还没轮到。不是被拦:稍后重试。"""


class NeedGrant(RuntimeError):
    """还没有(或失效了)系统「远程操作」授权。"""


class TypedPartial(RuntimeError):
    """借键盘打字打到一半前台换了窗口,停下了。typed = 已经打出去几个字,total = 一共要打几个。"""

    def __init__(self, typed, total, why="前台换成了别的窗口"):
        self.typed, self.total = typed, total
        super().__init__(f"{why},SeeU 停下没再打:已经打了 {typed} 个字(共 {total} 个);先 see 看看打进去了哪些")


GRANT_HOW = ("借真鼠标键盘要先在系统里允许一次「远程操作」:请用户在终端运行 python3 -m seeu 检查 --fix,"
             "在弹出的框里打开「允许远程操作」,再点「共享」。之后 SeeU 借鼠标就不再弹框")


def _home(*p):
    from seeu_lib import home
    return home(*p)


TOKEN = None


def _token_file():
    return _home("seeu_linux_remote_token")


def _load_token():
    try:
        with open(_token_file(), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def _save_token(tok):
    if not tok:
        return
    p = _token_file()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)     # 只有自己读得到
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(tok)
    os.replace(tmp, p)


def _drop_token(tok):
    """令牌失效了就删掉:不删的话每次借都带着它去问系统,系统每次都闪一下授权框又被关掉。
    删前重读一遍,文件里还是 tok 才删:中间别的 SeeU 进程可能刚换了新令牌存进来,不能把新的删了。"""
    if not tok or _load_token() != tok:
        return
    try:
        os.remove(_token_file())
    except OSError:
        pass


# 带令牌 Start 超时(系统一直没回话)的次数,按令牌记:超时可能只是桌面一时卡住,不能一次就当令牌失效删掉;
# 同一个令牌连着两次超时才删。次数也记进令牌旁边的小文件(只存令牌的摘要):命令行每次是新进程,只记在内存里永远到不了 2 次
_START_MISS = {}


def _miss_file():
    return _token_file() + ".miss"


def _tok_id(tok):
    import hashlib
    return hashlib.sha256(tok.encode("utf-8")).hexdigest()[:16]


def _miss_bump(tok):
    """这个令牌又超时一次,返回累计次数(内存和文件取大的再加一)。"""
    disk = 0
    try:
        with open(_miss_file(), encoding="utf-8") as f:
            k, _, n = f.read().strip().partition(" ")
            disk = int(n) if k == _tok_id(tok) else 0
    except (OSError, ValueError):
        disk = 0
    n = max(_START_MISS.get(tok, 0), disk) + 1
    _START_MISS[tok] = n
    try:
        with open(_miss_file(), "w", encoding="utf-8") as f:
            f.write(f"{_tok_id(tok)} {n}")
    except OSError:
        pass
    return n


def _miss_clear(tok):
    _START_MISS.pop(tok, None)
    try:
        os.remove(_miss_file())
    except OSError:
        pass


def has_grant():
    return bool(_load_token())


# ─────────────────────────────── 设置(跟 Mac / Windows 同一个「借用鼠标」) ───────────────────────────────

from seeu.where import settings_file as _sf
from seeu.common import settings as _cfg     # noqa: E402 A3:设置文件的读写三个系统共用一份
_SETTINGS = _sf()   # SEEU_SETTINGS_FILE 优先(在 where 里);插件版存用户文件夹
_SESSION_AUTO = [False]


def settings():
    try:
        with open(_SETTINGS, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {"借用鼠标": "问我"}
    except FileNotFoundError:
        return {}
    except Exception:   # noqa: BLE001   文件坏了:借用鼠标按「问我」算(同 Windows 版)
        return {"借用鼠标": "问我"}


def _mode_of(v):
    v = str(v if v is not None else "开").strip().lower() or "开"
    if v in ("关", "off", "0", "false", "no"):
        return "off"
    if v in ("问我", "ask"):
        return "ask"
    return "on"


def mode():
    """借用鼠标:on(默认)| ask | off。环境变量 SEEU_REAL_MOUSE 优先。"""
    v = _cfg.env("SEEU_REAL_MOUSE")      # v2.0.0 4.7:写了名字、值是空的当没设
    return _mode_of(v if v is not None else settings().get("借用鼠标"))


def allowed(allow=None):
    if mode() == "off":       # 「关」就是关 —— 之前问过得到的「就这一次 / 本轮不再问」一起作废(原来带着它照样能借)
        _SESSION_AUTO[0] = False
        return False
    a = str(allow or "").strip().lower()
    if a in ("auto", "自动使用"):
        _SESSION_AUTO[0] = True
    if a in ("once", "仅此一次", "auto", "自动使用"):
        return True
    m = mode()
    return m == "on" or (m == "ask" and _SESSION_AUTO[0])


def settings_cmd(args):
    """python3 -m seeu 设置 [借用鼠标 开|问我|关](同 Mac / Windows):不带参数看现在的值;带了就改 设置.json(只改这一项)。"""
    from seeu.linux.lang import say as print   # noqa: A001   打印给人看的走中英文
    vals = {"开": "开", "on": "开", "问我": "问我", "ask": "问我", "关": "关", "off": "关"}
    args = list(args)
    if args and args[0].lower() == "borrow-mouse":
        args[0] = "借用鼠标"
    from seeu import upcheck
    from seeu.linux.lang import is_en
    import builtins
    en = is_en()
    if not args:
        fv = _mode_of(settings().get("借用鼠标"))      # v2.0.0 4.1(同 Windows):先显示文件里的,环境变量盖过时另起一行说生效的
        builtins.print(f"borrow-mouse: {fv}  (on / ask / off)" if en else
                       "借用鼠标: " + {"on": "开", "ask": "问我", "off": "关"}[fv] + "  (开 = on / 问我 = ask / 关 = off)", flush=True)
        try:                                             # 文件在但读不出来:上面是兜底值,说一声为什么(同 Windows)
            _cfg.load(_SETTINGS, not_dict="不是一组设置")
        except FileNotFoundError:
            pass
        except Exception as ex:   # noqa: BLE001
            builtins.print(f"(the settings file can't be read, so the default is used until it is fixed: {_SETTINGS} · {ex})" if en else
                           f"(设置文件读不出来,修好之前按默认算:{_SETTINGS} · {ex})", flush=True)
        if _cfg.env("SEEU_REAL_MOUSE") is not None:
            builtins.print("(SEEU_REAL_MOUSE is set and wins: now " + mode() + ")" if en else
                           "(设了环境变量 SEEU_REAL_MOUSE,以它为准:现在是 " + mode() + ")", flush=True)
        builtins.print(upcheck.settings_line(is_en()), flush=True)       # 自动检查更新(同 Mac)
        from seeu import i18n
        builtins.print(i18n.settings_line(is_en()), flush=True)          # 语言(三个系统共用)
        return 0
    from seeu import i18n
    rc = i18n.settings_set(args, _SETTINGS, is_en())                     # 设置 语言 中文|English|自动
    if rc is not None:
        return rc
    rc = upcheck.settings_set(args, _SETTINGS, is_en())                  # 设置 自动检查更新 开|关(三个系统共用)
    if rc is not None:
        return rc
    if len(args) != 2 or args[0] != "借用鼠标" or args[1].lower() not in vals:
        builtins.print("Usage: python3 -m seeu set borrow-mouse on|ask|off | update-check on|off | language zh|en|auto" if en
                       else "用法:python3 -m seeu 设置 借用鼠标 开|问我|关 | 自动检查更新 开|关 | 语言 中文|English|自动", flush=True)
        return 2
    from collections import OrderedDict
    try:
        d = _cfg.load(_SETTINGS, ordered=True, not_dict="不是一组设置")
    except FileNotFoundError:
        d = OrderedDict()
    except (OSError, ValueError) as ex:              # 读不出来就不写:别把用户别的设置盖掉
        builtins.print(f"Not changed: can't read the settings file ({ex}): {_SETTINGS}" if en
                       else f"没改:设置文件读不出来({ex}):{_SETTINGS}", flush=True)
        return 1
    d["借用鼠标"] = vals[args[1].lower()]
    try:
        _cfg.save(_SETTINGS, d, mkdir=True)
    except OSError as ex:                     # v2.0.0 4.1(同 Windows):写不进去说人话
        builtins.print(f"Not changed: can't write the settings file ({ex})" if en else f"没改:设置文件写不进去({ex})", flush=True)
        return 1
    builtins.print("Set: borrow-mouse = " + {"开": "on", "问我": "ask", "关": "off"}[d["借用鼠标"]] if en
                   else "已改:借用鼠标 = " + d["借用鼠标"], flush=True)
    return 0


def signature():
    s = str(settings().get("署名") or "").strip()
    if s:
        return s
    try:
        import getpass
        return "@" + getpass.getuser()
    except Exception:   # noqa: BLE001
        return "SeeU"


def color(kind="real"):
    d = settings()
    return str(d.get("让路模式颜色") or ORANGE) if kind == "real" else str(d.get("后台模式颜色") or PURPLE)


# ─────────────────────────────── 系统「远程操作」会话 ───────────────────────────────

class Session:
    """一次借用 = 一个远程操作会话(用完就关,系统右上角的提示跟着灭)。"""

    def __init__(self, interactive=False):
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.sender = self.bus.get_unique_name()[1:].replace(".", "_")
        self.interactive = interactive
        self.handle = None

    def _request(self, method, fmt, args, opts, timeout):
        GLib, Gio = self.GLib, self.Gio
        token = f"seeu{os.getpid()}_{int(time.time() * 1000)}"
        opts = dict(opts)
        opts["handle_token"] = GLib.Variant("s", token)
        path = f"/org/freedesktop/portal/desktop/request/{self.sender}/{token}"
        loop, res = GLib.MainLoop(), {}

        def on_resp(conn, snd, p, iface, sig, params):
            code, results = params.unpack()
            res.update(code=code, r=results)
            loop.quit()
        sid = self.bus.signal_subscribe(PORTAL, "org.freedesktop.portal.Request", "Response", path, None,
                                        Gio.DBusSignalFlags.NO_MATCH_RULE, on_resp)
        try:
            self.bus.call_sync(PORTAL, OBJ, IF, method, GLib.Variant(fmt, tuple(args) + (opts,)), None,
                               Gio.DBusCallFlags.NONE, 5000, None)
            GLib.timeout_add(int(timeout * 1000), loop.quit)            # 硬上限
            loop.run()
        finally:
            self.bus.signal_unsubscribe(sid)
        return res

    def open(self):
        """开会话。中途哪一步抛错(包括存令牌写盘失败)都先关掉已开的会话再抛,不让「远程操作中」挂在屏幕上。"""
        try:
            return self._open()
        except BaseException:
            self.close()
            raise

    def _open(self):
        GLib = self.GLib
        tok = _load_token()
        if not tok and not self.interactive:
            raise NeedGrant(GRANT_HOW)
        # 会话名带上时间:同一个进程连着借两次,上一次的会话还没关干净时不撞名
        stoken = f"seeus{os.getpid()}_{int(time.time() * 1000)}"
        r = self._request("CreateSession", "(a{sv})", [], {"session_handle_token": GLib.Variant("s", stoken)}, 5)
        if r.get("code") != 0:
            raise RuntimeError(f"系统远程操作会话开不了(代码 {r.get('code')})")
        self.handle = r["r"]["session_handle"]
        opts = {"types": GLib.Variant("u", 1 | 2), "persist_mode": GLib.Variant("u", 2)}
        if tok:
            opts["restore_token"] = GLib.Variant("s", tok)
        r = self._request("SelectDevices", "(oa{sv})", [self.handle], opts, 5)
        if r.get("code") != 0:
            self.close()
            raise RuntimeError(f"系统远程操作选不了设备(代码 {r.get('code')})")
        r = self._request("Start", "(osa{sv})", [self.handle, ""], {}, GRANT_WAIT if self.interactive else START_WAIT)
        if r.get("code") != 0:
            self.close()                                    # 令牌失效时系统会弹框;关掉会话框就收起,不让它挂在用户屏幕上
            if tok and r:
                _drop_token(tok)                            # 带着令牌系统明说没给 = 令牌失效了,删掉,下次直接说要重新允许、不再闪框
            elif tok:
                if _miss_bump(tok) >= 2:                    # 同一个令牌连着两次没回话:当失效删掉
                    _miss_clear(tok)
                    _drop_token(tok)
            if not r:
                raise NeedGrant("系统没有马上给远程操作授权(上次的「下次免问」失效了)。" + GRANT_HOW)
            raise NeedGrant(("用户在系统框里没允许远程操作。" if r.get("code") == 1 else "系统没给远程操作授权。") + GRANT_HOW)
        if tok:
            _miss_clear(tok)
        _save_token((r.get("r") or {}).get("restore_token"))     # 🔴 令牌每次换新,旧的作废
        return self

    def close(self):
        if not self.handle:
            return
        try:
            self.bus.call_sync(PORTAL, self.handle, "org.freedesktop.portal.Session", "Close", None, None,
                               self.Gio.DBusCallFlags.NONE, 3000, None)
        except Exception:   # noqa: BLE001
            pass
        self.handle = None

    def _call(self, m, fmt, args):
        self.bus.call_sync(PORTAL, OBJ, IF, m, self.GLib.Variant(fmt, (self.handle, {}) + tuple(args)), None,
                           self.Gio.DBusCallFlags.NONE, 3000, None)

    def motion(self, dx, dy):
        self._call("NotifyPointerMotion", "(oa{sv}dd)", (float(dx), float(dy)))

    def button(self, btn, down):
        self._call("NotifyPointerButton", "(oa{sv}iu)", (int(btn), 1 if down else 0))

    def axis(self, steps, horizontal=False):
        self._call("NotifyPointerAxisDiscrete", "(oa{sv}ui)", (1 if horizontal else 0, int(steps)))

    def keysym(self, sym, down):
        self._call("NotifyKeyboardKeysym", "(oa{sv}iu)", (int(sym), 1 if down else 0))


def grant():
    """检查 --fix 用:开一次会话让系统弹框,用户点允许后存下令牌。返回 True / 抛 NeedGrant。"""
    s = Session(interactive=True)
    try:
        s.open()
    finally:
        s.close()
    return True


# ─────────────────────────────── 让路、前台、对准 ───────────────────────────────

def _idle():
    """用户多久没动鼠标键盘(问 GNOME),秒;问不到返回 None。"""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        r = bus.call_sync("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor",
                          "GetIdletime", None, None, Gio.DBusCallFlags.NONE, 1000, None)
        return r.unpack()[0] / 1000.0
    except Exception:   # noqa: BLE001
        return None


def idle_seconds():
    """用户多久没动鼠标键盘(问 GNOME)。
    问不到原来返回很大的数(= 当成用户没在用,直接借);改成返回 0(按「用户在用」处理,不借)。"""
    v = _idle()
    return 0.0 if v is None else v


IDLE_UNKNOWN = "问不到你是不是正在用电脑(GNOME 没回话),SeeU 先不借鼠标键盘(等几秒再试)"


def wait_idle():
    t0, asked = time.time(), False
    while time.time() - t0 < WAIT_MAX:
        v = _idle()
        asked = asked or v is not None
        if v is not None and v >= IDLE_NEED:
            return
        time.sleep(0.1)
    # 一次都没问到 = 不知道用户在不在用,按「在用」不借,原因照实说(别说成「用户正在用电脑」)
    raise UserBusy("用户正在用电脑,SeeU 先不借鼠标键盘(等用户停手再试)" if asked else IDLE_UNKNOWN)


def _fresh(w):
    """按窗口号重新取一次窗口(位置、前台、工作区都是这一刻的)。"""
    for x in W.list_windows():
        if x["id"] == w["id"]:
            return x
    raise RuntimeError("窗口已经关了")


def check_window(w):
    """借之前先查(查完再让路、再亮光圈:不借就别打扰)。"""
    safety.check_unlocked()
    check_modal()
    safety.check_window(w)
    if w.get("minimized"):
        raise safety.Refused("窗口最小化了,SeeU 不把它拉出来(请先把窗口打开)")
    if not w.get("active_ws", True):
        raise safety.Refused(OTHER_WS_WHY)


# v2.0.0 结果约定 2.4:这种情况结果带子码 other_desktop(同 Mac / Windows),act._gate 按这句认
OTHER_WS_WHY = "窗口在另一个工作区:借鼠标要把它拉到前台,系统会把你切到那个工作区,SeeU 不借;请你切过去,或把窗口挪到现在的工作区"

MODAL_WHY = ("系统的弹框开着(密码 / 钥匙环 / 管理员授权框、系统授权确认框或运行框),这时键盘鼠标都给它,"
             "SeeU 不借(防止打进密码框);请用户先处理掉那个框")


OVERVIEW_WHY = ("电脑停在「活动概览」(刚开机登录、没开窗口时会停在这里),这时键盘鼠标都给它,SeeU 不借;"
                "请用户点一下桌面或按 Esc 退出活动概览")


def check_modal():
    """Shell 自己的弹框开着就不借(登录后 VS Code 要钥匙环密码,弹框盖在所有窗口上、收着键盘)。"""
    p = shell.ping()
    n, ov = int(p.get("modal") or 0), bool(p.get("overview"))
    if ov and n <= 1:                 # 概览自己算 1 层(modal=1、overview=True);多出来的才是别的弹框
        raise safety.Refused(OVERVIEW_WHY)
    if n > 0:
        raise safety.Refused(MODAL_WHY)


def _bring(w):
    if shell.focus() == w["id"]:
        return
    shell.activate(w["id"])
    t0 = time.time()
    while time.time() - t0 < 1.5:
        if shell.focus() == w["id"]:
            time.sleep(0.12)              # 刚到前台的窗口要一下才收键盘
            return
        time.sleep(0.03)
    raise RuntimeError("没能把目标窗口拉到前台")


def check_point(w, x, y):
    wins = W.list_windows()
    me = next((v for v in wins if v["id"] == w["id"]), None)
    if me is None:
        raise RuntimeError("窗口已经关了")
    if not (me["x"] <= x < me["x"] + me["w"] and me["y"] <= y < me["y"] + me["h"]):
        raise RuntimeError("那个位置不在目标窗口里,SeeU 不点")
    if not W.point_visible(me, x, y, wins):
        top = next((v for v in sorted(wins, key=lambda v: -v["z"]) if v["id"] != me["id"] and v.get("active_ws", True)
                    and not v.get("minimized") and v["x"] <= x < v["x"] + v["w"] and v["y"] <= y < v["y"] + v["h"]), None)
        why = safety.why_not(top) if top else None
        raise RuntimeError("那个位置最上面不是目标窗口" + (f"(是「{(top.get('title') or '')[:20]}」)" if top else "")
                           + (f";而且{why}" if why else "") + ",SeeU 不点")


def move_to(sess, x, y):
    """指针挪到 (x, y):先让小插件直接挪(准、快);没挪准再用相对挪动一步步对准(探路时 8 步到像素)。"""
    try:
        shell.warp(x, y)
        time.sleep(0.02)
    except Exception:   # noqa: BLE001
        pass
    for _ in range(30):                                  # 硬上限
        cx, cy = shell.pointer()
        dx, dy = x - cx, y - cy
        if abs(dx) <= 1 and abs(dy) <= 1:
            return
        sx = dx if abs(dx) <= 3 else dx * 0.5           # GNOME 鼠标加速跟速度有关:远了挪一半,近了一像素一像素挪
        sy = dy if abs(dy) <= 3 else dy * 0.5
        sess.motion(sx, sy)
        time.sleep(0.03)
    raise RuntimeError("鼠标没能对准那个位置")


@contextlib.contextmanager
def _slot():
    try:
        from seeu import sched
        cm = sched.real_slot()
    except Exception:   # noqa: BLE001   调度模块出问题不挡借鼠标
        yield 0
        return
    try:
        waited = cm.__enter__()
    except Exception as ex:   # noqa: BLE001
        if type(ex).__name__ == "Busy":
            raise SeeUBusy(str(ex))
        yield 0
        return
    try:
        yield waited
    finally:
        cm.__exit__(None, None, None)


def task_cursor(mode="bg"):
    """这个任务的光标:(名牌, 颜色 "#RRGGBB", 任务名)。照 Windows act._cursor:一个任务一只光标,
    任务名 = 调度分的显示名(Claude、Claude2…);后台模式名牌写任务名、颜色用任务色(第 0 号用设置里的后台模式颜色);
    借鼠标照旧是署名 + 让路模式颜色。拿不到任务名 = None(跟老写法共用一只)。"""
    base = color("real" if mode == "real" else "bg")
    try:
        from seeu import sched
        key = sched.cursor_key() or None
    except Exception:   # noqa: BLE001
        return (signature() if mode == "real" else "SeeU"), base, None
    if mode == "real":
        return signature(), base, key
    try:
        rgb = sched.cursor_color(tuple(int(base.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        col = "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in rgb)
    except Exception:   # noqa: BLE001
        col = base
    return (key or "SeeU"), col, key


def float_front(app):
    """程序自己跳到了最前面(点菜单、刚打开)→ 悬浮标说一声「正在把应用切到最前面」。
    v2.1.1:调用方先把前台还回去再调这里,而且放到旁边去发、不等它(悬浮标进程没起来时发一条最多要等几秒)。
    小插件是老版本(没有悬浮标)不发;只是显示,出错不耽误干活。一次性的命令行调用可能来不及发出去,只少一句提示。"""
    import threading

    def tell():
        try:
            if shell.api() < 3:
                return
            from seeu.linux import floatwin
            floatwin.borrow(str(app or ""), "front")
        except Exception:   # noqa: BLE001
            pass
    try:
        t = threading.Thread(target=tell, name="seeu-front-notice", daemon=True)
        _FRONT_T[0] = t
        t.start()
    except Exception:   # noqa: BLE001
        pass


_FRONT_T = [None]           # 最近一次放到旁边发的借前台提示(测试等它发完用)


def _float_borrow(w, kind):
    """告诉悬浮标正在借鼠标 / 键盘,借的这段时间每秒续一次(悬浮标最后一次消息后 2.5 秒自己恢复)。
    返回停止续的开关;小插件是老版本(没有悬浮标)返回 None。只是显示,出错不耽误干活。"""
    try:
        if shell.api() < 3:
            return None
        import threading
        from seeu.linux import floatwin
        app = w.get("app_id") or w.get("wm_class") or w.get("title") or ""
        k = "keyboard" if kind == "keyboard" else "mouse"
        floatwin.borrow(app, k)
        stop = threading.Event()

        def run():
            while not stop.wait(1.0):
                floatwin.borrow(app, k)
        threading.Thread(target=run, daemon=True).start()
        time.sleep(0.05)                     # 让悬浮标先变穿透,再挪指针
        return stop
    except Exception:   # noqa: BLE001
        return None


def _still_ours(fid, w):
    """借完以后前台 fid 还算「这次动作的」:就是目标窗口、跟目标同一个进程,或目标窗口已经不在了。"""
    if fid == w["id"]:
        return True
    rs = {int(r.get("id") or 0): r for r in shell.rects()}
    if int(w["id"]) not in rs:
        return True
    pid = rs[int(w["id"])].get("pid")
    return bool(pid) and rs.get(int(fid), {}).get("pid") == pid


def borrow(w, act, kind="mouse", at=None):
    """查 → 排队 → 让路 → 亮光圈 → 拉前台 → act(sess) → 还原。返回 dict(held_ms, back, waited)。
    at = (x, y):代理光标先滑过去的位置。"""
    shell.need_v2()
    check_window(w)
    with _slot() as waited:
        sess = Session().open()                         # 没授权在这里就报(不先让路、不亮光圈)
        try:
            wait_idle()
            safety.check_unlocked()
            col, name = color("real"), signature()
            # 悬浮标续命 / 光圈一亮起来就进 try,中途 pointer / focus / cursor 出错也能在 finally 里收掉(原来会一直橙色、一直穿透)
            beat, old, p0, f0, back = None, False, None, 0, True
            t0 = time.time()
            try:
                beat = _float_borrow(w, kind)        # 悬浮标变橙、写「正在借用你的系统鼠标」、这几秒穿透;光圈由它按灯光档位亮
                if beat is None:                     # 小插件老版本:老的右上角提示 + 光圈
                    old = True
                    shell.halo(col, True)
                    what = {"mouse": "借用鼠标", "keyboard": "借用键盘", "scroll": "借用鼠标滚动"}.get(kind, "借用鼠标")
                    shell.badge(f"SeeU · {what}", "请先别动鼠标键盘,马上还给你", col, 6000)
                p0, f0 = shell.pointer(), shell.focus()
                if at:
                    t = shell.cursor(at[0], at[1], name, col, 60000, "click" if kind == "mouse" else "move", key=task_cursor("real")[2])
                    if t > 0:
                        time.sleep(min(t, 0.65))
                t0 = time.time()
                _bring(_fresh(w))
                check_modal()                          # 拉完前台再查一次:刚好弹出来的框也拦住
                act(sess)
                time.sleep(0.05)
            finally:
                if p0:
                    try:
                        shell.warp(*p0)
                    except Exception:   # noqa: BLE001
                        pass
                # 前台换成了别的程序的窗口(用户中途自己切走了,TypedPartial 就是这种)就不还原:再拉回借之前的窗口会把用户从他刚切去的窗口拽走。
                # 前台还是目标窗口、是同一个程序弹出来的窗口(点按钮弹的对话框)、或目标窗口已经关了(Ctrl+W)→ 照旧拉回
                if f0 and f0 != w["id"]:
                    try:
                        if not _still_ours(shell.focus(), w):
                            raise RuntimeError("前台已换")
                        shell.activate(f0)
                        time.sleep(0.05)
                        back = shell.focus() == f0
                    except Exception:   # noqa: BLE001
                        back = False
                if old:
                    try:
                        shell.halo(col, False)
                    except Exception:   # noqa: BLE001
                        pass
                elif beat is not None:
                    beat.set()
        finally:
            sess.close()
    r = dict(held_ms=round((time.time() - t0) * 1000), back=back)
    if waited and waited >= 0.5:
        r["waited"] = waited
    return r


# ─────────────────────────────── 动作 ───────────────────────────────

LONG_MAX_MS = 10000      # 长按上限(同 Mac / Windows)


def long_press(w, x, y, ms=1000):
    """借真鼠标长按(照 Windows real.long_press):挪过去、按下、按住 ms 毫秒、松开。"""
    ms = max(50, min(int(ms), LONG_MAX_MS))

    def act(sess):
        check_point(w, x, y)
        move_to(sess, x, y)
        check_point(w, x, y)                   # 挪过去之后再查一次(悬停弹出的东西之类)
        sess.button(BTN["left"], True)
        try:
            time.sleep(ms / 1000)
        finally:
            sess.button(BTN["left"], False)
    return borrow(w, act, "mouse", at=(x, y))


def drag(w, pts, hold_ms=0):
    """借真鼠标拖动(照 Windows real.drag):pts = 屏幕点(起点在前),每个点都要在目标窗口上、最上面就是它。
    按住后沿折线一小段一小段挪(每段约 20 像素,用相对挪动 + 读回指针对准,程序看到的是「按着移动」)。"""
    pts = [(float(p[0]), float(p[1])) for p in pts]

    def act(sess):
        for p in pts:
            check_point(w, *p)
        move_to(sess, *pts[0])
        check_point(w, *pts[0])
        sess.button(BTN["left"], True)
        try:
            time.sleep(max(0, hold_ms) / 1000 + 0.05)
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                n = max(2, int(max(abs(bx - ax), abs(by - ay)) / 20))
                for i in range(1, n + 1):
                    _step_to(sess, ax + (bx - ax) * i / n, ay + (by - ay) * i / n)
                    time.sleep(0.012)
            move_to(sess, *pts[-1])              # 终点对准到像素
            time.sleep(0.05)
        finally:
            sess.button(BTN["left"], False)
    return borrow(w, act, "mouse", at=pts[0])


def _step_to(sess, x, y):
    """拖动中间的一小步:只用相对挪动(真的「按着移动」事件),不用小插件直接挪指针(那不算拖)。最多补 3 次。"""
    for _ in range(3):
        cx, cy = shell.pointer()
        dx, dy = x - cx, y - cy
        if abs(dx) <= 2 and abs(dy) <= 2:
            return
        sess.motion(dx, dy)
        time.sleep(0.01)


def click(w, x, y, right=False):
    def act(sess):
        check_point(w, x, y)
        move_to(sess, x, y)
        check_point(w, x, y)                 # 挪过去之后再查一次(悬停弹出的提示框之类)
        b = BTN["right" if right else "left"]
        sess.button(b, True)
        time.sleep(0.04)
        sess.button(b, False)
    return borrow(w, act, "mouse", at=(x, y))


def scroll(w, x, y, dy=0, dx=0):
    """dy 负 = 往下翻(跟别的工具一样)。约 100 = 一格滚轮。"""
    def act(sess):
        check_point(w, x, y)
        move_to(sess, x, y)
        for amount, horiz in ((dy, False), (dx, True)):
            if not amount:
                continue
            steps = max(1, min(30, round(abs(amount) / 100)))
            sign = 1 if amount < 0 else -1           # 滚轮「往下」是正数
            for _ in range(steps):
                sess.axis(sign, horiz)
                time.sleep(0.015)
    return borrow(w, act, "scroll", at=(x, y))


KEYSYM = {"return": 0xff0d, "enter": 0xff0d, "tab": 0xff09, "escape": 0xff1b, "esc": 0xff1b, "backspace": 0xff08,
          "delete": 0xffff, "space": 0x20, "up": 0xff52, "down": 0xff54, "left": 0xff51, "right": 0xff53, "home": 0xff50,
          "end": 0xff57, "pageup": 0xff55, "pagedown": 0xff56, "insert": 0xff63,
          "forwarddelete": 0xffff}      # safety.norm_key 把 delete / del 归成 forwarddelete,原来查不到、Delete 按不出
KEYSYM.update({f"f{i}": 0xffbe + i - 1 for i in range(1, 13)})
MODSYM = {"ctrl": 0xffe3, "shift": 0xffe1, "alt": 0xffe9}


def keysym_of(key):
    k = safety.norm_key(key)
    if k in KEYSYM:
        return KEYSYM[k]
    if len(k) == 1 and 0x20 <= ord(k) < 0x7f:
        return ord(k)
    raise RuntimeError(f"不认识的键「{key}」")


def _tap_key(sess, sym, mods=()):
    for m in mods:
        sess.keysym(MODSYM[m], True)
    try:
        sess.keysym(sym, True)
        time.sleep(0.015)
        sess.keysym(sym, False)
    finally:
        for m in reversed(mods):
            sess.keysym(MODSYM[m], False)


def key(w, name, mods=(), click_at=None, check=None):
    """按一个键(可带 ctrl / shift / alt)。click_at=(x, y):先点进那个框再按。
    check:真按之前再核对一次(排队 + 等用户停手这几秒焦点可能换了),出问题抛 RuntimeError / Refused 就不按。"""
    # 原来把不认识的修饰键悄悄丢掉(ctrl+alt+fn+delete 按出去是 Ctrl+Alt+Delete,绕过安全检查)→ 直接拒;
    # 这里自己再查一遍危险组合(调用方没先查也拦得住)
    safety.check_keys(name, mods, w)    # 带上窗口(Shift+Delete 只在文件管理器里拦)
    m = safety.norm_mods(mods)
    bad = [x for x in m if x not in MODSYM]
    if bad:
        raise safety.Refused(f"不认识的修饰键「{bad[0]}」(只认 ctrl / shift / alt),SeeU 不按(这一步请你自己来)")
    sym = keysym_of(name)

    def act(sess):
        if click_at:
            _click_in(sess, w, *click_at)
        if check:
            check()
        # check 只看目标窗口里的焦点控件,不看目标窗口还在不在前台:前台换了,回车 / Delete / Ctrl+W 会按进别的窗口
        if shell.focus() != w["id"]:
            raise RuntimeError("按键之前前台换成了别的窗口,SeeU 没按;请重新 see 再试")
        _tap_key(sess, sym, m)
    return borrow(w, act, "keyboard", at=click_at)


def _click_in(sess, w, x, y):
    check_point(w, x, y)
    move_to(sess, x, y)
    check_point(w, x, y)
    sess.button(BTN["left"], True)
    time.sleep(0.04)
    sess.button(BTN["left"], False)
    time.sleep(0.15)


def _plain(ch):
    # \t 不再按成 Tab 键(会把后半段打进下一个框,可能是密码框),当成字贴进去
    return ch == "\n" or 0x20 <= ord(ch) < 0x7f


PASTE_OVER = 200        # 超过这么多字优先借剪贴板一次贴进去(逐个按太久,中途用户切走窗口的机会大)
FRONT_EVERY = 20        # 逐个按时每打这么多字核对一次前台还是不是目标窗口


def type_text(w, text, click_at=None, check=None):
    """借真键盘打字。英文、数字、符号逐个按;别的字(中文等)借剪贴板贴,贴完把用户原来的剪贴板文字还回去。
    check:点进框以后、开打之前核对焦点(点的是 see 时记下的位置,可能已经滚走了),出问题抛错就不打。
    点进框以后、每打 FRONT_EVERY 个字、每个换行之前都核对前台还是目标窗口:换了就停(一个没打 → 报错;打了一部分 → TypedPartial)。
    很长(超过 PASTE_OVER 字)的也走剪贴板贴(剪贴板里是图片 / 文件时退回逐个按)。"""
    text = str(text).replace("\r\n", "\n").replace("\r", "\n")      # 同 Mac / Windows,换行只算一个
    from seeu import newline
    nl = newline.mods(w.get("comm"), w.get("wm_class"), w.get("app_id"), *(w.get("names") or []))   # VS Code / 表格按单独回车
    if not all(_plain(c) for c in text):
        other, _ = shell.clipboard()
        if other:
            raise RuntimeError("要打的字里有按键打不出来的字(中文等),得借剪贴板贴;但你的剪贴板里现在是图片或文件,"
                               "SeeU 不动它。清掉剪贴板或先打英文,再试")

    def front(n):
        try:
            f = shell.focus()
        except Exception:   # noqa: BLE001   中途问前台出错(GNOME 没回话等):已经打了字就照实说打了多少,别报整个失败
            if n:
                raise TypedPartial(n, len(text), "问不到前台是哪个窗口(GNOME 没回话)") from None
            raise
        if f != w["id"]:
            if n:
                raise TypedPartial(n, len(text))
            raise RuntimeError("点进框以后前台换成了别的窗口,SeeU 没打字;请重新 see 再试")

    def act(sess):
        if click_at:
            _click_in(sess, w, *click_at)
        if check:
            check()
        front(0)
        plain = all(_plain(c) for c in text)
        if plain and len(text) > PASTE_OVER and shell.clipboard()[0]:
            pass                                    # 剪贴板里是图片 / 文件:不动它,照旧逐个按
        elif plain and len(text) > PASTE_OVER:
            plain = False
        if plain:
            for i, ch in enumerate(text):
                if ch == "\n" or (i and i % FRONT_EVERY == 0):
                    front(i)
                if ch == "\n":
                    _tap_key(sess, KEYSYM["return"], nl)    # 换行按 Shift+回车,不按单独的回车 —— 微信 / Slack / Teams 这类「回车就发送」的框里,多行字原来第一行打完就发出去了;编辑器里 Shift+回车同样换行。\r\n、单独的 \r 先并成一个换行(原来 \r\n 按两下、空一行)
                else:
                    _tap_key(sess, ord(ch))
                time.sleep(0.008)
            return
        other, old = shell.clipboard()
        if other:
            raise RuntimeError("剪贴板里是图片或文件,SeeU 不动它")
        shell.set_clipboard(text)
        time.sleep(0.08)
        try:
            front(0)
            _tap_key(sess, ord("v"), ["ctrl"])
            time.sleep(0.6)                     # 等程序把剪贴板读走再还回去(0.3 秒慢的程序会贴成用户原来的内容)
        finally:
            shell.set_clipboard(old)
    return borrow(w, act, "keyboard", at=click_at)
