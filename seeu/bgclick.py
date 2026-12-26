# -*- coding: utf-8 -*-
"""SeeU 第二级(实验中):后台把鼠标点击直接投给目标窗口 —— 不挪真鼠标、不抢前台。

🔴 用的是 SkyLight 私有接口,只当"加速层":系统升级可能失效,失效就退回真鼠标 + 让路 + 桌面锁。
做法照开源项目 Cua(trycua/cua,libs/cua-driver/rust/crates/platform-macos/src/input/{skylight,mouse}.rs)的公开代码,
不逆向任何闭源程序。

一次点击 = mouseMoved(先让窗口知道指针在哪)→ mouseDown → mouseUp,每个事件都盖上:
  窗口内坐标(CGEventSetWindowLocation)、f1 点击次数、f3 按键号、f7 子类型、f51/f91/f92 窗口号、f58 点击组号、f40 目标 pid,
再用 SLEventPostToPid 投给目标进程。可选:附"事件认证"(auth)、先发"只聚焦不置前"记录(focus)。

用法:python3 -m seeu.bgclick <App 名> <屏幕x> <屏幕y> [--auth] [--raw]   (默认走 tap():聚焦 + 窗口外垫一下 + 点)
"""
import ctypes
import re
import ctypes.util
import json
import os
import sys
import time
from seeu_lib import home   # 状态/日志目录统一取法(SEEU_HOME,没设 = ~/.seeu;开源包里默认 ~/.seeu)

_SL = ctypes.CDLL("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight")
_CG = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
_OBJC = ctypes.CDLL(ctypes.util.find_library("objc"))
_CARBON = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


_vp = ctypes.c_void_p
_CG.CGEventCreateMouseEvent.restype = _vp
_CG.CGEventCreateMouseEvent.argtypes = [_vp, ctypes.c_uint32, CGPoint, ctypes.c_uint32]
_CG.CFRelease.argtypes = [_vp]


def _sym(lib, name, res, args):
    try:
        f = getattr(lib, name)
    except AttributeError:
        return None
    f.restype = res
    f.argtypes = args
    return f


SLEventPostToPid = _sym(_SL, "SLEventPostToPid", None, [ctypes.c_int, _vp])
SLEventSetIntegerValueField = _sym(_SL, "SLEventSetIntegerValueField", None, [_vp, ctypes.c_uint32, ctypes.c_int64])
CGEventSetWindowLocation = _sym(_SL, "CGEventSetWindowLocation", None, [_vp, CGPoint]) \
    or _sym(_CG, "CGEventSetWindowLocation", None, [_vp, CGPoint])
SLEventSetAuthenticationMessage = _sym(_SL, "SLEventSetAuthenticationMessage", None, [_vp, _vp])
SLPSPostEventRecordTo = _sym(_SL, "SLPSPostEventRecordTo", ctypes.c_int32, [_vp, _vp])
GetProcessForPID = _sym(_CARBON, "GetProcessForPID", ctypes.c_int32, [ctypes.c_int, _vp])

_OBJC.objc_getClass.restype = _vp
_OBJC.objc_getClass.argtypes = [ctypes.c_char_p]
_OBJC.sel_registerName.restype = _vp
_OBJC.sel_registerName.argtypes = [ctypes.c_char_p]
_OBJC.class_respondsToSelector.restype = ctypes.c_bool
_OBJC.class_respondsToSelector.argtypes = [_vp, _vp]
_msg_factory = ctypes.CFUNCTYPE(_vp, _vp, _vp, _vp, ctypes.c_int, ctypes.c_uint32)(
    ctypes.cast(_OBJC.objc_msgSend, _vp).value)

MOVED, LDOWN, LUP, LDRAG = 5, 1, 2, 6


def available():
    return bool(SLEventPostToPid and SLEventSetIntegerValueField and CGEventSetWindowLocation)


# Intel Mac(macOS 14.8)第三轮,打字时整个 SeeU 服务进程崩了(怀疑下面按偏移读指针在那个系统上读错,
# 未证实)。改成:每个系统版本第一次要附认证时,先在一个单独的小 Python 里照样造一次(只造不发,不碰任何 App);
# 小 Python 正常退出才附,崩了 / 超时就这台机器这个系统版本不再附(按键照发,只是不带认证),SeeU 服务本身不倒。
# 结果记在 seeu_auth_probe.json(按系统版本号),换系统会重试一次。
_AUTH_OK = None
AUTH_PROBE_TIMEOUT_S = 15


def _os_build():
    try:
        import subprocess
        return subprocess.run(["sysctl", "-n", "kern.osversion"], capture_output=True, text=True, timeout=3).stdout.strip() or "?"
    except Exception:
        return "?"


_PROBE = """
import os, sys
sys.path[:0] = %r
import Quartz
from seeu import bgclick as bg
ev = Quartz.CGEventCreateKeyboardEvent(Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState), 0, True)
bg._attach_auth_raw(ev.__c_void_p__().value, os.getpid())
m = bg._CG.CGEventCreateMouseEvent(None, 1, bg.CGPoint(0, 0), 0)
bg._attach_auth_raw(m, os.getpid())
bg._CG.CFRelease(m)
print("ok")
"""


import threading as _th
from seeu import apps as _apps     # App 名单集中在一处
_AUTH_LOCK = _th.Lock()


def auth_ok():
    """这台机器上附事件认证安不安全(见上)。
    只有小 Python 被信号打死(真崩了,退出码 < 0)才按系统版本记进文件、以后不再试;
    超时、导入失败这类(机器忙、库还没装齐)只在本进程里当不安全,下次启动再试。"""
    global _AUTH_OK
    if _AUTH_OK is not None:
        return _AUTH_OK
    with _AUTH_LOCK:                 # 几个线程同时第一次打字:只试一次
        if _AUTH_OK is not None:
            return _AUTH_OK
        import json
        import os
        import subprocess
        import sys
        build = _os_build()
        f = home("seeu_auth_probe.json")
        try:
            with open(f, encoding="utf-8") as fh:
                rec = json.load(fh)
            if not isinstance(rec, dict):
                rec = {}
        except Exception:
            rec = {}
        if isinstance(rec.get(build), bool):
            _AUTH_OK = rec[build]
            return _AUTH_OK
        crashed, why = False, ""
        try:
            r = subprocess.run([sys.executable, "-c", _PROBE % (list(sys.path),)], capture_output=True, text=True,
                               timeout=AUTH_PROBE_TIMEOUT_S, stdin=subprocess.DEVNULL)
            ok = r.returncode == 0 and r.stdout.strip().endswith("ok")
            crashed = r.returncode < 0
            why = f"exit={r.returncode} " + (r.stderr or "").strip()[-300:]
        except subprocess.TimeoutExpired:
            ok, why = False, "timeout"
        except Exception as e:   # noqa: BLE001
            ok, why = False, repr(e)[:300]
        _AUTH_OK = ok
        if ok or crashed:            # 定论才记文件
            try:
                os.makedirs(os.path.dirname(f), exist_ok=True)
                rec[build] = ok
                rec[build + "_why"] = "" if ok else why
                tmp = f + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(rec, fh, ensure_ascii=False, indent=1)
                os.replace(tmp, f)
            except Exception:
                pass
        return ok


def _attach_auth(ev, pid):
    """附"事件认证"。这台机器试过不安全就不附(见 auth_ok)。"""
    if not auth_ok():
        return False
    return _attach_auth_raw(ev, pid)


def _attach_auth_raw(ev, pid):
    """附"事件认证":用 SkyLight 自己公开导出的工厂方法造(Cua 键盘路径的做法)。造不出来就不附。"""
    cls = _OBJC.objc_getClass(b"SLSEventAuthenticationMessage")
    sel = _OBJC.sel_registerName(b"messageWithEventRecord:pid:version:")
    if not cls or not SLEventSetAuthenticationMessage or not _OBJC.class_respondsToSelector(cls, sel):
        return False
    for off in (24, 32, 16):  # __CGEvent 里 SLSEventRecord* 的位置(Cua 注释:按系统版本探这几个偏移)
        rec = ctypes.c_void_p.from_address(ev + off).value
        if rec:
            msg = _msg_factory(cls, sel, rec, pid, 0)
            if msg:
                SLEventSetAuthenticationMessage(ev, msg)
                return True
            return False
    return False


def _safari_has_focus(pid, wid):
    """Safari 自己报的当前窗口就是 wid → 打字、按键前不用再发「得到焦点」。
    🔴 Safari 收过那条记录就一直以为自己在最前面,那个窗口一关,之后新开的窗口不再收后台按键(要垫一下才好,见 bgkey.revive_safari);
    本来就是当前窗口时,不发记录按键也进得去。🔴 点击不能省:不发记录后台点击点不进网页。别的程序、对不上、读不出 → False(照旧发)。"""
    try:
        from AppKit import NSRunningApplication
        ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        if not ra or str(ra.bundleIdentifier() or "") != "com.apple.Safari":
            return False
        from seeu import ax
        fw = ax.attr(ax.app_element(int(pid))[0], "AXFocusedWindow")
        f = ax.frame(fw) if fw is not None else None
        if not f:
            return False
        f, t = tuple(int(v) for v in f), str(ax.attr(fw, "AXTitle") or "")
        same = [c["id"] for c in window_candidates("Safari") if c["pid"] == pid and (c["x"], c["y"], c["w"], c["h"]) == f and c["name"] == t]
        return same == [wid]                # 同框同标题的不止一个 = 分不清
    except Exception:   # noqa: BLE001
        return False


def dry_run():
    """试运行开关:环境变量 SEEU_INPUT_DRYRUN=1(判断跟 seeu_lib.input_guard.dry_run 一致)。
    开着时本文件和 bgkey 最底下的发送口只打印一行、不发事件,照「发出去了」返回(上层核对画面没变,自己会报没生效)。
    每次调用现读,不存。"""
    v = os.environ.get("SEEU_INPUT_DRYRUN")
    return v == "1"


def _dry(what, pid):
    """试运行开着:往 stderr 打一行(stdout 是服务跟客户端说话的通道,不能占)并返回 True;没开返回 False。"""
    if not dry_run():
        return False
    try:
        sys.stderr.write("[试运行] 没发出:%s(进程 %s)\n" % (what, pid))
        sys.stderr.flush()
    except Exception:   # noqa: BLE001
        pass
    return True


def focus_without_raise(pid, wid, keys=False):
    """给目标进程发一条"窗口获得焦点"记录,不把它提到前面(Cua/yabai 的公开做法)。keys=True:只是为了打字、按键(见 _safari_has_focus)。"""
    if not (SLPSPostEventRecordTo and GetProcessForPID):
        return False
    if keys and _safari_has_focus(pid, wid):
        return True
    if _dry("窗口得到焦点的记录", pid):
        return True
    psn = (ctypes.c_uint8 * 8)()
    if GetProcessForPID(pid, psn) != 0:
        return False
    # 🔴 记录本身 0xF8,但系统里的事件记录比这长,macOS 14(Intel)会接着往后读一个「认证信息」指针;只给 0xF8 就读到
    # 外面的内存 → SIGSEGV(Intel 朋友和 Sonoma 虚拟机打字崩的根因)。多给些清零的地方,读到的是空指针就跳过。
    buf = (ctypes.c_uint8 * 0x400)()
    buf[0x04] = 0xF8
    buf[0x08] = 0x0D
    for i in range(4):
        buf[0x3C + i] = (wid >> (8 * i)) & 0xFF
    buf[0x8A] = 0x01
    return SLPSPostEventRecordTo(psn, buf) == 0


def key_window(pid, wid):
    """让目标窗口当它那个 App 的「键盘窗口」(yabai 的公开做法),不提到前面、不换前台。
    只发「获得焦点」不够:后台按「加粗」这类按钮,按钮变了、字没变(App 找不到该改哪个框)。"""
    if not (SLPSPostEventRecordTo and GetProcessForPID):
        return False
    if _dry("窗口当键盘窗口的记录", pid):
        return True
    psn = (ctypes.c_uint8 * 8)()
    if GetProcessForPID(pid, psn) != 0:
        return False
    done = True
    for step in (1, 2):
        buf = (ctypes.c_uint8 * 0x400)()        # 多给些清零的地方,原因同 focus_without_raise
        buf[0x04], buf[0x08], buf[0x3A] = 0xF8, step, 0x10
        for i in range(0x20, 0x30):
            buf[i] = 0xFF
        for i in range(4):
            buf[0x3C + i] = (wid >> (8 * i)) & 0xFF
        done = SLPSPostEventRecordTo(psn, buf) == 0 and done
    return done


DRAG_SUBTYPE = {"down": 3, "drag": 0}   # 实验中:f7 子类型(3=触控,0=普通)


def _subtype(etype, drag):
    if etype == MOVED:
        return 0
    if etype == LDRAG:
        return DRAG_SUBTYPE["drag"]
    return DRAG_SUBTYPE["down"] if drag else 3


def _post(etype, pid, wid, sx, sy, wx, wy, click_state, group, auth, drag=False, delta=None):
    if _dry("后台鼠标事件 %s @(%d,%d)" % (etype, sx, sy), pid):
        return
    ev = _CG.CGEventCreateMouseEvent(None, etype, CGPoint(sx, sy), 0)
    if not ev:
        raise RuntimeError("建事件失败")
    try:
        CGEventSetWindowLocation(ev, CGPoint(wx, wy))
        for f, v in ((1, click_state), (3, 0), (7, _subtype(etype, drag)), (51, wid), (58, group),
                     (91, wid), (92, wid), (40, pid)):
            SLEventSetIntegerValueField(ev, f, v)
        if delta:  # f4/f5 = kCGMouseEventDeltaX/Y:真实拖动每步带位移
            SLEventSetIntegerValueField(ev, 4, int(round(delta[0])))
            SLEventSetIntegerValueField(ev, 5, int(round(delta[1])))
        if auth:
            _attach_auth(ev, pid)
        SLEventPostToPid(pid, ev)
    finally:
        _CG.CFRelease(ev)


# ---------------------------------------------------------------- 监看悬浮窗钩子
# 有的程序直接调这里(不走 seeu.act),悬浮窗要接在最底层才看得到。纯显示、有节流,任何异常吞掉。
# 关:seeu/设置.json「监看小窗」= 关,或环境变量 SEEU_NO_WATCH=1。
_W = {"on_t": 0.0, "on": True, "show_t": {}, "geo": {}}
WATCH_SHOW_EVERY_S = 1.0     # 同一窗口最多每秒发一次 show(高频连点约 7 下/秒,不能每下都查)


def set_step(text=None):
    """调用方说一句现在在做什么(如「录入第 5 行」),之后浏览器卡片上写「正在录入第 5 行」,换一句或传 None 才变回默认
    (正在点击 / 正在打字)。只影响浏览器的卡片(直接调 bgkey/bgclick 的程序卡片上看不到进度)。"""
    _W["user_step"] = str(text).strip() if text and str(text).strip() else None


def _watch_on():
    import json
    import os
    now = time.time()
    if now - _W["on_t"] > 2.0:
        _W["on_t"] = now
        try:
            from seeu.where import settings_file   # 插件版存用户文件夹
            from seeu.common import settings as _cfg   # A3:读设置共用一份;这里原来就不认带 BOM 的,照原样
            v = str(_cfg.load(settings_file(), bom=False).get("监看小窗", "开")).strip()
        except Exception:
            v = "开"
        _W["on"] = not os.environ.get("SEEU_NO_WATCH") and v not in ("关", "off")
    return _W["on"]


BROWSERS = _apps.BROWSER_CARD_APPS      # 名单在 seeu/apps.py
_W["owner"] = {}       # 窗口号 -> App 名
_W["owner_pid"] = {}   # 进程号 -> App 名
_W["step_t"] = {}


def _owner_of_wid(wid):
    if wid not in _W["owner"]:
        import Quartz
        info = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, int(wid)) or []
        _W["owner"][wid] = info[0].get("kCGWindowOwnerName", "") if info else ""
    return _W["owner"][wid]


def watch_step(app, step, wid=None):
    """浏览器上的后台动作:悬浮标卡片写「正在 step」(同一步每秒最多发一次)。不是浏览器返回 False。纯显示,异常吞掉。
    wid = 正在操作的浏览器窗口号(卡片上「看画面」就播这个窗口;不知道就不传,按钮变灰)。"""
    if app not in BROWSERS:
        return False
    step = _W.get("user_step") or step          # 调用方 set_step 说过就用它的话
    try:
        if not _watch_on():
            return True
        now = time.time()
        last_step, last_t = _W["step_t"].get(app, (None, 0))
        # 同一步每秒最多一次;换了步骤也至少隔 0.3 秒(打字里夹着空格/回车别来回刷)
        if now - last_t > (WATCH_SHOW_EVERY_S if step == last_step else 0.3):
            _W["step_t"][app] = (step, now)
            from seeu_lib import watch_window as ww
            if wid:
                ww.browser(app, step, wid=int(wid))
            else:
                ww.browser(app, step)
            # 屏幕光圈也要亮(悬浮窗「被控提示」开着,或设置里光圈 = 全部);以前只有 seeu.act 和个别调用方自己点亮,直接调这层的没有
            from seeu import act
            act._halo("bg")
    except Exception:
        pass
    return True


def watch_pid(pid, step):
    """bgkey 用:按进程号找 App 名,是浏览器就写卡片步骤。"""
    try:
        hit = _W["owner_pid"].get(pid)
        if not hit or time.time() - hit[0] > 30:        # 进程号会被重用,名字只记 30 秒
            from AppKit import NSRunningApplication
            a = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
            hit = _W["owner_pid"][pid] = (time.time(), (a.localizedName() or "") if a else "")
        app = hit[1]
        wid = None
        if app in BROWSERS:      # 后台打字也知道是哪个窗口(打字前 tap 过的那个 = 主窗口)
            try:
                mw = main_window(app)
                wid = mw["id"] if mw else None
            except Exception:
                wid = None
        watch_step(app, step, wid)
    except Exception:
        pass


def _watch(wid, sx=None, sy=None, win_xy=None, step="点击"):
    try:
        if not _watch_on():
            return
        if watch_step(_owner_of_wid(wid), step, wid):
            return
        from seeu_lib import watch_window as ww
        now = time.time()
        if now - _W["show_t"].get(wid, 0) > WATCH_SHOW_EVERY_S or _W.get("mode") != "bg":
            _W["show_t"][wid] = now
            _W["mode"] = "bg"
            ww.show(wid, "bg") if "mode" in ww.show.__code__.co_varnames else ww.show(wid)
            import Quartz
            info = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, int(wid)) or []
            if info:
                b = info[0]["kCGWindowBounds"]
                _W["geo"][wid] = (b["X"], b["Y"], b["Width"], b["Height"])
        g = _W["geo"].get(wid)
        if sx is not None and g and g[2] and g[3]:
            fx, fy = (sx - g[0]) / g[2], (sy - g[1]) / g[3]
            if fy * g[3] > 30:                # 标题栏"垫一下"那下不画
                ww.mark("click", fx, fy)
    except Exception:
        pass


# ---------------------------------------------------------------- 让路:用户开着的系统浮层
# 我们发的「按下」会被系统当成"在浮层外点了一下",把用户开着的 Apps 面板(Siri 进程层 23)、菜单等收掉
# 所以按下前查一眼:有就等它关,最多 OVERLAY_WAIT_S 秒,超时照点并记进 last_overlay。
# 查一次约 1ms,高频连点也能每下查。超时的那个窗口记住,以后不再为它等(防常驻的高层窗口每下都卡)。
# 用户在场:只有 Apps、Spotlight(都是 Siri 进程层 23)会被后台点击收掉;控制中心、通知中心(含横幅)、
# 音量/蓝牙/专注模式/天气等顶部菜单都不受影响 → 只等 OVERLAY_OWNERS 里的,其余白等(曾因通知横幅停手)。
OVERLAY_WAIT_S = 15.0
OVERLAY_LAYERS = (8, 999)          # 模态面板 8 … 弹出菜单 101 …;3=浮动面板(悬浮窗等常驻)、1000+=屏保层(代理光标)、输入法超高层都不算
OVERLAY_BASELINE = {("Dock", "Dock"), ("Window Server", "Menubar")}   # (进程, 窗口名):平时就在
OVERLAY_OWNERS = _apps.OVERLAY_OWNERS      # 名单在 seeu/apps.py
_OV = {"ignore": set()}
last_overlay = None                 # 最近一次等浮层的结果:dict(waited=秒, overlays=[...], timeout=bool);没等过是 None


def user_overlays(exclude_pid=None):
    """屏幕上用户开着的系统浮层:[(进程名, 窗口名, 层级, 窗口号)]。"""
    import Quartz
    me = os.getpid()
    out = []
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []:
        lv = w.get("kCGWindowLayer", 0)
        if not (OVERLAY_LAYERS[0] <= lv <= OVERLAY_LAYERS[1]) or w.get("kCGWindowAlpha", 1) <= 0:
            continue
        owner, name, wn = w.get("kCGWindowOwnerName") or "", w.get("kCGWindowName") or "", int(w["kCGWindowNumber"])
        pid = int(w.get("kCGWindowOwnerPID", 0))
        if owner not in OVERLAY_OWNERS or (owner, name) in OVERLAY_BASELINE or pid in (me, exclude_pid) or wn in _OV["ignore"]:
            continue
        b = w.get("kCGWindowBounds") or {}
        if b.get("Width", 0) < 8 or b.get("Height", 0) < 8:
            continue
        out.append((owner, name, lv, wn))
    return out


OVERLAY_SNAP_DIR = home("seeu_overlay")   # 等浮层时的取证(截图 + 窗口信息)
OVERLAY_SNAP_KEEP = 40                                           # 最多留这么多个文件,超了删最旧的


def snap_overlays(ov):
    """🔴 开始等浮层时,把每个浮层窗口单独截一张(只截它自己,不截整屏)+ 记 App/层级/范围/进程号,
    存 OVERLAY_SNAP_DIR,打印路径,好事后知道是镜像转发的手机通知还是 Mac 上哪个 App。任何异常吞掉,绝不影响点击。"""
    try:
        import Quartz
        from seeu_lib import sck_capture
        os.makedirs(OVERLAY_SNAP_DIR, exist_ok=True)
        info = {int(w["kCGWindowNumber"]): w for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []}
        stamp = time.strftime("%m%d-%H%M%S")
        for owner, name, lv, wn in ov:
            base = os.path.join(OVERLAY_SNAP_DIR, f"{stamp}-{re.sub(r'[^0-9A-Za-z]+', '_', owner)}-{wn}")
            w = info.get(wn, {})
            meta = dict(time=stamp, owner=owner, name=name, layer=lv, window=wn, pid=w.get("kCGWindowOwnerPID"),
                        bounds=w.get("kCGWindowBounds") and dict(w["kCGWindowBounds"]), alpha=w.get("kCGWindowAlpha"),
                        shot=None)
            try:
                if sck_capture.capture_window(wn, base + ".png"):
                    meta["shot"] = base + ".png"
            except Exception as e:
                meta["shot_error"] = str(e)
            json.dump(meta, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
            print(f"[SeeU] 浮层取证:{owner}「{name}」层级{lv} → {base}.json" + (" + .png" if meta["shot"] else "(截图失败)"),
                  file=sys.stderr, flush=True)
        files = sorted(os.listdir(OVERLAY_SNAP_DIR))
        for f in files[:-OVERLAY_SNAP_KEEP]:
            os.remove(os.path.join(OVERLAY_SNAP_DIR, f))
    except Exception:
        pass


def wait_overlays(exclude_pid=None, timeout=None):
    """有用户开着的系统浮层就等它关,最多 timeout 秒(默认 OVERLAY_WAIT_S)。返回等了多少秒;查不了就当没有。"""
    global last_overlay
    try:
        ov = user_overlays(exclude_pid)
    except Exception:
        return 0.0
    if not ov:
        return 0.0
    timeout = OVERLAY_WAIT_S if timeout is None else timeout
    t0 = time.time()
    from seeu.i18n import T
    print(T("overlay.wait", what=", ".join(o[0] + (("「" + o[1] + "」") if o[1] else "") for o in ov), secs=f"{timeout:.0f}"),
          file=sys.stderr, flush=True)
    snap_overlays(ov)
    while ov and time.time() - t0 < timeout:
        time.sleep(0.2)
        try:
            ov = user_overlays(exclude_pid)
        except Exception:
            ov = []
    waited = time.time() - t0
    last_overlay = dict(waited=round(waited, 1), overlays=[o[:3] for o in ov], timeout=bool(ov))
    if ov:
        _OV["ignore"].update(o[3] for o in ov)
        print(T("overlay.timeout", secs=f"{waited:.0f}", what=", ".join(o[0] for o in ov)), file=sys.stderr, flush=True)
    return waited


# 隐身浏览器被用户叫出来(程序坞图标 / 看画面)以后会抢键盘,藏回去也救不回来,只能重开。
# seeu.stealth 的看门狗发现被叫出来,就把 pid 记进来;之后往这个 pid 点击/按键一律抛 CalledOut,等 stealth.restart 重开。
CALLED_OUT = {}             # pid -> (App 名, 发现时间)


class CalledOut(RuntimeError):
    """隐身浏览器被叫出来过,SeeU 已停手。重开:python3 -m seeu.stealth restart <浏览器>。"""


NO_SAFETY = "安全检查模块没载入,SeeU 这一步不做(重装或更新 SeeU 后再试)"


def _no_safety(ex):
    """安全模块导入失败时要抛的拒绝(能拿到 AXRefused 就用它,上层按「拒绝」处理、不换别的路再做;拿不到用 RuntimeError)。"""
    try:
        from seeu.ax import AXRefused as E
    except Exception:   # noqa: BLE001
        E = RuntimeError
    return E(f"{NO_SAFETY}:{ex}")


def _safety(pid):
    """安全底线硬拦(终端、系统权限弹窗、Claude 自己…,见 seeu/safety.py)。
    安全模块载不进来 → 拒绝(原来是跳过检查直接放行;出错应该往「不做」那边倒)。"""
    try:
        from seeu import safety
    except ImportError as ex:
        raise _no_safety(ex)
    safety.check_pid(pid)


def check_called_out(pid):
    hit = CALLED_OUT.get(pid)
    if not hit:          # 本进程没记,再查记录文件(MCP 重启过也认;带进程号核对,不误伤用户自己开的那份)
        try:
            from seeu import stealth
            name = stealth.called_out_pid(pid)
        except Exception:
            name = None
        if name:
            hit = CALLED_OUT[pid] = (name, time.time())
    if hit:
        b = "Chrome" if "Chrome" in hit[0] else hit[0]
        raise CalledOut(f"卡在:往 {hit[0]} 点击/按键 原因:{hit[0]} 被叫出来过(藏回去也会抢键盘),SeeU 已停手 "
                        f"怎么办:跟 AI 说一声就能重开,标签照原样开回来(也可以终端 python3 -m seeu.stealth restart {b})")


def click(pid, wid, win_xy, sx, sy, auth=False, focus=False, hold=0.05):
    """在屏幕点 (sx,sy) 处后台点一下。win_xy = 目标窗口左上角屏幕坐标(算窗口内坐标用)。
    按下前先等用户开着的系统浮层关掉(wait_overlays,有上限)。"""
    check_called_out(pid)
    _safety(pid)
    if not available():
        raise RuntimeError("SkyLight 私有接口不可用(系统可能升级改了),退回真鼠标")
    wait_overlays(pid)
    _watch(wid, sx, sy, win_xy)
    wx, wy = sx - win_xy[0], sy - win_xy[1]
    group = int(time.time() * 1000) & 0x7FFFFFFF
    if focus:
        focus_without_raise(pid, wid)
        time.sleep(0.03)
    _post(MOVED, pid, wid, sx, sy, wx, wy, 0, group, auth)
    time.sleep(0.02)
    _post(LDOWN, pid, wid, sx, sy, wx, wy, 1, group, auth)
    try:
        time.sleep(hold)
    finally:            # 按下之后出什么事都补发抬起(别让目标 App 以为鼠标一直按着)
        _post(LUP, pid, wid, sx, sy, wx, wy, 1, group, auth)


class TapNoEffect(RuntimeError):
    """verify=True 时点完画面一点没变:后台点击多半被丢了(SLEventPostToPid 没有返回值,发出去 ≠ 点进去)。
    调用方接住后退回系统鼠标;现场已存进 TAP_FAIL_DIR。"""


def tap(app_name, sx, sy, prime=None, auth=False, step=None, verify=False, settle=False):
    """推荐入口:后台点 App 窗口里的屏幕点 (sx,sy)。step = 这一步在做什么(浏览器卡片上写,同 set_step)。
    verify:点前截一张,点完最多等 TAP_VERIFY_S 秒看画面变没变;
    一点没变 → 记现场、抛 TapNoEffect(调用方退回系统鼠标)。只给「点了画面肯定会变」的按钮开(翻页、进入);
    🔴 页面慢到超时才动的,退回系统鼠标会再点一下,点第二下有害的地方别开。截不到图就不核实(照旧当成功)。
    settle(刚关完弹窗/面板马上点,两次「假成功」):点前每 SETTLE_GAP_S 截一张,前后两张几乎一样(< SETTLE_STILL)
    才点;最多等 SETTLE_MAX_S 秒,一直在动(转盘灯、视频)也照点。给「刚关弹窗、页面还在收」的那一下开。截不到图就直接点。
    prime(默认按 PRIME_APPS 定):先"只聚焦不置前" + 在窗口左上角外面垫一下(以前垫在标题栏),吃掉"激活点击",再点目标。
    iPhone 镜像:不垫的话聚焦后第一下点击会被吃掉(跟真鼠标点没激活的窗口一样);垫了之后 3/3 一次点进。
    对镜像点击不需要。返回 (pid, wid)。"""
    if step:
        set_step(step)
    pid, wid, xy = _prepare(app_name, sx, sy, prime)
    before = _wait_settled(wid) if settle else None
    if verify and before is None:
        before = _grab_gray(wid)
    elif not verify:
        before = None
    click(pid, wid, xy, sx, sy, auth=auth, focus=True)
    if before is not None:
        _verify_tap(app_name, pid, wid, sx, sy, before)
    if split_target(app_name)[0] in PRIME_APPS:
        _drift_mark(wid, "点完")
        _tapped_mark(pid)   # 点过 → 下次滚动前要先"小拖动"(见 scroll)
    if split_target(app_name)[0] in BROWSERS:     # 记下来,第一次打字前 bgkey 核实焦点进没进(没进就在这再点一次)
        PENDING_TAP[pid] = (app_name, sx, sy, time.time())
    return pid, wid


TAP_VERIFY_S = 2.0          # 点完最多等这么久看画面动没动
SETTLE_MAX_S = 1.5          # 点前等画面稳定最多这么久(硬上限,到了照点)
SETTLE_GAP_S = 0.15         # 隔这么久截一张比
SETTLE_STILL = 0.002        # 前后两张变化像素比例低于这个算稳定(没点进的图互相 0.0000%,弹窗收起动画远大于这个)
TAP_CHANGE_MIN = 0.003      # 变化像素比例超过这个算点进去了。没点进的 3 张图互相 0.0000%,点进去 48%
TAP_FAIL_DIR = home("seeu_tapfail")   # 没点进的现场(前后图 + 诊断),只留最近 TAP_FAIL_KEEP 组
TAP_FAIL_KEEP = 10


def _wait_settled(wid):
    """点前等画面稳定(tap settle=True):返回最后一张灰度图(给 verify 当「点前」那张);截不到图返回 None(调用方直接点)。"""
    t0 = time.time()
    prev = _grab_gray(wid)
    while prev is not None and time.time() - t0 < SETTLE_MAX_S:
        time.sleep(SETTLE_GAP_S)
        cur = _grab_gray(wid)
        if cur is None:
            return prev
        r = _change_ratio(prev, cur)
        prev = cur
        if r is not None and r < SETTLE_STILL:
            return cur
    if prev is not None:
        print(f"[SeeU] 点前等画面稳定 {SETTLE_MAX_S} 秒还在动,照点")
    return prev


def _verify_tap(app_name, pid, wid, sx, sy, before):
    t0, ratio, after = time.time(), None, None
    while time.time() - t0 < TAP_VERIFY_S:
        time.sleep(0.25)
        after = _grab_gray(wid)
        if after is None:
            return                                  # 截不到就不判(别因为截图坏了把好点击当失败)
        ratio = _change_ratio(before, after)
        if ratio is None or ratio >= TAP_CHANGE_MIN:
            return
    path = _tap_fail_snap(app_name, pid, wid, sx, sy, before, after, ratio)
    raise TapNoEffect(f"后台点了 ({sx:.0f},{sy:.0f}) 等 {TAP_VERIFY_S:.0f} 秒画面没变"
                      f"(变化 {ratio * 100:.2f}%),多半没点进;现场 {path}")


def _tap_diag(pid, wid, sx, sy):
    """没点进时的现场:目标窗口在不在屏、点上最上层是谁、前台 App、显示器。"""
    import Quartz
    d = dict(t=time.strftime("%Y-%m-%d %H:%M:%S"), pt=[round(sx), round(sy)], pid=pid, wid=wid)

    def brief(w):
        b = w.get("kCGWindowBounds") or {}
        return dict(owner=w.get("kCGWindowOwnerName"), pid=w.get("kCGWindowOwnerPID"), id=w.get("kCGWindowNumber"),
                    name=w.get("kCGWindowName"), layer=w.get("kCGWindowLayer"), alpha=w.get("kCGWindowAlpha"),
                    onscreen=bool(w.get("kCGWindowIsOnscreen")),
                    bounds=[int(b.get(k, 0)) for k in ("X", "Y", "Width", "Height")])
    try:
        tw = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, int(wid)) or []
        d["target"] = brief(tw[0]) if tw else None
        top = []
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []:
            b = w.get("kCGWindowBounds") or {}
            if b.get("X", 0) <= sx < b.get("X", 0) + b.get("Width", 0) and b.get("Y", 0) <= sy < b.get("Y", 0) + b.get("Height", 0) \
                    and w.get("kCGWindowAlpha", 1) > 0:
                top.append(brief(w))
            if len(top) >= 3:
                break
        d["at_point"] = top                         # 从上往下前 3 个
    except Exception as e:
        d["win_err"] = repr(e)
    try:
        from AppKit import NSWorkspace
        fa = NSWorkspace.sharedWorkspace().frontmostApplication()
        d["front"] = str(fa.localizedName()) if fa else None
    except Exception as e:
        d["front_err"] = repr(e)
    try:
        err, ids, n = Quartz.CGGetActiveDisplayList(8, None, None)
        d["displays"] = [dict(id=int(i), w=int(Quartz.CGDisplayPixelsWide(i)), h=int(Quartz.CGDisplayPixelsHigh(i)),
                              main=bool(Quartz.CGDisplayIsMain(i)), asleep=bool(Quartz.CGDisplayIsAsleep(i)))
                         for i in list(ids)[:n]]
    except Exception as e:
        d["disp_err"] = repr(e)
    try:
        d["overlays"] = [dict(owner=o.get("owner"), layer=o.get("layer")) if isinstance(o, dict) else str(o)
                         for o in (user_overlays(pid) or [])]
    except Exception as e:
        d["ov_err"] = repr(e)
    return d


def _tap_fail_snap(app_name, pid, wid, sx, sy, before, after, ratio):
    """存一组没点进的现场,返回文件夹;任何异常吞掉。"""
    import json
    base = os.path.join(TAP_FAIL_DIR, time.strftime("%m%d-%H%M%S"))
    try:
        os.makedirs(base, exist_ok=True)
        d = _tap_diag(pid, wid, sx, sy)
        d.update(app=app_name, ratio=ratio, wait_s=TAP_VERIFY_S)
        with open(os.path.join(base, "diag.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        import cv2
        cv2.imwrite(os.path.join(base, "before.png"), before)
        if after is not None:
            cv2.imwrite(os.path.join(base, "after.png"), after)
        print(f"[SeeU] 后台点击没点进,现场存在 {base}", file=sys.stderr, flush=True)
        olds = sorted(os.listdir(TAP_FAIL_DIR))
        import shutil
        for x in olds[:-TAP_FAIL_KEEP]:
            shutil.rmtree(os.path.join(TAP_FAIL_DIR, x), ignore_errors=True)
    except Exception:
        pass
    return base


# 浏览器上点完,焦点偶尔没进输入框(自动测试 7 次有 2 次),后面打字全落空。
# tap() 记下"刚点过哪";bgkey 第一次打字前核实,没进就原地再点一次,还不行就报错停手。按过别的键就作废(免得点回旧格子)。
PENDING_TAP = {}            # pid -> (app_name, sx, sy, 时间)
PENDING_TAP_S = 15.0        # 点完多久内的第一次打字才核实

PRIME_APPS = _apps.PRIME_APPS      # 名单在 seeu/apps.py
TAPPED_FILE = home("seeu_tapped.json")   # {pid: 最近一次点击时间};有的调用方点/滚各开子进程,标记得落文件


def _tapped_mark(pid):
    try:
        os.makedirs(os.path.dirname(TAPPED_FILE), exist_ok=True)
        try:
            d = json.load(open(TAPPED_FILE))
        except Exception:
            d = {}
        now = time.time()
        d = {k: v for k, v in d.items() if now - v < 3600}      # 一小时前的旧记录丢掉(进程早没了)
        d[str(pid)] = now
        json.dump(d, open(TAPPED_FILE, "w"))
    except Exception:
        pass


def _tapped_take(pid):
    """点过且还没解开过 → True 并清掉标记(只在"点过之后第一次滚"返回 True)。"""
    try:
        d = json.load(open(TAPPED_FILE))
        if str(pid) in d:
            del d[str(pid)]
            json.dump(d, open(TAPPED_FILE, "w"))
            return True
    except Exception:
        pass
    return False


def _wait_mouse_up(timeout=3.0):
    """用户正按着鼠标键时,别往标题栏发"按下":系统可能把两者混成"拖标题栏",把窗口拖到用户鼠标那儿
    (跨桌面疑似:镜像闪到用户桌面一下、位置被挪)。等松开,最多 timeout 秒,超时照做。"""
    import Quartz
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not any(Quartz.CGEventSourceButtonState(Quartz.kCGEventSourceStateCombinedSessionState, b) for b in (0, 1, 2)):
            return True
        time.sleep(0.05)
    return False


# 🔴 (另一个项目转告、只读查过):镜像在当前桌面时窗口又飘了一次,而且是上一下点完约 1.4 秒、下一下还没开始时才走,
# 日志里没有真鼠标位置和按键状态,判断不了是不是跟着用户的鼠标走。所以:镜像上每次动作开始 / 做完都把「记录」延到 2 秒后,
# 后台线程每 0.05 秒记一次 窗口位置、真鼠标位置、鼠标键、修饰键;这段时间里窗口挪过 > 1pt 才整段写进 DRIFT_LOG,没动不写。
# 只记不改,出错一律吞掉(不能影响点击)。调用方进程提前退出 = 这段丢了,无所谓。
DRIFT_LOG = home("seeu_drift.log")
DRIFT_WATCH_S = 2.0
DRIFT_GAP_S = 0.05
DRIFT_LOG_MAX = 1_000_000          # 超过就砍掉前一半
_DRIFT = {"until": 0.0, "wid": None, "th": None, "marks": []}
_DRIFT_LOCK = _th.Lock()


def _drift_sample(wid):
    import Quartz
    info = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, int(wid)) or []
    b = info[0]["kCGWindowBounds"] if info else None
    ev = Quartz.CGEventCreate(None)
    loc = Quartz.CGEventGetLocation(ev) if ev is not None else None
    st = Quartz.kCGEventSourceStateCombinedSessionState
    btn = "".join("1" if Quartz.CGEventSourceButtonState(st, i) else "0" for i in (0, 1, 2))
    flags = int(Quartz.CGEventSourceFlagsState(st)) & 0x00FF0000      # 只留 Shift / Ctrl / Option / Cmd / Fn 那几位
    return (time.time(), (round(b["X"]), round(b["Y"])) if b else None,
            (round(loc.x), round(loc.y)) if loc is not None else None, btn, flags)


def _drift_run():
    rows = []
    try:
        while True:
            with _DRIFT_LOCK:
                wid, until = _DRIFT["wid"], _DRIFT["until"]
            if time.time() > until:
                break
            try:
                rows.append(_drift_sample(wid))
            except Exception:
                pass
            time.sleep(DRIFT_GAP_S)
        with _DRIFT_LOCK:
            marks, _DRIFT["marks"], _DRIFT["th"] = _DRIFT["marks"], [], None
        pos = [r[1] for r in rows if r[1]]
        if not pos or all(abs(x - pos[0][0]) <= 1 and abs(y - pos[0][1]) <= 1 for x, y in pos):
            return
        f = lambda t: time.strftime("%m-%d %H:%M:%S", time.localtime(t)) + f".{int(t % 1 * 1000):03d}"
        out = [f"===== 窗口挪了 wid={wid} 起点{pos[0]} 终点{pos[-1]}"]
        out += [f"{f(t)} 动作 {m}" for t, m in marks]
        last = None
        for t, w, c, btn, fl in rows:
            key = (w, c, btn, fl)
            if key != last:                       # 一样的行不重复写
                out.append(f"{f(t)} 窗口{w} 鼠标{c} 键{btn} 修饰{fl:#x}")
                last = key
        os.makedirs(os.path.dirname(DRIFT_LOG), exist_ok=True)
        if os.path.exists(DRIFT_LOG) and os.path.getsize(DRIFT_LOG) > DRIFT_LOG_MAX:
            old = open(DRIFT_LOG, encoding="utf-8", errors="replace").read()
            open(DRIFT_LOG, "w", encoding="utf-8").write(old[len(old) // 2:])
        with open(DRIFT_LOG, "a", encoding="utf-8") as fh:
            fh.write("\n".join(out) + "\n")
        print(f"[SeeU] 镜像窗口在动作前后挪了 {pos[0]}→{pos[-1]},已记到 {DRIFT_LOG}", file=sys.stderr, flush=True)
    except Exception:
        with _DRIFT_LOCK:
            _DRIFT["th"] = None


def _drift_mark(wid, what):
    """镜像上的动作开始 / 做完时调:把记录延到 DRIFT_WATCH_S 秒后,没在记就开一个后台线程。"""
    try:
        with _DRIFT_LOCK:
            now = time.time()
            if _DRIFT["wid"] != wid and _DRIFT["th"] is not None:
                _DRIFT["marks"].append((now, f"(换窗口 {_DRIFT['wid']}→{wid})"))
            _DRIFT["wid"] = wid
            _DRIFT["until"] = now + DRIFT_WATCH_S
            _DRIFT["marks"].append((now, what))
            if _DRIFT["th"] is None:
                _DRIFT["th"] = _th.Thread(target=_drift_run, name="seeu-drift", daemon=True)
                _DRIFT["th"].start()
    except Exception:
        pass


def _prepare(app_name, sx, sy, prime=None, keys=False):
    """找窗口 + 聚焦(+ PRIME_APPS 里的再在窗口左上角外面垫一下)。返回 (pid, wid, 窗口左上角)。"""
    if prime is None:
        prime = split_target(app_name)[0] in PRIME_APPS
    hit = window_of(app_name, sx, sy)
    if not hit:
        raise RuntimeError(f"{app_name} 在 ({sx:.0f},{sy:.0f}) 没有窗口")
    pid, wid, xy = hit
    check_called_out(pid)
    _safety(pid)
    _watch(wid)
    if split_target(app_name)[0] in PRIME_APPS:
        _drift_mark(wid, f"开始 ({sx:.0f},{sy:.0f}) 窗口({xy[0]:.0f},{xy[1]:.0f})" + (" 垫一下" if prime else ""))
    if prime and not _wait_mouse_up():
        # 🔴 (拖悬浮标时镜像窗口被一起拖走):用户按着鼠标 3 秒还没松 = 多半在拖东西,
        # 这时垫一下会被系统混成"拖标题栏"(当时垫在标题栏;现在垫在窗口外,照旧保守)→ 不垫了,只聚焦(第一下点击可能被吃掉,调用方核实会重试)
        print("[SeeU] 你正按着鼠标,这次不在镜像上垫一下", file=sys.stderr)
        prime = False
    if prime:
        # 🔴 垫在标题栏会被系统当成拖标题栏,窗口跟着用户的真鼠标走(6/170,多半是抬起后才开始走,
        # 等鼠标停、缩短按住都挡不住);垫在窗口左上角外面 0/110,激活点击照样吃得掉(6/6;不垫 0/6)
        click(pid, wid, xy, xy[0] - 1, xy[1] - 1, focus=True)
        time.sleep(0.3)
    else:
        focus_without_raise(pid, wid, **({"keys": True} if keys else {}))
        time.sleep(0.03)
    return pid, wid, xy


def drag(app_name, pts, hold_ms=0, step_ms=280, prime=None):
    """iPhone 镜像里能用(hold_ms=550, step_ms=280 后台画 7 点手势,一次画对、不切前台;翻面板也一直在用)。
    早先那次「镜像里不生效」的结论已过时。
    后台沿路径拖(屏幕点坐标)。hold_ms=0 快速划(翻页/上划);>0 先长按再拖(拖图标、手势解锁)。
    事件节奏照 seeu_lib.mac_input.qdrag(真鼠标版已在镜像里验证过)。"""
    x0, y0 = pts[0]
    pid, wid, xy = _prepare(app_name, x0, y0, prime)
    group = int(time.time() * 1000) & 0x7FFFFFFF
    last = [x0, y0]

    def P(t, x, y, cs=1):
        d = (x - last[0], y - last[1]) if t == LDRAG else None
        _post(t, pid, wid, x, y, x - xy[0], y - xy[1], cs, group, False, drag=True, delta=d)
        last[:] = [x, y]
    wait_overlays(pid)
    P(MOVED, x0, y0, 0)
    time.sleep(0.2)
    P(LDOWN, x0, y0)
    cx, cy = x0, y0
    try:
        if hold_ms:
            time.sleep(hold_ms / 1000.0)
            for _ in range(3):
                P(LDRAG, x0, y0)
                time.sleep(0.05)
        for nx, ny in pts[1:]:
            frames = max(6, int(max(abs(nx - cx), abs(ny - cy), 1) / 12))
            for i in range(1, frames + 1):
                t = i / frames
                P(LDRAG, cx + (nx - cx) * t, cy + (ny - cy) * t)
                time.sleep((step_ms / 1000.0) / frames)
            if hold_ms:
                for _ in range(2):
                    P(LDRAG, nx, ny)
                    time.sleep(0.06)
            cx, cy = nx, ny
        time.sleep(0.08)
    finally:            # 按下之后出什么事都补发抬起(抬在最后到过的位置)
        P(LUP, last[0], last[1])
    if split_target(app_name)[0] in PRIME_APPS:
        _drift_mark(wid, "拖完")
    return pid, wid


def long_press(app_name, sx, sy, ms=900, prime=None):
    """后台长按。"""
    pid, wid, xy = _prepare(app_name, sx, sy, prime)
    click(pid, wid, xy, sx, sy, hold=max(0.0, float(ms)) / 1000.0)   # 负数原来按下后抛异常、不抬起
    if split_target(app_name)[0] in PRIME_APPS:
        _drift_mark(wid, "长按完")
    return pid, wid


def scroll(app_name, sx, sy, dy, dx=0, steps=6, prime=None, prime_at=None):
    """见 _scroll。镜像上滚完也给「点完记 2 秒」记一笔。"""
    pid, wid = _scroll(app_name, sx, sy, dy, dx, steps, prime, prime_at)
    if split_target(app_name)[0] in PRIME_APPS:
        _drift_mark(wid, "滚完")
    return pid, wid


def _scroll(app_name, sx, sy, dy, dx=0, steps=6, prime=None, prime_at=None):
    """后台在 (sx,sy) 处滚动,dy 像素(负数 = 内容往上走 = 往下翻)。分 steps 次发,像触控板。
    🔴 镜像被切到前台过、再切走之后,某些 App 里的弹出面板滚动会卡死:后台发的、往系统发的、借真光标瞬移过去发的全不动,
    等两分钟也不好;用户亲手滚能滚,而且滚过之后后台也恢复。查清:缺的是"鼠标从窗口外移进来"——
    往镜像进程发一串从窗口外到滚动点的鼠标移动就解开(3/3,不碰真光标)。所以滚镜像前先 _move_in。
    (补发滚动取消/惯性结束、后台点面板都没用;关面板重开也能解。)调用方滚完照样要核实画面变没变。
    prime_at=(x,y)(屏幕点):"点过之后第一次滚"补的那下小拖动默认落在滚动点上,起终点同一处 = 对列表就是一次点击
    (弹出面板里误点了任务行、跳进别的 App)。调用方给一个面板里**没有可点东西的空白点**,补拖动就落在那里;不给 = 落滚动点。
    补拖动只在"点过之后第一次滚、而且滚完画面没变"时才做(见下);能滚的列表不补,不会误点。"""
    pid, wid, xy = _prepare(app_name, sx, sy, prime)
    if split_target(app_name)[0] not in PRIME_APPS:
        _wheel(pid, wid, xy, sx, sy, dy, dx, steps)
        return pid, wid
    _move_in(pid, wid, xy, sx, sy)
    if not _tapped_take(pid):
        _wheel(pid, wid, xy, sx, sy, dy, dx, steps)
        return pid, wid
    # 🔴 某些 App 的弹出面板里后台点过任何一下,之后后台滚动全卡死(关面板重开才好)——
    # 面板滚不动的真因(打开面板后点过里面的标签)。补一个来回小触摸拖动就解开(2/2),长按一下也行,
    # 按住时长、补 LUP、再移动、再移入都没用。
    # 🔴 那下补拖动起终点同一处,对列表 = 一次点击,弹出面板里误点任务行跳进了别的 App。
    # 改成"点过之后第一次滚"先正常滚,滚前滚后截图对比;画面变了 = 没卡,不补拖动;没变才补拖动(落 prime_at 或滚动点)再滚一次。
    # 截不到图就不补(宁可滚不动交给调用方的兜底,也不冒误点的险)。
    before = _grab_gray(wid)
    _wheel(pid, wid, xy, sx, sy, dy, dx, steps)
    if before is None:
        print("[SeeU] 点过后第一次滚:截不到图,不补拖动", file=sys.stderr)
        return pid, wid
    time.sleep(SCROLL_SETTLE_S)
    after = _grab_gray(wid)
    ratio = _change_ratio(before, after) if after is not None else None
    _scroll_snap(before, after, ratio)
    print(f"[SeeU] 点过后第一次滚:画面变化 {'?' if ratio is None else f'{ratio * 100:.2f}%'}"
          f"(≥{SCROLL_CHANGE_MIN * 100:.0f}% 算滚动了)", file=sys.stderr, flush=True)
    if ratio is None or ratio >= SCROLL_CHANGE_MIN:
        return pid, wid
    px, py = prime_at if prime_at else (sx, sy)
    print(f"[SeeU] 点过后第一次滚画面没变,补一下小拖动解卡({'调用方给的空白点' if prime_at else '滚动点'})再滚", file=sys.stderr)
    drag(app_name, [(px, py), (px, py - 40), (px, py)], step_ms=80)
    time.sleep(0.3)
    _move_in(pid, wid, xy, sx, sy)
    _wheel(pid, wid, xy, sx, sy, dy, dx, steps)
    return pid, wid


SCROLL_SETTLE_S = 0.5        # 滚完等画面停下再截(滚动有惯性)
SCROLL_CHANGE_MIN = 0.02     # 变化像素比例超过这个算"滚动了"。弹出面板:两张没滚的图只差 0.01%;
                             # 原来用 0.3%(同 act._ladder)可能被面板上的小动画/点按高亮顶过去,误判成滚了、不补拖动。真滚几百像素整片都变。
SCROLL_SNAP_DIR = home("seeu_scroll")   # 点过后第一次滚的前后对比图(排查用,只留最近 SCROLL_SNAP_KEEP 组)
SCROLL_SNAP_KEEP = 10


def _wheel_steps(dy, dx, steps):
    """每一下滚多少。原来 int(dy / steps) 小距离时每下都取整成 0,等于没滚。
    现在按累计值取整(总量一点不丢),而且步数不超过总像素数(主方向每一下至少 ±1)。返回 [(dy_i, dx_i), …]。"""
    ty, tx = int(round(dy or 0)), int(round(dx or 0))
    n = max(1, min(int(steps or 1), max(abs(ty), abs(tx)) or 1))
    out = []
    for i in range(n):
        out.append((round(ty * (i + 1) / n) - round(ty * i / n), round(tx * (i + 1) / n) - round(tx * i / n)))
    return out


def _wheel(pid, wid, xy, sx, sy, dy, dx, steps):
    if _dry("后台滚动 dy=%s dx=%s @(%d,%d)" % (dy, dx, sx, sy), pid):
        return
    import Quartz
    for sy_i, sx_i in _wheel_steps(dy, dx, steps):
        ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 2,
                                                  int(sy_i), int(sx_i))
        Quartz.CGEventSetLocation(ev, (sx, sy))
        p = ev.__c_void_p__().value
        CGEventSetWindowLocation(p, CGPoint(sx - xy[0], sy - xy[1]))
        for f, v in ((51, wid), (91, wid), (92, wid), (40, pid)):
            SLEventSetIntegerValueField(p, f, v)
        SLEventPostToPid(pid, p)
        time.sleep(0.03)


def _grab_gray(wid):
    """截窗口(ScreenCaptureKit,不触发 iOS 截屏弹窗)→ 灰度图,去掉顶部 12%(状态栏时钟会自己变)。失败返回 None。"""
    try:
        import cv2
        import tempfile
        from seeu_lib import sck_capture
        fd, png = tempfile.mkstemp(suffix=".png", prefix="seeu_scroll_")
        os.close(fd)
        try:
            if not sck_capture.capture_window(wid, png):
                return None
            img = cv2.imread(png, cv2.IMREAD_GRAYSCALE)
        finally:
            try:
                os.remove(png)
            except OSError:
                pass
        if img is None:
            return None
        return img[int(img.shape[0] * 0.12):]
    except Exception:
        return None


def _change_ratio(a, b):
    """两张灰度图变化像素的比例;尺寸不同算全变(1.0);出错返回 None。"""
    try:
        import cv2
        import numpy as np
        if a.shape != b.shape:
            return 1.0
        return float(np.count_nonzero(cv2.absdiff(a, b) > 25)) / a.size
    except Exception:
        return None


def _scroll_snap(before, after, ratio):
    """存一组前后图 + 变化比例,任何异常吞掉。"""
    try:
        import cv2
        os.makedirs(SCROLL_SNAP_DIR, exist_ok=True)
        base = os.path.join(SCROLL_SNAP_DIR, time.strftime("%m%d-%H%M%S") + ("" if ratio is None else f"-{ratio * 100:.2f}pct"))
        cv2.imwrite(base + "-a.png", before)
        if after is not None:
            cv2.imwrite(base + "-b.png", after)
        files = sorted(os.listdir(SCROLL_SNAP_DIR))
        for f in files[:-2 * SCROLL_SNAP_KEEP]:
            os.remove(os.path.join(SCROLL_SNAP_DIR, f))
    except Exception:
        pass


def _move_in(pid, wid, xy, sx, sy, n=15):
    """往进程发一串"鼠标从窗口左边外面移到 (sx,sy)"(不碰真光标),让镜像当成鼠标刚进来(见 scroll)。约 0.3 秒。"""
    if _dry("后台鼠标移进窗口 @(%d,%d)" % (sx, sy), pid):
        return
    import Quartz
    ox = xy[0] - 60
    for i in range(n + 1):
        x = ox + (sx - ox) * i / n
        ev = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, (x, sy), 0)
        p = ev.__c_void_p__().value
        CGEventSetWindowLocation(p, CGPoint(x - xy[0], sy - xy[1]))
        for f, v in ((51, wid), (91, wid), (92, wid), (40, pid)):
            SLEventSetIntegerValueField(p, f, v)
        SLEventPostToPid(pid, p)
        time.sleep(0.02)
    time.sleep(0.03)


def split_target(app_name):
    """目标写法:"应用名" 或 "应用名「窗口标题」"(同一应用开了好几个窗口/实例时指定其中一个,
    如 BlueStacks 多开里的 "BlueStacks「助手」")。返回 (应用名, 标题或 None)。"""
    m = re.match(r"^(.*?)「(.*)」$", app_name or "")
    return (m.group(1), m.group(2)) if m else (app_name, None)


FLOAT_MIN = 100     # 置顶浮动窗口至少这么宽、这么高才算(小提示条、小工具条不算)


def onscreen_normal_pids(wins):
    """这份窗口表里,在屏幕上有普通窗口(第 0 层、至少 50×50)的进程号。给 _float_ok 用。"""
    out = set()
    for w in wins or []:
        b = w.get("kCGWindowBounds") or {}
        if w.get("kCGWindowLayer", 0) == 0 and w.get("kCGWindowIsOnscreen") and \
                b.get("Width", 0) >= 50 and b.get("Height", 0) >= 50:
            out.add(w.get("kCGWindowOwnerPID"))
    return out


def _float_ok(w, normal):
    """普通 App 的置顶浮动窗口(第 1 ~ 24 层)什么时候也当成它的窗口:窗口在屏幕上、够大,
    而且这个 App 在屏幕上一个普通窗口都没有(normal = onscreen_normal_pids 的结果)。
    这时后面没有它自己的窗口,按浮动窗口截图、点击不会落到后面去(普通 App 有普通窗口在屏时,浮动面板照旧不认)。
    例:微信开发者工具只剩置顶的模拟器窗口,另有一个藏着的「Project List」普通窗口。SeeU 自己的悬浮标 / 光标不算。"""
    try:
        lay = int(w.get("kCGWindowLayer", 0))
        b = w.get("kCGWindowBounds") or {}
        pid = w.get("kCGWindowOwnerPID")
        if not (0 < lay < 25) or not w.get("kCGWindowIsOnscreen") or pid in normal or \
                b.get("Width", 0) < FLOAT_MIN or b.get("Height", 0) < FLOAT_MIN:
            return False
        from seeu import safety
        return not safety.is_self_ui(pid)
    except Exception:   # noqa: BLE001
        return False


def _match(w, app_name, normal=None):
    """normal:这份窗口表的 onscreen_normal_pids;给了才多认「没有普通窗口在屏时的置顶浮动窗口」,不给跟原来一样。"""
    owner, title = split_target(app_name)
    try:                                        # 英文名在中文系统里也认(Safari → Safari浏览器)
        from seeu.ax import same_app
        same = same_app(w.get("kCGWindowOwnerName"), owner)
    except Exception:
        same = w.get("kCGWindowOwnerName") == owner
    lay = w.get("kCGWindowLayer", 0)
    return same and (lay == 0 or (0 < lay < 25 and (_accessory(w.get("kCGWindowOwnerPID")) or
                                                    (normal is not None and _float_ok(w, normal))))) and \
        (title is None or (w.get("kCGWindowName") or "") == title)


_ACC = {}     # pid -> (时间, 是不是不进程序坞的后台 App(Raycast 这类));10 秒有效,进程号会被重用
_ACC_TTL_S = 10


def _accessory(pid):
    """Raycast 这类唤出式 App 的窗口是浮动层(层级 8),原来只认层级 0 → 后台按键 / 点击报「没有窗口」。
    只给不进程序坞的后台 App(activationPolicy = 1、不是 com.apple.* 系统组件)放宽;普通 App 的浮动面板照旧不认。"""
    try:
        pid = int(pid or 0)
        hit = _ACC.get(pid)
        if hit and time.time() - hit[0] < _ACC_TTL_S:
            return hit[1]
        from AppKit import NSRunningApplication
        ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        ok = bool(ra) and ra.activationPolicy() == 1 and \
            not str(ra.bundleIdentifier() or "com.apple.").startswith("com.apple.")
        if ok:                      # SeeU 自己的悬浮窗 / 悬浮标 / 多任务岛 / 代理光标不算
            from seeu import safety
            ok = not safety.is_self_ui(pid)
        _ACC[pid] = (time.time(), ok)
        return ok
    except Exception:    # noqa: BLE001
        return False


def main_window(app_name, min_w=50, min_h=50):
    """App 的主窗口(面积最大的普通窗口),**包括不在当前桌面的**。返回 dict(x,y,w,h,id,pid,onscreen) 或 None。
    app_name 可写 "应用名「窗口标题」" 只认那个标题的窗口。"""
    cand = window_candidates(app_name, min_w, min_h)
    if not cand:
        return None
    owner, title = split_target(app_name)
    # 镜像还有个隐藏的「Welcome to iPhone Mirroring」大窗,同名窗口优先
    # 🔴 同名窗口排最前(隐藏的「Welcome」大窗有时报在屏,见 seeu_lib.mac_input.win_geo)
    try:
        from seeu.ax import local_name
        main_names = {title} if title else {owner, local_name(owner)}   # 中文系统里镜像主窗口叫「iPhone镜像」
    except Exception:
        main_names = {title or owner}
    cand.sort(key=lambda d: (d["name"] in main_names, d["onscreen"], d["w"] * d["h"]), reverse=True)
    return cand[0]


def window_candidates(app_name, min_w=50, min_h=50):
    """main_window 挑选的那批窗口(普通窗口、够大、不在隐藏名单里,含不在当前桌面的)。从 main_window 拆出来,
    给「浏览器开着几个窗口」这类判断用,跟后台打字挑窗口用同一套标准。"""
    import Quartz
    cand = []
    from seeu_lib import mac_input as _mi
    HIDDEN_WINDOWS = _mi.HIDDEN_WINDOWS
    wins = list(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, 0) or [])
    normal = onscreen_normal_pids(wins)
    for w in wins:
        if not _match(w, app_name, normal) or (w.get("kCGWindowName") or "") in HIDDEN_WINDOWS:
            continue
        b = w.get("kCGWindowBounds") or {}
        if b.get("Width", 0) < min_w or b.get("Height", 0) < min_h:
            continue
        cand.append(dict(x=int(b["X"]), y=int(b["Y"]), w=int(b["Width"]), h=int(b["Height"]),
                         id=int(w["kCGWindowNumber"]), pid=int(w["kCGWindowOwnerPID"]),
                         onscreen=bool(w.get("kCGWindowIsOnscreen")), name=w.get("kCGWindowName") or ""))
    owner, title = split_target(app_name)
    aux = getattr(_apps, "AUX_WINDOWS", {}).get(owner)
    if aux and not title:                    # 设备程序自带的小窗口不算主窗口(只剩它们时照旧留着,让调用方如实报)
        real = [c for c in cand if c["name"] not in aux]
        cand = real or cand
    return _drop_shells(app_name, cand)


_CGS = {}


def _spaces(wid):
    """这个窗口在哪几个桌面;查不了回 None。私有接口,只读。"""
    try:
        if not _CGS:
            import objc
            f = {}
            objc.loadBundleFunctions(None, f, [("CGSMainConnectionID", b"i"),
                                               ("CGSCopySpacesForWindows", b"@ii@", "", {"retval": {"already_retained": True}})])
            _CGS.update(f)
        sp = _CGS["CGSCopySpacesForWindows"](_CGS["CGSMainConnectionID"](), 7, [int(wid)])
        return None if sp is None else list(sp)
    except Exception:   # noqa: BLE001
        return None


def _drop_shells(app_name, cand):
    """去掉 Safari 关掉的窗口留在系统列表里的空壳(带标题、不在屏,会一直留着):当成真窗口会数错、挑错。
    空壳不属于任何桌面;最小化的、在别的桌面的都查得到。至少要有一个窗口查得到桌面才信这个接口;查不了的当真窗口留着。"""
    if len(cand) < 2 or not any(c["name"] and not c["onscreen"] for c in cand):
        return cand
    try:
        from seeu.ax import same_app
        owner = split_target(app_name)[0]
        if not (same_app("Safari", owner) or same_app(owner, "Safari")):      # 中文系统里叫「Safari浏览器」
            return cand
    except Exception:   # noqa: BLE001
        return cand
    try:
        from AppKit import NSRunningApplication
        if any(getattr(NSRunningApplication.runningApplicationWithProcessIdentifier_(p), "isHidden", lambda: True)() for p in {c["pid"] for c in cand}):
            return cand      # 整个藏着(⌘H)的时候查不准,都留着
    except Exception:   # noqa: BLE001
        return cand
    sp = {c["id"]: _spaces(c["id"]) for c in cand if c["name"]}
    if not any(sp.values()):
        return cand
    return [c for c in cand if c["onscreen"] or not c["name"] or sp[c["id"]] != []]


def window_of(app_name, sx, sy):
    """找 App 在 (sx,sy) 那一点上的窗口:返回 (pid, wid, (x,y))。"""
    import Quartz
    wins = list(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or [])
    normal = onscreen_normal_pids(wins)
    for w in wins:
        if not _match(w, app_name, normal):
            continue
        b = w["kCGWindowBounds"]
        if b["X"] <= sx < b["X"] + b["Width"] and b["Y"] <= sy < b["Y"] + b["Height"]:
            return int(w["kCGWindowOwnerPID"]), int(w["kCGWindowNumber"]), (b["X"], b["Y"])
    # 不在当前桌面(切了桌面)时屏上列表里没有它 → 用全部窗口里的主窗口(点要落在它范围内)
    m = main_window(app_name)
    if m and m["x"] <= sx < m["x"] + m["w"] and m["y"] <= sy < m["y"] + m["h"]:
        return m["pid"], m["id"], (m["x"], m["y"])
    return None


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) < 3:
        print(__doc__)
        return 2
    auth, raw = "--auth" in a, "--raw" in a
    a = [x for x in a if not x.startswith("--")]
    app, sx, sy = a[0], float(a[1]), float(a[2])
    try:
        if raw:  # 只发一次点击,不聚焦不垫(调试用)
            hit = window_of(app, sx, sy)
            if not hit:
                raise RuntimeError(f"{app} 在 ({sx:.0f},{sy:.0f}) 没有窗口")
            pid, wid, xy = hit
            click(pid, wid, xy, sx, sy, auth=auth)
        else:
            pid, wid = tap(app, sx, sy, auth=auth)
    except RuntimeError as ex:
        print("失败:", ex)
        return 1
    print(f"已后台点 {app} pid={pid} 窗口={wid} 屏幕({sx:.0f},{sy:.0f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
