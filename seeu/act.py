# -*- coding: utf-8 -*-
"""SeeU 统一入口(动作层,外面用 `import seeu` 直接调,不用写 act):用的人只说"对哪个 App、做什么",SeeU 自己挑路、自己核实、失效自动往下退。

    import seeu
    v = seeu.see("TextEdit")                 # 截图 + 编号清单(原生 App 用辅助功能控件;镜像用识字)
    seeu.tap("TextEdit", "bold")             # 按文字找;也可以传编号(上一次 see 的)或屏幕点 (x, y)
    seeu.type("iPhone Mirroring", "淘宝", enter=True)
    seeu.scroll("iPhone Mirroring", dy=-600) # 不给点就在窗口中间
    seeu.menu("iPhone Mirroring", "View", "Spotlight")

每个动作返回 dict:outcome = delivered(核实生效)| unverified(做了,没窗口可核实)| ineffective(做了但画面没变)| refused(安全底线/锁被占/用户在用)
| failed(出错);route = 最后走的那条路;tried = 依次试过的路和结果;png = 最后一张截图。

退路(前一条没生效自动试下一条):
  原生 App 点击:辅助功能按控件(先聚焦)→ 后台点击 → 真鼠标(拿桌面锁 + input_guard 让路 + 用完还原前台和鼠标)
  镜像点击:    后台点击 → 真鼠标
  打字:        后台 → 前台打字(拿桌面锁 + 让路 + 切到前台投给目标进程 + 还原前台;BlueStacks 不走,见 NO_FRONT_TYPING)
  长按/滚动:   后台
  拖动:         iPhone 镜像先后台拖 → 真鼠标;别的 App 直接真鼠标
命令行:python3 -m seeu see|tap|type|scroll|press|menu|base|home|open <App> ...
镜像:默认不动窗口大小(钉 391×859 只是个别调用方要的,它们自己调尺寸);要每个进程第一次动作前自动钉,设 SEEU_BASELINE=1。
"""
import os
import re
import sys
import tempfile
import threading
import time

from seeu_lib import mac_input as mi
from seeu import ax, bgclick as bg, bgkey as bk
from seeu import apps as _apps     # App 名单集中在一处

ICON_ABOVE_LABEL = 30   # 镜像基准尺寸下,主屏图标中心在名字上方约 30 点
CANVAS_APPS = _apps.CANVAS_APPS      # 名单在 seeu/apps.py
PROJECT = os.environ.get("SEEU_PROJECT", "SeeU")
_TMP = [None]
KEEP_SHOTS = 300    # 一个进程里只留最近这么多张截图(原来只涨不落,长驻的 MCP 服务攒到十几 MB)。
#                     库调用方拿到的截图路径只短期有效(一个动作核实要截 2~7 张),要留就自己拷走。


def _tmp():
    """截图临时目录:第一次截图才建(原来一 import 就建,只跑「设置」这类命令也留个空目录);
    顺手删掉一天前别的进程留下的 seeu_* 目录(命令行打印的截图路径 AI 还要读,所以退出时不删,隔天再清)。"""
    if _TMP[0] is None:
        root = tempfile.gettempdir()
        try:
            import shutil
            for n in os.listdir(root):
                d = os.path.join(root, n)
                if not (n.startswith("seeu_") and os.path.isdir(d) and time.time() - os.path.getmtime(d) > 86400):
                    continue
                m = re.match(r"seeu_(\d+)_", n)          # 目录名带进程号:那个进程还活着就不删(长驻的 MCP 服务一天没截图也别删它的)
                if m and _pid_alive(int(m.group(1))):
                    continue
                shutil.rmtree(d, ignore_errors=True)
        except Exception:
            pass
    if _TMP[0] is None or not os.path.isdir(_TMP[0]):    # 万一被别人删了(系统清临时目录等)就重建,别从此截不到图
        _TMP[0] = tempfile.mkdtemp(prefix=f"seeu_{os.getpid()}_")
    return _TMP[0]


def _pid_alive(pid):
    # 拿不准当「还在」:只用来决定删不删别的进程留下的截图目录,宁可多留一天,也别删掉还在用的
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except Exception:
        return True


def _ocr(png):
    """认字。seeu_lib.ocr 读不到图 / 识别失败抛的是 SystemExit(不是 Exception),
    没人接就把整个进程带走(MCP 服务认字失败一次就退出)→ 这里转成普通错误。"""
    from seeu_lib import ocr
    try:
        return ocr.ocr(png)
    except SystemExit as ex:
        raise RuntimeError(f"认字失败:{ex}")
_last = {}   # app -> 上一次 see() 的清单(按编号点用)
_shot_win = {}   # app -> 上一次截图截的窗口号
_seen_modals = {}   # app -> 上一次 see() 时弹着的表单 / 对话框框(只有 AI 看过的弹窗才允许借鼠标往里点)
_n = [0]


def _is_canvas(app):
    return bg.split_target(app)[0] in CANVAS_APPS


def _pid(app):
    """目标的进程号:带「窗口标题」的按那个窗口找(同名多实例),否则按应用名。"""
    g = bg.main_window(app)
    if g:
        return g["pid"]
    return ax.app_element(app)[1]


def _activate(app, wait_front_s=1.5):
    """真鼠标前把目标提到前台。一律按进程号激活:按名字激活分不清多实例;中文系统里前台名叫「iPhone镜像」,
    按英文名核对前台永远对不上(白等 1.5 秒还报没到前台)。"""
    import AppKit
    from seeu_lib import input_guard as ig
    pid = _pid(app)
    fa = ig.frontmost_app()
    if fa and fa["pid"] == pid:
        return True                   # 已经在前台:不再激活,免得窗口一闪
    ra = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if ra is None:
        return False
    ra.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
    try:                              # macOS 14 起后台进程发起的激活可能被系统忽略 → 按包名 AppleScript 兜底
        time.sleep(0.3)
        fa = ig.frontmost_app()
        if not (fa and fa["pid"] == pid) and ra.bundleIdentifier():
            import subprocess
            subprocess.run(["osascript", "-e", f'tell application id "{ra.bundleIdentifier()}" to activate'],
                           capture_output=True, timeout=10)
    except Exception:   # noqa: BLE001
        pass
    t0 = time.time()
    while time.time() - t0 < wait_front_s:
        time.sleep(0.2)
        fa = ig.frontmost_app()       # 🔴 别直接问 NSWorkspace:没事件循环时一直返回旧值(又踩到)
        if fa and fa["pid"] == pid:
            time.sleep(0.2)
            return True
    return False


# ---------------------------------------------------------------- 镜像基准尺寸
# 定好的基准视图(一直这么用):⌘0 实际尺寸 → ⌘+ 放大一档 = 391×859 点(截图 782×1718)。
# 所有截图坐标/模板都按这个量,所以镜像动作前先钉一次。SeeU 走菜单项(后台、不发真按键、不抢前台)。
MIRROR_BASE = (391, 859)
_based = set()


def _wait_base(app, g):
    for _ in range(10):  # 最多等 3 秒窗口动画
        time.sleep(0.3)
        g = bg.main_window(app) or g
        if (g["w"], g["h"]) == MIRROR_BASE:
            break
    return g


def mirror_baseline(app="iPhone Mirroring", force=False):
    """把镜像窗口钉成基准尺寸。已经是基准就跳过(⌘0/⌘+ 会让画面流关了重开、菜单栏紫图标闪,踩过)。
    退路:后台点菜单(实际尺寸 → 放大)→ 真按键 ⌘0、⌘+(拿桌面锁、让路、用完还原前台)。
    返回 {ok, route, before, after}。"""
    g0 = bg.main_window(app)
    if not g0:
        raise RuntimeError(f"找不到 {app} 的窗口")
    if not force and (g0["w"], g0["h"]) == MIRROR_BASE:
        _based.add(app)
        return {"ok": True, "route": "已是基准", "before": g0, "after": g0}
    g, route = g0, None
    try:
        ax.menu(app, "View", "Actual Size")
        time.sleep(0.6)
        ax.menu(app, "View", "Zoom In")
        g, route = _wait_base(app, g0), "后台菜单"
    except Exception:
        pass
    if (g["w"], g["h"]) != MIRROR_BASE and not real_allowed():
        route = "后台菜单没调到基准大小;按设置没借真键盘"
    elif (g["w"], g["h"]) != MIRROR_BASE:
        def keys(ig):
            ig.preflight(g0["x"] + g0["w"] / 2, g0["y"] + 20, ax.local_name(app), check_modal=False)   # 中文系统进程名
            # 前台不是镜像时 key_cmd 不按并抛错(strict),走下面的「真按键失败」
            mi.key_cmd(app, "0", strict=True)
            time.sleep(0.6)
            mi.key_cmd(app, "+", strict=True)
            ig.note_injected()
        try:
            keys._seeu_notice = "keyboard"
            _real_mouse(app, keys)()
            g, route = _wait_base(app, g), "真按键"
        except Exception as ex:
            route = f"真按键失败:{ex}"
    ok = (g["w"], g["h"]) == MIRROR_BASE
    if ok:
        _based.add(app)
    return {"ok": ok, "route": route, "before": g0, "after": g}


class BaselineError(RuntimeError):
    """镜像钉不成基准尺寸。用存好的坐标/模板的调用方必须停;SeeU 自己现量坐标的动作可以设 SEEU_ALLOW_UNSIZED=1 放行。"""


def _ensure_base(app):
    """设了 SEEU_BASELINE=1 才钉:镜像每个进程第一次动作前钉一次基准尺寸;钉不上(菜单、真按键都不行)抛 BaselineError 停手。
    默认不钉(以前默认钉、SEEU_NO_BASELINE 关)。"""
    if app == "iPhone Mirroring" and app not in _based and os.environ.get("SEEU_BASELINE"):
        r = mirror_baseline(app)
        if not r["ok"]:
            msg = (f"镜像钉不成基准尺寸 {MIRROR_BASE[0]}×{MIRROR_BASE[1]}(现在 {r['after']['w']}×{r['after']['h']},"
                   f"{r['route']})")
            if not os.environ.get("SEEU_ALLOW_UNSIZED"):
                raise BaselineError(msg)
            print("⚠️ " + msg + ",按 SEEU_ALLOW_UNSIZED 继续", file=sys.stderr)


def _geo(app, by_title=False):
    """App 的目标窗口(屏幕点 + 窗口号)。原生 App 取辅助功能里的焦点窗口(多窗口时不会截错),取不到再按面积挑最大的。
    写了「标题」或 by_title(按键指明了浏览器窗口):框一样的几个里认标题;没指明照旧取最上面那个(点击、聚焦也是落在它上面,要一致)。"""
    if not _is_canvas(app):
        try:
            import Quartz
            el, pid = ax.app_element(app)
            mw = ax.main_window(el, ax.split_window(app)[1])            # 写了「窗口标题」就截那个窗口
            f = ax.frame(mw)
            # 同 App 两个窗口位置大小一模一样(都最大化)时只比框会拿到上面那个 → 框一样的里面先认标题
            by_title = by_title or ax.split_window(app)[1] is not None
            want = _browser_title(ax.attr(mw, "AXTitle")) if mw is not None and by_title else None
            same = []
            wins = list(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or [])
            normal = bg.onscreen_normal_pids(wins)
            for w in wins:
                b = w.get("kCGWindowBounds") or {}
                # Raycast 这类唤出式面板在层级 8(浮在上面),原来只认层级 0 → 挑到屏幕外 500×500 的隐形窗口,
                # 截图干等 10 秒失败。框跟辅助功能的窗口一模一样时,状态栏以下的浮动层也认;层级 0 的排前面(普通 App 照旧)
                lay = w.get("kCGWindowLayer", 0)
                # 浮动层只认后台 App(跟 bgclick._match 同一条件),普通 App 的浮动窗口照旧不认,免得截图按它、点击落到后面
                # v2.0.0 4c:这个 App 在屏幕上没有普通窗口时,它够大的置顶浮动窗口也认(bg._float_ok,同 bgclick._match)
                if f and w.get("kCGWindowOwnerPID") == pid and \
                        (lay == 0 or (0 < lay < 25 and (bg._accessory(pid) or bg._float_ok(w, normal)))) and \
                        (round(b["X"]), round(b["Y"]), round(b["Width"]), round(b["Height"])) == tuple(round(v) for v in f):
                    same.append((lay == 0 and _browser_title(w.get("kCGWindowName")) == want,
                                 dict(x=int(b["X"]), y=int(b["Y"]), w=int(b["Width"]), h=int(b["Height"]),
                                      id=int(w["kCGWindowNumber"]), _lay=lay)))
            if same:
                same.sort(key=lambda t: t[1].pop("_lay", 0) != 0)      # 层级 0 排前面(sort 稳定,同层保持前后顺序)
                return next((g for hit, g in same if hit), same[0][1])
        except Exception:
            pass
    g = bg.main_window(app)   # 含不在当前桌面的窗口
    if not g:
        raise RuntimeError(f"找不到 {app} 的窗口")
    return g


def _app_hidden(pid):
    from AppKit import NSRunningApplication
    ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
    return bool(ra and ra.isHidden())


NO_CAPTURE = "这个窗口不让截图(App 自己打开了系统的防截图保护)"


def no_capture(wid):
    """App 给窗口标了「不许别的程序截」(共享状态 = 0)→ True。认出来、照实说,不绕过。读不到当没有。"""
    try:
        import Quartz
        w = list(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, int(wid)) or [])
        return bool(w) and int(w[0].get("kCGWindowNumber", -1)) == int(wid) and int(w[0].get("kCGWindowSharingState", 1)) == 0
    except Exception:   # noqa: BLE001
        return False


def shoot(app):
    """截 App 主窗口(ScreenCaptureKit,不触发 iOS 截屏弹窗)。每次新文件。"""
    from seeu_lib import sck_capture as sc
    g = _geo(app)
    if g.get("onscreen") is False and g.get("pid") and _app_hidden(g["pid"]):
        raise RuntimeError("App 藏着,截不到图")   # 藏着的 App 截图要干等 10 秒超时才失败,直接跳过(别的桌面上的窗口照截)
    if g.get("onscreen") is False and min(g.get("w", 0), g.get("h", 0)) < 100:
        # App 没开窗口时挑到的是屏幕外 64×64 的占位小窗,截它同样干等 10 秒 → 直接跳过
        raise RuntimeError("App 没开窗口,截不到图")
    if no_capture(g.get("id")):
        raise RuntimeError(NO_CAPTURE)
    _n[0] += 1
    png = os.path.join(_tmp(), f"s{_n[0]}.png")
    old = os.path.join(_tmp(), f"s{_n[0] - KEEP_SHOTS}.png")
    if _n[0] > KEEP_SHOTS and os.path.exists(old):
        try:
            os.remove(old)
        except OSError:
            pass
    if not sc.capture_window(g["id"], png):
        raise RuntimeError("截图失败")
    _shot_win[app] = g.get("id")       # see 把截的是哪个窗口交给 MCP,之后按位置 / 编号点之前核对窗口没换
    return png


def _scale(app, png):
    import cv2
    h, w = cv2.imread(png).shape[:2]
    g = _geo(app)
    return g, w / g["w"]


def _verify_box(app, png):
    """核实时比对的区域:镜像避开顶部状态栏(时钟会自己变)。"""
    if not _is_canvas(app):
        return None
    import cv2
    h, w = cv2.imread(png).shape[:2]
    return (0, int(h * 0.12), w, h)


# ---------------------------------------------------------------- 看

def see(app, _note_modals=True):
    """返回 {png, items}。items 每项:id、kind(ax|ocr)、text、x/y(屏幕点中心)、以及 ax 项带 el/role。
    浏览器(Chrome / Safari …)转给 seeu.web:返回 {route, items, text, url, title, tab},没有 png。"""
    from seeu import web, safety
    app = web.canon(app)
    # 看画面也过安全底线(原来终端、密码 App、隐私设置页都能被截图 + 读文字发给 AI;probe 是跳过的)。
    # 被拦抛 safety.Refused(= ax.AXRefused)。look=True,启动器能看不能动
    safety.check_app(app, look=True)
    if web.is_browser(app) or web.is_cdp(app):     # SeeU 专用那份网页壳 App(调试端口)也转过去
        return web.see(app)
    _ensure_base(app)
    canvas = _is_canvas(app)
    noshot = False
    try:
        png = shoot(app)
    except RuntimeError:
        if canvas:                      # 镜像/模拟器靠截图认字,截不到就没法看
            raise
        try:
            noshot = no_capture((_geo(app) or {}).get("id"))
        except Exception:   # noqa: BLE001 —— App 没开窗口:连窗口号都没有,照样往下读控件(原来这里又抛一次,整步报错)
            noshot = False
        png = None                      # 原生 App 藏着截不到图,照样按辅助功能读控件
        _shot_win.pop(app, None)        # 这次没截到:别拿上一次截的窗口号去核对「窗口换没换」
    items = []
    if not canvas:
        _shell_ax_on(app, wait=True)    # MiniMax / DeepSeek 这类平时只交出菜单栏,先让它交出整个界面的控件
    if canvas:
        g, s = _scale(app, png)
        for e in _ocr(png):
            items.append(dict(kind="ocr", text=e["text"], x=g["x"] + e["x"] / s, y=g["y"] + e["y"] / s,
                              rx=e["x"] / s, ry=e["y"] / s))
    else:
        for e in ax.elements(app):
            f = e["frame"]
            if not f or f[2] <= 0:
                continue
            text = " ".join(t for t in (e["title"], e["desc"], e["value"]) if t)
            items.append(dict(kind="ax", text=text, role=e["role"], x=f[0] + f[2] / 2, y=f[1] + f[3] / 2,
                              ax=e))
    for i, it in enumerate(items, 1):
        it["id"] = i
    _last[app] = items
    if not canvas and _note_modals:      # 按编号点时顺手补的那次 see 不算「AI 看过」
        try:
            _seen_modals[app] = [f for f in (_modal_frames(_pid(app)) or []) if f]
        except Exception:
            _seen_modals[app] = []
    wins = []
    if not canvas and bg.split_target(app)[1] is None:
        try:                            # App 开着好几个窗口(如 Gemini 的设置)时告诉 AI 怎么指定
            wins = ax.window_titles(ax.app_element(app)[0])
        except Exception:
            pass
    stale = stale_why(app) if png else None        # Chrome / Electron 窗口看不见,截图可能是旧的
    return {"png": png, "items": items, "windows": wins, "stale": stale, "wid": _shot_win.get(app) if png else None, "no_shot": not png and noshot}


def describe(items):
    return "\n".join(f"{it['id']:>3}. {it.get('role', 'OCR')[2:] if it.get('role') else '字'}  {it['text']}  "
                     f"({it['x']:.0f},{it['y']:.0f})" for it in items)


class Stale(RuntimeError):
    """按编号操作时发现画面已经不是 see 那时候的样子(那个控件不在了)。不点,让调用方重新 see。"""
    code = "stale"      # MCP 结果里带 code: stale


WINDOW_SWITCHED = "上次看的窗口已经换了,先 see 一次"
COVERED_NO_PRESS = ("这个控件所在的窗口被同一个 App 的另一个窗口盖着:按位置点会点进上面那个窗口,SeeU 只能用辅助功能直接按它,"
                    "但这个控件不支持直接按下,没点。请用户把那个窗口挪开或切到前面,或改用菜单(menu)/ 快捷键(press)")
COVERED_PRESS_FAILED = ("这个控件所在的窗口被同一个 App 的另一个窗口盖着:用辅助功能直接按没成功,按位置点会点进上面那个窗口,所以没点。"
                        "请用户把那个窗口挪开或切到前面,或改用菜单(menu)/ 快捷键(press)")
COVERED_LONG_PRESS = ("这个控件所在的窗口被同一个 App 的另一个窗口盖着:长按只能按位置做,会按进上面那个窗口,没做。"
                      "请用户把那个窗口挪开或切到前面再试")
COVERED_PRESS_NOTE = ("这个控件所在的窗口被同一个 App 的另一个窗口盖着,只用辅助功能直接按了它(没按位置点,免得点进上面那个窗口);"
                      "画面几乎没变,先 see 看一眼再决定要不要再点")
# 被盖着的输入框:按键会落进上面那个窗口,改成用辅助功能直接把字写进这个框(写在框里现在的光标处,写完读回核对)
COVERED_FIELD = ("这个输入框所在的窗口被同一个 App 的另一个窗口盖着,点不了它(会点进上面那个窗口)。"
                 "要往里写字就用 seeu_type 带 target(这个框的编号),SeeU 会直接把字写进去")
COVERED_NO_WRITE = ("这个输入框所在的窗口被同一个 App 的另一个窗口盖着,而这个框不支持用辅助功能直接写入,没写。"
                    "请用户把那个窗口挪开或切到前面再试")
COVERED_TYPED_NOTE = ("这个输入框所在的窗口被同一个 App 的另一个窗口盖着,SeeU 用辅助功能直接把字写进了框里现在的光标处"
                      "(没按键,读回来核对过)")
COVERED_TYPED_UNSURE = ("这个输入框所在的窗口被同一个 App 的另一个窗口盖着,SeeU 用辅助功能直接写了,但读回来对不上"
                        "(可能这个框不认这种写法,或只写进去一部分);先 see 看一眼再决定")
COVERED_ENTER_SKIPPED = "回车要按键,会按进上面那个窗口,没按"
COVERED_GONE = "这个输入框现在没被盖着了(或认不出了),先 see 再按编号打字"
COVERED_HAS_SEL = ("这个输入框所在的窗口被同一个 App 的另一个窗口盖着,框里有选中的字:直接写会把选中的字换掉,没写。"
                   "请用户把那个窗口挪开或切到前面再试")
COVERED_APPENDED_NOTE = ("这个输入框所在的窗口被同一个 App 的另一个窗口盖着,SeeU 用辅助功能直接把字接在了框里原有文字的末尾"
                         "(没按键,读回来核对过)")


def _other_window_hit(app, el, x, y):
    """控件所在窗口跟点 (x, y) 这一刻会落进的窗口(同一进程里最上面那个)不是同一个?
    只在读得到、而且能认出「落进的是这个 App 的另一个普通窗口」时才说是;读不到、认不出(浮动面板、表单、两个窗口框一样)一律当不是。"""
    try:
        import Quartz
        wf = [ax.frame(w) for w in (ax.attr(el, "AXWindow"), ax.attr(el, "AXTopLevelUIElement")) if w is not None]
        wf = [f for f in wf if f]
        if not wf:
            return False
        pid = _pid(app)
        hit = None
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly
                                                   | Quartz.kCGWindowListExcludeDesktopElements, 0) or []:   # 从最上层往下
            if w.get("kCGWindowOwnerPID") != pid or int(w.get("kCGWindowLayer", 0)) != 0:
                continue
            b = w.get("kCGWindowBounds") or {}
            if b.get("X", 0) <= x < b.get("X", 0) + b.get("Width", 0) and b.get("Y", 0) <= y < b.get("Y", 0) + b.get("Height", 0):
                hit = (b["X"], b["Y"], b["Width"], b["Height"])
                break
        if hit is None or any(_same_frame(hit, f) for f in wf):
            return False
        wins = ax.attr(ax.app_element(pid)[0], "AXWindows") or []
        return any(_same_frame(hit, ax.frame(w)) for w in wins)
    except Exception:   # noqa: BLE001
        return False


def _seen_window_still_target(app, el):
    """控件被同 App 另一个窗口盖着时,它所在的窗口是不是仍是现在的目标窗口(_geo 挑的那个)。
    是 = 写了「窗口标题」指定它,或者没写但当前窗口没换、只是另一个窗口叠在上面 → 可以只用辅助功能按下;
    不是 = see 之后当前窗口换了(同 App 切到了另一个窗口)→ 照旧算画面变了。读不到当不是。"""
    try:
        g = _geo(app)
        want = _shot_win.get(app)
        if want is not None and g.get("id") is not None and g["id"] != want:
            return False                  # see 时截的窗口跟现在的目标窗口不是同一个:窗口换了
        gf = (g["x"], g["y"], g["w"], g["h"])
        wf = [ax.frame(w) for w in (ax.attr(el, "AXWindow"), ax.attr(el, "AXTopLevelUIElement")) if w is not None]
        return any(f and _same_frame(gf, f) for f in wf)
    except Exception:   # noqa: BLE001
        return False


CLIP_UP_MAX = 40        # 往上找滚动区最多几层
CLIPPED_STALE = "画面变了:第 {n} 项「{text}」现在被滚出了可视区域,先滚动(scroll)让它露出来,再 see 一次"
CLIPPED_PRESS_FAILED = ("这个控件被滚出了可视区域:用辅助功能直接按没成功,按位置点会点到别的东西,所以没点。"
                        "先滚动(scroll)让它露出来,再 see 一次")
CLIPPED_PRESS_NOTE = "这个控件被滚出了可视区域,只用辅助功能直接按了它(没按位置点);画面几乎没变,先 see 看一眼再决定要不要再点"


def _clip_scrolled(el, f):
    """控件的框 f 按它外面每一层滚动区(AXScrollArea)的可视范围裁一下。
    滚出可视区的控件辅助功能照样报原来的框,原来直接按它点 → 点到盖在那儿的别的东西。
    整个被裁掉返回 None;读不到滚动区 / 框就原样返回 f。到窗口 / 表单就停。"""
    x0, y0, x1, y1 = f[0], f[1], f[0] + f[2], f[1] + f[3]
    cur = el
    try:
        for _ in range(CLIP_UP_MAX):
            cur = ax.attr(cur, "AXParent")
            if cur is None:
                break
            role = ax.attr(cur, "AXRole") or ""
            if role in ("AXWindow", "AXSheet", "AXApplication"):
                break
            if role != "AXScrollArea":
                continue
            s = ax.frame(cur)
            if not s or s[2] <= 0 or s[3] <= 0:
                continue
            x0, y0 = max(x0, s[0]), max(y0, s[1])
            x1, y1 = min(x1, s[0] + s[2]), min(y1, s[1] + s[3])
            if x1 - x0 < 1 or y1 - y0 < 1:
                return None
    except Exception:   # noqa: BLE001 —— 读不全就按原来的框
        return f
    return (x0, y0, x1 - x0, y1 - y0)


def _still_there(app, it):
    """按编号点之前核对:see 的时候那个控件还在不在、现在在哪。返回现在的中心点 (x, y);不在了抛 Stale。
    原来直接用 see 时记下的位置:之后列表滚了、弹了框、界面换了都不知道,会点到别的东西上。
      - 控件还在:用它**现在**的位置(滚动、挪窗口后也点得准),顺手更新清单里记的位置。
      - 控件对象失效:有的 App 每读一次就换一批对象、界面其实没变 → 看原位置上现在是不是同一种、同名的控件,是就照点。
      - 都不是:抛 Stale(不退回去点老位置)。
    只有画面的项(镜像、模拟器,靠认字)没有控件可问,这里不核对(先做控件类)。"""
    e = it.get("ax")
    if not e:
        return it["x"], it["y"]
    el = e["el"]
    e.pop("covered", None)                # 上一次核对留下的「被盖着」不算数,每次重看
    e.pop("clipped", None)
    if (ax.attr(el, "AXRole") or "") == e["role"]:
        f = ax.frame(el)
        if f and f[2] > 0 and f[3] > 0:
            fc = _clip_scrolled(el, f)
            if fc is None:
                # 控件还在,但被滚出了它所在的滚动区(框还报着原位置,按位置点下去是别的东西)。
                #   能用辅助功能直接按的照样按(不用露出来),记下 clipped,tap 只走这一条;按不了的报 stale,让先滚出来
                acts = e.get("actions") or []
                if "AXPress" not in acts and "AXPick" not in acts:
                    raise Stale(CLIPPED_STALE.format(n=it["id"], text=(it.get("text") or "")[:20]))
                e["clipped"] = True
                it["x"], it["y"] = f[0] + f[2] / 2, f[1] + f[3] / 2
                return it["x"], it["y"]
            f = fc
            e["frame"] = f
            it["x"], it["y"] = f[0] + f[2] / 2, f[1] + f[3] / 2
            if _other_window_hit(app, el, it["x"], it["y"]):     # see 之后同 App 换了当前窗口,控件还在但被另一个窗口盖着
                # 用「App「窗口标题」」指定了这个窗口、或它就是 see 的那个当前窗口只是被盖着 → 不算 stale,
                #   记下「被盖着」,tap 只用辅助功能直接按(按位置点会落进上面那个窗口);当前窗口换了的照旧 stale
                if not _seen_window_still_target(app, el):
                    raise Stale(WINDOW_SWITCHED)
                e["covered"] = True
            return it["x"], it["y"]
    now = None
    if e.get("title") or e.get("desc"):          # 没名字的控件认不出「是不是同一个」,不走这条
        try:
            now = ax.element_at(ax.app_element(app)[0], it["x"], it["y"])
        except Exception:   # noqa: BLE001
            now = None
    if (now is not None and (ax.attr(now, "AXRole") or "") == e["role"]
            and ax._short(ax.attr(now, "AXTitle") or "") == e["title"]
            and ax._short(ax.attr(now, "AXDescription") or "") == e["desc"]):
        it["ax"] = dict(e, el=now, actions=ax.action_names(now), frame=ax.frame(now) or e["frame"])
        return it["x"], it["y"]
    raise Stale(f"画面变了:第 {it['id']} 项「{(it.get('text') or '')[:20]}」已经不在 see 时的位置,先 see 一次再操作")


def _host_refused(app):
    """按名字点宿主时,原来先读宿主的控件、报「没找到」才停,没走到安全底线。
    找目标之前先过一遍,被拦就返回 refused 结果(跟 _ladder 一样),没被拦返回 None。"""
    from seeu import safety
    try:
        safety.check_app(app)
    except safety.Refused as ex:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
    return None


def _resolve(app, target):
    """target → (x, y, ax项或None)。"""
    if isinstance(target, (tuple, list)) and len(target) == 2:
        return float(target[0]), float(target[1]), None
    if isinstance(target, int) or (isinstance(target, str) and target.isdigit()):
        items = _last.get(app) or see(app, _note_modals=False)["items"]
        n = int(target)
        it = next((i for i in items if i["id"] == n), None)
        if not it:
            raise RuntimeError(f"没有编号 {n},先 see 一次")
        x, y = _still_there(app, it)
        return x, y, it.get("ax")
    t = str(target)
    if not _is_canvas(app):
        e = ax.find(app, t)
        f = e["frame"]
        return f[0] + f[2] / 2, f[1] + f[3] / 2, e
    items = see(app)["items"]
    hits = [i for i in items if i["text"] == t] or [i for i in items if t in i["text"]]
    if not hits:
        raise RuntimeError(f"画面上没找到「{t}」")
    return hits[0]["x"], hits[0]["y"], None


def _rel(app, x, y):
    """屏幕点 → 相对窗口左上角的偏移(窗口可能被挪,点之前要按当时位置换算回来)。"""
    g = _geo(app)
    return x - g["x"], y - g["y"]


def _abs(app, rx, ry):
    g = _geo(app)
    return g["x"] + rx, g["y"] + ry


# ---------------------------------------------------------------- 截图不可信
# Chrome / Electron 内核的 App 窗口看不见时(整个被盖住、在别的桌面、缩进程序坞)不重画,截图停在旧画面;
# VS Code:后台按 Cmd+B,页面里侧栏 1 秒就变了,截图 20 秒一动不动,露出来才跟上(被盖住、别的桌面两种都是)。
# 这类 App 网页里的控件辅助功能又读不到,AI 只能照截图按位置点 → 会点到已经不在那儿的东西上。照 Windows win/act.stale_why 做:
# 看不见就不按截图位置点。按编号 / 菜单 / 按键照常。露出一部分的没测,不拦(Chromium 自己也只在整个盖住时才停画)。
COVER_WHY = "它整个被别的窗口盖住了,Chrome / Electron 这类程序被盖住时不重画"
DESK_WHY = "它不在当前桌面上(在别的桌面、缩进了程序坞,或被隐藏了),Chrome / Electron 这类程序这时不重画"
LOCK_WHY = "Mac 锁着屏或显示器睡着了,Chrome / Electron 这类程序这时不重画"     # Chromium 官方文档:锁屏、关屏一律算遮挡
STALE_PIXEL = ("这个窗口的截图现在不可信:{why}。按截图位置操作会照着旧画面点到别的东西"
               "(页面已经变了,截图 20 秒没变),SeeU 没做。{tip}")
STALE_TIP = ("改用 see 列表里的编号、菜单(menu)或快捷键(press);都不行的话,请用户{how},再 see。"
             "要全程藏着操作,可以改用 SeeU 专用的那份(Python:from seeu import cdp; cdp.launch(\"{app}\")),它藏着也能读清页面")
COVER_HOW = "把这个窗口露出来一块(比如一个角,别只露一条缝)"
DESK_HOW = "切到那个桌面,或把窗口挪到当前桌面"
LOCK_HOW = "解锁 Mac、唤醒显示器"
STALE_DONE = ("已经做了,但没法核实:{why},截图不会变。没有换别的办法再做一遍(免得重复)。"
              "先 see 看列表里的文字有没有变来核对;别凭截图判断,也别马上重做")
STALE_DESK_EXTRA = (";这类 App 的列表里多半也读不到输入框里的字,核对不了 —— 别急着按回车 / 发送,"
                    "先请用户切到那个桌面(或把窗口挪到当前桌面)再 see 确认")   # DeepSeek 在别的桌面时打字回 unverified,其实字没进去
VISIBLE_MIN = 0.5        # 露出不到百分之几算「整个盖住」(菜单栏阴影、圆角缝隙那点不算露出)
_KIND = {}               # App 包路径 → Chromium 内核 App 的包名(如「Visual Studio Code」,cdp.launch 用它),不是就 None


def _chromium(pid):
    # 原来按进程号缓存 → 进程号被别的 App 复用会认错;刚启动读不到包路径也会一直记成「不是」。
    #   改成每次现查包路径(便宜),只按路径缓存内核判断;读不到不缓存。
    try:
        from AppKit import NSRunningApplication
        ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        path = str(ra.bundleURL().path()) if ra and ra.bundleURL() else None
    except Exception:   # noqa: BLE001
        return None
    if not path:
        return None
    if path not in _KIND:
        try:
            from seeu import cdp
            k = cdp.kind(path)
        except Exception:   # noqa: BLE001
            return None
        _KIND[path] = os.path.basename(path.rstrip("/"))[:-4] if k and path.rstrip("/").endswith(".app") else None
    return _KIND[path]


COVER_MAX_LAYER = 20      # 层 1~19 是普通浮窗(浮动 3、模态面板 8、工具面板 19);20 起是 Dock、菜单栏、状态栏、弹出菜单、屏保这些系统层
COVER_SKIP_OWNERS = {"Window Server", "Dock", "SystemUIServer", "Control Center", "控制中心", "Notification Center", "通知中心",
                     "Spotlight", "WindowManager", "TextInputMenuAgent", "Screenshot", "screencaptureui", "loginwindow"}


def _covers(w):
    """排在目标窗口前面的这个窗口算不算「盖住」它。原来只认层 0,钉在最上面的浮窗(层 3 的置顶小窗)不算挡;
    现在层 0~19 的普通窗口都算,系统层(Dock、菜单栏…)、系统界面进程、SeeU 自己的悬浮标 / 代理光标(Python 进程)不算;透明度低于 0.9 的不算。"""
    try:
        layer = int(w.get("kCGWindowLayer", 0))
        alpha = float(w.get("kCGWindowAlpha", 1))
    except (TypeError, ValueError):
        return False
    if layer < 0 or layer >= COVER_MAX_LAYER or alpha < 0.9:
        return False
    owner = str(w.get("kCGWindowOwnerName") or "")
    if layer > 0 and (owner in COVER_SKIP_OWNERS or owner.lower().startswith("python")):
        return False
    return True


def _visible_pct(wid, wins):
    """窗口号 wid 露出来的百分比:wins = 当前桌面的窗口(从前往后);排在它前面的普通窗口(_covers:层 0~19、不透明)算盖住。不在 wins 里返回 None。"""
    me = next((w for w in wins if int(w.get("kCGWindowNumber", -1)) == int(wid)), None)
    if me is None:
        return None
    import numpy as np
    b = me["kCGWindowBounds"]
    k = 4.0                                       # 按 4 点一格算,够准、也快
    W_, H_ = max(1, int(b["Width"] / k)), max(1, int(b["Height"] / k))
    mask = np.zeros((H_, W_), bool)
    for w in wins:
        if w is me:
            break
        if not _covers(w):
            continue
        r = w["kCGWindowBounds"]
        x0, y0 = max(int((r["X"] - b["X"]) / k), 0), max(int((r["Y"] - b["Y"]) / k), 0)
        x1 = min(int((r["X"] + r["Width"] - b["X"]) / k), W_)
        y1 = min(int((r["Y"] + r["Height"] - b["Y"]) / k), H_)
        if x1 > x0 and y1 > y0:
            mask[y0:y1, x0:x1] = True
    return 100.0 - float(mask.mean()) * 100.0


def _screen_off():
    """锁着屏或主显示器睡着了。读不到当没有。"""
    try:
        import Quartz
        d = Quartz.CGSessionCopyCurrentDictionary() or {}
        if d.get("CGSSessionScreenIsLocked"):
            return True
        return bool(Quartz.CGDisplayIsAsleep(Quartz.CGMainDisplayID()))
    except Exception:   # noqa: BLE001
        return False


def stale_why(app):
    """这个 App 的截图现在可不可信:不可信返回原因,可信 / 不适用返回 None。只管 Chrome / Electron 内核的 App(镜像、模拟器、原生 App 不管)。"""
    try:
        if _is_canvas(app):
            return None
        pid = _pid(app)
        if not pid or not _chromium(pid):
            return None
        if _screen_off():
            return LOCK_WHY
        g = _geo(app)
        if not g.get("id"):
            return None
        import Quartz
        wins = list(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or [])
        v = _visible_pct(g["id"], wins)
        if v is None:
            return DESK_WHY
        return COVER_WHY if v < VISIBLE_MIN else None
    except Exception:   # noqa: BLE001 —— 判断不了就当可信,不挡正常操作(跟原来一样)
        return None


def _stale_pixel(app):
    """按截图位置操作之前查一次:截图不可信返回一个「没做」的结果(failed + 原因),可信返回 None。"""
    why = stale_why(app)
    if not why:
        return None
    how = {DESK_WHY: DESK_HOW, LOCK_WHY: LOCK_HOW}.get(why, COVER_HOW)
    try:
        name = _chromium(_pid(app)) or app
    except Exception:   # noqa: BLE001 —— App 刚好退出时 _pid 会抛错,别让整个 tap 失败
        name = app
    tip = STALE_TIP.format(how=how, app=name)
    # v2.0.0 结果约定 2.3:带子码 shot_untrusted(Mac / Windows 一样;Linux 没有这道检查)
    return dict(outcome="failed", route=None, tried=[], png=None, stale=True, code="shot_untrusted",
                reason=STALE_PIXEL.format(why=why, tip=tip))


# ---------------------------------------------------------------- 核实 + 退路

FINE_PIX_THR = 12      # 彩色原尺寸比时,算「变了」的色差(静止画面里 12 以上只剩光标闪动,没有画面噪声)
FINE_TAP_PT2 = 12      # 点击处附近变了多大算有反应(平方点;光标约 2×20)
FINE_NEAR = (90, 50)   # 点击处左右、上下各看多远(点)
FINE_KEY_PCT = 0.002   # 按键:整块区域变了多少算有反应


def _fine_area(before, after, box, at=None, scale=1.0, moving=None):
    """彩色、不缩小地比两张图,返回变了的面积(平方点)。给了 at(图上像素)只看它附近。
    moving = 动作前就在自己变的像素(_fine_moving 给的,原尺寸布尔图),这些不算。
    读不出 / 尺寸对不上 = 比不了,返回 None(原来返回 inf,调用处当成「变了」报生效)。"""
    import cv2
    import numpy as np
    a, b = cv2.imread(before), cv2.imread(after)
    if a is None or b is None or a.shape != b.shape:
        return None
    x0, y0, x1, y1 = box or (0, 0, a.shape[1], a.shape[0])
    if at:
        x0, x1 = max(x0, int(at[0] - FINE_NEAR[0] * scale)), min(x1, int(at[0] + FINE_NEAR[0] * scale))
        y0, y1 = max(y0, int(at[1] - FINE_NEAR[1] * scale)), min(y1, int(at[1] + FINE_NEAR[1] * scale))
    d = cv2.absdiff(a[y0:y1, x0:x1], b[y0:y1, x0:x1]).max(axis=2) > FINE_PIX_THR
    if moving is not None and moving.shape == a.shape[:2]:
        d &= ~moving[y0:y1, x0:x1]
    return float(np.count_nonzero(d)) / (scale * scale)


# ---------------------------------------------------------------- 画面自己在动
# 轮播图、视频、加载转圈这类画面不碰也在变:原来「动作后整窗变了 ≥ 0.3%」就算生效 → 点空了也报 delivered。
# 动手前隔 MOTION_GAP_S 秒拍两张,两张之间已经在变的区域(稍微放大一圈)从对比里扣掉;静止的窗口两张一样,结果跟原来完全相同。
# 自己在动的区域超过 MOTION_MAX(整屏视频)时扣不干净(那一小段碰巧没变的格子之后照样变),截图下不了结论 → 直接报 unverified(不报 delivered,也不报 ineffective 免得换下一条路再做一遍)。
MOTION_GAP_S = 0.15     # 原来 0.4,每条截图核对路线动手前都多等这么久(tap 两段可 +1 秒)→ 0.15
MOTION_MAX = 0.5
MOTION_GROW = 1          # 缩小图上往外扩几格(动的东西会挪位置)
MOTION_FINE_GROW = 6     # 原尺寸图上往外扩几像素
MOTION_NOTE = "画面上有一大块自己在动(视频、动画这类),截图核实不了这一下有没有生效;没有换别的办法再做一遍(免得重复)。先 see 看一眼再决定"


def _small_gray(png, box, size=160):
    """跟 seeu_lib.wait.frame_change 同样的缩小灰度图(同样的裁法、缩法),读不了返回 None。"""
    import cv2
    a = cv2.imread(png, cv2.IMREAD_GRAYSCALE)
    if a is None:
        return None
    if box:
        x0, y0, x1, y1 = (int(v) for v in box)
        a = a[y0:y1, x0:x1]
        if a.size == 0:
            return None
    h, w = a.shape
    s = min(1.0, size / max(h, w))
    return cv2.resize(a, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)


def _motion_mask(a_png, b_png, box, pix_thr=25):
    """动作前两张图之间已经在变的格子(缩小图上,往外扩 MOTION_GROW 格)。没变 / 读不了返回 None(= 静止,照原来比)。"""
    import cv2
    import numpy as np
    a, b = _small_gray(a_png, box), _small_gray(b_png, box)
    if a is None or b is None or a.shape != b.shape:
        return None
    m = cv2.absdiff(a, b) > pix_thr
    if not m.any():
        return None
    if MOTION_GROW:
        m = cv2.dilate(m.astype(np.uint8), np.ones((2 * MOTION_GROW + 1,) * 2, np.uint8)) > 0
    return m


def _masked_change(a_png, b_png, box, mask, pix_thr=25):
    """同 frame_change,但 mask 里的格子不算变(分母照旧是整块,只会比原来小)。mask=None 就是 frame_change 本身。"""
    from seeu_lib import wait
    if mask is None:
        return wait.frame_change(a_png, b_png, box)
    import cv2
    a, b = _small_gray(a_png, box), _small_gray(b_png, box)
    if a is None or b is None or a.shape != b.shape or a.shape != mask.shape:
        return wait.frame_change(a_png, b_png, box)
    return float(((cv2.absdiff(a, b) > pix_thr) & ~mask).mean())


def _fine_moving(a_png, b_png):
    """原尺寸彩色图上,动作前两张之间已经在变的像素(往外扩 MOTION_FINE_GROW 像素);没变 / 读不了 None。"""
    import cv2
    import numpy as np
    a, b = cv2.imread(a_png), cv2.imread(b_png)
    if a is None or b is None or a.shape != b.shape:
        return None
    m = cv2.absdiff(a, b).max(axis=2) > FINE_PIX_THR
    if not m.any():
        return None
    k = 2 * MOTION_FINE_GROW + 1
    return cv2.dilate(m.astype(np.uint8), np.ones((k, k), np.uint8)) > 0


def _fine_expect(app, at=None, min_change=0.003):
    """镜像、模拟器专用的核实:原来的「整块画面变多少」之外,再看小变化(光标、选中高亮)。
    at = 相对窗口的点击位置(点);不给 = 按键,看整块。普通 App 返回 None,照旧。"""
    if not _is_canvas(app):
        return None
    import shutil
    from seeu_lib import wait

    def factory():
        first = shoot(app)
        # 每次覆盖,不留一堆文件。放进本进程的截图临时目录(原来直接放系统临时目录,每个进程留一张、没人清)
        keep = os.path.join(_tmp(), "fine_keep.png")
        shutil.copyfile(first, keep)
        box = _verify_box(app, keep)
        g = _geo(app)
        import cv2
        scale = cv2.imread(keep).shape[1] / g["w"]

        st = {"mask": None, "moving": None}

        def expect(png):
            if _masked_change(keep, png, box, st["mask"]) >= min_change:
                return True
            # _fine_area 比不了(None)不算「变了」,只看上面整块的结果
            if at:
                fa = _fine_area(keep, png, box, (at[0] * scale, at[1] * scale), scale, st["moving"])
                return fa is not None and fa >= FINE_TAP_PT2
            total = (box[2] - box[0]) * (box[3] - box[1]) / (scale * scale)
            fa = _fine_area(keep, png, box, None, scale, st["moving"])
            return fa is not None and fa >= total * FINE_KEY_PCT
        expect.rebase = lambda: shutil.copyfile(shoot(app), keep)    # 排完队重拍,比的是这张(见 _act_and_verify)

        def motion(a_png, b_png):
            # _act_and_verify 动手前拍的两张交过来:已经在变的地方不算;比的「动作前」换成后一张(离动作最近)
            st["mask"] = _motion_mask(a_png, b_png, box)
            st["moving"] = _fine_moving(a_png, b_png) if st["mask"] is not None else None
            shutil.copyfile(b_png, keep)
        expect.motion = motion
        return expect
    return factory

_REBASE = threading.local()      # 借真鼠标排完队、真要动手前,重拍「动作前」那张图(见 _act_and_verify、_real_mouse)


def _rebase():
    f = getattr(_REBASE, "f", None)
    if f:
        try:
            f()
        except Exception:   # noqa: BLE001 —— 重拍不成就用原来那张(跟以前一样)
            pass


def _act_and_verify(app, act, expect=None, box=None, min_change=0.003, timeout=2.5, interval=0.4):
    """同 seeu_lib.wait.act_and_verify(做 → 反复截图比「动作前」),多一条:act 里排队等过(借真鼠标等别的任务、等用户停手),
    真动手前调 _rebase() 重拍「动作前」—— 原来那张是排队前拍的,等的这段时间画面自己变了会被当成「点成了」。"""
    import shutil
    import tempfile
    from seeu_lib import wait
    tmpdir = tempfile.mkdtemp(prefix="verify_")
    before = os.path.join(tmpdir, "before.png")
    try:
        shutil.copyfile(shoot(app), before)
        # 隔 MOTION_GAP_S 再拍一张,两张之间已经在变的地方(轮播、视频)不算「点了有反应」;
        #   只给比截图的核实用(给了 expect 又不认 motion 的 —— 按输入框文字核实那种 —— 不受影响,也不多等)
        mask, pixel = None, expect is None or hasattr(expect, "motion")
        if pixel:
            still = os.path.join(tmpdir, "still.png")
            try:
                time.sleep(MOTION_GAP_S)
                shutil.copyfile(shoot(app), still)
                mask = _motion_mask(before, still, box)
                if expect is not None:
                    expect.motion(before, still)
                shutil.copyfile(still, before)        # 比的「动作前」用离动作最近的那张
            except Exception:   # noqa: BLE001 —— 第二张拍不到就照原来只比一张
                mask = None
        heavy = mask is not None and float(mask.mean()) > MOTION_MAX

        def rebase():
            shutil.copyfile(shoot(app), before)
            rb = getattr(expect, "rebase", None)      # 给了 expect(镜像 / 模拟器的精细核实、文字核实)时比的是它自己记的那张
            if rb:
                rb()
        _REBASE.f = rebase
        try:
            result = act()
        finally:
            _REBASE.f = None
        t0 = time.time()
        early = getattr(_EARLY, "f", None) if pixel else None
        while True:
            time.sleep(interval)
            png = shoot(app)
            change = wait.frame_change(before, png, box)
            if heavy and pixel:
                # 大半个画面自己在动:动作前 0.4 秒里碰巧没变的那些格子之后照样会变,扣完也比不出东西 → 不拿截图下结论
                return {"outcome": "unverified", "png": png, "change": change, "result": result, "note": MOTION_NOTE}
            ok = bool(expect(png)) if expect else _masked_change(before, png, box, mask) >= min_change
            if ok:
                return {"outcome": "delivered", "png": png, "change": change, "result": result}
            # 点输入框画面常常不变,原来要等满 timeout 才去看光标;现在每拍一张就看一眼,光标进了框就算成
            #   (放在画面比较和「大半个画面在动」之后,画面能下结论的照旧按画面)
            try:
                hit = early() if early else False
            except Exception:   # noqa: BLE001
                hit = False
            if hit:
                return {"outcome": "delivered", "png": png, "change": change, "result": result,
                        "note": hit if isinstance(hit, str) else FOCUS_IN_NOTE}
            if time.time() - t0 + interval > timeout:
                return {"outcome": "ineffective", "png": png, "change": change, "result": result}
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


_EARLY = threading.local()       # tap 设的「提前算成」检查(光标已经进了点的那个输入框),见 _act_and_verify
FOCUS_IN_NOTE = "点的是输入框:画面没变,但光标已经进去了"


def _try(app, act, min_change, expect=None):
    from seeu_lib import wait
    try:
        first = shoot(app)
    except RuntimeError:  # 没窗口可截(比如菜单新建前):照做,但没法核实
        from seeu_lib import input_guard as ig
        try:
            act()
        finally:
            ig.note_injected()
        return "unverified", None
    done = []

    def act_once():
        from seeu_lib import input_guard as ig
        try:
            act()
        finally:
            # 后台点击(SkyLight 发的事件)也会刷新系统"最近有输入"的时间;不登记成自己的,
            # 下一条路(真鼠标)先让路时会把自己刚点的这一下当成用户在用 → 误报 user_takeover
            ig.note_injected()
        done.append(1)
    try:
        r = _act_and_verify(app, act_once, expect=expect, box=_verify_box(app, first), min_change=min_change,
                            timeout=2.5, interval=0.4)
    except Exception:     # noqa: BLE001 —— 原来只接 RuntimeError,动作已经发出去后核实环节出别的错
        if not done:      # (认字、比图、临时文件…)会被 _ladder 当成这条路走不通,换下一条路把同一个动作再做一遍
            raise
        # 动作做完窗口没了/被藏回去(备忘录菜单拉前台后 _keep_front 藏回)→ 截不到图 = 没法核实,
        # 不能当成这条路失败,否则 _ladder 会换下一条路把同一个动作再做一遍
        return "unverified", None
    _VNOTE.v = r.get("note")          # 核实那一步留的说明(画面自己在动)交给 _ladder 写进结果
    return r["outcome"], r["png"]


_VNOTE = threading.local()


def _ladder(app, steps, min_change=0.003, expect_factory=None):
    """expect_factory:每条路动手前调一次,返回 expect(png) 函数(给了就不比截图,按它核实)。"""
    from seeu import safety
    try:
        safety.check_app(app)        # 安全底线:终端、系统权限弹窗、Claude 自己(借真鼠标那条路也拦住)
    except safety.Refused as ex:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
    _ensure_base(app)
    stale = stale_why(app)   # 截图不可信时「截图没变」不代表没生效,不能换下一条路再做一遍
    tried = []
    png = None
    for name, act in steps:
        _VNOTE.v = None
        _ODD.v = False
        try:
            outcome, png = _try(app, act, min_change, expect_factory() if expect_factory else None)
        except ax.AXRetry as ex:          # 暂时忙 / 窗口不对 —— 不是拒绝,AI 稍后或先点一下再试
            done_before = bool(tried)     # 前面已经走过一条路(后台点 / 打字可能已经发出去了)
            tried.append((name, f"{ex.outcome}:{ex}"))
            if ex.outcome == "busy" and done_before:
                # 后台那一下其实发出去了,报 busy 会让 AI 再来一遍(字打两遍、开关点两次)→ 报 ineffective,让它先看
                return dict(outcome="ineffective", route=name, tried=tried, png=png, reason=str(ex), code="busy_after_try",
                            note=AFTER_TRY_NOTE)
            if ex.code == "stale" and any(_sent(t) for t in tried[:-1]):
                return dict(outcome="ineffective", route=name, tried=tried, png=png, reason=str(ex), code="busy_after_try",
                            note=AFTER_WAIT_NOTE)
            return dict(outcome=ex.outcome, route=name, tried=tried, png=png, reason=str(ex), code=ex.code)
        except ax.AXRefused as ex:
            tried.append((name, f"refused:{ex}"))
            r = dict(outcome="refused", route=name, tried=tried, png=png, reason=str(ex))
            if str(ex) == OTHER_DESKTOP:      # 跟「问我」档、Windows 一样带上 code
                r["code"] = "other_desktop"
            return r
        except _SelfVerified as ex:       # 这条路自己核实过了(控件的值变了),不再比截图、不再换下一条路
            tried.append((name, "delivered"))
            return dict(outcome="delivered", route=name, tried=tried, png=png, note=str(ex))
        except Exception as ex:  # 这条路走不通(私有接口没了、控件不支持…)→ 下一条
            if _user_busy(ex):
                # 借真鼠标前让路,发现用户正在用电脑。原来记成 failed(AI 的规矩是「先看再试」,会反复跟用户抢)
                why = f"用户正在用电脑,SeeU 先不借鼠标(等用户停手再试):{ex}"
                tried.append((name, f"refused:{why}"))
                return dict(outcome="refused", route=name, tried=tried, png=png, reason=why, code="user_busy")
            tried.append((name, f"error:{ex}"))
            continue
        tried.append((name, outcome))
        if outcome in ("delivered", "unverified"):
            r = dict(outcome=outcome, route=name, tried=tried, png=png)
            note = getattr(_VNOTE, "v", None) if outcome in ("unverified", "delivered") else None
            if note:
                r["note"] = note
            return r
        if outcome == "ineffective" and getattr(_ODD, "v", False):
            return dict(outcome="unverified", route=name, tried=tried, png=png, note=PRESS_NO_CHANGE, odd=True)
        if outcome == "ineffective" and stale:
            # 窗口看不见(Chrome / Electron 不重画):做了,但截图核实不了。原来会换后台点击、借真鼠标再点两次
            return dict(outcome="unverified", route=name, tried=tried, png=png, note=STALE_DONE.format(why=stale))
    last = tried[-1][1] if tried else "failed"
    out = "refused" if str(last).startswith("refused") else ("ineffective" if last == "ineffective" else "failed")
    return dict(outcome=out, route=tried[-1][0] if tried else None, tried=tried, png=png)


AFTER_TRY_NOTE = "后台已经试过一次(可能已经生效、只是画面没变),借真鼠标那一步排不上;先看一眼(see)再决定要不要再做"

AFTER_WAIT_NOTE = "后台已经试过一次(可能已经生效),等用户停手的时候画面又变了,没再借鼠标键盘重做;先看一眼(see)再决定要不要再做"


def _sent(t):
    """tried 里的一条:这条路真发出去过没有(出错 / 被拒 / 排不上的不算)。"""
    return not str(t[1]).startswith(("error:", "refused:", "busy:"))


def _busy_after_bg(r, r2):
    """后台那几条路真发出去过(r 里有不是出错 / 被拒 / 排不上的记录)、借真鼠标这一步报「暂时忙」时,
    改报「已经试过一次」:原样报 busy 的话 AI 等几秒重来,同一个按钮会被点两下、同一段会被拖两遍。
    跟 _ladder 里同一条梯子上的做法、Windows 的 _tried_before 一致。r2["tried"] 调用方已经把两段接起来了。"""
    stale = r2.get("code") == "stale"       # 等用户停手的时候变了:变化可能就是后台那一下造成的
    if r2.get("outcome") != "busy" and not stale:
        return r2
    if not any(_sent(t) for t in (r.get("tried") or [])):
        return r2
    r2.update(outcome="ineffective", code="busy_after_try", note=AFTER_WAIT_NOTE if stale else AFTER_TRY_NOTE)
    return r2


def _user_busy(ex):
    """这个异常是不是「让路时发现用户在用电脑」(seeu_lib.input_guard.GuardBlocked 一族)。"""
    try:
        from seeu_lib import input_guard as ig
        # 只认这两种;GuardBlocked 的其它情况(被别的窗口挡住、有弹窗、点落在窗口外…)照旧算这条路出错
        return isinstance(ex, (ig.UserTakeover, ig.GuardTimeout))
    except Exception:
        return False


SELF_VERIFY_S = 0.6        # 按完勾选框 / 开关后,最多等它自己的值变这么久


PRESS_TIMEOUT_ERR = "错误码 -25204"       # kAXErrorCannotComplete:按下后对方没及时回话(弹菜单的按钮常见)
_ODD = threading.local()      # .v = 刚才那下按完回了 -25205(其实多半生效了):核实不到时 _ladder 就此打住,不换下一条路再点
PRESS_ODD_ERR = "错误码 -25205"           # kAXErrorAttributeUnsupported:按下后控件自己没了 / 换了,动作其实做了
PRESS_MENU_OPENED = "按下时系统报超时,但菜单已经弹出来了(没再点第二下,免得把菜单关上);先 see 看菜单里的项"
MENU_OPEN_WAIT_S = 0.6


def _menu_key(i):
    return (i.get("title"), i.get("desc"))


def _menu_shown(i):
    """看得见的菜单项(有位置、宽高都 > 0;收起的导航菜单项常是零尺寸,see 也不列它们)。"""
    f = i.get("frame")
    return bool(f) and len(f) >= 4 and f[2] > 0 and f[3] > 0


def _app_popup_menu(app):
    """挂在 App 根上的弹出菜单(右键式菜单不在主窗口树里):App 的直接子节点里有 AXMenu 且有菜单项。"""
    try:
        root, _ = ax.app_element(app)
        for c in ax.attr(root, "AXChildren") or []:
            if ax.attr(c, "AXRole") == "AXMenu" and ax.attr(c, "AXChildren"):
                return True
    except Exception:   # noqa: BLE001
        pass
    return False


def _menu_open(app, before=None):
    """这个 App 现在有没有展开的菜单。等一小会儿,菜单可能慢半拍才进辅助功能树;读不到当没有。
    只认「按之前没有、按之后多出来」的菜单项(before = 上次 see 时的清单)——网页 / Electron 里常驻的
    导航菜单也报 AXMenuItem,原来见到就当菜单开了;另外也看挂在 App 根上的弹出菜单。"""
    from collections import Counter
    # see 的清单项把控件放在 ax 里;按「标题 + 描述」数个数比(不比位置:see 之后滚动 / 挪窗口,常驻项的位置会变)
    base = Counter(_menu_key(i.get("ax") or i) for i in (before or []) if i.get("role") == "AXMenuItem")
    t0 = time.time()
    while True:
        try:
            now = Counter(_menu_key(i) for i in ax.elements(app, include_menu=False) if i.get("role") == "AXMenuItem" and _menu_shown(i))
            if any(n > base.get(k, 0) for k, n in now.items()):
                return True
        except Exception:   # noqa: BLE001
            return False
        if _app_popup_menu(app):
            return True
        if time.time() - t0 >= MENU_OPEN_WAIT_S:
            return False
        time.sleep(0.15)


class _SelfVerified(Exception):
    """这条路已经用控件自己的状态核实过生效了(不用再比截图)。只在 _ladder 里接。"""


PRESS_BTN_CHANGED = "按下后这个按钮自己变了(换了名字或已经不在了)"


def _app_replies(app):
    """程序现在回不回话(读一下它自己的角色)。"""
    try:
        return bool(ax.attr(ax.app_element(_pid(app))[0], "AXRole"))
    except Exception:   # noqa: BLE001
        return False


def _btn_name(el):
    """按钮现在的(角色, 标题, 说明);控件没了 / 读不到返回 None。"""
    role = ax.attr(el, "AXRole")
    return (role, ax.attr(el, "AXTitle"), ax.attr(el, "AXDescription")) if role else None


FORMAT_NAME = re.compile(r"\b(bold|italics?|underlined?|strikethrough|strike)\b|加粗|粗体|粗體|斜体|斜體|下划线|底線|删除线|刪除線", re.I)
FORMAT_NO_CHANGE = ("按钮的状态变了,但选中的字样子没变,这次没改成(App 在后台没认)。先 see 看一眼,别反复按;"
                    "还不行就请用户把这个窗口点到前面再做")


FORMAT_SEEN = "选中的字样子变了"
FORMAT_UNSURE = "按了,但读不回选中的字现在什么样,没法核对改成没有;先 see 看一眼,别反复按"
FORMAT_MOVED = "准备改格式时光标或选中的字变了,没按;先 see 看一眼,重新选中再做"


def _own_window_id(pid, f):
    """控件 f 所在窗口的窗口号:位置大小在这个 App 的窗口里只对上一个才算,对不上 / 有两个一样的 → None(不猜)。"""
    import Quartz
    w = ax.attr(f, "AXWindow")
    b = ax.frame(w) if w is not None else None
    if not b:
        return None
    hit = []
    for i in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, 0) or []:
        c = i.get("kCGWindowBounds") or {}
        if i.get("kCGWindowOwnerPID") == pid and i.get("kCGWindowLayer", 0) == 0 and \
                all(abs(float(c.get(k, -9)) - v) <= 1 for k, v in zip(("X", "Y", "Width", "Height"), b)):
            hit.append(int(i["kCGWindowNumber"]))
    return hit[0] if len(hit) == 1 else None


def _picked_text(pid):
    """(光标所在的框, 起点, 长度);没有选中的字 → None。"""
    f = ax.attr(ax.app_element(pid)[0], "AXFocusedUIElement")
    if f is None or ax.attr(f, "AXRole") not in ax.TEXT_ROLES:
        return None
    sel = _range(ax.attr(f, "AXSelectedTextRange"))
    return (f, sel[0], sel[1]) if sel and sel[1] > 0 else None


def _format_ready(app, check=None):
    """要给选中的字改格式(名字像「加粗」的按钮、⌘B / ⌘I / ⌘U)之前:让那个框所在的窗口当键盘窗口(不换前台),App 才知道改哪儿。
    返回 (框, 起点, 长度, 现在的样子) 给按完核对用;没有选中的字、不归这条管 → None。
    check:指明了窗口时的核对,没过就什么都不发(后面按键那步会照常报)。App 已经在前台、认不准是哪个窗口 → 不发,只核对。
    发完光标或选中的字变了 → 抛 AXRetry,不按。"""
    from seeu_lib import input_guard as ig
    try:
        if _is_canvas(app) or _is_browser_app(app):
            return None
        pid = _pid(app)
        if check:
            check(pid)
        st = _picked_text(pid)
        if not st:
            return None
        look = ax.text_look(*st)
        fa = ig.frontmost_app()
        wid = None if fa and fa["pid"] == pid else _own_window_id(pid, st[0])
        sent = bool(wid) and bg.key_window(pid, wid)
    except Exception:   # noqa: BLE001 —— 只是锦上添花,出错照原来按
        return None
    if sent:
        time.sleep(0.15)
        try:
            now = _picked_text(pid)
            same = bool(now) and now[1:] == st[1:] and (now[0] == st[0] or ax.frame(now[0]) == ax.frame(st[0]))
        except Exception:   # noqa: BLE001
            same = False
        if not same:
            raise ax.AXRetry(FORMAT_MOVED, "failed")
    return st + (look,)


def _format_result(st):
    """按完等一会儿,看那段字的样子:"changed" 变了 / "same" 没变 / None 读不到。"""
    t0 = time.time()
    while True:
        try:
            now = ax.text_look(*st[:3])
        except Exception:   # noqa: BLE001
            now = None
        if now and now != st[3]:
            return "changed"
        if time.time() - t0 > SELF_VERIFY_S:
            return "same" if now else None
        time.sleep(0.05)


def _is_format_key(key, mods):
    from seeu import safety
    return key in ("b", "i", "u") and set(safety.norm_mods(mods)) == {"cmd"}


def _format_key_done(r, st):
    """选着字按 ⌘B / ⌘I / ⌘U 之后:字的样子真变了 → 成;没变 → 不报成。读不到样子的照原来的结果。"""
    if not (st and st[3]) or r.get("outcome") not in ("delivered", "unverified", "ineffective"):
        return r
    got = _format_result(st)
    if got == "same":
        r.update(outcome="unverified", reason=FORMAT_KEY_NO_CHANGE)
    elif got == "changed" and r["outcome"] != "delivered":
        r["outcome"] = "delivered"
        r.pop("reason", None)
    return r


FORMAT_KEY_NO_CHANGE = "快捷键发了,但选中的字样子没变(这个框可能不能改格式,或 App 在后台没认)。先 see 看一眼,别反复按"


def _press_seen(app, e):
    """按下 see / find 时拿到的那个控件本身。原来传编号让 ax.press 重新遍历后按序号取,
    see 和 tap 之间界面多一行、焦点窗口一换就按到另一个控件,而且多半报 delivered。
    控件已经不在了会报错 → 阶梯换下一条路(按当时的位置后台点击)。"""
    ax.check_safe(e)
    if e["role"] != "AXMenuBarItem":
        try:
            ax._focus(app, e)
        except Exception:
            pass
    acts = e["actions"]
    act = "AXPress" if "AXPress" in acts else ("AXPick" if "AXPick" in acts else None)
    if not act:
        raise ax.AXError(f"{ax.describe(e)} 不支持按下")
    fmt = None
    if e["role"] not in ("AXMenuItem", "AXMenuBarItem") and FORMAT_NAME.search(f"{e.get('title') or ''} {e.get('desc') or ''}"):
        fmt = _format_ready(app)
    v0 = ax.attr(e["el"], "AXValue")
    name0 = _btn_name(e["el"])
    _watch(app)       # 按控件这条路原来不叫悬浮窗(只有后台点击 / 打字路会),按按钮时用户看不到 SeeU 在干活
    try:
        ax.perform(e["el"], act)
    except ax.AXError as ex:
        # v2.0.0(例:Gemini 图片查看器的「更多选项」):弹菜单的按钮按下去,系统要等菜单关掉才回话,等超时就报 -25204 —— 菜单其实已经开了。
        #   原来当成没按成,接着后台点一下 / 借真鼠标点一下,把刚开的菜单又关上(还报 delivered)。报这个错时先看有没有展开的菜单项
        if PRESS_TIMEOUT_ERR in str(ex) and _menu_open(app, _last.get(app)):
            raise _SelfVerified(PRESS_MENU_OPENED)
        # Copilot for Xcode 的 Install / Close,SwiftUI:按下去已经生效,系统却回 -25205(属性不支持,不是「动作不支持」的 -25206)。
        #   原来当成没按成,接着后台点、借真鼠标点 → 装上、卸载、又装上。当成按过了,照常核实;核实不到报「拿不准」,不点第二下
        if PRESS_ODD_ERR not in str(ex):
            raise
        _ODD.v = True
        t0 = time.time()
        while name0 and time.time() - t0 < SELF_VERIFY_S:      # 按钮自己换了名字 / 没了(Install → Uninstall、关掉的弹框)= 生效了
            name1 = _btn_name(e["el"])
            if name1 != name0 and (name1 or _app_replies(app)):      # 读不到可能只是程序正卡着,不算「没了」
                raise _SelfVerified(PRESS_BTN_CHANGED)
            time.sleep(0.05)
    if fmt and fmt[3]:              # 改格式的按钮:按钮自己变了不算数,看选中的字真变了没有
        got = _format_result(fmt)
        if got == "changed":
            raise _SelfVerified(FORMAT_SEEN)
        raise ax.AXRetry(FORMAT_NO_CHANGE if got == "same" else FORMAT_UNSURE, "unverified")
    # 勾选框、单选、开关这类「按一下值就变」的控件,按完读一下它自己的值,变了就是生效了。
    #   原来只比截图:窗口在后面 / 变化太小时看不出来 → 判没生效 → 换下一条路再点一次 → 把勾又点了回去
    #   (文本编辑:辅助功能按下 0→1,后台点击又 1→0,还报 ineffective)。
    if v0 is not None and not isinstance(v0, str):
        # 原来只等 6×0.05 秒,慢一点的 App 值还没变就判没核实 → 换后台点击再点一次(把勾又点回去);改成最多等 SELF_VERIFY_S
        t0 = time.time()
        while time.time() - t0 < SELF_VERIFY_S:
            time.sleep(0.05)
            v1 = ax.attr(e["el"], "AXValue")
            if v1 is not None and v1 != v0:
                raise _SelfVerified(f"控件自己的值变了({v0} → {v1})")


OTHER_DESKTOP = ("目标窗口不在当前桌面上(在别的桌面,或窗口被收起来了):后台做不成,借鼠标 / 切前台可能把用户整个切到那个桌面,SeeU 没借。"
                 "请用户切到那个桌面,或把窗口挪到 / 打开在现在的桌面,再 see 一次接着做")
# 收进菜单栏的 App(Clash Verge、UU远程)窗口关着也是「有窗口、都不在屏上」,分不清是不是在别的桌面
#   (辅助功能只列当前桌面的窗口,私有接口不用)。这种借鼠标也点不到,一起拦下,原因写成两种都包括。


def _other_desktop(app):
    """目标窗口在别的桌面(Space)上:有窗口,但没有一个在当前桌面;藏起来的(⌘H)、缩进程序坞的不算(激活它们不会切桌面)。
    照 Windows `_gate`:借鼠标 / 前台打字前查,在别的桌面就不借(激活会把用户切过去)。判断不了当不在。"""
    try:
        g = bg.main_window(app)
        if not g or g.get("onscreen") is not False or min(g.get("w", 0), g.get("h", 0)) < 100:
            return False
        if _app_hidden(g["pid"]):
            return False
        el = ax.app_element(g["pid"])[0]
        ws = ax.attr(el, "AXWindows") or []
        if ws and all(ax.attr(w, "AXMinimized") for w in ws):
            return False
        return True
    except Exception:   # noqa: BLE001
        return False


def _desk_refused(r, app):
    """在别的桌面:把结果改成 refused(停下告诉用户),不先问用户、也不借。不在返回 None。"""
    if not _other_desktop(app):
        return None
    r.update(outcome="refused", code="other_desktop", reason=OTHER_DESKTOP)
    return r


def _modal_frames(pid):
    """pid 这个 App 弹着的每个表单 / 对话框的屏幕框 [(x, y, w, h) 或 None…];认法跟 input_guard.modal_state 一样
    (表单 AXSheet、AXModal 窗口、不是主窗口的 AXDialog,红黄绿那种小窗不算)。读不到整张表返回 None。"""
    try:
        el, _ = ax.app_element(int(pid))
        wins = ax.attr(el, "AXWindows")
        if wins is None:
            return None
        out = []
        for w in wins:
            sheets = list(ax.attr(w, "AXSheets") or []) + [
                c for c in (ax.attr(w, "AXChildren") or []) if ax.attr(c, "AXRole") == "AXSheet"]
            if sheets:
                out += [ax.frame(s) for s in sheets]
                continue
            if ax.attr(w, "AXModal"):
                out.append(ax.frame(w))
            elif ax.attr(w, "AXSubrole") in ("AXDialog", "AXSystemDialog") and ax.attr(w, "AXMain") is False:
                f = ax.frame(w)
                if f and f[2] < 120 and f[3] < 40:
                    continue
                out.append(f)
        return out
    except Exception:
        return None


def _same_frame(a, b, tol=2):
    return bool(a and b) and all(abs(p - q) <= tol for p, q in zip(a, b))


def _under(el, f, depth=40):
    """控件 el 顺着 AXParent 往上,先碰到的表单 / 窗口是不是框 f 那个(表单在窗口之前碰到;对话框本身就是窗口)。"""
    for _ in range(depth):
        if el is None:
            return False
        role = ax.attr(el, "AXRole") or ""
        if role in ("AXSheet", "AXWindow"):
            if _same_frame(ax.frame(el), f):
                return True
            if role == "AXWindow":
                return False
        el = ax.attr(el, "AXParent")
    return False


def _in_modal(app, pts, e=None):
    """AI 明确指着对话框 / 表单里面的位置 → 借鼠标照常点(原来一律被「弹着对话框」拦住)。
    后来收紧,下面全满足才算:
      ① 所有点落在**同一个**弹窗框里(往里收 1 点;同一个框里两点连线不出框,拖动中间不会划过主窗口);
      ② 这个弹窗 AI 上次 see 时就已经在了(_seen_modals 记着同样的框)—— 后来冒出来的意外弹窗照旧拦;
      ③ 每个点上最上面的控件确实属于这个弹窗(同 App 别的窗口叠在框上面就不算);
      ④ 按编号点的,那个控件本身也在这个弹窗里(不是被弹窗挡住的主窗口控件)。
    读不到任何一样都不算(照旧拦)。"""
    try:
        pid = _pid(app)
        frames = [f for f in (_modal_frames(pid) or []) if f]
    except Exception:
        return False
    if not frames or not pts:
        return False

    def inside(p, f):
        return f[0] + 1 <= p[0] <= f[0] + f[2] - 1 and f[1] + 1 <= p[1] <= f[1] + f[3] - 1
    box = next((f for f in frames if all(inside(p, f) for p in pts)), None)
    if box is None or not any(_same_frame(box, g) for g in (_seen_modals.get(app) or [])):
        return False
    try:
        app_el = ax.app_element(int(pid))[0]
        if not all(_under(ax.element_at(app_el, p[0], p[1]), box) for p in pts):
            return False
        if e is not None and not _under(e.get("el"), box):
            return False
    except Exception:
        return False
    return True


def _has_modal(app):
    """目标现在弹着表单 / 对话框没有(同 input_guard.modal_state;读不到当没有,交给老规矩)。"""
    from seeu_lib import input_guard as ig
    try:
        return bool(ig.modal_state(_pid(app))[0])
    except Exception:
        return False


def _modal_recheck(app, pts, e=None):
    """真点下去之前再核一次(让路可能等了几秒,弹窗换了):不在了就按「弹着对话框」拦。"""
    from seeu_lib import input_guard as ig
    if not _in_modal(app, pts, e):
        raise ig.GuardBlocked("modal_sheet", "目标应用的弹窗变了(跟 see 时不一样),不点,先 see 一次", pid=None)


BORROW_WAIT_S = 6.0        # 借之前用户在用电脑:先等他停手(1 秒没动 = 停了),最多等这么久(Windows / Linux 同)
BORROW_POLL_S = 0.1
# 系统报的「多久没动」会偏大 0.5 ~ 1.03 秒(鼠标一直在动也这么报)→ 要真停够约 1 秒,得等它报到 2 秒;
# 拿 1 秒去判,手还在动就会碰巧放行
BORROW_IDLE_S = 2.0
WAIT_MOVED = "窗口挪动或改了大小"
WAIT_CHANGED = "要点的地方画面变了"
WAIT_FIELD = "光标位置或框里的字变了"
WAIT_SCREEN = "画面变了"
WAIT_SCREEN_MIN = 0.003    # 读不到框里字的(镜像)打字:整块画面变了这么多就不打(同「有没有生效」的门槛)
WAIT_STALE = "等用户停手等了 {n:.0f} 秒,这期间{what},就没借鼠标键盘;先看一眼(see)再决定要不要做"


def _wait_user(app, ig, where=None, state=None):
    """借真鼠标 / 真键盘之前的让路。用户在用电脑 → 等他停手,最多 BORROW_WAIT_S 秒;还在用照旧抛 UserTakeover(报 user_busy)。
    真等过才核对:等的时候用户可能动过目标窗口 → 变了就不做,报 stale。
      where() → (要点的屏幕点列表, 按编号点的控件或 None):窗口挪了、起点 / 终点附近画面变了、那个控件不在原处了;
      state() → 光标所在输入框的样子(_field_state),打字用;镜像、模拟器读不到框 → 比整块画面。
    程序自动跑那一档(SEEU_INPUT_MODE=script)有自己的暂停规矩,不走这里。"""
    if getattr(ig, "_suspended", 0) or ig.input_mode() != "manual" or not ig.user_active(BORROW_IDLE_S)[0]:
        ig.yield_to_user()
        return
    from seeu import sched as _sc
    pts, e = where() if where else ([], None)
    ends = [pts[0], pts[-1]] if len(pts) > 1 else list(pts)
    canvas = bool(state) and _is_canvas(app)
    snap = {}
    if ends or canvas:
        _sc._snap_before(app, snap)
    el = (e or {}).get("el")
    at0 = ax.frame(el) if el is not None else None
    st0 = state() if state else None
    t0 = time.monotonic()
    while True:
        busy, why = ig.user_active(BORROW_IDLE_S)
        if not busy:
            break
        if time.monotonic() - t0 >= BORROW_WAIT_S:
            raise ig.UserTakeover("user_takeover", f"用户正在操作电脑({why}),停下交还给用户")
        time.sleep(BORROW_POLL_S)
    if _other_desktop(app):              # 等的时候用户切了桌面 / 挪了窗口
        raise ax.AXRefused(OTHER_DESKTOP)
    what = _wait_changed(app, _sc, snap, ends, canvas)
    if what is None and at0 and ax.frame(el) != at0:
        what = WAIT_CHANGED              # 列表滚了整数行:附近看着一样,那个控件其实不在原处了
    if what is None and state and state() != st0:
        what = WAIT_FIELD
    if what:
        raise ax.AXRetry(WAIT_STALE.format(n=time.monotonic() - t0, what=what), "failed", "stale")


def _wait_changed(app, _sc, snap, ends, canvas):
    """等之前拍的(snap)跟现在比:哪里变了 → 一句话;没变 / 比不了 → None。"""
    g0, before = snap.get("geo"), snap.get("before")
    if g0:
        try:
            g1 = _sc._win_rect(app)
        except Exception:   # noqa: BLE001
            g1 = None
        if g1 and any(abs(a - b) > 2 for a, b in zip(g0, g1)):
            return WAIT_MOVED
    if not before:
        return None
    for i, p in enumerate(ends):
        # 拖动的终点可以在窗口外(桌面、别的 App):那里这张图比不了
        if i and g0 and not (g0[0] <= p[0] <= g0[0] + g0[2] and g0[1] <= p[1] <= g0[1] + g0[3]):
            continue
        ch = _sc._changed(app, before, p)
        if ch is not None and ch >= _sc.STALE_CHANGE:
            return WAIT_CHANGED
    if canvas:
        try:
            from seeu_lib import wait
            if wait.frame_change(before, shoot(app), _verify_box(app, before)) >= WAIT_SCREEN_MIN:
                return WAIT_SCREEN
        except Exception:   # noqa: BLE001 —— 截不到图就比不了,跟不等的时候一样照做
            pass
    return None


def _field_state(app):
    """光标在哪个控件、里面是什么字(等用户停手前后比);读不到的那项是 None。
    控件按类型和位置认,不比对象:有的 App 每读一次就换一批控件对象。"""
    f = None
    try:
        f = ax.attr(ax.app_element(_pid(app))[0], "AXFocusedUIElement")
        who = (ax.attr(f, "AXRole"), ax.frame(f)) if f is not None else None
    except Exception:   # noqa: BLE001
        who = None
    try:
        rng = _range(ax.attr(f, "AXSelectedTextRange")) if f is not None else None      # 光标挪了、选中的那段变了也算变
    except Exception:   # noqa: BLE001
        rng = None
    return who, _focused_text(app), rng


FRONT_NOTICE_S = 0.4       # 要把目标切到前台时,悬浮标先弹开说一声,留这么久给人看见再切


def _front_notice(app, kind):
    """借鼠标 / 借键盘要把目标切到前台(全屏用别的程序时会连带切桌面)之前,先让悬浮标弹开「正在借用你的系统鼠标 / 键盘」。
    原来这句提示挂在「点 / 打字」那一刻,切前台排在它前面 → 人先被切走、后看到提示。
    目标本来就在前台、悬浮窗关着:不提示、不等。任何异常都吞掉(提示不能挡住正事)。"""
    try:
        if os.environ.get("SEEU_NO_WATCH") or str(_settings().get("监看小窗", "开")).strip() in ("关", "off"):
            return False
        from seeu_lib import input_guard as ig
        fa = ig.frontmost_app()
        if fa and fa["pid"] == _pid(app):
            return False
        _watch(app, "keyboard" if kind == "keyboard" else "move")
        time.sleep(FRONT_NOTICE_S)
        return True
    except Exception:   # noqa: BLE001
        return False


def jump_notice(app, desk=False, wait=False):
    """SeeU 的动作让目标程序跑到了前面(点菜单、右键菜单、打开程序、浏览器自己跳出来),悬浮标弹开说一声:
    desk=True 写「可能切到应用所在桌面」(目标窗口在别的桌面,人会被带过去),否则写「正在把应用切到最前面」。
    wait=True:事先就知道会切时用,弹开后等 FRONT_NOTICE_S 再动手。
    wait=False:程序已经跳出来了,调用方马上要把前台还回去 → 提示放到旁边去发,不等它
    (悬浮标进程还没起来时,发一条要先等它起来,最多 3 秒;这几秒里用户打的字会落进跳出来的程序)。
    连发两条:悬浮标正显示浏览器卡片时,第一条只让它退出浏览器卡片,第二条才弹开写字。
    悬浮窗关着不提示、不等;任何异常都吞掉。"""
    try:
        if os.environ.get("SEEU_NO_WATCH") or str(_settings().get("监看小窗", "开")).strip() in ("关", "off"):
            return False
        kind = "desk" if desk else "front"

        def tell():
            try:
                _watch(app, kind)
                _watch(app, kind)
            except Exception:   # noqa: BLE001
                pass
        if wait:
            tell()
            time.sleep(FRONT_NOTICE_S)
        else:
            t = threading.Thread(target=tell, name="seeu-jump-notice", daemon=True)
            _JUMP_T[0] = t
            t.start()
        return True
    except Exception:   # noqa: BLE001
        return False


_JUMP_T = [None]           # 最近一次放到旁边发的提示(测试等它发完用)


def _real_mouse(app, fn, modal=False, state=None):
    """真鼠标兜底:拿桌面锁 → 让路检查 → (悬浮标先说一声)→ 激活窗口 → 做 → 还原前台和鼠标 → 放锁。
    切前台前悬浮标弹开写哪一句(_front_notice):fn 上带 _seeu_notice = "keyboard" 写键盘那句,不带写鼠标那句
    (不加参数:好些老测试把这个函数换成了固定参数的替身)。
    modal=True:fn 里会查「目标弹着对话框 / 表单就不点」(ig.guarded)的,激活前先查一遍。
    modal 也可以是返回 (要点的屏幕点列表, 按编号点的控件或 None) 的函数:AI 明确指着看过的弹窗里面(_in_modal)就不拦
    (fn 里自己也要按同样办法放开)。
    state:打字用,返回光标所在输入框的样子(_field_state);等过用户停手后变了就不打。"""
    from seeu_lib import desktop_lock as dl, input_guard as ig

    def act():
        if _other_desktop(app):          # 激活会把用户切到那个桌面 → 不借(_ladder 收成 refused)
            raise ax.AXRefused(OTHER_DESKTOP)
        # 先让路再激活。原来激活后才在 fn 里查用户在不在用 → 用户在用就停手,
        # 但前台已经被抢、还原又因"用户在用"跳过,目标 App 一直挂在前台
        # 用户在用不再直接放弃,先等他停手
        _wait_user(app, ig, modal if callable(modal) else None, state)
        if modal:
            # 弹窗 / 表单这条规则原来只在激活之后(fn 里的 ig.guarded)才查 → 注定被拦的也先把目标拉到前台
            # (Parallels 设置的表单里点下拉框:没点,但窗口被激活变亮)。它按进程号读,不用在前台 → 提到激活前。
            # 读不到进程号就留给后面那次查;被拦抛的错跟后面那次一样。
            try:
                pid = _pid(app)
            except Exception:
                pid = None
            if pid:
                try:
                    getattr(ig, "check_no_modal", lambda _p: None)(pid)
                except ig.GuardBlocked:
                    # 先按老规矩查(没弹窗时不多读一遍);弹着的话,AI 明确指着弹窗里面(_in_modal)才放过
                    if not (callable(modal) and _in_modal(app, *modal())):
                        raise
        try:            # 占着的是别的 SeeU 任务就排队等它借完(最多 15 秒);别的项目占着照协议直接拒
            from seeu import sched as _sc
            r = _sc.real_wait(lambda: _dl_acquire(dl, app),
                              lambda h: bool(h) and str(h.get("label", "")).startswith("SeeU 真鼠标"))
        except ImportError:
            r = _dl_acquire(dl, app)
        if not r["ok"]:
            msg = "桌面锁被占:" + dl.describe(r["held"]) + (f"(排队等了 {r['waited']:.0f} 秒还没轮到)" if r.get("waited") else "")
            if str((r.get("held") or {}).get("label", "")).startswith("SeeU 真鼠标"):
                raise ax.AXRetry(msg, "busy", "busy")     # 别的 SeeU 任务借着 = 暂时忙,稍后再试(不是拒绝)
            raise ax.AXRefused(msg)
        _rebase()                         # 让路、排队都等完了,真动手前重拍「动作前」
        try:
            _halo("real", 5)              # 借用系统鼠标期间亮光圈(按档位);结束后 0.8 秒淡出
            with ig.FrontState(avoid_owner=ax.local_name(bg.split_target(app)[0]) if _is_canvas(app) else None) as fs:
                _front_notice(app, getattr(fn, "_seeu_notice", "mouse"))
                _activate(app)
                try:                      # 记下切了谁:停手时用户在操作,也能切回他原来的程序;读不到进程号就不记
                    fs.took(_pid(app))
                except Exception:   # noqa: BLE001
                    pass
                fn(ig)
        finally:
            _halo("real", 0.8)
            if not r.get("reentrant"):    # 调用方(同一个进程)自己先拿着桌面锁时,这把锁是它的,SeeU 点完不能替它放掉
                dl.release()
    return act


# ---------------------------------------------------------------- 代理光标(纯显示)
# 跟别家 Computer Use 一样,动手时在那个位置画个光标给人看;位置被别的窗口挡住、或窗口不在当前桌面,就不画。
# 用 seeu_lib.cursor_overlay(纯显示,不碰真鼠标)。任何异常都吞掉,绝不影响动作本身。不想要光标设 SEEU_NO_CURSOR=1。
# 用名牌 + 颜色区分:后台模式 = 「SeeU」紫色;让路模式(借用系统鼠标)= 署名(设置.json,没写就 SeeU)亮橙(原蓝色);
# 用户自己的鼠标 = 系统黑色指针、无名牌。
from seeu.where import settings_file as _sf
from seeu.common import settings as _cfg     # A3:设置文件的读写三个系统共用一份
from seeu.common import flock as _flk        # B2:文件锁的拿 / 放 / 等,几处共用一份
from seeu.common import borrow as _borrow     # v2.0.0:借真键盘打字前「字多先问」
from seeu.common import run_rules as _run     # 编辑器里的运行 / 调试入口(三个系统共用一份表)


def _run_family(app, pid=None):
    """这个 App 是哪一家编辑器(读不到、不是编辑器 → None)。"""
    try:
        from seeu import safety
        name, bundle = safety._info(pid or _pid(app))
        return _run.family(name, bundle)
    except Exception:   # noqa: BLE001
        return None


def _run_refused(what=None, route=None):
    """编辑器里的运行 / 调试不按。what 给了 = 键 / 菜单 / 按钮;不给 = 往命令面板里打的命令名。"""
    return dict(outcome="refused", route=route, tried=[], png=None, code=_run.CODE,
                reason=_run.REASON.format(what=what) if what else _run.REASON_PALETTE)
_SETTINGS = _sf()  # 插件版存用户文件夹(seeu/where.py)


def _hex(v, default):
    try:
        v = v.lstrip("#")
        return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except Exception:
        return default


def _settings():
    """读 设置.json。没有这个文件 = 全用默认;文件在但读不出来(格式坏了、不是一组设置)→ 借用鼠标按「问我」算
    (跟 Windows / Linux 同一口径:原来一律当成空 = 「开」,手改成「关」但存坏了会被当成「开」)。带 BOM 的也认。"""
    try:
        return _cfg.load(_SETTINGS)
    except FileNotFoundError:
        return {}
    except Exception:
        return {"借用鼠标": "问我"}


def _default_sign():
    """没写署名时用这台 Mac 的系统账号名(开源后别人装了显示他自己):全名 → 短名 → 都拿不到才用默认名。"""
    n = ""
    try:
        from Foundation import NSFullUserName, NSUserName
        n = str(NSFullUserName() or "").strip() or str(NSUserName() or "").strip()
    except Exception:
        pass
    n = n or os.environ.get("USER", "").strip()
    return "@" + n.lstrip("@") if n else "@SeeU"


def _cursor_style(mode):
    """mode = bg(后台)| real(让路模式)→ (名牌, 颜色)。每次现读设置文件,改了立刻生效。"""
    st = _settings()
    if mode == "real":
        return str(st.get("署名") or "").strip() or _default_sign(), _hex(st.get("让路模式颜色", ""), (1.0, 0.624, 0.039))
    return "SeeU", _hex(st.get("后台模式颜色", ""), (0.50, 0.47, 0.87))


SEE_THROUGH = ("Screenshot", "screencaptureui")
_HALO_ALIAS = {"关": "off", "off": "off", "仅让路模式": "real", "real": "real", "全部": "all", "all": "all"}


_ON = ("开", "on", "1", "true", "yes")
_OFF = ("关", "off", "0", "false", "no")
_ASK = ("问我", "ask")
ALLOW_ONCE = ("once", "仅此一次")
ALLOW_AUTO = ("auto", "自动使用")
_SESSION_AUTO = [False]       # 「问我」时用户选了「自动使用」:本进程(这一轮任务 / 这个 MCP 服务)不再问
NO_BG_CLICK_BUNDLES = _apps.NO_BG_CLICK_BUNDLES      # 名单在 seeu/apps.py
NO_BG_CLICK_NOTE = "这个 App 收到后台合成点击会把界面弄崩(窗口变黑),SeeU 不在后台点它"


def _no_bg_click(app):
    """这个 App 不能后台合成点击吗(按包名对 NO_BG_CLICK_BUNDLES);读不到当能。"""
    try:
        bid = _bundle_of(_pid(app)).lower()
    except Exception:   # noqa: BLE001
        return False
    return any(bid.startswith(b) for b in NO_BG_CLICK_BUNDLES)


# MiniMax Code 这类网页壳 App 平时只把菜单栏交给辅助功能,点它的输入框画面不变
#   → 判没生效 → 白借一次真鼠标(借了画面也不变)。名单里的 App:判没生效后先打开它的辅助功能树(AXManualAccessibility,
#   跟 ⌘A 那条同一个开关),看有焦点的文本框是不是正好在点的位置;是就算点成,不借鼠标。
#   同日起 see 时就先开,整个界面的按钮、输入框都读得到,按编号点更稳。
#   🔴 名单要逐个在真实 App 上核对再加:VS Code 开这个开关会弹「检测到读屏软件」、进读屏模式(定不开)。SEEU_NO_AX_FOCUS=1 关掉。
AX_FOCUS_FULL_N = 30     # 读到的控件超过这么多项,就当开关早开着了(只有壳时是个位数,开了以后一两百项)
AX_FOCUS_BUNDLES = _apps.AX_FOCUS_BUNDLES      # 名单在 seeu/apps.py
AX_FOCUS_ENHANCED = _apps.AX_FOCUS_ENHANCED      # 名单在 seeu/apps.py
AX_FOCUS_WAIT_S = 2.5        # 开关刚写下去,文本框出现在树里要 1~2 秒;开过一阵的只看一眼
_AX_FOCUS_ON = {}            # 进程号 → 写开关的时间


def _shell_ax_on(app, wait=False):
    """名单里的网页壳 App:写一次控件树开关(每个进程一次,不关回去)。返回写开关的时间;不归这条路管 / 出错 → None。
    wait=True 且这次才写:等控件长出来(比写之前多了就算),最多 AX_FOCUS_WAIT_S 秒。"""
    if os.environ.get("SEEU_NO_AX_FOCUS") == "1" or _is_canvas(app):
        return None
    try:
        pid = _pid(app)
        bid = _bundle_of(pid).lower()
        if not any(bid.startswith(b) for b in AX_FOCUS_BUNDLES):
            return None
        el, pid = ax.app_element(pid)
        if pid not in _AX_FOCUS_ON:
            n0 = len(ax.elements(app, include_menu=False)) if wait else 0
            if n0 > AX_FOCUS_FULL_N:              # 控件已经是全的(别的进程开过开关;命令行每次是新进程)→ 不白等 2.5 秒
                wait = False
            keys = ["AXManualAccessibility"] + (["AXEnhancedUserInterface"]
                                                if any(bid.startswith(b) for b in AX_FOCUS_ENHANCED) else [])
            for k in keys:
                try:
                    ax.set_attr(el, k, True)      # 常报「不支持」,但会生效
                except Exception:   # noqa: BLE001
                    pass
            _AX_FOCUS_ON[pid] = time.time()
            while wait and time.time() - _AX_FOCUS_ON[pid] < AX_FOCUS_WAIT_S:
                time.sleep(0.25)
                if len(ax.elements(app, include_menu=False)) > n0:
                    break
        return _AX_FOCUS_ON[pid]
    except Exception:   # noqa: BLE001
        return None


def _shell_focus_at(app, x, y):
    """名单里的网页壳 App:光标是不是在点的那个输入框里(位置不留边距)。不归这条路管 / 读不到 → False(照旧借鼠标)。"""
    t_on = _shell_ax_on(app)
    if t_on is None:
        return False
    try:
        while True:
            f = _focused_text_el(app)
            if f is not None:
                fr = ax.frame(f)
                return bool(fr) and fr[0] <= x <= fr[0] + fr[2] and fr[1] <= y <= fr[1] + fr[3]
            if time.time() - t_on >= AX_FOCUS_WAIT_S:   # 开关开够久了还没有 = 光标不在文本框里
                return False
            time.sleep(0.25)
    except Exception:   # noqa: BLE001
        return False


# v2.0.0 结果约定 2.2:借用鼠标 = 关、后台又做不成时,结果带同一个子码(三个系统一样),AI 认出来就能告诉用户可以改成「问我」
REAL_OFF = "real_off"
NO_REAL_NOTE = ("后台做了但画面没变;按设置没借用户的鼠标键盘(设置.json「借用鼠标」= 关)。"
                "先 see 看是不是其实已经生效(点输入框常常画面不变);真没生效就换个目标或写法再试一次,还不行停手告诉用户卡在哪")
ASK_NOTE = ("这一步后台做不到,要借用户的鼠标键盘几秒(设置.json「借用鼠标」= 问我)。"
            "请问用户三选一:仅此一次 / 自动使用(这一轮都不再问)/ 拒绝;选前两个就带上 allow_real=once 或 auto 再做一次这一步,拒绝就停手告诉用户卡在哪")


def real_mode():
    """借用鼠标的档位:on(默认)| off | ask。环境变量 SEEU_REAL_MOUSE 优先(1/0/ask),否则设置.json「借用鼠标」= 开 / 关 / 问我。
    默认开(关着无人值守容易卡住);Trae 那种「点输入框画面不变被当没效果」由 tap 里先查焦点挡住,不白借。"""
    v = _cfg.env("SEEU_REAL_MOUSE")       # v2.0.0 4.7:写了名字、值是空的当没设
    if v is None:
        v = _settings().get("借用鼠标") or "开"
    v = str(v).strip().lower()
    if v in _OFF:
        return "off"
    if v in _ASK:
        return "ask"
    return "on"


def real_allowed(allow=None):
    """现在能不能借真鼠标/真键盘。allow = 用户在「问我」时的回答:once(仅此一次)/ auto(自动使用,本轮不再问)。"""
    if real_mode() == "off":       # 「关」就是关 —— 之前问过得到的「就这一次 / 本轮不再问」一起作废(原来带着它照样能借)
        _SESSION_AUTO[0] = False
        return False
    a = str(allow or "").strip().lower()
    if a in ALLOW_AUTO:
        _SESSION_AUTO[0] = True
    if a in ALLOW_ONCE or a in ALLOW_AUTO:
        return True
    m = real_mode()
    return m == "on" or (m == "ask" and _SESSION_AUTO[0])


SETTABLE = {"借用鼠标": {"开": "开", "on": "开", "问我": "问我", "ask": "问我", "关": "关", "off": "关"},
            "自动检查更新": {"开": "开", "on": "开", "关": "关", "off": "关"}}      # (seeu/upcheck.py)
SET_ALIAS = {"borrow-mouse": "借用鼠标", "update-check": "自动检查更新"}   # 英文文档写 set borrow-mouse on|ask|off,设置.json 里照旧存中文
SET_EN = {"借用鼠标": "borrow-mouse", "自动检查更新": "update-check"}
SET_DEFAULT = {"借用鼠标": "开", "自动检查更新": "开"}
EN_VAL = {"开": "on", "问我": "ask", "关": "off"}


def settings_cmd(args):
    """python3 -m seeu 设置 [借用鼠标 开|问我|关]:不带参数列出现在的值;带了就改 设置.json(只认 SETTABLE 里的键和值)。"""
    from seeu.i18n import lang
    en = lang() == "en"
    if not args:
        st = _settings()
        if os.path.exists(_SETTINGS) and st == {"借用鼠标": "问我"}:
            try:
                _cfg.load(_SETTINGS)
                _ok = True
            except Exception:   # noqa: BLE001
                _ok = False
            if not _ok:         # 读坏了按「问我」算,但要告诉人原因(原来只显示「问我」,查不到为什么)
                print(f"(The settings file can't be read, so borrow-mouse counts as \"ask\" until it's fixed: {_SETTINGS})" if en
                      else f"(设置文件读不出来,修好前借用鼠标按「问我」算:{_SETTINGS})")
        v = str(st.get('借用鼠标') or '开')
        if v not in EN_VAL:     # 设置.json 被手改成表外的值时原来 KeyError;按 real_mode 的兜底(认不出 = 开)显示
            lv = v.strip().lower()
            eff = "off" if lv in _OFF else ("ask" if lv in _ASK else "on")
            zh = {"on": "开", "ask": "问我", "off": "关"}[eff]
            v_en, v = f"{eff} (unrecognized value \"{v}\")", f"{zh}(认不出的值「{v}」)"
        else:
            v_en = EN_VAL[v]
        print(f"borrow-mouse: {v_en}  (on / ask / off)" if en else f"借用鼠标: {v}  (开 = on / 问我 = ask / 关 = off)")
        if _cfg.env("SEEU_REAL_MOUSE") is not None:      # v2.0.0 4.1(同 Windows):环境变量盖过文件时说清实际生效的
            print("(SEEU_REAL_MOUSE is set and wins: now " + real_mode() + ")" if en else
                  "(设了环境变量 SEEU_REAL_MOUSE,以它为准:现在是 " + real_mode() + ")")
        # 自动检查更新:跟 Windows / Linux 共用 upcheck 那一行(按实际生效的值显示,手写的 off / 0 也认,环境变量覆盖时注明)
        try:
            from seeu import upcheck
            print(upcheck.settings_line(en))
        except Exception:   # noqa: BLE001
            pass
        try:                                             # 语言(三个系统共用 i18n.settings_line)
            from seeu import i18n
            print(i18n.settings_line(en))
        except Exception:   # noqa: BLE001
            pass
        return 0
    from seeu import i18n                                # 设置 语言 中文|English|自动(三个系统共用)
    rc = i18n.settings_set(list(args), _SETTINGS, en)
    if rc is not None:
        return rc
    args = [SET_ALIAS.get(args[0].lower(), args[0])] + list(args[1:])
    if len(args) != 2 or args[0] not in SETTABLE or args[1].lower() not in SETTABLE[args[0]]:
        print("Usage: python3 -m seeu set borrow-mouse on|ask|off  /  set update-check on|off  /  set language zh|en|auto" if en
              else "用法:python3 -m seeu 设置 借用鼠标 开|问我|关  /  设置 自动检查更新 开|关  /  设置 语言 中文|English|自动")
        return 2
    from collections import OrderedDict
    try:
        d = _cfg.load(_SETTINGS, ordered=True)                # 带 BOM 的也认(同 _settings)
    except FileNotFoundError:                 # 原来文件不在 / 读坏时这里直接抛错(一屏 traceback)
        d = OrderedDict()
    except Exception as ex:   # noqa: BLE001 —— 读不懂就不覆盖(里面可能还有别的设置),说清楚让人先修
        print(f"The settings file can't be read, nothing was changed: {_SETTINGS} ({ex}). Fix or delete it, then try again." if en
              else f"设置文件读不懂,没改:{_SETTINGS}({ex})。先把它修好或删掉,再运行这条。")
        return 1
    d[args[0]] = SETTABLE[args[0]][args[1].lower()]
    try:
        _cfg.save(_SETTINGS, d, mkdir=True)
    except OSError as ex:                     # v2.0.0 4.1(同 Windows):写不进去说人话,不吐一屏报错
        print(f"Not changed: can't write the settings file ({ex})" if en else f"没改:设置文件写不进去({ex})")
        return 1
    print(f"Set: {SET_EN[args[0]]} = {EN_VAL[d[args[0]]]}" if en else f"已改:{args[0]} = " + d[args[0]])
    return 0


def _ask_user(r, what, app=None):
    """「问我」档:不借,结果改成 ask_user 交给 AI 去问;屏幕上弹提示条提醒用户回对话里选。
    目标在别的桌面:借了也会把用户切走 → 直接 refused,不先问(照 Windows)。"""
    if app and _desk_refused(r, app):
        return r
    r.update(outcome="ask_user", reason=ASK_NOTE)
    try:
        from seeu_lib import cursor_overlay as co
        from seeu.i18n import T
        co.toast(T("ask.title"), T("ask.body", what=T(what)), 12)
    except Exception:
        pass
    return r


def _focus_at(app, x, y, pad=6):
    """点完画面没变时查一下:焦点是不是已经进了点的那个输入框。"""
    if _is_canvas(app):
        return False
    try:
        el, _ = ax.app_element(app)
        f = ax.attr(el, "AXFocusedUIElement")
        if f is None or (ax.attr(f, "AXRole") or "") not in ax.TEXT_ROLES:
            return False
        fr = ax.frame(f)
        return bool(fr) and fr[0] - pad <= x <= fr[0] + fr[2] + pad and fr[1] - pad <= y <= fr[1] + fr[3] + pad
    except Exception:
        return False


def _halo_policy():
    """被CU提示(屏幕四周光圈)档位:环境变量 SEEU_HALO 优先(接入方自己定),否则设置.json,默认仅让路模式。"""
    v = os.environ.get("SEEU_HALO") or _settings().get("被CU提示") or "仅让路模式"
    return _HALO_ALIAS.get(str(v).strip(), "real")


def _halo(mode, secs=2.5):
    """按档位亮光圈;动作持续就反复调来续时。异常吞掉。
    悬浮窗上的「抢占/被控」开关(seeu_lib.watch_window.halo_allowed)设过就以它为准,没设过才看环境变量/设置文件。"""
    try:
        from seeu_lib import watch_window as ww
        ok = ww.halo_allowed(mode)
        if ok is None:
            pol = _halo_policy()
            ok = not (pol == "off" or (pol == "real" and mode != "real"))
        if not ok:
            return
        from seeu_lib import cursor_overlay as co
        _cursor_serve()
        co.glow(_cursor_style(mode)[1], secs)
    except Exception:
        pass


_cursor_up = [False]


def _cursor_serve():
    import socket
    import subprocess
    from seeu_lib import cursor_overlay as co
    if _cursor_up[0] and time.time() - _cursor_up[0] < 20:     # 原来一个进程只拉起一次,显示进程退了以后再也不画
        return
    _cursor_up[0] = time.time()
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.bind(("127.0.0.1", co.PORT))   # 绑得上 = 没人在监听 → 拉起(名牌/颜色每条消息自带)
        probe.close()
        subprocess.Popen(["/usr/bin/python3", co.__file__, "serve"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(0.8)
    except OSError:
        probe.close()


def _cursor_visible(app, x, y):
    """(x,y) 这一点上用户看得见 app 的窗口吗:在屏幕可用区内,且最上层窗口就是它(不在当前桌面时屏上列表里没它)。"""
    from seeu_lib import input_guard as ig
    if not any(ig._inside(x, y, r) for r in ig._screens_visible_rects()):
        return False
    # 截图工具(⌘⇧4/5)会挂一个全屏、报不透明的透明层,只影响"画不画",不算挡住(紫色光标因它没出来)
    top = ig.window_at(x, y, skip=SEE_THROUGH)
    owner, title = bg.split_target(app)
    return bool(top and ax.same_app(top["owner"], owner) and (title is None or (top.get("name") or "") == title))


def _watch(app, kind=None, x=None, y=None):
    """监看悬浮窗(seeu_lib.watch_window):SeeU 动手时自动出现,停手 60 秒收起;动作位置画在小窗里。
    设置.json「监看小窗」= 关 / 环境变量 SEEU_NO_WATCH=1 就不开。不管窗口在不在当前桌面都显示(就是为了这个)。异常吞掉。"""
    if os.environ.get("SEEU_NO_WATCH") or str(_settings().get("监看小窗", "开")).strip() in ("关", "off"):
        return
    try:
        from seeu_lib import watch_window as ww
        g = bg.main_window(app)
        if not g:
            return
        mode = "real" if kind is not None else "bg"     # 只有真鼠标那条路会带 kind 进来(见 _cursor)
        if kind in ("keyboard", "front", "desk"):       # 借真键盘 → 「正在借用你的系统键盘」;切前台 / 切桌面各一句
            mode = kind
        ww.show(g["id"], mode)
        try:                                            # 灵动岛那行的圆点用这个任务的光标色
            from seeu import sched as _sc
            ww.tint(_sc.cursor_hex(_cursor_style("bg")[1]))
        except Exception:
            pass
        try:
            bg._W["mode"] = mode                          # 下一次后台动作立刻切回紫色
        except Exception:
            pass
        if kind == "click" and x is not None and g["w"] and g["h"]:
            ww.mark("click", (x - g["x"]) / g["w"], (y - g["y"]) / g["h"])
    except Exception:
        pass


def _cursor(app, kind, x, y, mode="bg", force=False):
    """kind = click | move;mode = bg(后台)| real(系统鼠标)。看得见就把光标送过去并等它滑到位(~0.3s,让波纹跟动作对上);
    看不见就藏。force:系统鼠标模式已经把目标窗口切到前台了,不用再判遮挡。"""
    _watch(app, kind if mode == "real" else None, x, y)   # 后台那条路 bgclick.click 自己会画,这里只补真鼠标的
    if os.environ.get("SEEU_NO_CURSOR"):
        return
    try:
        from seeu_lib import cursor_overlay as co
        _halo(mode)
        if force or _cursor_visible(app, x, y):
            _cursor_serve()
            label, color = _cursor_style(mode)
            owner = ax.local_name(bg.split_target(app)[0])   # 显示进程按系统显示名比对(中文系统「iPhone镜像」)
            # 一个任务一只光标(key = 任务显示名);后台模式名牌按规则(只剩一只写 SeeU,多只写任务名)
            from seeu import sched as _sc
            key = _sc.cursor_key()
            if mode != "real":
                label, color = key, _sc.cursor_color(color)
            # 显示进程自己每 0.2s 查遮挡,两次动作之间被挡也会藏
            t = co.show(kind, x, y, label, color, owner=owner, key=key, auto=mode != "real")
            # 光标按距离走 0.22~0.65 秒,show 返回要等多久;长进程里是旧版就返回 None,按老的 MOVE_S
            time.sleep(min(1.0, t) if isinstance(t, (int, float)) else co.MOVE_S)
        else:
            try:        # 只藏自己这只(原来 hide 一藏全藏,会把别的任务的光标也藏掉)
                from seeu import sched as _sc
                co.hide(_sc.cursor_key())
            except Exception:
                co.send("hide")
    except Exception:
        pass


def _shown(app, kind, rx, ry, fn):
    """按窗口当时位置算出屏幕点 → 画光标 → 做 fn(x, y)。"""
    x, y = _abs(app, rx, ry)
    _cursor(app, kind, x, y)
    return fn(x, y)


# ---------------------------------------------------------------- 动作

# 按位置点原生 App,点下去正好是个按钮 → 改成按这个按钮(跟按编号点一样)。
# 而且按钮按完画面几乎没变(计算器「789 +」时按 C 只变 0.24%)不再往下换后台点击 / 借真鼠标(那样会把同一个键再按一次),
# 报 unverified 让 AI 先看;同一个按钮 PRESS_RETRY_S 秒内 AI 再点 = 它看过了、确实没生效 → 这次跳过「按控件」,照老路走。
PIXEL_PRESS_ROLES = ("AXButton",)
PRESS_RETRY_S = 20
_press_no_change = {}          # (App, 按钮位置) -> 上次「按了但画面没变」的时间
PRESS_NO_CHANGE = ("按下了这个按钮,但画面几乎没变(有的按钮按了本来就没变化)。没有再换后台点击 / 借鼠标点一遍(免得按两次);"
                   "先 see 看一眼:生效了就别再点,没生效再点一次,SeeU 会换别的办法")


# 计算器按数字、等号真按成了,但显示的数字只占窗口一小块,截图比不出来 → 报 unverified。
#   按按钮前记下窗口里各段文字(静态文字 / 输入框的值),按完每拍一张就比一次,有一段变了就算按成(不用等满、也不报拿不准)。
TEXT_SNAP_ROLES = ("AXStaticText", "AXTextField", "AXTextArea")
TEXT_SNAP_NODES = 400
TEXT_SNAP_S = 0.3
PRESS_TEXT_NOTE = "画面整体变化很小,按控件核实:窗口里的文字变了"


_TEXT_TOO_BIG = {}        # (进程号, 窗口标题) → 上次「太大没读完」的时间(这么大的窗口一阵子内不再白数)


def _win_texts(app, win=None):
    """按钮所在窗口(win;没给用当前窗口)里各段文字(角色, 值)按顺序的列表;读不到 / 太大没读完返回 None(不拿它下结论)。"""
    try:
        pid = _pid(app)
        if win is None:
            el = ax.app_element(pid)[0]
            win = ax.attr(el, "AXFocusedWindow") or ax.attr(el, "AXMainWindow") or (ax.attr(el, "AXWindows") or [None])[0]
        if win is None:
            return None
        big_key = (pid, str(ax.attr(win, "AXTitle") or ""))
        if time.time() - _TEXT_TOO_BIG.get(big_key, 0) < 60:
            return None
        out, n, stack, t0 = [], 0, [win], time.time()
        while stack:
            e = stack.pop()
            n += 1
            if n > TEXT_SNAP_NODES or time.time() - t0 > TEXT_SNAP_S:
                _TEXT_TOO_BIG[big_key] = time.time()
                return None
            role = ax.attr(e, "AXRole") or ""
            if role in TEXT_SNAP_ROLES:
                v = ax.attr(e, "AXValue")
                if isinstance(v, (str, int, float)):
                    out.append((role, str(v)))
            stack.extend(reversed(ax.attr(e, "AXChildren") or []))
        return out or None
    except Exception:   # noqa: BLE001
        return None


def _texts_changed(app, before, win=None):
    now = _win_texts(app, win)
    return PRESS_TEXT_NOTE if now is not None and now != before else False


def _button_at(app, x, y):
    """按位置点时,(x, y) 处正好是个能按的按钮 → 返回跟 see 清单同样的控件字典;不是 / 问不到返回 None(照老路按位置点)。"""
    try:
        el = ax.element_at(ax.app_element(_pid(app))[0], x, y)
        if el is None or (ax.attr(el, "AXRole") or "") not in PIXEL_PRESS_ROLES:
            return None
        acts = ax.action_names(el)
        f = ax.frame(el)
        if "AXPress" not in acts or not f or ax.attr(el, "AXEnabled") is False:
            return None
        if not (f[0] <= x <= f[0] + f[2] and f[1] <= y <= f[1] + f[3]):
            return None
        return dict(el=el, role=ax.attr(el, "AXRole"), title=ax._short(ax.attr(el, "AXTitle") or ""),
                    desc=ax._short(ax.attr(el, "AXDescription") or ""), value="", path="", frame=f, actions=acts,
                    enabled=True)
    except Exception:   # noqa: BLE001
        return None


NOPRESS_ROLES = ("AXButton", "AXMenuButton", "AXPopUpButton", "AXCheckBox", "AXRadioButton")
NOPRESS_NO_CHANGE = ("后台点了这个按钮,但画面几乎没变(它不支持辅助功能直接按下,有的按钮点了本来就没变化)。没有再借鼠标点一遍(免得点两次);"
                     "先 see 看一眼:生效了就别再点,没生效再点一次,SeeU 会借鼠标点")
NOPRESS_DONE = "画面整体变化很小,按控件 / 点击处附近核实:{what}"
NOPRESS_LOCAL = "点击处附近的画面变了"


def _nopress_el(app, e, x, y):
    """要点的是「不支持直接按下」的按钮类控件 → 返回它(辅助功能元素),否则 None。按位置点的先问那个位置是什么(只读)。"""
    if _is_canvas(app):
        return None
    try:
        if e is not None:
            acts = e.get("actions") or []
            if e.get("role") in NOPRESS_ROLES and "AXPress" not in acts and "AXPick" not in acts:
                return e.get("el")
            return None
        el = ax.element_at(ax.app_element(_pid(app))[0], x, y)
        if el is None or (ax.attr(el, "AXRole") or "") not in NOPRESS_ROLES:
            return None
        acts = ax.action_names(el) or []
        return el if "AXPress" not in acts and "AXPick" not in acts else None
    except Exception:   # noqa: BLE001
        return None


def _ctl_snapshot(app, el):
    """不支持按下的按钮点之前 / 之后读一次:它自己的值、选中 / 展开状态、App 的焦点控件和焦点窗口。读不到的项是 None。"""
    try:
        app_el = ax.app_element(_pid(app))[0]
    except Exception:   # noqa: BLE001
        app_el = None
    rd = lambda o, k: ax.attr(o, k) if o is not None else None     # noqa: E731
    v = rd(el, "AXValue")
    # 非基本类型(CF 对象)不比 —— 原来 str() 一下,里面带内存地址,每次读都不同,点了没反应也算「值变了」
    return dict(value=v if isinstance(v, (int, float, str, bool)) else None,
                selected=rd(el, "AXSelected"), expanded=rd(el, "AXExpanded"),
                focus=rd(app_el, "AXFocusedUIElement"), win=rd(app_el, "AXFocusedWindow"))


# 不支持按下的按钮报过「拿不准」后,按控件(角色 + 标题 + 在窗口里的相对位置)记、60 秒内 AI 再点它就照老路;
#   原来按屏幕坐标记、20 秒 —— 窗口挪了、或 AI 看图想了超过 20 秒,就一直报 unverified、永远不借鼠标
NOPRESS_RETRY_S = 60
NOPRESS_POS_STEP = 4      # 相对位置取整到几点(同一个按钮读两次可能差一两点)


def _nopress_key(app, el, x, y):
    """记「这个按钮报过拿不准」用的键:读得到角色 / 标题 / 在窗口里的位置就按控件记,读不到退回按屏幕坐标。"""
    try:
        role = str(ax.attr(el, "AXRole") or "")
        title = str(ax.attr(el, "AXTitle") or ax.attr(el, "AXDescription") or ax.attr(el, "AXHelp") or "")[:60]
        pos, win = ax.attr(el, "AXPosition"), ax.attr(el, "AXWindow")
        wpos = ax.attr(win, "AXPosition") if win is not None else None
        p, w = _ax_point(pos), _ax_point(wpos)
        if role and p is not None and w is not None:
            st = NOPRESS_POS_STEP
            return (app, "nopress", role, title, round((p[0] - w[0]) / st), round((p[1] - w[1]) / st))
    except Exception:   # noqa: BLE001
        pass
    return (app, "nopress", round(x), round(y))


def _ax_point(v):
    """AXPosition 读出来的值 → (x, y);认不出 None(测试里也可能直接给元组)。"""
    if isinstance(v, (tuple, list)) and len(v) == 2:
        return float(v[0]), float(v[1])
    return ax._axvalue(v, ["x", "y"])


def _nopress_prepare(app, e, x, y):
    """tap 走后台点击之前:是「不支持按下的按钮」就记下状态和一张截图(之后 _nopress_settle 用),不是返回 None。"""
    el = _nopress_el(app, e, x, y)
    if el is None:
        return None
    key = _nopress_key(app, el, x, y)
    if time.time() - _press_no_change.get(key, 0) <= NOPRESS_RETRY_S:
        return None               # 刚报过「拿不准」、AI 看过又点同一个 = 确实没生效 → 照老路(可以借鼠标)
    pre = None
    try:
        import shutil
        # 每次一个新文件名(原来固定 nopress_pre.png,几个任务同时点会互相覆盖);_nopress_settle 用完删
        fd, pre = tempfile.mkstemp(prefix="nopress_pre_", suffix=".png", dir=_tmp())
        os.close(fd)
        if isinstance(getattr(_NOP_TMP, "files", None), list):
            _NOP_TMP.files.append(pre)      # tap 结束时删(复制失败留下的空文件也一样)
        shutil.copyfile(shoot(app), pre)
    except Exception:   # noqa: BLE001
        pre = None
    return dict(el=el, key=key, state=_ctl_snapshot(app, el), pre=pre)


def _local_change(app, pre, post, x, y):
    """点击处 (x, y)(屏幕点)附近,点前点后两张图变了多大(平方点);比不了返回 0。"""
    try:
        import cv2
        g = _geo(app)
        img = cv2.imread(post)
        if img is None or not g.get("w"):
            return 0.0
        s = img.shape[1] / g["w"]
        fa = _fine_area(pre, post, None, ((x - g["x"]) * s, (y - g["y"]) * s), s)
        return 0.0 if fa is None else fa          # 比不了 = 0(原来 inf 当成「变了」)
    except Exception:   # noqa: BLE001
        return 0.0


def _nopress_settle(app, nop, r, x, y):
    """后台点了不支持按下的按钮、判没生效:控件 / 焦点变了或点击处附近变了 → delivered;都没有 → unverified(不借鼠标重点)。"""
    a, b = nop["state"], _ctl_snapshot(app, nop["el"])
    what = None
    for k, desc in (("value", "控件自己的值变了"), ("selected", "控件自己的值变了"), ("expanded", "控件自己的值变了"),
                    ("win", "换了窗口"), ("focus", "光标换了地方")):
        if a.get(k) is not None and b.get(k) is not None and a[k] != b[k]:
            what = desc
            break
    post = r.get("png")
    if not what and nop.get("pre") and post and os.path.exists(post) and _local_change(app, nop["pre"], post, x, y) >= FINE_TAP_PT2:
        what = NOPRESS_LOCAL
    if nop.get("pre"):
        try:
            os.remove(nop["pre"])         # 每次的新文件用完就删
        except OSError:
            pass
    if what:
        r.update(outcome="delivered", note=NOPRESS_DONE.format(what=what))
        if r.get("tried"):
            r["tried"][-1] = (r["tried"][-1][0], "delivered")
        return r
    _press_no_change[nop["key"]] = time.time()
    r.update(outcome="unverified", note=NOPRESS_NO_CHANGE)
    return r


_HIT = threading.local()


def _hit_label(e, app, target):
    """按到的是哪个控件,写进结果(hit)。把清单里的 14(减号)当成「4」按,SeeU 照清单按对了,
    但结果里只有坐标,AI 看不出读错 → 回显控件种类和名字(按编号的带上编号),AI 当场能发现。名字最多 40 字。"""
    n = int(target) if isinstance(target, int) or (isinstance(target, str) and target.isdigit()) else None
    if e:
        role = (e.get("role") or "")[2:] or "?"
        name = " ".join(t for t in (e.get("title"), e.get("desc")) if t) or (e.get("value") or "")
    elif n is not None:
        it = next((i for i in (_last.get(app) or []) if i["id"] == n), None)
        if not it:
            return None
        role, name = "text", it.get("text") or ""
    else:
        return None
    name = " ".join(str(name).split())[:40]
    return (f'{role} "{name}"' if name else role) + (f" (#{n})" if n is not None else "")


def _dl_acquire(dl, app):
    """拿桌面锁借真鼠标。借的是镜像 / BlueStacks 这类设备时在锁上写明 device(别的项目看锁就知道占的是哪台)。"""
    dev = None
    try:
        if _is_canvas(app):
            dev = bg.split_target(app)[0]
    except Exception:   # noqa: BLE001
        dev = None
    if dev:
        return dl.acquire(PROJECT, f"SeeU 真鼠标:{app}", attended=True, device=dev)
    return dl.acquire(PROJECT, f"SeeU 真鼠标:{app}", attended=True)


def _with_hit(fn):
    import functools

    @functools.wraps(fn)            # 要带上原签名,sched.scheduled 靠签名取第一个参数当 App 名(不带就成了整个元组)
    def wrap(*a, **k):
        _HIT.v = None
        r = fn(*a, **k)
        h = getattr(_HIT, "v", None)
        if h and isinstance(r, dict) and r.get("outcome") not in ("refused", "failed"):
            r.setdefault("hit", h)
        return r
    return wrap


SELECT_READBACK_S = 1.0      # 写完立刻读回可能还是旧值
SELECT_SETTLE_S = 0.2        # 有的程序过一会儿自己把选区改回去:隔这么久再读一次


def select_text(app, target, text, nth=None):
    """在输入框里选中其中一段字(后台,不借鼠标)。target = 输入框的编号 / 名字;text 要一字不差;有好几处时 nth = 第几处(从 1 数)。"""
    from seeu import safety, web
    from seeu.common import pick_text as pt
    if web.is_browser(web.canon(app)) or web.is_cdp(app):
        return pt.failed(pt.NO_WEB, "bad_args")
    ref = _host_refused(app)
    if ref:
        return ref
    if _is_canvas(app):
        return pt.failed(pt.NO_READ)
    try:
        x, y, e = _resolve(app, target)
    except Stale as ex:
        return pt.failed(str(ex), "stale")
    if e is None or e.get("role") not in ax.TEXT_ROLES:
        return pt.failed(pt.NOT_FIELD, "bad_target")
    el = e["el"]
    try:
        ax.check_safe(e, typing=True)         # 密码框、验证码框、窗口上弹着对话框
    except ax.AXRefused as ex:
        return dict(outcome="refused", route=pt.ROUTE, tried=[(pt.ROUTE, f"refused:{ex}")], png=None, reason=str(ex))
    try:
        ed = _is_editor_app(_pid(app))
    except Exception:   # noqa: BLE001
        ed = False
    if _looks_terminal(el, editor=ed):        # 编辑器里嵌着的终端不碰(同 type_covered)
        return dict(outcome="refused", route=pt.ROUTE, tried=[(pt.ROUTE, "refused:terminal")], png=None, reason=TERMINAL_FOCUS)
    val = ax.attr(el, "AXValue")
    if not pt.readable(val):
        return pt.failed(pt.NO_READ)
    try:
        s, t = pt.locate(val, text, nth)
    except pt.Pick as ex:
        return pt.failed(str(ex), ex.code)
    want = (_utf16_len(val[:s]), _utf16_len(val[s:t]))
    _shown_at(app, x, y)
    try:
        ax._focus(app, e)                     # 先让它所在的窗口成为这个 App 的焦点窗口(不抢前台),接着的打字 / 快捷键才落在这里
    except Exception:   # noqa: BLE001
        pass
    try:
        ax.set_attr(el, "AXFocused", True)
    except Exception:   # noqa: BLE001 —— 有的控件不让设;下面照样核焦点
        pass

    def got():
        r = ax._axvalue(ax.attr(el, "AXSelectedTextRange"), ["location", "length"])
        return (int(r[0]), int(r[1])) if r else None
    try:
        ax.set_attr(el, "AXSelectedTextRange", ax._AX["AXValueCreate"](ax.kAXValueCFRangeType, want))
        t0 = time.time()
        while got() != want:
            if time.time() - t0 > SELECT_READBACK_S:
                return pt.failed(pt.NO_TAKE, touched=True)
            time.sleep(0.05)
        time.sleep(SELECT_SETTLE_S)
        if got() != want:
            return pt.failed(pt.NO_TAKE, touched=True)
    except Exception:   # noqa: BLE001
        return pt.failed(pt.NO_TAKE, touched=True)
    if ax.attr(el, "AXValue") != val:         # 选的这一下里框里的字变了(用户在改):位置对不上
        return pt.failed(pt.CHANGED, touched=True)
    picked = ax.attr(el, "AXSelectedText")    # 位置对得上还不够:有的网页壳 App 选区和整段字不是同一套数法
    if isinstance(picked, str) and picked and not pt.same(picked, val[s:t]):
        return pt.failed(pt.NO_TAKE, touched=True)
    return pt.done(_is_focused(app, el), (x, y), note=None if picked else pt.NO_CONTENT)


def _is_focused(app, el):
    """键盘焦点是不是就在这个控件(读不到算不是)。"""
    try:
        f = ax.attr(ax.app_element(_pid(app))[0], "AXFocusedUIElement")
        return f is not None and (f == el or (ax.attr(f, "AXRole") == ax.attr(el, "AXRole") and ax.frame(f) is not None
                                              and ax.frame(f) == ax.frame(el)))
    except Exception:   # noqa: BLE001
        return False


def _shown_at(app, x, y):
    """代理光标挪到那里(只是显示)。"""
    try:
        _cursor(app, "click", x, y)
    except Exception:   # noqa: BLE001
        pass


def type_covered(app, target, text, enter=False):
    """往被同 App 另一个窗口盖着的输入框里写字(tap 报了 code=covered_field 之后由 seeu_type 调)。
    按键会落进上面那个窗口的焦点,所以不按键:能写 AXSelectedText 就插在框里现在的光标处(保留格式、撤销);
    单行框只能写 AXValue 时接在末尾。写完读回 AXValue 核对。回车要按键,不按。"""
    from seeu import safety, web
    if web.is_browser(app) or web.is_cdp(app):    # 网页另有一套(按网页编号、核实);这里只管原生输入框
        return dict(outcome="failed", route=None, tried=[], png=None, reason="网页里打字走 seeu_type 的网页那条路,这里不写")
    try:
        safety.check_text(text, app=app)       # M28:sudo 只在能执行命令的 App 里拦
        safety.check_app(app)
    except safety.Refused as ex:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
    if _run.palette_hit(_run_family(app), text):
        return _run_refused()
    try:
        _x, _y, e = _resolve(app, target)
    except Stale as ex:
        return dict(outcome="failed", route=None, tried=[], png=None, code="stale", reason=str(ex))
    if e is None or not e.get("covered") or e.get("role") not in ax.TEXT_ROLES:
        return dict(outcome="failed", route=None, tried=[], png=None, code="stale", reason=COVERED_GONE)
    el, route = e["el"], "辅助功能写入"
    try:
        ax.check_safe(e, typing=True)         # 密码框、系统密码状态、窗口上弹着对话框都不写
    except ax.AXRefused as ex:
        return dict(outcome="refused", route=route, tried=[(route, f"refused:{ex}")], png=None, reason=str(ex))
    try:
        ed = _is_editor_app(_pid(app))
    except Exception:   # noqa: BLE001
        ed = False
    if _looks_terminal(el, editor=ed):        # 内嵌终端的输入框也不写(通用 terminal class 只在编辑器里认)
        return dict(outcome="refused", route=route, tried=[(route, "refused:terminal")], png=None, reason=TERMINAL_FOCUS)
    raw = ax.attr(el, "AXValue")
    v0 = raw if isinstance(raw, str) else ""
    sel = _range(ax.attr(el, "AXSelectedTextRange"))
    if sel and sel[1] > 0:                    # 普通打字先点框会把选区收掉;这里不点,写 AXSelectedText 会把选中的字换掉
        return dict(outcome="failed", route=route, tried=[(route, "error:框里有选中的字")], png=None, reason=COVERED_HAS_SEL)
    appended = False
    try:
        if ax.settable(el, "AXSelectedText"):
            ax.set_attr(el, "AXSelectedText", text)
        elif ax.settable(el, "AXValue") and e["role"] != "AXTextArea" and isinstance(raw, str):
            # 多行框整段改写会丢格式,不走;原值读不出来也不走(会把框里原有的字整个换掉)
            ax.set_attr(el, "AXValue", v0 + text)
            appended = True
        else:
            return dict(outcome="failed", route=route, tried=[(route, "error:不支持写入")], png=None, reason=COVERED_NO_WRITE)
    except ax.AXError as ex:
        return dict(outcome="failed", route=route, tried=[(route, f"error:{ex}")], png=None, reason=COVERED_NO_WRITE)
    want = text.replace("\r\n", "\n").replace("\r", "\n")
    ok = False
    for _ in range(10):
        time.sleep(0.05)
        v1 = ax.attr(el, "AXValue")
        v1 = v1.replace("\r\n", "\n").replace("\r", "\n") if isinstance(v1, str) else ""
        # 比出现次数(框里原来就有同样的字也不误判);单行框会吞掉换行
        if v1 != v0 and any(w and v1.count(w) > v0.replace("\r\n", "\n").count(w) for w in (want, want.replace("\n", ""))):
            ok = True
            break
    r = dict(outcome="delivered" if ok else "unverified", route=route, tried=[(route, "delivered" if ok else "unverified")],
             png=None, note=(COVERED_APPENDED_NOTE if appended else COVERED_TYPED_NOTE) if ok else COVERED_TYPED_UNSURE)
    if enter:
        r["enter"] = "skipped"
        r["note"] += "; " + COVERED_ENTER_SKIPPED
    return r


def _covered_press(app, e, x, y, rx, ry):
    """按编号点的控件被同 App 另一个窗口盖着(_still_there 记了 covered):只用辅助功能直接按它。
    不退回按位置的后台点击 / 借鼠标:那个位置最上面是另一个窗口,点下去落在它上面。"""
    if not ("AXPress" in e["actions"] or "AXPick" in e["actions"]):
        return dict(outcome="failed", route=None, tried=[], png=None, reason=COVERED_NO_PRESS)
    r = _ladder(app, [("辅助功能按下", lambda: _press_seen(app, e))], expect_factory=_fine_expect(app, (rx, ry)))
    r["xy"] = (round(x), round(y))
    if e.get("role") in ax.TEXT_ROLES:
        r["covered_text"] = True              # 按下的是被盖着的输入框(下拉框):seeu_type 接着要走 type_covered,不能按键
    if r["outcome"] == "ineffective":         # 没有别的路可换:按了但画面没变,报 unverified 让 AI 先看
        r.update(outcome="unverified", note=COVERED_PRESS_NOTE)
    elif r["outcome"] == "failed":
        r["reason"] = COVERED_PRESS_FAILED
    return r


_NOP_TMP = threading.local()        # 这次 tap 拍的「点前」临时图,tap 结束一律删(不管走哪条路返回)


@_with_hit
def tap(app, target, real=True, allow=None):
    _NOP_TMP.files = []
    try:
        return _tap(app, target, real, allow)
    finally:
        for f in getattr(_NOP_TMP, "files", None) or []:
            try:
                os.remove(f)
            except OSError:
                pass
        _NOP_TMP.files = []


def _tap(app, target, real=True, allow=None):
    from seeu import web
    app = web.canon(app)
    if web.is_browser(app) or web.is_cdp(app):     # 浏览器 / SeeU 专用那份网页壳 App:按网页里的编号/名字点,见 seeu/web
        return web.tap(app, target)
    ref = _host_refused(app)
    if ref:
        return ref
    x, y, e = _resolve(app, target)
    if e is None:                 # 按截图位置点(不是控件):Chrome / Electron 窗口看不见时截图是旧的,不点
        bad = _stale_pixel(app)
        if bad:
            return bad
        if not _is_canvas(app):
            e = _button_at(app, x, y)       # 点的正好是按钮 → 按这个按钮
    _HIT.v = _hit_label(e, app, target)
    blocked = _tap_secret_block(app, e, x, y)      # 点「粘贴」按钮 / 右键菜单里的粘贴项 = 粘贴,光标在密码框里就不点
    if blocked:
        return blocked
    blocked = _tap_danger_block(e, app, x, y)       # 叫「清倒废纸篓 / 关机 / 注销」的按钮、菜单项也不点(原来只有 menu() 查)
    if blocked:
        return blocked
    rx, ry = _rel(app, x, y)   # 窗口被挪了也点得准:每条路动手前按窗口当时位置重算
    if e is not None and e.get("clipped"):     # 滚出可视区、能直接按的控件:只用辅助功能按,不按位置点
        r = _ladder(app, [("辅助功能按下", lambda: _press_seen(app, e))], expect_factory=_fine_expect(app, (rx, ry)))
        r["xy"] = (round(x), round(y))
        if r["outcome"] == "ineffective":
            r.update(outcome="unverified", note=CLIPPED_PRESS_NOTE)
        elif r["outcome"] == "failed":
            r["reason"] = CLIPPED_PRESS_FAILED
        return r
    if e is not None and e.get("covered"):
        if e.get("role") in ax.TEXT_ROLES and not ("AXPress" in e["actions"] or "AXPick" in e["actions"]):
            # 输入框没法「按下」:告诉调用方改走 type_covered(seeu_type 带 target 会自动走);能按下的(下拉框)照旧按
            return dict(outcome="failed", route=None, tried=[], png=None, code="covered_field", reason=COVERED_FIELD,
                        xy=(round(x), round(y)))
        return _covered_press(app, e, x, y, rx, ry)
    steps, pre_tried = [], []
    can_press = e is not None and ("AXPress" in e["actions"] or "AXPick" in e["actions"])
    # 刚按过、回的是 -25205、核实不到 → 这么久之内 AI 再点同一个 = 看过确实没生效,换别的路(时限同 NOPRESS_RETRY_S:AI 看图要想一会儿)
    odd_key = (app, "odd", tuple(round(v) for v in ((e or {}).get("frame") or (x, y))))
    odd_again = time.time() - _press_no_change.get(odd_key, 0) <= NOPRESS_RETRY_S
    if can_press and e.get("role") in PIXEL_PRESS_ROLES and not _is_canvas(app):
        key = (app, tuple(round(v) for v in (e.get("frame") or (x, y))))
        if not odd_again and time.time() - _press_no_change.get(key, 0) > PRESS_RETRY_S:
            pwin = ax.attr(e.get("el"), "AXWindow") if e.get("el") is not None else None
            texts0 = _win_texts(app, pwin)
            if texts0 is not None:                # 隔一下再取一次:自己在变的(时钟、计时、进度)不拿来核实
                time.sleep(MOTION_GAP_S)
                if _win_texts(app, pwin) != texts0:
                    texts0 = None
            _EARLY.f = (lambda: _texts_changed(app, texts0, pwin)) if texts0 else None
            try:
                r0 = _ladder(app, [("辅助功能按下", lambda: _press_seen(app, e))], expect_factory=_fine_expect(app, (rx, ry)))
            finally:
                _EARLY.f = None
            r0["xy"] = (round(x), round(y))
            odd = r0.pop("odd", None)
            if odd:
                _press_no_change[odd_key] = time.time()
            if odd or r0["outcome"] == "ineffective":
                _press_no_change[key] = time.time()
                r0.update(outcome="unverified", note=PRESS_NO_CHANGE)
                return r0
            if r0["outcome"] != "failed":
                return r0
            pre_tried = r0["tried"]           # 按不了(控件没了 / 不支持)→ 照老路按位置点
        can_press = False                     # 刚按过、AI 看了说没生效 → 这次不再按控件,换后台点击 / 借鼠标
    if can_press and not odd_again:      # 刚按过、回的是 -25205、AI 看了说没生效 → 换别的路
        steps.append(("辅助功能按下", lambda: _press_seen(app, e)))
    nobg = _no_bg_click(app)
    if not nobg:
        steps.append(("后台点击", lambda: _shown(app, "click", rx, ry, lambda x, y: bg.tap(app, x, y))))
    if not nobg and _is_canvas(app) and isinstance(target, str) and not target.isdigit():
        # 镜像主屏的 App 名字点不进,要点字上方的图标(「Settings」:点字没反应,上移 30 点就进了)
        steps.append(("后台点击(字上方图标)",
                      lambda: _shown(app, "click", rx, ry - ICON_ABOVE_LABEL, lambda x, y: bg.tap(app, x, y))))
    factory = _fine_expect(app, (rx, ry))     # 镜像、模拟器读不到控件,光标、高亮这种小变化靠看点击处附近
    # 不支持直接按下的按钮(没有 AXPress)只能后台点;点完画面变化太小会被判没生效、再借真鼠标点一次 = 按了两下。
    #   先记下它和焦点的状态、拍一张,没生效时先比这些;还拿不准就报 unverified,不借鼠标重点(同一个按钮 AI 看过再点才走老路)
    nop = None if nobg else _nopress_prepare(app, e, x, y)   # 没后台点过就没有「点了但没变」可比
    # 跟下面「判没生效后再看光标」同一条判断,只是提前看(等满了结论也一样)。点之前光标就已经在那个框里时,
    #   只认点的位置正好在框里面(不留 6 点边距),免得点框边上的「发送」小图标没点着也算成
    _EARLY.f = (lambda: _focus_at(app, x, y, pad=0)) if _focus_at(app, x, y) else (lambda: _focus_at(app, x, y))
    try:
        r = _ladder(app, steps, expect_factory=factory) if steps else \
            dict(outcome="ineffective", route=None, tried=[], png=None, note=NO_BG_CLICK_NOTE,
                 not_clicked=True)      # 什么都没点(调用方别当成「点过了」接着打字)
    finally:
        _EARLY.f = None
    r["xy"] = (round(x), round(y))
    if r.pop("odd", None):
        _press_no_change[odd_key] = time.time()
    if pre_tried:
        r["tried"] = pre_tried + r["tried"]
    # 后台那几条路全部「出错」(私有接口失效时 bgclick 抛错)原来直接报 failed,不借真鼠标,
    # 跟「私有接口只当加速层、失效有退路」不符 → 出错跟没生效一样往下走。
    #   「那个位置没有窗口」(按编号点了滚出窗口的控件)、隐身浏览器被叫出来,不算接口失效:借真鼠标也点不到,只会白抢一次前台。
    broke = (r["outcome"] == "failed" and r["tried"] and all(str(t[1]).startswith("error:") for t in r["tried"])
             and not any(k in str(t[1]) for t in r["tried"] for k in ("没有窗口", "叫出来")))
    if r["outcome"] != "ineffective" and not broke:
        return r
    # 一下都没点时(不后台点击的 App、又按不了)只认点的位置正好在光标所在的框里面,不留 6 点边距
    if not broke and ((_focus_at(app, x, y, pad=0) if r.get("not_clicked") else _focus_at(app, x, y)) or _shell_focus_at(app, x, y)):
        r.update(outcome="delivered", note=FOCUS_IN_NOTE)
        r.pop("not_clicked", None)
        return r
    if not broke and nop is not None:
        return _nopress_settle(app, nop, r, x, y)
    if not real:
        return r
    if nobg and not steps and real_mode() == "off" and not real_allowed(allow):
        r.update(outcome="failed", reason=NO_BG_CLICK_NOTE + ";按设置也不借用户的鼠标(借用鼠标 = 关),这一步请用户自己点,"
                 "或改设置:python3 -m seeu 设置 借用鼠标 问我")
        r.setdefault("code", REAL_OFF)
        return r
    if real_allowed(allow):
        def real_tap(ig):
            ax_, ay_ = _abs(app, rx, ry)
            _cursor(app, "click", ax_, ay_, mode="real", force=True)
            from seeu import safety
            safety.check_point(ax_, ay_)      # 位置盖着 SeeU 自己的浮标(没让路)就不点
            # 点的位置就在 AI 看过的对话框 / 表单里面 = AI 明确要点它 → 不按「弹着对话框」拦(_in_modal 的四条);
            #   别的照旧拦。放过的,点下去前再核一次(让路可能等了几秒)
            inside = _has_modal(app) and _in_modal(app, [(ax_, ay_)], e)

            def do():
                if inside:
                    _modal_recheck(app, [(ax_, ay_)], e)
                    _seen_modals.pop(app, None)     # 往弹窗里点过一次就作废:同样大小的下一个弹窗要 AI 再看一次才算看过
                mi.qtap(ax_, ay_)
            ig.guarded(ax_, ay_, ax.local_name(bg.split_target(app)[0]), do=do, check_modal=not inside)
        r2 = _ladder(app, [("真鼠标", _real_mouse(app, real_tap, modal=lambda: ([_abs(app, rx, ry)], e)))],
                     expect_factory=factory)
        r2["tried"] = r["tried"] + r2["tried"]
        r2["xy"] = r["xy"]
        _busy_after_bg(r, r2)
        # 借真鼠标点进输入框画面也不变 → 光标进去了就算点成(原来报 ineffective,AI 会再点一遍)
        if r2["outcome"] == "ineffective" and (_focus_at(app, x, y) or _shell_focus_at(app, x, y)):
            r2.update(outcome="delivered", note=FOCUS_IN_NOTE)
            if r2.get("code") == "busy_after_try":    # 已经点成了:摘掉「先看一眼再决定」那个标签,免得成功和提醒混在一起
                r2.pop("code")
        return r2
    if real_mode() == "ask":
        return _ask_user(r, "ask.tap", app)
    r["reason"] = NO_REAL_NOTE
    r.setdefault("code", REAL_OFF)
    return r


CTX_NATIVE_OK = "右键菜单出来了;先 see 一次,再按新编号点菜单项"
CTX_NATIVE_NONE = "这个控件没有右键菜单(辅助功能打不开);要找的操作可能在菜单栏(seeu_menu)或「更多」按钮里"
CTX_NATIVE_NO = "发了右键,没看到菜单;先 see 看一眼,别再重复右键"


def context_at(app, x, y, item=None):
    """本地 App 里按屏幕位置右键(没有编号的,如微信);item = 顺手点菜单里的哪一项。见 popup.py。"""
    from seeu import popup, web
    app = web.canon(app)
    if web.is_browser(app) or web.is_cdp(app) or _is_canvas(app):
        return dict(outcome="ineffective", route=None, tried=[], png=None, code="bad_args", reason=popup.NOT_HERE)
    ref = _host_refused(app) or _stale_pixel(app)
    if ref:
        return ref
    if _no_bg_click(app):
        return dict(outcome="failed", route=None, tried=[], png=None, reason=NO_BG_CLICK_NOTE + ",右键也不做;这一步请用户自己来")
    return popup.run(app, float(x), float(y), item)


def paste_block(app, at=None):
    """右键菜单里点「粘贴」前查:光标(或要右键的那一点 at)在密码框 / 验证码框 / 内置终端里 → refused 结果,否则 None。
    右键会把光标带到那一点上,所以右键之前就要看那一点是什么。"""
    if _focus_terminal(app):
        return dict(outcome="refused", route=None, tried=[], png=None, reason=TERMINAL_FOCUS)
    r = _secret_block(app, "粘贴")
    if r or at is None:
        return r
    try:
        pid = _pid(app)
        el = ax.element_at(ax.app_element(pid)[0], *at)
        if el is None:
            return None
        kind = ax.secret_kind(*(ax.attr(el, k) for k in ("AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXPlaceholderValue", "AXHelp")))
        if kind:
            return dict(outcome="refused", route=None, tried=[], png=None, reason=f"光标在{kind}里,SeeU 不往里粘贴(这一步请你自己来)")
        if _looks_terminal(el, editor=_is_editor_app(pid)):
            return dict(outcome="refused", route=None, tried=[], png=None, reason=TERMINAL_FOCUS)
    except Exception:   # noqa: BLE001 —— 读不到控件(微信这类自己画的):跟打字一样查不了
        pass
    return None


def context(app, target):
    """右键(打开右键菜单)。浏览器 → 网页自己的右键菜单(web.context);本地 App → 控件支持辅助功能
    「打开菜单」(AXShowMenu)才做,全程后台、不动鼠标;不支持的照实说(不借鼠标右键:菜单弹出来要用户收拾)。"""
    from seeu import web
    app = web.canon(app)
    if web.is_browser(app) or web.is_cdp(app):
        return web.context(app, target)
    ref = _host_refused(app)
    if ref:
        return ref
    x, y, e = _resolve(app, target)
    if e is None or "AXShowMenu" not in (e.get("actions") or []) or e.get("el") is None:
        return dict(outcome="ineffective", route=None, tried=[], png=None, reason=CTX_NATIVE_NONE, xy=(round(x), round(y)))
    try:
        before = [i for i in ax.elements(app, include_menu=False) if i.get("role") == "AXMenuItem"]
    except Exception:   # noqa: BLE001
        before = []
    try:
        ax.perform(e["el"], "AXShowMenu")
    except Exception as ex:   # noqa: BLE001
        return dict(outcome="failed", route="辅助功能打开菜单", tried=[("辅助功能打开菜单", f"error: {ex}")], png=None,
                    reason=f"打开右键菜单出错:{ex}", xy=(round(x), round(y)))
    ok = _menu_open(app, before)
    r = dict(outcome="delivered" if ok else "unverified", route="辅助功能打开菜单",
             tried=[("辅助功能打开菜单", "delivered" if ok else "unverified")], png=None, xy=(round(x), round(y)))
    if ok:
        r["note"] = CTX_NATIVE_OK
    else:
        r["reason"] = CTX_NATIVE_NO
    return r


@_with_hit
def long_press(app, target, ms=1000):
    from seeu import web
    app = web.canon(app)
    if web.is_browser(app):
        # 浏览器上的长按原来直接走下面的原生路线,按屏幕位置能对名单外的页面
        # (含 SeeU 专用的隐身 Chrome)发后台点击,也点得到工具栏上的插件图标(「允许这个网站」= AI 替自己批准)。
        # 网页层的点击本来就只收编号、不收坐标(tap 给坐标会报找不到),长按跟它对齐:浏览器里一律不做。
        # 按编号长按浏览器原来是 KeyError(网页清单里没有屏幕位置),现在也是这句。
        return dict(outcome="refused", route=None, tried=[], png=None,
                    reason="浏览器里不能长按(长按是按屏幕位置点,会绕开网页的允许名单);点网页上的东西用 tap,按编号")
    ref = _host_refused(app)
    if ref:
        return ref
    x, y, e = _resolve(app, target)
    _HIT.v = _hit_label(e, app, target)
    if e is not None and e.get("covered"):        # 被同 App 另一个窗口盖着:长按只能按位置,会按进上面那个窗口
        return dict(outcome="failed", route=None, tried=[], png=None, reason=COVERED_LONG_PRESS)
    if e is not None and e.get("clipped"):        # 滚出可视区:长按只能按位置,会按到别的东西
        return dict(outcome="failed", route=None, tried=[], png=None, code="stale",
                    reason=CLIPPED_STALE.format(n=target, text=(e.get("title") or e.get("desc") or "")[:20]))
    if e is None:                 # 同 tap
        bad = _stale_pixel(app)
        if bad:
            return bad
    blocked = _tap_secret_block(app, e, x, y)      # 长按 50 毫秒就是一次点击,跟 tap 查同一条
    if blocked:
        return blocked
    blocked = _tap_danger_block(e, app, x, y)       # 同 tap
    if blocked:
        return blocked
    rx, ry = _rel(app, x, y)
    if _no_bg_click(app):          # 同 tap,这些 App 不后台长按
        return dict(outcome="failed", route=None, tried=[], png=None, reason=NO_BG_CLICK_NOTE + ",长按也不做;这一步请用户自己来")
    return _ladder(app, [("后台长按", lambda: _shown(app, "click", rx, ry,
                                                  lambda x, y: bg.long_press(app, x, y, ms=ms)))])


def _center(app):
    g = _geo(app)
    return g["x"] + g["w"] / 2, g["y"] + g["h"] * 0.55


def scroll(app, dy=0, dx=0, at=None, safe=None):
    """dy 负 = 往下翻;dx 负 = 往左翻页(镜像主屏)。🔴 镜像主屏上竖向往下滚会打开 Spotlight。
    safe=(x,y)(屏幕点,同 at 的坐标):点过之后第一次滚会先补一下小拖动,默认落在滚动点上(对列表 = 一次点击,可能误点任务行);
    给一个面板里没有可点东西的空白点,补拖动就落那里(弹出面板里误点了任务行)。"""
    rx, ry = _rel(app, *(at if at else _center(app)))
    return _ladder(app, [("后台滚动", lambda: _shown(app, "move", rx, ry, lambda x, y: bg.scroll(app, x, y, dy, dx, prime_at=safe)))])


def type(app, text, enter=False, fallback=True, allow=None):
    """往 App 当前的输入焦点里打字(细节见 _type)。没有 target 参数:要先对准某个输入框,
    先 tap(app, 编号或屏幕点, real=False) 点进去再调本函数(MCP 的 seeu_type 带 target 时就是这个顺序)。
    「画面上有密码类字样」的提醒放在这里加,_type 里哪条路先 return 都带得上。"""
    if _run.palette_hit(_run_family(app), text):        # 往编辑器命令面板里打运行 / 调试 / 任务 / 终端类命令名
        return _run_refused()
    box = {}
    r = _type(app, text, enter, fallback, allow, box)
    scr = box.get("scr")
    if scr and isinstance(r, dict) and r.get("outcome") != "refused":
        r["note"] = ((r.get("note") or "") + ";" + SCREEN_SECRET_NOTE.format(line=scr[1])).lstrip(";")
    return r


def _after_bg_set(r, got, enter):
    """把 redo_check 的结论写进结果;"no"(真没进,照旧往下走)返回 False。"""
    st, why = got
    if st == "no":
        return False
    if st == "in":
        r.update(outcome="delivered", note=why)
    else:
        r.update(code="busy_after_try", reason=why)
        if enter:
            r["enter"] = "skipped"
    return True


def _type(app, text, enter=False, fallback=True, allow=None, box=None):
    """先后台打字;画面没变就走 SeeU 兜底:拿桌面锁 → 让路 → 把目标切到前台打 → 还原前台。
    fallback=False 只走后台(调用方自己有退路、不想被抢前台时用)。都不行报 ineffective,交给项目自己的办法。
    🔴 后台那次如果其实打进去了但画面没变(核实不到),兜底会再打一遍,看到重复字就是这种情况。"""
    from seeu import web as _web
    app = _web.canon(app)
    from seeu_lib import input_guard as ig
    from seeu import safety
    pid = ig.secure_input_pid()
    if pid:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=_secure_input_why(pid))
    try:
        safety.check_text(text, app=app)       # (M28)
    except safety.Refused as ex:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
    h = _cdp_handle(app)
    # 有 SeeU 专用那份(调试端口)在跑时不走辅助功能这一查 —— 按名字找到的多半是用户自己那份同名浏览器,
    # 查的不是要打字的那个进程(还会给用户那份开网页结构开关、白等);专用那份由 cdp._chrome_guard 把关。
    kind = None if h else _focus_secret(app)
    if kind:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=f"光标在{kind}里,SeeU 不往里打字(这一步请你自己来)")
    tid = None
    if h:
        try:
            tid = _cdp_tab_for(h, app)          # 写了「窗口标题」就打进那个窗口(页面)
        except ax.AXRetry as ex:
            return dict(outcome=ex.outcome, route="调试端口", tried=[], png=None, reason=str(ex), code=ex.code)
        except Exception:   # noqa: BLE001 —— 列不出页面:交给 cdp.type 自己报
            tid = None
    if (_cdp_terminal(h, tid) if h else _focus_terminal(app)):     # 编辑器内置终端
        return dict(outcome="refused", route=None, tried=[], png=None, reason=TERMINAL_FOCUS)
    if not h:
        sb = _secret_block(app, "打字") if _is_browser_app(app) else None    # 密码框先报,再查名单(同 press)
        if sb:
            return sb
        blk = _browser_allow_block(app)          # 原生浏览器路线打字也查当前标签页在不在允许名单(同 press)
        if blk:
            return blk
    scr = None if h else _shell_screen_secret(app)
    if box is not None:
        box["scr"] = scr
    if scr and scr[0] == "block":
        return dict(outcome="refused", route=None, tried=[], png=None, reason=SCREEN_SECRET.format(line=scr[1], what="打字"))
    if h:                               # SeeU 专用那份(调试端口)藏着打,回车也走它
        from seeu import cdp
        r = cdp.type(h, text, tab=tid)
        # 这条路是例外:cdp.type 直接把字交给页面、恒返回 unverified,所以 unverified 也按回车(下面普通那条路只在 delivered 时按)
        if enter and r.get("code"):          # 字发出去了、没等到回话:不知道进去多少,别接着按回车
            r["enter"] = "skipped"
        elif enter and r["outcome"] in ("delivered", "unverified"):
            time.sleep(0.3)
            from seeu import web as _we
            _we.enter_result(r, lambda: cdp.key(h, "enter", tab=tid))
        return r
    _watch(app)
    tail = _tail(text)
    factory = _text_changed_factory(app)
    # 🔴 回车一律单独按:先只打字、核实打进去了,再按一次回车。
    #   Codex:打字+回车一起核实,发出后框空了 → 判没生效 → 兜底再打 → 重复发送。
    #   Codex:空格后面的字全丢了,截图有变化就报成功,回车照按 → 差点把半句话发出去。
    from seeu import web
    browser = web.is_browser(app)
    shell = ocr_check = False
    if not browser and not _is_canvas(app):
        try:
            shell = bool(_chromium(_pid(app)))
        except Exception:   # noqa: BLE001
            shell = False
    if shell and not (_focused_text(app) or ""):
        # 网页壳 App(VS Code 编辑区)的框读出来一直是空的 / 读不到,「框里文字变没变」永远没变;整窗截图一行字又不到 0.1%
        #   → 打进去了也报 ineffective,还会借键盘再打一遍(叠字)。改成认字比结尾那几个字打字前后出现了几次
        factory = _ocr_count_factory(app, text)
        ocr_check = True
    wcheck = _focus_window_check(app)
    wst = {"t": None, "lock": 0.0}     # 拿锁等了多久、拿到锁的时刻(判断有没有真等过)
    bt = {}                             # 真等过时动手前重读的「打字前」框里文字

    def _check(pid):
        if wcheck:
            wcheck(pid)
        # 开头那次查密码框之后还要等锁(最多 10 秒)、等用户停手,焦点可能已经挪进密码框;Safari 在后台没有系统密码状态兜底
        k = _focus_secret(app, pid)
        if k:
            raise ax.AXRefused(f"光标在{k}里,SeeU 不往里打字(这一步请你自己来)")
        if _focus_terminal(app, pid):           # 等的这段时间焦点挪进了内置终端
            raise ax.AXRefused(TERMINAL_FOCUS)
        # 网页壳 App 读不到光标时,开头靠认字看有没有弹密码框;等锁 / 等用户停手期间新弹出来的也要再认一次
        # 只有真等过(排队拿锁、等用户停手)才重认;没等过用开头那次的结果(原来每次打字前都多认一次字)
        waited = wst["lock"] > TYPE_WAITED_S or (wst["t"] is not None and time.time() - wst["t"] > TYPE_PREP_WAITED_S)
        scr2 = _shell_screen_secret(app, pid, max_age=RECHECK_MAX_AGE_S if waited else None)
        if scr2 and scr2[0] == "block":
            raise ax.AXRefused(SCREEN_SECRET.format(line=scr2[1], what="打字"))
        # 真等过(排队、等用户停手)才在动手前重读一次框里的字,当核对用的「打字前」;
        # 原来只有排队前读的那份,排队期间别的任务 / 用户改过这个框,字序核对会对着旧内容比(只会漏报)
        if waited and "txt" not in bt:
            bt["txt"] = _focused_text(app)

    def _bg_type():
        t = time.time()
        with _TypeLock(app):
            wst["t"] = time.time()
            wst["lock"] = wst["t"] - t
            out = bk.type_to(app, text, enter=False, check=_check)
            wst["sent"] = True
            return out
    def _after_bg():
        """后台那次判没打进、要借真键盘再打(或去问用户)之前核对;后台那步根本没发出去的不用查。"""
        if _is_canvas(app) or not wst.get("sent"):
            return "no", ""
        return redo_check(app, text, before_txt)

    def _before_front():
        st, why = _after_bg()
        if st == "in":
            raise _SelfVerified(why)
        if st == "stop":
            raise ax.AXRetry(why, outcome="ineffective", code="busy_after_try")
    steps = [("后台打字", _bg_type)]
    # 浏览器不走前台兜底——藏着/在后面的窗口截图看不出字变,后台其实打进去了也判"没变",
    # 兜底就把浏览器拉到前台、还会叠出重复字。网页填表按编号用 web.type 才核实得了。
    if fallback and not real_allowed(allow):
        fallback = None                  # None = 本来要兜底,按设置没借(结果里写原因 / 「问我」档交给 AI 去问)
    long_ask = False
    # 只在读不到框里字(改用认字核实)时才不借前台;Slack 这类读得到字的网页壳 App,ineffective 可靠,照旧兜底
    if fallback and not browser and not ocr_check and bg.split_target(app)[0] not in NO_FRONT_TYPING:
        if _borrow.long_type_ask(text, allow, _SESSION_AUTO[0]):
            # v2.0.0 借用鼠标 = 开也一样,要借真键盘打的字超过 100 个先问(Gemini 713 个字占了用户键盘 55 秒)
            fallback, long_ask = None, True
    if fallback and not browser and not ocr_check and bg.split_target(app)[0] not in NO_FRONT_TYPING:
        _ft = lambda ig: _front_type(app, ig, text, False)   # noqa: E731
        _ft._seeu_notice = "keyboard"
        front = _real_mouse(app, _ft, state=lambda: _field_state(app))
        steps.append(("前台打字", lambda: (_before_front(), front())[1]))
    before_txt = _focused_text(app)
    _TYPED_WIN.pop(app, None)
    r = _ladder(app, steps, min_change=0.001, expect_factory=factory)
    if bt.get("txt") is not None:
        before_txt = bt["txt"]
    if enter and r.get("code") == "busy_after_try":
        r.setdefault("enter", "skipped")
    if r.get("outcome") == "unverified" and r.get("note") == STALE_DONE.format(why=DESK_WHY):
        r["note"] += STALE_DESK_EXTRA     # 只在打字时提醒「读不到输入框的字、别急着回车」(原来点 / 滚 / 按键也带上了)
    if ocr_check and r["outcome"] == "ineffective":
        r.update(outcome="unverified", reason="后台打了,但这个 App 的输入框读不到字、画面上也没认出来(可能已经打进去,也可能没点进输入框)。"
                 "先 see 看一眼:字在就别重打;不在就先点一下输入框再打")
    elif browser and r["outcome"] == "ineffective":
        r.update(outcome="unverified", reason="后台打了,但浏览器画面核实不到(可能已经打进去)。"
                 "先 see 看框里的字;网页填表用 seeu.web.type(App, 编号, 文字) 才能核实,别重打")
    elif fallback is None and r["outcome"] == "ineffective" and _after_bg_set(r, _after_bg(), enter):
        if r["outcome"] != "delivered":
            return r
    elif fallback is None and r["outcome"] == "ineffective":
        if long_ask:
            r = _ask_user(r, "ask.type", app)
            if r["outcome"] == "ask_user":
                r.update(reason=_borrow.LONG_TYPE_REASON, code=_borrow.LONG_TYPE_CODE)
            return r
        if real_mode() == "ask":
            return _ask_user(r, "ask.type", app)
        r["reason"] = NO_REAL_NOTE + "(打字落空多半是输入框没聚焦:先点一下输入框再打)"
        r.setdefault("code", REAL_OFF)
    # "动了"不等于打全了:读得到框里文字的直接看,读不到的(网页做的框、镜像画面)截图识字,找最后几个字;
    # 找不到 = 只打进一部分 → 报 partial、不按回车、也不兜底重打(重打会叠出重复字)
    if r["outcome"] == "delivered" and browser and (factory is None or ocr_check) and _fox_frozen(app):
        # 读不到框里的字、只能看画面时:火狐那张画面是旧的,认到、认不到都不算数(别处正好有同样的字也会认到)
        r.update(outcome="unverified", reason=FOX_FROZEN)
    if r["outcome"] == "delivered" and tail:
        if factory is not None and not ocr_check:
            now_txt = _focused_text(app)
            chk = _order_check(text, now_txt, before_txt)
            if chk and chk[0] == "scrambled":
                r.update(outcome="unverified", reason=ORDER_HINT_ENTER if enter else ORDER_HINT)
                if enter:
                    r["enter"] = "skipped"
                return r
            if chk:                 # App 自动纠正了拼写(recieve → receive):字都进去了,照常算 delivered,写明改了什么
                r["note"] = ((r.get("note") or "") + ";" + AUTOCORRECT_NOTE.format(a=chk[1][0], b=chk[1][1])).lstrip(";")
                seen = True
            else:
                seen = _tail_typed(tail, now_txt, before_txt, text)
                if seen and _typed_short(text, now_txt, before_txt):
                    time.sleep(0.4)             # 读回可能慢半拍:隔一下再读一次,还是少才算(这次读不到了也按少算,别照按回车)
                    now_txt = _focused_text(app)
                    if now_txt is None or _typed_short(text, now_txt, before_txt):
                        r.update(outcome="partial", reason=SHORT_HINT_ENTER if enter else SHORT_HINT)
                        return r
        else:
            seen = _ocr_has_tail(app, text)
        if seen is False:
            r.update(outcome="partial", reason=f"画面变了,但没认到最后几个字「{tail}」,可能只打进一部分;没按回车")
            return r
    # 截不到图(App 藏着)= unverified,但读得到输入框文字的可以直接核对结尾 → 对上了算 delivered
    if r["outcome"] == "unverified" and tail and not browser:
        txt = _focused_text(app)        # 要「跟打字前不一样」而且结尾对得上(框里原本就有同样结尾的字不算)
        chk = _order_check(text, txt, before_txt)
        if chk and chk[0] == "scrambled":
            r["reason"] = ORDER_HINT_ENTER if enter else ORDER_HINT     # 截不到图又读到字序乱了:照旧 unverified(下面不按回车)
        elif chk:
            r.update(outcome="delivered", note="截不到图,按输入框里读到的文字核实;" + AUTOCORRECT_NOTE.format(a=chk[1][0], b=chk[1][1]))
        elif txt is not None and txt != before_txt and _tail_typed(tail, txt, before_txt, text) and not _typed_short(text, txt, before_txt):
            r.update(outcome="delivered", note="截不到图,按输入框里读到的文字核实")
    # 🔴 回车只在核实打进去(delivered)时按。原来 unverified 也按,浏览器核实不到、App 藏着截不到图时
    # 可能把半句话发出去,跟上面「核实打进去了再按回车」的规矩相反。
    if enter and r["outcome"] == "delivered":
        from seeu_lib import input_guard as ig
        time.sleep(0.3)
        rec = _TYPED_WIN.get(app)
        pid = rec[0] if rec else _pid(app)      # 打字时的那个进程(打完标题可能变了,再按名字找会找错)
        why = _enter_block(app, pid)
        if not why:
            # 跟 press 一样:回车 = 按下焦点控件 / 默认按钮,是「清倒废纸篓」这类危险按钮就不按
            blk = _key_danger_block(app, "return", pid=pid)
            why = blk["reason"] if blk else None
        if why:
            r["enter"] = "skipped"
            r["reason"] = ((r.get("reason") or "") + ";字打进去了,但没按回车:" + why).lstrip(";")
            return r
        try:
            bk.press(pid, "return")             # 投给目标进程,不抢前台;只按这一次,不核实不重试
        finally:
            ig.note_injected()
        r["enter"] = "sent"
    elif enter and r["outcome"] == "unverified":
        r["enter"] = "skipped"
        if r.get("reason") not in (ORDER_HINT, ORDER_HINT_ENTER):       # 字序乱那句自己已经写了「没按回车」
            r["reason"] = ((r.get("reason") or "") + ";没核实到字打进去,所以没按回车(先 see 看一眼,字在就单独按一次回车)").lstrip(";")
    return r


ORDER_HINT = "打进去了,但读回的字跟要打的顺序对不上(可能有相邻的字对调了)。先 see 看一眼,错了就删掉那段重打"
ORDER_HINT_ENTER = ("打进去了,但读回的字跟要打的顺序对不上(可能有相邻的字对调了);没按回车。先 see 看一眼,"
                    "错了就删掉那段重打")       # 要求了回车时用这句(同 Windows)
AUTOCORRECT_NOTE = "App 自动纠正了拼写: {a} → {b}"


def _spell_ok(word):
    """系统拼写检查:True 拼对、False 拼错、None 查不了(非英文字母、没有 AppKit)。"""
    if not word or not word.isascii() or not word.isalpha():
        return None
    try:
        from AppKit import NSSpellChecker
        return NSSpellChecker.sharedSpellChecker().checkSpellingOfString_startingAt_(word, 0).length == 0
    except Exception:   # noqa: BLE001
        return None


def _spell_fix(word):
    """系统给拼错的词的自动纠正结果(小写);没有 / 查不了 None。①:新词要正是系统给的纠正,
    免得「原词拼错、字序乱了又恰好成了另一个词」(wierd → wired)被当成纠拼写放过去、还按了回车。"""
    try:
        from AppKit import NSSpellChecker
        sc = NSSpellChecker.sharedSpellChecker()
        c = sc.correctionForWordRange_inString_language_inSpellDocumentWithTag_((0, len(word)), word, sc.language(), 0)
        if not c:       # 这个接口时有时无(同一个词先回 receive、后来回空)→ 退到系统的第一个拼写建议
            g = sc.guessesForWordRange_inString_language_inSpellDocumentWithTag_((0, len(word)), word, sc.language(), 0)
            c = g[0] if g else None
        return str(c).lower() if c else None
    except Exception:   # noqa: BLE001
        return None


def _low(s):
    """只留汉字 / 字母 / 数字并逐字转小写;转完变长的字(土耳其 İ)保留原样,免得下标错位(④)。"""
    return "".join((c.lower() if len(c.lower()) == 1 else c) for c in str(s) if c.isalnum())


def _order_check(text, got, before):
    """(照 Windows):读回的输入框文字里,这次新打进去的那段字一个不少、顺序却对不上 →
    ("scrambled", None);其实是 App 自动纠正拼写(相邻字母对调,如 recieve → receive)→ ("autocorrect", (原词, 新词));
    没乱 / 判不了 → None。
    只比汉字 / 字母 / 数字,不分大小写(乱了又被自动首字母大写时也认得出)。新打进去的那段 = 跟打字前相比、
    去掉共同开头和结尾后多出来的部分。原样打对的一定能在读回里找到整段,不会误报;App 改写(字变了)对不上字数,也不报。
    纠拼写:不同的地方都落在要打的同一个词里、原词系统拼写检查说拼错、新词说拼对,才算 App 纠正(
    文本编辑 / 备忘录默认开着自动纠正,原来会被当成字序乱、还拦下回车)。打字前读不到(None)、太短(< 4 个字)不判。"""
    if before is None or got is None:
        return None
    want = _low(text)
    have = _low(got)
    old = _low(before)
    # (照 Windows 那处):要打的那段在读回里比打字前「多出现了一次」才算打对;
    # 原来只看读回里有没有这段 → 框里原本就有同一段字时,新打的对调了也放行、还按了回车
    if len(want) < 4 or have == old or have.count(want) > old.count(want):
        return None
    p = 0
    while p < min(len(old), len(have)) and old[p] == have[p]:
        p += 1
    s = 0
    while s < min(len(old), len(have)) - p and old[-1 - s] == have[-1 - s]:
        s += 1
    seg = have[p:len(have) - s]
    from collections import Counter
    if len(seg) != len(want) or Counter(seg) != Counter(want) or seg == want:
        return None
    diff = [k for k in range(len(want)) if want[k] != seg[k]]
    a = 0
    for isw, run in __import__("itertools").groupby(str(text), key=str.isalnum):
        if not isw:
            continue
        n = len(list(run))
        if a <= diff[0] and diff[-1] < a + n:
            ow, nw = want[a:a + n], seg[a:a + n]
            if _spell_ok(ow) is False and _spell_ok(nw) is True and _spell_fix(ow) == nw:
                return ("autocorrect", (ow, nw))
            break
        a += n
    return ("scrambled", None)


def _order_scrambled(text, got, before):
    """字序乱了(不含 App 自动纠正拼写)→ True。见 _order_check。"""
    c = _order_check(text, got, before)
    return bool(c) and c[0] == "scrambled"


def _grown(old, have):
    """两段字去掉共同开头、共同结尾后,中间那段在 have 里的位置:返回 (共同开头长度, 共同结尾长度)。"""
    p = 0
    while p < min(len(old), len(have)) and old[p] == have[p]:
        p += 1
    s = 0
    while s < min(len(old), len(have)) - p and old[-1 - s] == have[-1 - s]:
        s += 1
    return p, s


def _tail_typed(tail, got, before, text=None):
    """读回的字里有没有这次打进去的最后几个字。
    原来只看读回里有没有这几个字 → 框里原本就有同样结尾时,只打进一部分也算打全了、还按了回车。
    现在:打字前读得到、而且这次是单纯往里加字(原有的字都还在)时,只在新增的那段里找(或者这几个字比打字前多出现了一次);
    别的情况(打字前读不到、替换了选中的字…)照旧只看在不在。"""
    have = "".join(c for c in (got or "") if c.isalnum())
    if tail not in have:
        return False
    if before is None:
        return True
    old = "".join(c for c in before if c.isalnum())
    w = "".join(c for c in str(text or "") if c.isalnum())
    if w and have.count(w) > old.count(w):       # 要打的整段比打字前多出现了一次 = 打全了
        return True                               # (选中旧字后替换、新字正好包着旧字时,下面按「单纯加字」切会切错:report.txt → final_report.txt)
    p, s = _grown(old, have)
    if p + s < len(old) or len(have) <= len(old):
        return True
    return tail in have[p:len(have) - s] or have.count(tail) > old.count(tail)


SHORT_HINT = "打进去了,但读回的字比要打的少(中间可能漏了字)。先 see 看一眼,缺了就删掉那段重打"
SHORT_HINT_ENTER = "打进去了,但读回的字比要打的少(中间可能漏了字);没按回车。先 see 看一眼:字是全的就单独按一次回车,缺了就删掉那段重打"
# 拆成两句(同 ORDER_HINT)。原来只有带回车那句,AI 没要回车(写草稿、填表)时也会照提示补按一次回车,把东西发出去


_LIST_MARK = re.compile(r"(?m)^[ \t]*(?:\d+[.)、]|[-*+•#>]+)[ \t]+")     # 行首的编号 / 项目符号 / 标题记号:带格式的编辑器会自己收走


def _typed_short(text, got, before):
    """见 _short_n。行首的「1. 」「- 」「# 」这类被编辑器收成编号 / 标题样式(读回里就没有它们)时不算漏字。
    只在「这次新增的字 = 要打的字去掉部分或全部行首记号、正文一个不少」时才这么认(_marks_only);原来是去掉记号再判一遍漏字,纯文本框里编号还留在读回里,
    去掉后要打的反而比读回短,真漏的字被放过(1. hello world → 1. helo world 照按回车)。"""
    n = _short_n(text, got, before)
    if n and got is not None and _LIST_MARK.search(str(text)):
        w, have, old = _low(_LIST_MARK.sub("", str(text))), _low(got), _low(before or "")
        p, s = _grown(old, have)
        if len(w) >= 4 and p + s >= len(old) and len(have) > len(old) and _marks_only(text, have[p:len(have) - s], _low):
            return 0
    return n

def _marks_only(text, new, low):
    """新增的字 new 是不是「要打的字,行首每个编号 / 记号要么还在、要么被编辑器收走了,正文一个不少」。
    (TextEdit 这类只把第一行的 1. 收成编号格式、后面的 2. 照样留在字里,也算。)10. 漏成 1. 这种不算。
    数字编号只在前后紧挨的都不是数字时才可省:「2. 25 shares」漏成「2. 5 shares」、「item 2 ↵ 2. item 3」丢了行尾的 2,
    比的时候已去掉标点空白,分不清丢的是编号还是正文 → 这种编号必须还在;这样拼出来的正则也不会回溯爆炸。"""
    if new is None:
        return False
    t, pat, last = str(text), [], 0
    ms = list(_LIST_MARK.finditer(t))
    for i, m in enumerate(ms):
        prev = low(t[last:m.start()])
        pat.append(re.escape(prev))
        mk = low(m.group())
        if mk:
            body = low(t[m.end():ms[i + 1].start() if i + 1 < len(ms) else len(t)])
            fixed = mk[:1].isdigit() and (body[:1].isdigit() or prev[-1:].isdigit())
            pat.append(re.escape(mk) if fixed else "(?:%s)?" % re.escape(mk))
        last = m.end()
    pat.append(re.escape(low(t[last:])))
    return re.fullmatch("".join(pat), new) is not None


def _short_n(text, got, before):
    """这次新打进去的字比要打的少了几个:0 = 没少 / 判不了。
    原来只核对「最后几个字在不在」和「字都在但顺序不对」,中间漏一个字(机器很卡时见过:abc123 → abc23)两样都不算,照报 delivered。
    只在把握大的时候判:打字前读得到、这次是单纯往里加字(原有的字都还在)、新增的字都是要打的字(多了别的字 = App 改写 / 自动补全,不判)、
    比要打的少。只比汉字 / 字母 / 数字,不分大小写;少于 4 个字不判。"""
    if got is None:
        return 0
    # 打字前读不到的按空框算(空的输入框常常读回来就是「读不到」):这时原有的字要是其实不空,新增那段会带上别的字 / 不比要打的少,下面照样不判
    want, have, old = _low(text), _low(got), _low(before or "")
    if len(want) < 4 or have == old or have.count(want) > old.count(want):
        return 0
    p, s = _grown(old, have)
    if p + s < len(old) or len(have) <= len(old):
        return 0
    seg = have[p:len(have) - s]
    from collections import Counter
    if len(seg) >= len(want) or Counter(seg) - Counter(want):
        return 0
    if _app_dropped(text, seg, _low):     # 少掉的都是 App 收走的(表情短码、@某人、表格换格……),不算漏字
        return 0
    return len(want) - len(seg)

_TOK = re.compile(r"[^\W_]+")
_KEEP_SPANS = (     # App 会整段收走 / 换掉的写法(按整段形状认,不再只看前一个字符)
    re.compile(r"(?<![A-Za-z0-9]):[A-Za-z0-9_+\-]+:"),            # 表情短码 :thumbsup: :+1: :white_check_mark:(10:30:45 前面是数字,不算)
    re.compile(r"(?<![A-Za-z0-9_.])@[\w.\-]*[^\W\d_][\w.\-]*"),       # @某人:只收名字字符、碰到标点空白就停,里面要有字母(@123、me@x.com 不算)
    re.compile(r"(?<![\w.])#[\w.\-]*[^\W\d_][\w.\-]*"),              # #话题:同上;# 前面紧挨字 / 汉字的(微博 #话题# 的后一个 #)不算开头(#7 不算)
    re.compile(r"(?<![\w.])#[^#\s]+#"),                               # 微博式 #话题#
    # 原来「到空白为止」,中文句子没空格,「请@张三,把文件不要删除,谢谢」整句后半段都被当成名字放过
    re.compile(r"\[[ xX]\]"),                                     # 勾选框 [ ] [x]
    re.compile(r"(?<=\])\([^)\s]+\)"),                              # Markdown 链接 [文字](网址) 的网址部分
)
_ALPHA_MARK = re.compile(r"(?m)^[ \t]*(?:[A-Za-z]{1,4}[.)]|\([0-9A-Za-z]{1,4}\))[ \t]+")   # a. / ii. / (1):至少两行这样开头才算列表


def _app_dropped(text, seg, low):
    """新增的字 seg(已按 low 只留字母 / 数字 / 汉字)比要打的少,少掉的是不是都是 App 自己收走的 → True = 不算漏字。
    按词比:要打的字里的词一个个往 seg 里对,对不上的词必须整个落在 App 会收走的那几种写法里(_KEEP_SPANS;字母编号要至少两行),
    或者它所在的那一行 / 那一格(按换行、Tab 分)一个词都没读到(表格里换格后读到的是新格);有一个不是就算真漏了字(照报 partial、不按回车)。
    原来是「少掉的正好是被标点 / 空白隔开的整段」就算,太宽:please do not delete 漏成 please do delete 也放过;
    第一版收窄只看词前面一个字符,#7、3:1 里丢了数字照样放过,:white_check_mark:、@mary-jane 的后半截却被当成漏字。"""
    t = str(text)
    toks = [(m.start(), m.end(), low(m.group())) for m in _TOK.finditer(t)]
    pos, hit = 0, []
    for _a, _b, tok in toks:
        ok = bool(tok) and seg.startswith(tok, pos)
        if ok:
            pos += len(tok)
        hit.append(ok)
    if pos != len(seg):
        return False
    spans = [m.span() for rx in _KEEP_SPANS for m in rx.finditer(t)]
    am = [m.span() for m in _ALPHA_MARK.finditer(t)]
    if len(am) >= 2:
        spans += am
    grp, g, j, cut = [], 0, 0, [i for i, c in enumerate(t) if c in "\n\t"]
    for a, _b, _t in toks:                  # 第几行 / 第几格:一次扫完
        while j < len(cut) and cut[j] < a:
            j += 1
        grp.append(j)
    seen = {grp[i] for i in range(len(toks)) if hit[i]}
    for i, (a, b, tok) in enumerate(toks):
        if hit[i] or not tok or grp[i] not in seen:
            continue
        if any(s <= a and b <= e for s, e in spans):
            continue
        return False
    return True


def _tail(text, n=4):
    """核实用的"最后几个字":只取汉字/字母/数字(标点空格识字常认错),最多 n 个。"""
    keep = [c for c in str(text) if c.isalnum()]
    return "".join(keep[-n:])


def _edit_tail(body, have):
    """body 跟 have 的某段「结尾贴着 have 末尾」的文字最少差几个字(多、少、错各算 1)。"""
    row = []        # 反过来比,开头不限:每多比一个字记一次「整个 body 比完差几个」
    rb, rh = body[::-1], have[::-1]
    prev = list(range(len(rb) + 1))
    for c in rh:
        cur = [0]
        for j, d in enumerate(rb, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (c != d)))
        prev = cur
        row.append(cur[-1])
    return min([len(rb)] + row)


_EMOJI = re.compile("[\\U0001F000-\\U0001FAFF\\u2600-\\u27BF\\u2B00-\\u2BFF\\uFE0F\\u200D]+")


FOX_FROZEN = "后台打了,但火狐不在当前桌面时网页画面不刷新,核实不到(可能已经打进去)。先 see 或 read 看框里的字,别重打"


def _fox_frozen(app):
    """真火狐:窗口不在当前桌面时,截到的网页是旧的(只有窗口边框会变)→ 画面变了也认不到新打的字。"""
    try:
        ws = [w for w in bg.window_candidates(bg.split_target(app)[0]) if w.get("name")]
        return bool(ws) and not any(w["onscreen"] for w in ws) and _bundle_of(_pid(app)).startswith("org.mozilla.")
    except Exception:   # noqa: BLE001
        return False


def _emoji_tail_seen(text, have):
    """结尾几个字中间夹着表情(第三行 🙂 "引号"):认字把表情认成别的字,整段比就对不上(微信,字都打进去了却报「只打进一部分」)。
    表情前后的字都要一字不差、中间最多隔 3 个字才算;前后紧挨着(表情没认出来)时要够长才算 —— 太短的(「好的谢谢」)画面别处常常本来就有。
    结尾附近没有表情 → False(照原来的比)。"""
    parts = ["".join(c.lower() for c in x if c.isalnum()) for x in _EMOJI.split(str(text))]
    if len(parts) < 2 or len(parts[-1]) < 2 or len(parts[-1]) >= 12 or len(parts[-2]) < 2:
        return False
    a, b = parts[-2][-6:], parts[-1]
    return re.search(re.escape(a) + (".{0,3}" if len(a + b) >= 5 else ".{1,3}") + re.escape(b), have) is not None


def _tail_seen(text, got, n=12):
    """画面认到的字 got 里有没有 text 的结尾。认字常认错、多认或漏认个别字(Indiana → Indliana),
    前面允许差 1/5;但最后 3 个字必须一字不差,这样漏打的结尾不会被放过(打一半不能按回车)。"""
    want = "".join(c.lower() for c in str(text) if c.isalnum())[-n:]
    have = "".join(c.lower() for c in str(got) if c.isalnum())
    if _emoji_tail_seen(text, have):
        return True
    if len(want) < 5:
        # 短字中间夹着表情、画面上认到的却没有表情:可能是认字漏了,也可能是画面别处本来就有的「好的谢谢」→ 拿不准(None),不说打全也不说没打全
        seen = want in have
        return None if seen and re.search(r"\w\s*" + _EMOJI.pattern + r"\s*\w", str(text)) else seen
    body, end = want[:-3], want[-3:]
    i = have.find(end)
    while i >= 0:
        if _edit_tail(body, have[max(0, i - len(body) - 3):i]) <= len(want) // 5:
            return True
        i = have.find(end, i + 1)
    return False


def _ocr_tail_count(png, tail):
    """画面上认到 tail 几次(只比字母数字、不分大小写);认不了 None。"""
    try:
        from seeu_lib import ocr
        parts = (str(it[0] if isinstance(it, (list, tuple)) else it.get("text", "")) for it in ocr.ocr(png))
        # 每段认字结果分开拼(中间隔开),免得两段首尾凑出假的结尾
        return "|".join("".join(c.lower() for c in t if c.isalnum()) for t in parts).count(tail.lower())
    except (Exception, SystemExit):   # seeu_lib.ocr 认不出会 SystemExit
        return None


def _ocr_count_factory(app, text):
    """打字核实:结尾几个字在画面上出现的次数比打字前多了 = 打进去了。结尾不到 3 个字(ok、12 这类状态栏里到处都有)不核实,返回 None。"""
    tail = _tail(text)
    if len(tail) < 3:
        return None

    def factory():
        st = {}

        def base():
            try:
                st["n"] = _ocr_tail_count(shoot(app), tail)
            except Exception:   # noqa: BLE001
                st["n"] = None
        base()

        def expect(png):
            n = _ocr_tail_count(png, tail)
            return st["n"] is not None and n is not None and n > st["n"]
        expect.rebase = base
        return expect
    return factory


# 网页壳 App 不开「网页结构」开关(会弹读屏提示)→ 后台读不到光标,认不出密码框。改看画面上的字:
#   同一行有密码类字样 + VS Code 输入框那句「按 Enter 确认、按 Esc 取消」= VS Code / Cursor / Trae 这类编辑器弹着密码框 → 拦;
#   只有密码类字样(编辑器里改配置文件也会有)→ 不拦,结果里提醒 AI 先看一眼。认字认不出密码框里的点、刚弹出的框也是空的,所以不看点。
# ①提示只认 VS Code 原句(原来「确认…取消」太宽,文档里一句说明露在编辑器里就整个 VS Code 打不了字);
#   ②Git 密码框的「Password for…」写在输入框灰字里、跟提示不在一行 → 也看提示上方紧挨着、横向重叠的几行;
#   ③提示要在窗口上部、横向居中(输入框弹出的位置);④拦用宽词、提醒用窄词(tokens 这类不提醒);⑤1.5 秒内不重复认字。
# 补繁体、日文、韩文(原来只认英文和简体,别的语言界面的 VS Code 密码框认不出)。日韩的 VS Code 提示原文没核对过,写得宽一点
_SECRET_WORDS = re.compile(r"password|passphrase|passcode|token|secret|api\s*key|verification\s*code|密码|口令|验证码|令牌|密钥|私钥"
                           r"|密碼|驗證碼|權杖|金鑰|私鑰|通行碼|パスワード|パスコード|暗証番号|認証コード|確認コード|トークン|秘密鍵"
                           r"|비밀번호|암호|인증\s*코드|인증\s*번호|토큰|비밀\s*키", re.I)
_WARN_WORDS = re.compile(r"\b(password|passphrase|passcode)\b|密码|口令|验证码|密碼|驗證碼|パスワード|暗証番号|認証コード|비밀번호|암호|인증\s*(코드|번호)", re.I)
# 中文那条的「以 / 来」改回必须有(VS Code 简繁体原文都带「以」);M38 改成可有可无后,
#   文档、聊天里随手写的「按 Enter 确认」也被当成密码输入框的提示,整句拦了打字
_INPUT_HINT = re.compile(r"press\W{0,3}enter\W{0,3}to\s*confirm"
                         r"|按\W{0,3}enter\W{0,3}(键|鍵)?\s*(以|來|来)\s*(确认|確認)"
                         r"|enter\W{0,3}\s*(キー)?\s*を押して.{0,12}確定|enter\W{0,3}\s*(キー)?\s*を押して.{0,12}確認"
                         r"|enter\W{0,3}\s*키를?\s*눌러.{0,12}확인", re.I)
# {line} 是屏幕上认到的原文,用 ⁨…⁩(看不见的隔离符)包住,转英文时整段照抄、不翻
# (原来 DeepSeek 聊天里「不碰终端/密码框」被翻成「不碰终端/ password field」,中英夹着)。
SCREEN_SECRET = "画面上有密码输入框(认到「⁨{line}⁩」),SeeU 不往里{what}(这一步请你自己来)"
SCREEN_SECRET_NOTE = "画面上有「⁨{line}⁩」这类字样,可能弹着登录 / 密码框;这个 App 查不了光标在不在里面,先 see 看一眼,是密码框就请用户自己来"
WARN_MAX_WIDTH = 56       # 40 太紧(「为了保护您的账号安全,请输入登录密码进行验证」宽 43 会漏);只提醒短的一行(密码框的标签、提示);长句子(聊天记录、说明文字里提到「密码框」)不算。汉字算 2


_QUOTE_JUNK = re.compile("[「」『』“”\"\u2068\u2069\u2066\u2067\u202a-\u202e\x00-\x1f]")


def _quote_safe(t):
    """屏幕原文要套进「…」引用,先去掉引号、隔离符、控制字符,免得一行字把引号提前关掉、看着像 SeeU 自己说的话。"""
    return _QUOTE_JUNK.sub("", str(t)).strip()


def _width(t):
    return sum(2 if ord(c) > 0x2E7F else 1 for c in t)
SCREEN_SECRET_CACHE_S = 1.5
RECHECK_MAX_AGE_S = 0.3       # 等过之后重看只认 0.3 秒内的认字结果(基本等于重认一次)
# 后台打字算「真等过」的门槛 —— 拿锁等了 TYPE_WAITED_S 秒以上(别的任务在打),
#   或拿到锁到打字前超过 TYPE_PREP_WAITED_S 秒(聚焦一般远不到 1 秒,超了多半是在等用户停手)
TYPE_WAITED_S = 0.3
TYPE_PREP_WAITED_S = 1.0
_SCR_CACHE = {}           # 进程号 → (时间, 结果):按键前后两次查、打字带回车时,不重复截图认字


def _screen_secret_lines(items, size=None):
    """认字结果 → ("block", 那行) / ("warn", 那行) / None。items:seeu_lib.ocr 的 dict(带 x / y / w),或只给字符串(只比同一行)。
    size = 截图 (宽, 高),给了才做位置限制。"""
    its = [it if isinstance(it, dict) else {"text": str(it)} for it in items]
    W, H = size or (None, None)
    for h in its:
        t = str(h.get("text", ""))
        if not _INPUT_HINT.search(t):
            continue
        has_xy = "y" in h and "x" in h
        if W and H and has_xy and (h["y"] > H * 0.45 or abs(h["x"] - W / 2) > W * 0.3):
            continue                                   # 不在输入框会弹出的地方(窗口上部、居中)
        near = [h]
        if H and has_xy:
            x0, x1 = h["x"] - h.get("w", 0) / 2, h["x"] + h.get("w", 0) / 2
            near += [o for o in its if o is not h and "y" in o and 0 < h["y"] - o["y"] <= H * 0.08
                     and o["x"] + o.get("w", 0) / 2 > x0 and o["x"] - o.get("w", 0) / 2 < x1]
        for o in near:
            if _SECRET_WORDS.search(str(o.get("text", ""))):
                return ("block", _quote_safe(o.get("text", ""))[:60])
    for o in its:
        t = str(o.get("text", "")).strip()
        if _WARN_WORDS.search(t) and _width(t) <= WARN_MAX_WIDTH:
            return ("warn", _quote_safe(t))
    return None


def _png_size(path):
    try:
        import Quartz
        from Foundation import NSURL
        src = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(path), None)
        img = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
        return (Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img))
    except Exception:
        return None


def _shell_screen_secret(app, pid=None, max_age=None):
    """网页壳 App(不是浏览器、不是画面类)读不到光标时,截图认字看是不是弹着密码框;别的情况、认不了都返回 None。
    max_age:缓存最多用多旧的(秒);等过锁 / 等过用户之后重看传 RECHECK_MAX_AGE_S,别拿等之前那次的结果。"""
    try:
        if _is_canvas(app):
            return None
        from seeu import web
        if web.is_browser(web.canon(bg.split_target(app)[0])):
            return None
        pid = pid or _pid(app)
        if not _chromium(pid):
            return None
        el, _ = ax.app_element(pid)
        if not _focus_vague(ax.attr(el, "AXFocusedUIElement")):
            return None
        hit = _SCR_CACHE.get(pid)
        if hit and time.time() - hit[0] < (SCREEN_SECRET_CACHE_S if max_age is None else max_age):
            return hit[1]
        from seeu_lib import ocr
        png = shoot(app)
        r = _screen_secret_lines(ocr.ocr(png), _png_size(png))
        _SCR_CACHE[pid] = (time.time(), r)
        return r
    except (Exception, SystemExit):     # seeu_lib.ocr 认不出会 SystemExit
        return None


def _ocr_has_tail(app, text):
    """截图识字,看 text 的结尾在不在画面上。认不了(识字出错)返回 None = 不确定,按原来的结果走。"""
    try:
        from seeu_lib import ocr
        png = shoot(app)
        got = "".join(str(it[0] if isinstance(it, (list, tuple)) else it.get("text", "")) for it in ocr.ocr(png))
        return _tail_seen(text, got)
    except (Exception, SystemExit):   # seeu_lib.ocr 认不出会 SystemExit
        return None


_AX_WEB_ON = {}           # 进程号 → 上次替它打开「网页结构」开关的时间
AX_WEB_WAIT_S = 4.0       # 开关打开后网页结构要一两秒才出来(Chrome 约 2 秒;页面重、机器忙会更久),最多等这么久
AX_WEB_RETRY_S = 45.0     # 开关会被关回去(浏览器一阵没人读就自己关、窗口管理工具也会改):又读不到时隔这么久再开一次
_GENERIC_FOCUS = {None, "AXWebArea", "AXGroup", "AXScrollArea", "AXWindow", "AXApplication", "AXUnknown"}


def _is_chromium_browser(pid):
    """Chromium 内核的浏览器(Chrome、Edge、Brave、Arc…):网页里的控件默认不交给辅助功能,要先打开开关才读得到。
    只认浏览器。Electron 做的 App 不替它开(开了 VS Code 会弹读屏提示、进读屏模式)
    —— 那里跟镜像、模拟器一样认不出是什么框,靠 AI 遵守。"""
    try:
        from AppKit import NSRunningApplication
        from seeu import web
        a = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        n = web._by_bundle(str(a.bundleIdentifier() or "")) if a is not None else None
        return bool(n) and n not in web.OTHERS            # Safari、Firefox 这几个不用开关
    except Exception:
        return False


def _focus_vague(f):
    """焦点没读到具体控件:空的,或只是外壳。外壳是网页区而且里面已经有内容 = 网页结构已经交出来了,只是光标不在哪个框里,不算。"""
    if f is None:
        return True
    role = ax.attr(f, "AXRole")
    if role == "AXWebArea" and (ax.attr(f, "AXChildren") or []):
        return False
    return role in _GENERIC_FOCUS


FOCUS_SCAN_S = 0.8          # 到窗口里找被选中的框最多这么久 / 这么多个控件,超了不找(当成读不到,跟原来一样)
FOCUS_SCAN_NODES = 4000
_FIELD_ROLES = ax.TEXT_ROLES | {"AXSecureTextField"}


def _is_browser_pid(pid):
    try:
        from AppKit import NSRunningApplication
        from seeu import web
        a = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        return bool(a is not None and web._by_bundle(str(a.bundleIdentifier() or "")))
    except Exception:
        return False


_LAST_FIELD = {}           # 进程号 → 上次找到的被选中的框(先问它还选没选中,几乎不花时间)


def _short_timeout(e):
    try:
        ax._AX["AXUIElementSetMessagingTimeout"](e, 0.5)     # 网页进程卡住时单次别陪着卡(默认约 6 秒)
    except Exception:
        pass


def _focused_field(el, title=None, pid=None, root=None):
    """找 AXFocused 的输入框:先看上次那个;再找 root(给了的话)、焦点窗口、标题窗口。找不到或超时 None。"""
    last = _LAST_FIELD.get(pid)
    if last is not None:
        _short_timeout(last)
        if ax.attr(last, "AXFocused"):
            return last
        _LAST_FIELD.pop(pid, None)
    roots = [root] if root is not None else []
    for w in (ax.main_window(el, None), ax.main_window(el, title) if title is not None else None):
        if w is not None and all(w != r for r in roots):
            roots.append(w)
    t0, n = time.time(), 0
    for r in roots:
        stack = [r]
        while stack and n < FOCUS_SCAN_NODES and time.time() - t0 < FOCUS_SCAN_S:
            e = stack.pop(); n += 1
            _short_timeout(e)
            if ax.attr(e, "AXRole") in _FIELD_ROLES:
                if ax.attr(e, "AXFocused"):
                    if pid is not None:
                        _LAST_FIELD[pid] = e
                    return e
                continue                     # 输入框里面不用再往下找
            stack.extend(reversed(ax.attr(e, "AXChildren") or []))
    return None


def _focus_secret(app, pid=None):
    """目标 App 当前焦点是不是密码框 / 新密码框 / 验证码框(是 → 返回叫法,不是或读不到 → None)。
    原来打字只查系统的「密码输入状态」,验证码框是普通文本框、不触发那个状态,
    后台点进去之后照打。镜像、模拟器读不到控件,查不了。
    Chrome 在后台时焦点控件读出来是空的,网页里的密码框 / 验证码框等于没查 ——
    要先写「网页结构」那两个开关(跟 web._ax_app 同一招),约 2 秒后才读得到。读得到就不等;又读不到时隔 AX_WEB_RETRY_S 再开一次。"""
    if _is_canvas(app):
        return None
    try:
        el, pid = ax.app_element(pid or _pid(app))
        f = ax.attr(el, "AXFocusedUIElement")
        browser = _is_chromium_browser(pid)
        # 🔴 撤回:网页壳 App(VS Code 这类)不开这个开关 —— 开了 VS Code 弹「检测到读屏软件」、状态栏进「Screen Reader
        #   Optimized」模式(改了用户 App 的行为)。撤掉,回到 v1.6.1:这类 App 在后台时认不出密码框,靠 AI 守规矩 + 前台时系统密码状态。
        if _focus_vague(f) and time.time() - _AX_WEB_ON.get(pid, 0) > AX_WEB_RETRY_S and browser:
            _AX_WEB_ON[pid] = time.time()
            for k in ("AXManualAccessibility", "AXEnhancedUserInterface"):
                try:
                    ax.set_attr(el, k, True)              # 都会报「不支持」,但会生效
                except Exception:
                    pass
            t0 = time.time()
            while time.time() - t0 < AX_WEB_WAIT_S:
                time.sleep(0.25)
                f = ax.attr(el, "AXFocusedUIElement")
                if not _focus_vague(f):
                    break
        web_area = f is not None and ax.attr(f, "AXRole") == "AXWebArea"
        if (_focus_vague(f) or web_area) and _is_browser_pid(pid):
            # Safari 在后台时 App 不说光标在哪(网页框归另一个进程),原来当成「不是密码框」放行 → 会把字打进密码框;
            #   框自己会报 AXFocused,到目标窗口里找被选中的那个
            #   焦点报成网页区(不是哪个框)时也在这个网页区里找
            f = _focused_field(el, bg.split_target(app)[1], pid, f if web_area else None) or f
        if f is None:
            return None
        return ax.secret_kind(ax.attr(f, "AXRole"), ax.attr(f, "AXSubrole"), ax.attr(f, "AXTitle"),
                              ax.attr(f, "AXDescription"), ax.attr(f, "AXPlaceholderValue"), ax.attr(f, "AXHelp"))
    except Exception:
        return None


WRONG_WINDOW = ("输入框不在「{want}」这个窗口里(现在焦点在「{got}」):可能刚才那一下没点上,或者别的任务把焦点点走了。"
                "SeeU 没打,免得写进别的窗口;先点一下「{want}」里的输入框再打")
WRONG_WINDOW_KEY = ("键盘焦点不在「{want}」这个窗口里(现在在「{got}」),SeeU 没按,免得按到别的窗口;"
                    "先点一下「{want}」里要按键的地方再按;要按的是对话框的话,先 see 确认是它,再只写 App 名按")
KEY_NO_REPLY = ("按键前读不到「{want}」所在 App 的窗口(App 可能正卡着),认不出键会进哪个窗口,SeeU 没按;等几秒先 see 看一眼再试;一直这样就告诉用户这个 App 可能卡住了(别改成只写 App 名按:App 醒过来键会进当时的窗口)")
KEY_REPLY_S = 1.5          # 读一次窗口超过这么久还什么都没有 = App 卡住没回话(单次上限 ax.MSG_TIMEOUT 2 秒)
ENTER_MOVED = "打完字以后键盘焦点换到别的窗口了,所以没按回车(先 see 看一眼再决定)"
TYPE_LOCK_WAIT_S = 10      # 等别的任务往同一个 App 打完字最多这么久,超时报忙(不无限等)


def _focus_window_check(app):
    """两任务:后台打字只认 App 当前焦点框,「App「标题」」的标题没核对 → 两个任务交错时字写进对方窗口,
    点没生效时也会写进同 App 的别的窗口,还报 delivered。带标题时返回 check(pid):焦点控件所在窗口标题不是目标就 AXRefused。
    不带标题、画布类、读不到焦点或窗口标题(镜像、自绘界面)→ 不查(返回 None / 放过),跟原来一样。"""
    title = bg.split_target(app)[1]
    if title is None or _is_canvas(app):
        return None
    from seeu import web as _web
    is_web = _web.is_browser(_web.canon(bg.split_target(app)[0]))   # 浏览器不走窗口表认法(同按键)

    def focus_title(el):
        f = ax.attr(el, "AXFocusedUIElement")
        w = ax.attr(f, "AXWindow") if f is not None else None
        if w is None:            # VS Code 这类刚启动时光标一直读不到,原来直接放行 → 字进了同 App 当前的窗口;焦点窗口读得到,看它
            w = _key_window(el)
        seen[0] = w              # 核对的和记下来的是同一次读数
        t = ax.attr(w, "AXTitle") if w is not None else None
        return title if t == "" and not is_web and _titled_by_table(el, w, title) else t
    seen = [None]

    def check(pid):
        try:
            el, _ = ax.app_element(pid)
            got = focus_title(el)
        except Exception:
            return
        if got is None or got == title:
            if got is not None:
                _TYPED_WIN[app] = (pid, _sheet_owner(seen[0]))
            return
        # 先在后台把目标窗口设成这个 App 的主窗口(文本编辑在后台时焦点跟着过去、前台不变),再核一次。
        # 目标 App 正在前台时不换(用户可能正在它另一个窗口里打字,换了等于抢用户的窗口),直接报窗口不对
        try:
            from seeu_lib import input_guard as _ig
            fa = _ig.frontmost_app()
            w = None if (fa and fa.get("pid") == pid) else ax.main_window(el, title)
            if w is not None:
                ax.set_attr(w, "AXMain", True)
                time.sleep(0.15)
                got = focus_title(el)
        except Exception:
            pass
        if got is not None and got != title:
            raise ax.AXRetry(WRONG_WINDOW.format(want=title, got=got or "没标题的窗口"), "failed", "wrong_window")
        if got is not None:
            _TYPED_WIN[app] = (pid, _sheet_owner(seen[0]))
    return check


_TYPED_WIN = {}            # 打字那一刻核对过的(进程号, 窗口元素):打完按回车前比的是它(打了字标题会变,不能比标题)


def _enter_block(app, pid):
    """打完字单独按回车之前(核实打字要等一两秒,这中间焦点可能换了窗口 / 进了密码框)。
    不能按 → 原因,能按 → None。没指明窗口的只查密码框。"""
    r = _secret_block(app, "按键", pid)
    if r:
        return r["reason"]
    check = _key_window_check(app)
    if not check:
        return None
    rec = _TYPED_WIN.get(app)
    if rec and rec[1] is not None:
        try:
            if _key_window(ax.app_element(pid)[0]) == rec[1]:
                return None
        except Exception:
            pass
        return ENTER_MOVED
    try:
        check(pid)
    except ax.AXRefused as ex:
        return str(ex)
    return None


def _key_window(el):
    """App 的键盘焦点现在在哪个窗口(元素);读不到 None。表单(存储面板这类)算在它所在的窗口上。"""
    f = ax.attr(el, "AXFocusedUIElement")
    w = ax.attr(f, "AXWindow") if f is not None else None
    if w is None:
        w = ax.attr(el, "AXFocusedWindow") or ax.attr(el, "AXMainWindow")
    return _sheet_owner(w)


def _sheet_owner(w):
    for _ in range(4):
        if w is None or ax.attr(w, "AXRole") != "AXSheet":
            break
        w = ax.attr(w, "AXParent")
    return w


def _no_reply(app):
    """App 现在回不回话(只问一次,最多等 ax.MSG_TIMEOUT 秒)。问了很久还是空 = 卡着;自绘界面没控件但回得快,不算。"""
    try:
        el, _ = ax.app_element(_pid(app))
        t0 = time.time()
        return ax.attr(el, "AXRole") is None and time.time() - t0 >= KEY_REPLY_S
    except Exception:
        return False


def _other_titled_window(pid, title):
    """这个进程在屏幕上还有没有别的、有标题的普通窗口(辅助功能什么都读不到时用窗口表数)。查不了算有。"""
    try:
        import Quartz
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []:
            b = w.get("kCGWindowBounds") or {}
            if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer", 0) == 0 and b.get("Width", 0) >= 100 \
                    and b.get("Height", 0) >= 60 and (w.get("kCGWindowName") or "") not in ("", title):
                return True
        return False
    except Exception:
        return True


def _titled_by_table(el, w, title):
    """有的窗口辅助功能里标题是空串、窗口表里才有名字(see 列出来、AI 照着写的是窗口表那个),原来指明它一律拒。
    只在认得准时才算:这个进程叫这个名的窗口恰好一个、位置大小跟焦点窗口一样、没有第二个窗口跟它同框,
    辅助功能里也没有别的窗口真叫这个名。拿不准一律 False(照旧拒)。"""
    try:
        import Quartz
        f = ax.frame(w)
        pid = ax.element_pid(w)
        if not f or not pid or not title or any(ax.attr(x, "AXTitle") == title for x in ax.attr(el, "AXWindows") or []):
            return False
        named, same = 0, []
        for x in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, 0) or []:
            if x.get("kCGWindowOwnerPID") != pid or x.get("kCGWindowLayer", 0) != 0:
                continue
            b = x.get("kCGWindowBounds") or {}
            hit = (x.get("kCGWindowName") or "") == title
            named += hit
            if tuple(round(b.get(k, -1)) for k in ("X", "Y", "Width", "Height")) == tuple(round(v) for v in f):
                same.append(hit)
        return named == 1 and same == [True]
    except Exception:
        return False


def _browser_title(t):
    """去掉浏览器在窗口标题后面加的「- Google Chrome」这类后缀。"""
    return re.sub(r"\s+[-–—]\s+(Google Chrome|Chromium|Microsoft\u200b? Edge|Brave|Arc|Vivaldi|Opera)(\s+[-–—].*)?$", "", str(t or "")).strip()


def _key_window_check(app, window=None):
    """按键指明了窗口时:返回 check(pid),键盘焦点不在那个窗口就 AXRetry(wrong_window)。没指明 / 画布类 → None。
    键盘事件不带窗口号,进哪个窗口全看 App 那一刻的当前窗口(指明 B,键会进主窗口 C)。
    🔴 只核对、不换窗口:换窗口会迟到、会把焦点记录发给别的窗口,换完密码框检查也作废。
    window = 浏览器的「标题」(入口归一时会去掉,单独传)。先定目标窗口,再比是不是同一个窗口:
      完全同名 → (浏览器)去掉后缀同名 → (浏览器)只有一个包含它的;包含的有几个就算认不出,不按。
    焦点读不到:App 只有一个窗口 → 放过(没得按错);有几个 → 再读两次,还不行就不按。"""
    title = bg.split_target(app)[1] or window
    if title is None or _is_canvas(app):
        return None
    browser = bool(window) and not bg.split_target(app)[1]
    from seeu import web as _web
    is_web = browser or _web.is_browser(_web.canon(bg.split_target(app)[0]))   # 写成「Chrome「标题」」也算浏览器

    def targets(ws, part=True):
        t = [(w, str(ax.attr(w, "AXTitle") or "")) for w in ws]
        hit = [w for w, x in t if x == title]
        if not hit and browser:
            want = _browser_title(title)
            hit = [w for w, x in t if _browser_title(x) == want]
            if part and not hit and len(want) >= 4:
                hit = [w for w, x in t if want in _browser_title(x)]
                hit = hit if len(hit) == 1 else []
        return hit

    def check(pid):
        try:
            el, _ = ax.app_element(pid)
        except Exception:
            raise ax.AXRetry(KEY_NO_REPLY.format(want=title), "failed", "no_reply")
        for n in range(3):
            t0 = time.time()
            ws = list(ax.attr(el, "AXWindows") or [])
            if not ws and time.time() - t0 >= KEY_REPLY_S:      # 第一次读就等到超时:App 卡着,不再一项项接着等(每项 2 秒)
                raise ax.AXRetry(KEY_NO_REPLY.format(want=title), "failed", "no_reply")
            w = _key_window(el)
            slow = time.time() - t0 >= KEY_REPLY_S
            if w is not None:
                got = ax.attr(w, "AXTitle")
                if any(w == x for x in targets(ws)):
                    return
                # 窗口名单没读全(别的桌面上的不在名单里):焦点窗口自己就叫这个名也算;「包含」的认法不在这里用
                if not any(w == x for x in ws) and targets([w], part=False):
                    return
                if got == "" and not is_web and _titled_by_table(el, w, title):
                    return
                if got is not None:
                    break
            elif not ws:
                # 🔴 卡住没回话(超时)跟「自绘界面、没有控件」读出来都是空,原来一律放过 → 键排在卡住的 App 里,
                #   醒过来进当时的窗口。慢 = 没回话,不按;快而空 = 自绘界面,屏幕上没有它别的窗口才放过
                if slow:
                    raise ax.AXRetry(KEY_NO_REPLY.format(want=title), "failed", "no_reply")
                if n == 2:
                    if _other_titled_window(pid, title):
                        raise ax.AXRetry(KEY_NO_REPLY.format(want=title), "failed", "no_reply")
                    return
            elif len(ws) == 1 and ws == targets(ws):      # 只有一个窗口、就是要按的那个
                return
            if slow:
                break
            time.sleep(0.15)
        got = ax.attr(w, "AXTitle") if w is not None else None
        if slow and got is None:
            raise ax.AXRetry(KEY_NO_REPLY.format(want=title), "failed", "no_reply")
        raise ax.AXRetry(WRONG_WINDOW_KEY.format(want=title, got=got or "没标题的窗口"), "failed", "wrong_window")
    return check


class _TypeLock:
    """同一个 App 同一时间只让一个 SeeU 进程后台打字(聚焦 → 核对窗口 → 打字 这一段不被别的任务插进来)。
    锁 ~/.seeu/seeu_typelock/<App>.lock(flock,进程退出自动放);等 TYPE_LOCK_WAIT_S 秒拿不到就 AXRefused 报忙。"""
    def __init__(self, app):
        import hashlib
        d = os.path.expanduser("~/.seeu/seeu_typelock")
        try:                                  # 名字先归一(中文系统里 TextEdit / 文本编辑 要落到同一把锁)
            name = bg.split_target(ax.canon_name(app))[0]
        except Exception:
            name = bg.split_target(app)[0]
        self.path = os.path.join(d, hashlib.md5(name.encode("utf-8")).hexdigest()[:12] + ".lock")
        self.app, self.f = app, None

    def __enter__(self):
        import fcntl
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.f = open(self.path, "a")
        except Exception:
            self.f = None               # 锁文件开不了就不锁(跟原来一样),不因为这个打不了字
            return self
        if _flk.wait(self.f.fileno(), TYPE_LOCK_WAIT_S, 0.1, tm=time):      # B2:等锁的循环共用一份
            return self
        self.f.close()
        self.f = None
        raise ax.AXRetry(f"另一个任务正在往「{bg.split_target(self.app)[0]}」打字,等了 {TYPE_LOCK_WAIT_S} 秒还没完,这次没打;稍后再试",
                         "busy", "busy")

    def __exit__(self, *a):
        if self.f:
            try:
                _flk.unlock(self.f.fileno())
            finally:
                self.f.close()


def _hidden_box(app, f, box):
    """名单里的网页壳 App(apps.AX_REFRESH_BUNDLES)窗口看不见时:找出光标在的输入框,先让它把最新内容交出来,返回这个框。
    不归这条路管 / 找不到框 → None(照旧读)。原来读到的是上一拍的旧字,打进去了也报「没法核对」。"""
    try:
        bid = _bundle_of(_pid(app)).lower()
        if not any(bid.startswith(b) for b in _apps.AX_REFRESH_BUNDLES) or stale_why(app) is None:
            return None
        el = next((e for e in (box, f) if e is not None and ax.attr(e, "AXRole") in ax.TEXT_ROLES), None)
        if el is None:
            el = _focused_text_el(app)
        if el is None:
            return None
        ax.perform(el, "AXScrollToVisible")       # 只当刷新用:输入框本来就在画面里,不会真滚
        time.sleep(AX_REFRESH_S)
        return el
    except Exception:   # noqa: BLE001
        return None


AX_REFRESH_S = 0.1


def _focused_text(app):
    """目标 App 当前焦点输入框里的文字(辅助功能读,App 在后台也能读);读不到返回 None。"""
    if _is_canvas(app):
        return None
    try:
        el, _ = ax.app_element(_pid(app))
        f = ax.attr(el, "AXFocusedUIElement")
        box = getattr(_FIELD, "el", None)
        fresh = _hidden_box(app, f, box)
        if fresh is not None:
            v = ax.attr(fresh, "AXValue")
            return v if isinstance(v, str) else None
        if box is not None and (f is None or ax.attr(f, "AXRole") not in ax.TEXT_ROLES):
            # 指明了往哪个框打、焦点读到的却不是输入框(JetBrains 的 Java 界面:焦点是「JavaAxIgnore」、值永远是 0)→ 读那个框自己的字
            v = ax.attr(box, "AXValue") if ax.attr(box, "AXRole") in ax.TEXT_ROLES else None
            if isinstance(v, str):
                return v
        v = ax.attr(f, "AXValue") if f is not None else None
        return str(v) if v is not None else None
    except Exception:
        return None


_FIELD = threading.local()      # .el = 这次打字指明的那个输入框(do_type 带 target 时设,打完清掉),给 _focused_text 用


def _java_focus(app):
    """焦点控件是 Java 界面那种读不出字的(角色不是 AX 开头)、指明的框也读不出字(或没指明)→ 看不出字进没进去。"""
    box = getattr(_FIELD, "el", None)
    try:
        if box is not None and ax.attr(box, "AXRole") in ax.TEXT_ROLES and isinstance(ax.attr(box, "AXValue"), str):
            return False
        f = ax.attr(ax.app_element(_pid(app))[0], "AXFocusedUIElement")
        role = ax.attr(f, "AXRole") if f is not None else None
        return isinstance(role, str) and not role.startswith("AX")
    except Exception:   # noqa: BLE001
        return False


TYPE_BLIND = ("字已经发给这个程序了,但它的输入框读不到字,不知道进去没有;没有重打(免得打成两遍)。先 see 看一眼,字在就别重打;"
              "下次打字带上输入框的编号(target),SeeU 就能核对")
TYPE_LATE_IN = "这个程序刚才忙,字晚了一会儿才出现,已经打进去了(没有重打)"
TYPE_HANG = "字已经发给这个程序了,但它一直没回话(可能卡住了),不知道进去没有;没有重打(免得打成两遍)。过几秒先 see 看一眼,字在就别重打"
TYPE_SAME = "框里原来就有这段字,看不出这次打进去没有;没有重打(免得打成两遍)。先 see 看一眼,没进去再打一次"
TYPE_PART = "框里的字变了,但跟要打的对不上(可能只进去一部分,或者程序改写了);没有重打(免得打成两遍)。先 see 看一眼,缺什么补什么"
_SAME_AT = {}             # (App, 文字) -> 上次报 TYPE_SAME 的时间(只记最近一条)
SAME_AGAIN_S = 60
REDO_WAIT_S = 8.0         # 后台判没打进之后,最多等程序回话 / 等字出全这么久(最后一次读卡住时再多几秒)
REDO_SETTLE_S = 0.4       # 程序有回话、框里没变:隔这么久再看一次,两次都没变才算真没进(卡着时排队的字要一会儿才进框)


def redo_check(app, text, before):
    """后台打字判「没打进」之后、再打一遍(或去问用户借键盘)之前先核对,返回 (结论, 给 AI 的话)。before = 打字前框里的字(读不到 None)。
      "in"   = 这段字比打字前多出现了一次:其实进去了,算成;
      "no"   = 程序有回话、框里跟打字前一样:真没进,可以重打;
      "stop" = 拿不准(读不出字 / 原来就有这段字 / 字还在变 / 一直没回话):不重打,把原因告诉 AI。
    例:Copilot for Xcode 的搜索框打第一个字就卡住几秒、JetBrains 的焦点永远读成 0,原来都当成没进又打一遍(「seeuseeu」)。"""
    if _java_focus(app):
        return "stop", TYPE_BLIND
    n0, t0, still = (before or "").count(text), time.time(), 0
    while True:
        got = _focused_text(app)
        why = None
        if got is None:
            why = None if _app_replies(app) else TYPE_HANG      # 焦点读不到但程序有回话 = 框没点上(Gemini 那种),可以重打
        elif before is not None and got.count(text) > n0:
            return "in", TYPE_LATE_IN
        elif before is not None and got != before:
            why = TYPE_PART                 # 正在一点点冒出来:接着等,别重打
        elif text in got:
            # 全选后打同样的字,值也不变 → 第一次分不清,先让 AI 看一眼;看过又来打同一段 = 确实没进,这次当 "no"(不然永远走不到借键盘)
            k, now = (app, text), time.time()
            if before is None or now - _SAME_AT.get(k, 0) > SAME_AGAIN_S:
                _SAME_AT.clear()
                _SAME_AT[k] = now
                return "stop", TYPE_SAME
        still = still + 1 if why is None else 0
        if still >= 2:
            return "no", ""
        if time.time() - t0 > REDO_WAIT_S:
            return "stop", why or TYPE_HANG
        time.sleep(REDO_SETTLE_S if why is None else 0.2)


def field_el(app, target):
    """seeu_type 的 target → 那个控件(辅助功能元素):编号查上次的清单,文字按名字找;按位置点的、找不到的返回 None。"""
    if not isinstance(target, (str, int)) or isinstance(target, bool):
        return None
    if str(target).isdigit():
        it = next((i for i in (_last.get(app) or []) if i.get("id") == int(target)), None)
        el = ((it or {}).get("ax") or {}).get("el")
    else:
        try:
            el = ax.find(app, str(target)).get("el")
        except Exception:   # noqa: BLE001
            el = None
    if el is not None:
        _short_timeout(el)                  # 程序卡住时单次别陪着卡约 6 秒
    return el


def _text_changed_factory(app):
    """普通 App 打字按"输入框文字变没变"核实:「文本编辑」打两个字,整窗截图变化太小被判没生效,
    兜底再打一遍就会重复。读不到文字(镜像、模拟器、网页做的框)返回 None,照旧比截图。
    变了之后 type() 还会再核对"最后几个字在不在",打进一半报 partial。"""
    if _focused_text(app) is None:
        return None

    def factory():
        st = {"before": _focused_text(app)}

        def expect(png):
            return _focused_text(app) not in (None, st["before"])
        expect.rebase = lambda: st.update(before=_focused_text(app))      # 排完队重读「动作前」的文字
        return expect
    return factory


NO_FRONT_TYPING = _apps.NO_FRONT_TYPING      # 名单在 seeu/apps.py


def _secure_input_why(pid):
    """系统「密码输入状态」被谁占着、怎么解开(原来只给进程号,AI 没法告诉用户是哪个 App)。"""
    name = ""
    try:
        from seeu import safety
        name = safety._info(pid)[0]
    except Exception:   # noqa: BLE001
        pass
    who = f"「{name}」(pid {pid})" if name else f"pid {pid}"
    return (f"系统处于密码输入状态,是{who}开着的,SeeU 现在不打字(防把字打进密码框)。"
            f"多半是它里面的光标停在密码框里:关掉那个密码框或在它里面点别处就好;它是终端的话,关掉终端菜单里的「安全键盘输入」")


def _front_type(app, ig, text, enter):
    """SeeU 兜底第二层:目标已被 _real_mouse 激活到前台。再让一次正在打字的用户、查密码框,
    确认前台真是目标才打(投给目标进程,不走全局键盘,中途前台被换也不会打到别的 App 里)。"""
    pid = _pid(app)
    ig.yield_to_user()
    ig.yield_to_typing()
    sp = ig.secure_input_pid()
    if sp:
        raise ax.AXRefused(_secure_input_why(sp))
    fa = ig.frontmost_app()
    if not fa or fa["pid"] != pid:
        raise RuntimeError(f"没能把 {app} 切到前台(现在是 {fa and fa['name']})")
    wcheck = _focus_window_check(app)
    if wcheck:
        wcheck(pid)
    # 排队 / 让路等过之后再查一遍密码框(含认字那条)和内置终端,不只开头那次
    k = _focus_secret(app, pid)
    if k:
        raise ax.AXRefused(f"光标在{k}里,SeeU 不往里打字(这一步请你自己来)")
    scr = _shell_screen_secret(app, pid, max_age=RECHECK_MAX_AGE_S)
    if scr and scr[0] == "block":
        raise ax.AXRefused(SCREEN_SECRET.format(line=scr[1], what="打字"))
    if _focus_terminal(app, pid):
        raise ax.AXRefused(TERMINAL_FOCUS)
    if enter:                         # 跟 press 一样查回车会按下的默认按钮;打字前就查,拦了一个字也不打
        blk = _key_danger_block(app, "return", pid=pid)
        if blk:
            raise ax.AXRefused(blk["reason"])
    _watch(app, "keyboard")           # 借真键盘 → 浮标变橙、弹开「正在借用你的系统键盘 / 请别碰键盘」(照 Windows)
    try:
        # 前台兜底原来还是走同一个私有接口(SLEventPostToPid),它不在 / 坏了兜底也一起坏 →
        #   私有接口不可用,或第一下就因接口本身出错(不是安全底线、焦点不对这类拒绝)时,改发系统公开的键盘事件(CGEventPost,发给前台)
        # 打到一半出错不整段重打(会叠字)—— 只在 available() 为假、或一个事件都没发出去时退公开接口
        used_bk = bool(bk.available())
        if used_bk:
            counting = _bk_count_sends()
            _BK_SENT.n = 0
            try:
                bk.type_unicode(pid, text)
            except _BK_BROKEN:
                if counting and _BK_SENT.n > 0:
                    raise                 # 已经打进去一部分:报错,不再用公开接口整段重打
                used_bk = False
            finally:
                _BK_SENT.n = None
        if not used_bk:
            _cg_type(pid, text, ig)
        if enter:
            time.sleep(0.3)
            if used_bk:
                bk.press(pid, "return")
            else:
                _cg_key(pid, CG_RETURN, 0, ig)
        _watch(app, "keyboard")       # 打得久时续一下,打完再留 BORROW_HOLD_S 秒
    finally:
        ig.note_injected()


# 私有接口本身坏了会抛的几种(拿不到函数、系统拒绝、ctypes 参数不对);安全底线(Refused)、被叫出来、焦点不对不在里面,照常往外抛
# 去掉 TypeError / NameError —— 那多半是我们自己代码的错,不是接口坏了,换路只会把错盖住
try:
    import ctypes as _ct
    _BK_BROKEN = (AttributeError, OSError, _ct.ArgumentError)
except Exception:   # noqa: BLE001
    _BK_BROKEN = (AttributeError, OSError)
_BK_SENT = threading.local()     # 本线程私有接口发出去了几个事件(n=None 不计)


def _bk_count_sends():
    """给 bk._send 套一层计数(只装一次):本线程 _BK_SENT.n 不是 None 时,每成功发出一个事件 +1。返回 True = 装上了。"""
    f = bk._send
    if getattr(f, "_seeu_counted", False):
        return True

    def counted(*a, **k):
        r = f(*a, **k)
        if getattr(_BK_SENT, "n", None) is not None:
            _BK_SENT.n += 1
        return r
    counted._seeu_counted = True
    bk._send = counted
    return True
CG_RETURN = 36
CG_FRONT_EVERY = 8           # 公开接口发给前台:每打几个字核对一次前台还是目标(换了就停,免得打进别的 App)
CG_GAP = 0.012


def _cg_front_ok(pid, ig):
    fa = ig.frontmost_app()
    if not fa or fa["pid"] != pid:
        raise RuntimeError(f"打字途中前台换成了「{fa and fa['name']}」,停了(剩下的没打)")


def _cg_key(pid, code, flags, ig, text=None, check=True):
    """系统公开接口发一个键(按下 + 松开)到前台;check:发之前核对前台还是 pid(连打时由 _cg_type 每几个字核一次)。"""
    import Quartz
    if check:
        from seeu import safety
        safety.check_pid(pid)
        _cg_front_ok(pid, ig)
    src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(src, code, down)
        if text is not None:
            Quartz.CGEventKeyboardSetUnicodeString(ev, len(text.encode("utf-16-le")) // 2, text)
        Quartz.CGEventSetFlags(ev, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        time.sleep(CG_GAP)


def _cg_type(pid, text, ig):
    """前台打字的公开接口版:每个字发一次带文字的键盘事件;换行按 Shift+回车(同 bgkey,编辑器那几个按单独回车)。"""
    import Quartz
    from seeu import safety
    safety.check_text(text, pid=pid)           # (M28)
    safety.check_pid(pid)
    try:
        nl = bk._newline_mods(pid)
    except Exception:   # noqa: BLE001
        nl = ["shift"]
    nl_flags = 0
    for m in nl or ():
        nl_flags |= {"cmd": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift,
                     "alt": Quartz.kCGEventFlagMaskAlternate, "ctrl": Quartz.kCGEventFlagMaskControl}.get(m, 0)
    for i, ch in enumerate(bk.one_newline(text)):
        if i % CG_FRONT_EVERY == 0:
            _cg_front_ok(pid, ig)
        if ch == "\n":
            _cg_key(pid, CG_RETURN, nl_flags, ig, check=False)
            continue
        _cg_key(pid, 49 if ch == " " else 0, 0, ig, text=ch, check=False)


# 编辑器的内置终端(Cursor / Trae / Windsurf / 用户自己开的 VS Code,xterm.js)原来只在「调试端口 + VS Code」那条路上查,
#   走辅助功能 / 后台按键时不拦。打字、按键前看焦点控件和往上几层:class 带 xterm / terminal,或名字 / 描述形如「Terminal 1, zsh」
#   「Terminal input」「终端 1」(照 linux/safety.looks_terminal)。🔴 Electron 程序不开「网页结构」开关时焦点读不到具体控件,这时查不了
#   (不替它开,见 _focus_secret 撤回那条);读得到才拦。
TERMINAL_FOCUS = "焦点在程序里嵌着的终端里(编辑器的内置终端这类),往里打字 / 按键等于能执行任何命令,SeeU 不碰(这一步请你自己来)"
# 认得太宽 —— 光秃秃的「Terminal」(机场航站楼页「Terminal - Airport」)、class 带 terminal 的航班表单
#   (flight-terminal)都当成终端。名字要带编号或「input / 输入」(「Terminal 1, zsh」「Terminal input」);
#   class 要 xterm,通用的 terminal class 只在编辑器类 App(EDITOR_APPS)里认
_TERM_NAME = re.compile(r"^\s*(terminal\s*(\d+|input)|终端\s*(\d+|输入)|終端機?\s*\d+|ターミナル\s*\d+|터미널\s*\d+)"
                        r"\s*($|[,，:：;；\-–—])", re.I)
_TERM_CLASS = re.compile(r"(^|[\s_-])(terminal|terminal-wrapper)([\s_-]|$)", re.I)
# 编辑器里光秃秃的「Terminal」「Terminal: Local」(JetBrains 工具窗口)也算(编辑器外不认,免得误拦航站楼页)
_TERM_NAME_EDITOR = re.compile(r"^\s*(terminal|终端|終端機?|ターミナル|터미널)\s*($|[,，:：;；\-–—])", re.I)
EDITOR_BUNDLES = _apps.EDITOR_BUNDLES      # 名单在 seeu/apps.py
EDITOR_NAMES = _apps.EDITOR_NAMES      # 名单在 seeu/apps.py
TERM_UP = 6              # 往上看几层(xterm 收键盘的是一个隐藏的 textarea,外面几层 div 才带 terminal 字样)
_TERM_STOP = {"AXWebArea", "AXWindow", "AXSheet", "AXApplication"}


def _is_editor_app(pid):
    """这个进程是编辑器类 App 吗(按包名 / 显示名对 EDITOR_BUNDLES / EDITOR_NAMES);读不到当不是。"""
    try:
        from AppKit import NSRunningApplication
        ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        if ra is None:
            return False
        bid = str(ra.bundleIdentifier() or "").lower()
        name = str(ra.localizedName() or "").strip().lower()
    except Exception:   # noqa: BLE001
        return False
    return any(bid.startswith(b) for b in EDITOR_BUNDLES) or name in EDITOR_NAMES or name.startswith("jetbrains") \
        or name.startswith("intellij") or name.startswith("pycharm") or name.startswith("webstorm")


def _looks_terminal(el, editor=False):
    """这个控件(或它往上 TERM_UP 层)看着像内嵌终端吗。读不到当不像。
    editor = 所在 App 是编辑器类(通用的 terminal class 只在这时认)。"""
    cur = el
    try:
        for _ in range(TERM_UP + 1):
            if cur is None:
                return False
            role = ax.attr(cur, "AXRole") or ""
            if role in _TERM_STOP:
                return False
            if role == "AXTerminal" or "xterm" in str(ax.attr(cur, "AXIdentifier") or "").lower() \
                    or "xterm" in str(ax.attr(cur, "AXDOMIdentifier") or "").lower():
                return True
            cls = ax.attr(cur, "AXDOMClassList")
            cls = " ".join(str(c) for c in cls) if isinstance(cls, (list, tuple)) or (cls is not None and not isinstance(cls, str)
                                                                                      and hasattr(cls, "__iter__")) else str(cls or "")
            if "xterm" in cls.lower() or (editor and _TERM_CLASS.search(cls)):
                return True
            for k in ("AXDescription", "AXRoleDescription", "AXHelp", "AXTitle", "AXIdentifier"):
                v = ax.attr(cur, k)
                if isinstance(v, str) and v and (_TERM_NAME.search(v) or (editor and _TERM_NAME_EDITOR.search(v))):
                    return True
            cur = ax.attr(cur, "AXParent")
    except Exception:   # noqa: BLE001
        return False
    return False


def _focus_terminal(app, pid=None):
    """目标 App 现在的键盘焦点在内嵌终端里吗(镜像、模拟器、读不到都当不在)。
    编辑器类 App(VS Code 这类网页壳)默认不交出辅助功能结构,焦点读不到 → 临时打开结构再找(_editor_term_scan)。"""
    if _is_canvas(app):
        return False
    try:
        pid = pid or _pid(app)
        el = ax.app_element(pid)[0]
        f = ax.attr(el, "AXFocusedUIElement")
        editor = _is_editor_app(pid)
        if _looks_terminal(f, editor=editor):
            return True
        # 网页壳编辑器里焦点只读到外壳(连带内容的网页区也算)→ 临时开结构到窗口树里找;原生编辑器(Zed、JetBrains…)开关没用,不扫
        if editor and (_focus_vague(f) or (ax.attr(f, "AXRole") or "") == "AXWebArea") and _chromium(pid):
            return _editor_term_scan(el, pid)
        return False
    except Exception:   # noqa: BLE001
        return False


# VS Code 这类编辑器默认不开辅助功能结构,SeeU 读不到焦点 → 内置终端拦不住。
#   撤回过「替它一直开着」(开着时 VS Code 弹读屏提示、进读屏优化模式)。现在改成:只在要往编辑器里打字 / 按键、焦点读不到时
#   临时打开,等结构出来(后台时约 3 秒)找有焦点的控件;SeeU 停手 EDITOR_AX_IDLE_S 秒后关回去(进程退出 / 收到 SIGTERM 时也关)。
#(VS Code 1.148 在后台):开 5 秒 / 30 秒都没弹读屏提示、状态栏没进读屏模式;后台时程序层面的焦点一直读不到,
#   要在窗口树里找 AXFocused 的控件(终端那个是 xterm-helper-textarea)。🔴 设开关的进程退出后开关不会自己关,必须显式关。
#   结构出不来按进程记 EDITOR_AX_FAIL_S 秒不再等;走树有时限;同一个动作里结果记 EDITOR_SCAN_CACHE_S 秒;每次都重设开关
#   (别的进程 / 工具可能关掉了);刚打开时找不到焦点多等两拍;几个报焦点的控件里有一个像终端就拦。
EDITOR_AX_WAIT_S = 4.0       # 结构最多等这么久
EDITOR_AX_IDLE_S = 15.0      # SeeU 停手这么久后关回去
EDITOR_AX_FAIL_S = 60.0      # 结构等不出来:这么久内不再等(当成读不到,跟原来一样)
EDITOR_SCAN_CACHE_S = 1.0    # 同一个动作里 type / press 会连着查几次:结果记这么久
EDITOR_WALK_S = 0.8          # 走一遍窗口树最多这么久
EDITOR_AX_NODES = 5000
_EDITOR_AX = {}              # 进程号 → (元素, 最后一次用的时间)
_EDITOR_AX_FAIL = {}         # 进程号 → 上次等不出结构的时间
_EDITOR_SCAN = {}            # 进程号 → (时间, 结果)
_EDITOR_AX_LOCK = threading.Lock()
_EDITOR_ATEXIT = []


def _editor_ax_set(el, on):
    for k in ("AXManualAccessibility",):
        try:
            ax.set_attr(el, k, bool(on))       # 常报「不支持」,但会生效
        except Exception:   # noqa: BLE001
            pass


def _editor_ax_off_idle():
    """到时间没再用的关回去(定时器调)。辅助功能写入放在锁外(App 卡住时别堵住别人)。"""
    now, off = time.time(), []
    with _EDITOR_AX_LOCK:
        for pid, (el, t) in list(_EDITOR_AX.items()):
            if now - t >= EDITOR_AX_IDLE_S - 0.05:
                off.append(el)
                _EDITOR_AX.pop(pid, None)
                _EDITOR_SCAN.pop(pid, None)
    for el in off:
        _editor_ax_set(el, False)


def _editor_ax_off_all():
    with _EDITOR_AX_LOCK:
        els = [el for el, t in _EDITOR_AX.values()]
        _EDITOR_AX.clear()
        _EDITOR_SCAN.clear()
    for el in els:
        _editor_ax_set(el, False)


def _editor_ax_touch(el, pid):
    with _EDITOR_AX_LOCK:
        first = pid not in _EDITOR_AX
        _EDITOR_AX[pid] = (el, time.time())
        if not _EDITOR_ATEXIT:
            import atexit
            atexit.register(_editor_ax_off_all)
            _EDITOR_ATEXIT.append(1)
    _editor_ax_set(el, True)                 # 每次都设(别的 SeeU 进程 / 工具可能刚关掉)
    tm = threading.Timer(EDITOR_AX_IDLE_S, _editor_ax_off_idle)
    tm.daemon = True
    tm.start()
    return first


def _focused_in_tree(win, limit=EDITOR_AX_NODES, deadline=None):
    """窗口树里报 AXFocused 的控件(列表)和数了多少个控件。超过 deadline(time.time() 时刻)就停。"""
    n, stack, hits = 0, [(win, 0)], []
    while stack and n < limit:
        if deadline is not None and time.time() > deadline:
            break
        e, d = stack.pop()
        n += 1
        if ax.attr(e, "AXFocused") and (ax.attr(e, "AXRole") or "") not in _GENERIC_FOCUS:
            hits.append(e)
        if d < 45:
            for c in ax.attr(e, "AXChildren") or []:
                stack.append((c, d + 1))
    return hits, n


def _editor_term_scan(el, pid):
    """临时打开编辑器的辅助功能结构,找有焦点的控件,看是不是内置终端。结构没出来 / 没找到 → False(跟原来一样)。"""
    now = time.time()
    hit = _EDITOR_SCAN.get(pid)
    if hit and now - hit[0] < EDITOR_SCAN_CACHE_S:
        return hit[1]
    if now - _EDITOR_AX_FAIL.get(pid, 0) < EDITOR_AX_WAIT_S + EDITOR_AX_FAIL_S:
        _editor_ax_touch(el, pid)            # 照样续着开关(结构可能过一会儿就出来了),但这次不等
        return False
    first = _editor_ax_touch(el, pid)
    t0, empty_rounds, out = time.time(), 0, None
    while out is None:
        f = ax.attr(el, "AXFocusedUIElement")
        if not _focus_vague(f) and (ax.attr(f, "AXRole") or "") != "AXWebArea":
            out = _looks_terminal(f, editor=True)
            break
        win = ax.attr(el, "AXFocusedWindow") or ax.attr(el, "AXMainWindow") or (ax.attr(el, "AXWindows") or [None])[0]
        if win is not None:
            hits, n = _focused_in_tree(win, deadline=time.time() + EDITOR_WALK_S)
            if hits:
                out = any(_looks_terminal(h, editor=True) for h in hits)
                break
            if n > 40:               # 结构已经出来了,只是没有控件报焦点
                empty_rounds += 1
                if not first or empty_rounds >= 3:      # 刚打开时树可能只长了一半:多等两拍再下结论
                    out = False
                    break
        if time.time() - t0 > EDITOR_AX_WAIT_S:
            _EDITOR_AX_FAIL[pid] = time.time()
            out = False
            break
        time.sleep(0.25)
    _EDITOR_SCAN[pid] = (time.time(), out)
    return out


def _cdp_terminal(h, tab=None):
    """调试端口那份(Cursor 这类网页壳 App,不只 VS Code)焦点在 xterm 终端里吗。cdp._not_terminal 也查(所有网页壳 App),这里先查、话说得更准;
    浏览器和问不到的当不在(VS Code 那边 cdp 自己还会再查)。"""
    try:
        from seeu import cdp, web
        if web.is_browser(h.app) or h.app == "Visual Studio Code":
            return False
        return bool(cdp.eval(h, cdp._VSC_TERMINAL_JS, tab))
    except Exception:   # noqa: BLE001
        return False


# 「App「窗口标题」」/ press(window=…) 指明了窗口,调试端口那份原来不认,键 / 字进了最新那个页面(几个 VS Code 窗口时进错窗口)。
#   按标题在它的页面里找:完全同名 → 去掉「 — Visual Studio Code」这类后缀同名 → 只有一个包含它的;找不到或有几个都不按。
CDP_NO_WINDOW = ("SeeU 专用那份里认不出标题是「{want}」的窗口(没找到,或有好几个对得上),没按 / 没打,免得进了别的窗口;"
                 "先 see 看一眼窗口标题再试")


def _cdp_tab_for(h, app, window=None):
    """标题 → 调试端口里那个页面的 id;没指明标题返回 None(照旧);认不出抛 ax.AXRetry(wrong_window)。"""
    title = bg.split_target(app)[1] or window
    if not title:
        return None
    from seeu import cdp
    ps = cdp.pages(h)
    strip = lambda t: re.sub(r"\s+[-–—]\s+[^-–—]+$", "", str(t or "")).strip()     # noqa: E731
    for pick in (lambda p: p.get("title") == title, lambda p: strip(p.get("title")) == strip(title),
                 lambda p: len(title) >= 4 and title in str(p.get("title") or "")):
        hit = [p for p in ps if pick(p)]
        if len(hit) == 1:
            return hit[0]["id"]
        if len(hit) > 1:
            break
    raise ax.AXRetry(CDP_NO_WINDOW.format(want=title), "failed", "wrong_window")


def _cdp_handle(app):
    """SeeU 专用那份(调试端口)在跑 → Handle;长进程里没有 cdp 模块就 None。"""
    try:
        from seeu import cdp
        return cdp.running(bg.split_target(app)[0])
    except Exception:
        return None


_ENTER_KEYS = {"space", "return", "enter", "delete", "forwarddelete"}
PASTE_MENU = re.compile(r"粘贴|粘貼|貼上|贴上|\bpaste\b", re.I)


def _key_enters(key, mods=()):
    """这个按键会不会往当前输入框里放东西 / 改它 / 提交它。规则在 safety.key_enters(调试端口那条路也用同一份)。"""
    from seeu import safety
    return safety.key_enters(key, mods)


def _edit_shortcut(item):
    """菜单项自己的快捷键是不是 ⌘V / ⌘X / ⌘Z(跟界面语言无关)。是 → "粘贴" / "按键",不是 → None。"""
    ch = str(ax.attr(item, "AXMenuItemCmdChar") or "").upper()
    try:
        no_cmd = int(ax.attr(item, "AXMenuItemCmdModifiers") or 0) & 8
    except (TypeError, ValueError):
        no_cmd = 0
    if ch in ("V", "X", "Z") and not no_cmd:
        return "粘贴" if ch == "V" else "按键"
    return None


_LABEL_ROLES = {"AXStaticText", "AXImage", "AXCell", "AXGroup", "AXUnknown"}   # 点到的多半是按钮 / 菜单项里面的字、图标、小分组:再往上看
_UP_STOP = {"AXWindow", "AXSheet", "AXDrawer", "AXApplication", "AXWebArea", "AXScrollArea", "AXToolbar", "AXTabGroup", "AXSplitGroup",
            "AXMenu", "AXMenuBar", "AXList", "AXTable", "AXOutline", "AXBrowser"}   # 往上找到这些大容器就停(窗口标题里有 paste 不算)
PASTE_UP = 3             # 往上最多看几层


def _paste_like(el, name=None):
    """按下这个控件是不是等于粘贴 / 剪切 / 撤销:名字写着粘贴,或是带那几个快捷键的菜单项。返回 "粘贴" / "按键" / None。
    名字 = 标题 + 描述;纯文字控件(按钮里那行字)再带上它显示的字。输入框里的内容不算名字。"""
    role = ax.attr(el, "AXRole")
    if name is None:
        name = f'{ax.attr(el, "AXTitle") or ""} {ax.attr(el, "AXDescription") or ""}'
        if role == "AXStaticText":
            name += f' {ax.attr(el, "AXValue") or ""}'
    if PASTE_MENU.search(name):
        return "粘贴"
    if role == "AXMenuItem":
        return _edit_shortcut(el)
    return None


def _paste_target(el, name=None):
    """点这个控件是不是等于粘贴:先看它自己;它只是字 / 图标 / 小分组时,再往上看 PASTE_UP 层(到窗口这类大容器就停)。
    网页视图、自绘界面里按钮常常是「按钮(叫粘贴)套一行字」,清单里两项都有,只看自己的话点里面那行字就绕过去了。"""
    what = _paste_like(el, name)
    if what or ax.attr(el, "AXRole") not in _LABEL_ROLES:
        return what
    cur = el
    for _ in range(PASTE_UP):
        cur = ax.attr(cur, "AXParent")
        if cur is None or ax.attr(cur, "AXRole") in _UP_STOP:
            return None
        what = _paste_like(cur)
        if what:
            return what
    return None


def _tap_secret_block(app, e, x, y):
    """点击也可能等于粘贴 —— 工具栏上叫「粘贴」的按钮、右键菜单里展开的粘贴项,都不经过 act.menu。
    目标是这类控件、而光标在密码框 / 验证码框里 → 返回 refused 结果,否则 None。
    按编号 / 名字点的直接看那个控件;按位置点的先问辅助功能那个位置是什么(只读)。
    镜像、模拟器读不到控件,查不了;问不到是什么控件的照旧放行(在别处点一下本来就是离开密码框的办法)。"""
    if _is_canvas(app):
        return None
    what = None
    try:
        if e is not None:
            name = f'{e.get("title") or ""} {e.get("desc") or ""}'
            if e.get("role") == "AXStaticText":
                name += f' {e.get("value") or ""}'
            what = _paste_target(e["el"], name)
        else:
            el = ax.element_at(ax.app_element(_pid(app))[0], x, y)
            what = _paste_target(el) if el is not None else None
    except Exception:
        what = None
    return _secret_block(app, what) if what else None


DANGER_TAP_ROLES = ("AXButton", "AXMenuItem", "AXMenuBarItem", "AXMenuButton")


def _danger_names_at(app, x, y):
    """按位置点时,问辅助功能那个位置是什么控件(只读);是字 / 图标就往上找 PASTE_UP 层,
    碰到按钮 / 菜单项就返回它的名字。读不到返回 []。"""
    try:
        el = ax.element_at(ax.app_element(_pid(app))[0], x, y)
    except Exception:
        return []
    cur = el
    for _ in range(PASTE_UP + 1):
        if cur is None:
            return []
        role = ax.attr(cur, "AXRole")
        if role in DANGER_TAP_ROLES:
            return [v for v in (ax.attr(cur, "AXTitle"), ax.attr(cur, "AXDescription")) if v]
        if role in _UP_STOP:
            return []
        cur = ax.attr(cur, "AXParent")
    return []


def _tap_danger_block(e, app=None, x=None, y=None):
    """访达废纸篓窗口右上角的「清倒」、确认框里的「清倒废纸篓」、苹果菜单展开后的「关机…」,
    按编号 / 名字点时不经过 act.menu,原来没人查(Linux 补过,Mac 漏了)。按钮、菜单项的名字过一遍菜单那张词表。
    按位置点的原来直接放行(按编号被拒后换位置点同一个按钮就过了)→ 先问那个位置是什么控件再查;
    镜像 / 模拟器(画面类)里读不到控件的查不了,照旧。"""
    if e is not None:
        if e.get("role") not in DANGER_TAP_ROLES:
            return None
        names = [x_ for x_ in (e.get("title"), e.get("desc")) if x_]
    elif app is not None and x is not None and not _is_canvas(app):
        names = _danger_names_at(app, x, y)
    else:
        return None
    from seeu import safety
    try:
        safety.check_menu(names)
        if app is not None and _is_finder(app):
            safety.check_finder_button(names)
    except safety.Refused as ex:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
    if app is not None and names and _run_family(app):  # 编辑器里叫 Run / Debug / 运行 / 调试 的按钮、菜单项不点
        for n in names:
            hit = _run.name_hit(n)
            if hit:
                return _run_refused(hit)
    return None


def _key_danger_block(app, key, pid=None):
    """原生 App 里按回车 / 空格 = 按下默认按钮 / 焦点按钮,原来不看那个按钮是不是「清倒废纸篓」这类。
    回车看焦点控件 + 焦点窗口(和它的表单)的默认按钮,空格只看焦点控件;名字过 _tap_danger_block 同一张词表。读不到就放过。"""
    from seeu import safety
    k = safety.norm_key(key)
    if k not in ("return", "enter", "space") or _is_canvas(app):
        return None
    try:
        app_el = ax.app_element(pid or _pid(app))[0]     # 有打字时记下的进程号就用它(同名多个进程时按名字找会找错)
        f = ax.attr(app_el, "AXFocusedUIElement")
        cands = [f] if f is not None else []
        if k != "space":
            wins = [ax.attr(app_el, "AXFocusedWindow")] + ([ax.attr(f, "AXWindow")] if f is not None else [])
            for w in [w for w in wins if w is not None]:
                for holder in [w] + [c for c in (ax.attr(w, "AXChildren") or []) if ax.attr(c, "AXRole") == "AXSheet"]:
                    d = ax.attr(holder, "AXDefaultButton")
                    if d is not None:
                        cands.append(d)
        for el in cands:
            e = dict(role=ax.attr(el, "AXRole"), title=str(ax.attr(el, "AXTitle") or ""), desc=str(ax.attr(el, "AXDescription") or ""))
            r = _tap_danger_block(e, app)
            if r:
                return r
    except Exception:   # noqa: BLE001
        return None
    return None


def _is_finder(app):
    try:
        n = ax.canon_name(bg.split_target(app)[0])
    except Exception:
        n = str(app)
    return str(n).split("「")[0].strip().lower() in ("finder", "访达")


ACTIVATE_KEYS = {"return", "enter", "space"}     # 会「按下」当前焦点所在按钮的键


PAGE_SCHEMES = {"http", "https", "file"}                 # 网页区的地址是这几种才算「网页里」
# 浏览器自带、内容就是网页的几页也算「网页里」(原来按键被拒,理由还说「不在网页里」):
#   Chrome 的 PDF 查看器(内置插件页)、新标签页、Safari 阅读器。🔴 Safari 阅读器在辅助功能里报的地址没核对过,按 safari-reader: 写
PAGE_URL_OK = re.compile(r"^(chrome-extension://mhjfbmdgcfjbbpaeojofohoefgiehjai/|chrome://(new-tab-page|newtab)(/|$|\?|#)"
                         r"|chrome-search://(local-ntp|most-visited)/|safari-reader:)", re.I)
BROWSER_OWN_PAGE = ("焦点在浏览器自己的页面「{name}」里({scheme} 开头的页,不是普通网页),SeeU 不替你按回车 / 空格"
                    "(这一步请你自己来;只想关掉弹窗可以按 Esc)")
NEUTRAL_SCHEMES = {"", "about-blank", "blob", "data", "javascript"}   # 说明不了是谁的页(内嵌的空白框等):接着往上找
FOCUS_WALK_MAX = 200                                     # 从焦点往上最多找几层(简单网页 11 层;很深的网页也到不了这个数)


def _web_scheme(webarea):
    """网页区地址的协议(小写)。about: 分两种:about:blank / about:srcdoc(网页里嵌的空白框)记成 "about-blank",
    其余 about:(Firefox 的 about:addons、about:preferences 这类浏览器自己的页)照原样返回 "about"。"""
    url = str(ax.attr(webarea, "AXURL") or "").strip()
    m = re.match(r"([a-z][a-z0-9+.-]*):", url, re.I)
    sc = m.group(1).lower() if m else ""
    if sc == "about" and re.match(r"about:(blank|srcdoc)\b", url, re.I):
        return "about-blank"
    return sc


def _el_name(el, default="按钮"):
    name = str(ax.attr(el, "AXTitle") or ax.attr(el, "AXDescription") or "").strip()
    return name[:40] or str(ax.attr(el, "AXRole") or "")[2:] or default


def _browser_ui_why(app, key="return"):
    """按回车 / 空格会按到浏览器自己的按钮 / 页面时,不按的原因;能按回 None。"""
    hit = _browser_ui_focus(app, key)
    if not hit:
        return None
    kind, name, sc = hit
    return (BROWSER_OWN_PAGE.format(name=name, scheme=sc) if kind == "page" else
            f"焦点在浏览器自己的按钮「{name}」上(不在网页里),SeeU 不替你按回车 / 空格"
            f"(这一步请你自己来;只想关掉弹窗可以按 Esc)")


def _browser_ui_focus(app, key="return"):
    """浏览器里按回车 / 空格之前:键盘焦点是不是落在**不是网页**的地方,按下去等于替用户点了浏览器自己的按钮。
    是 → 返回 (种类, 名字):种类 "page" = 浏览器自己的页(分开说),"ui" = 浏览器的按钮 / 控件;否则 None(放行)。
    老问题,跟「浏览器里不长按」同理:把焦点挪到工具栏的插件图标上再回车,
    等于点了「允许这个网站」这类按钮 = AI 替自己批准。
    从焦点往上找网页区,看它的地址:
      http / https / file 的网页里 → 放行;
      浏览器自己的页(插件弹出页 / 侧边栏、设置页、扩展管理页:chrome-extension://、chrome:// …)→ 拒(这些也是「网页区」,只看角色会放行);
      根本不在网页区里(工具栏、弹窗等原生控件):输入框(地址栏、查找栏)和读不到 / 只读到外壳的放行,其余拒;
      另外:不在网页里、而所在窗口 / 对话框有「默认按钮」时,回车会直接触发它(不管焦点在哪)→ 回车也拒(空格不触发,不管)。
    往上找满 FOCUS_WALK_MAX 层还没结果 = 没看清,放行(不拿「不在网页里」去误导)。
    浏览器自己的界面是原生控件,不用开「网页结构」开关也读得到;读不到的基本就是网页里面。"""
    try:
        app_el = ax.app_element(_pid(app))[0]
        f = ax.attr(app_el, "AXFocusedUIElement")
        cur, n, in_web = f, 0, False
        while cur is not None and n < FOCUS_WALK_MAX:
            if ax.attr(cur, "AXRole") == "AXWebArea":
                sc = _web_scheme(cur)
                if sc in PAGE_SCHEMES or PAGE_URL_OK.match(str(ax.attr(cur, "AXURL") or "").strip()):
                    return None
                if sc not in NEUTRAL_SCHEMES:
                    return ("page", _el_name(f), sc)
                in_web = True
            cur = ax.attr(cur, "AXParent")
            n += 1
        if cur is not None:
            return None                                   # 找满上限还没到顶:没看清,放行
        if in_web:
            return None                                   # 在网页区里,只是地址说明不了是谁的(about:blank、读不到地址):照旧放行
        role = ax.attr(f, "AXRole") if f is not None else None
        if key in ("return", "enter"):
            for w in ((ax.attr(f, "AXTopLevelUIElement"), ax.attr(f, "AXWindow")) if f is not None else ()) + (ax.attr(app_el, "AXFocusedWindow"),):
                d = ax.attr(w, "AXDefaultButton") if w is not None else None
                if d is not None:
                    return ("ui", f"{_el_name(d)}(对话框的默认按钮)", None)
        # 删掉「父链半路断了放行」(那是新放宽,原来没有);回到原来的判断,宁可误拒
        if f is None or role in ax.TEXT_ROLES or role in _GENERIC_FOCUS:
            return None
        return ("ui", _el_name(f), None)
    except Exception:
        return None



def _secret_block(app, what, pid=None, max_age=None):
    """光标在密码框 / 新密码框 / 验证码框里 → 返回一条 refused 结果,否则 None。
    认法:辅助功能读目标 App 的焦点控件(同 type());读不到时再看系统的「密码输入状态」是不是这个 App 占着。
    镜像、模拟器读不到控件,查不了(跟打字一样)。pid = 已经知道键要发给哪个进程(同名多进程时查的就是它)。"""
    kind = _focus_secret(app, pid)
    if not kind and not _is_canvas(app):
        try:
            from seeu_lib import input_guard as ig
            sp = ig.secure_input_pid()
            if sp and sp == (pid or _pid(app)):
                kind = "密码框"
        except Exception:
            pass
    if kind:
        return dict(outcome="refused", route=None, tried=[], png=None,
                    reason=f"光标在{kind}里,SeeU 不往里{what}(这一步请你自己来)")
    scr = _shell_screen_secret(app, pid, max_age=max_age)
    if scr and scr[0] == "block":
        return dict(outcome="refused", route=None, tried=[], png=None, reason=SCREEN_SECRET.format(line=scr[1], what=what))
    return None


KEY_NO_CHANGE = "按了,但画面没看出变化(这不等于没生效:一个字、回车提交、挪光标常常看不出来)。先 see 看一眼,别直接重按"


def _key_state(app):
    """按键前后各读一次、拿来比的东西(只读):焦点控件、框里的文字、选区 / 光标位置、焦点窗口和它的标题。
    画面类(镜像、模拟器)和读不到的返回 None。"""
    if _is_canvas(app):
        return None
    try:
        app_el = ax.app_element(_pid(app))[0]
        t0 = time.time()
        f = ax.attr(app_el, "AXFocusedUIElement")
        if f is None and time.time() - t0 >= KEY_REPLY_S:      # App 卡着没回话:不再接着等
            return None
        w = ax.attr(app_el, "AXFocusedWindow")
        v = ax.attr(f, "AXValue") if f is not None else None
        sel = ax.attr(f, "AXSelectedTextRange") if f is not None else None
        return dict(focus=f, role=ax.attr(f, "AXRole") if f is not None else None,
                    text=None if v is None else str(v), sel=_range(sel),
                    win=w, title=ax.attr(w, "AXTitle") if w is not None else None)
    except Exception:
        return None


def _range(v):
    """选区的 AXValue → (起点, 长度);读不出 None。不能直接 str():里面带内存地址,每次读都不一样。"""
    m = re.search(r"location[:=]\s*(\d+)[,\s]+length[:=]\s*(\d+)", str(v)) if v is not None else None
    return (int(m[1]), int(m[2])) if m else None


def _key_change(a, b, text_only=False):
    """text_only = 往输入框打一个普通字:只认同一个框里的文字变了(换窗口、光标动、标题变都可能是别的原因)。
    两次 _key_state 之间变了什么(一句话),没变 / 读不到返回 None。读到一半没了的(None)不算变。"""
    if not a or not b:
        return None
    def moved(k):
        return a[k] is not None and b[k] is not None and a[k] != b[k]
    if text_only:
        return "框里的文字变了" if a["focus"] == b["focus"] and moved("text") else None
    if moved("win"):
        return "换了窗口"
    if moved("focus"):
        return "光标换了地方"
    if moved("text"):
        return "框里的文字变了"
    if moved("sel"):
        return "光标 / 选中的位置变了"
    # 只有窗口标题变了不算按键生效(标题会自己变:计时、下载进度、聊天未读数…),原来会误报 delivered
    return None


def _key_verify(app, r, before, key, mods):
    """原来只看画面变了 0.1% 没有 —— 大窗口里打一个字才 0.02%,字进去了却报 ineffective,AI 照规矩会重按
    (重打一个字、重发一次)。截图看不出来的,再比按键前后的文字、光标、焦点:变了 = delivered;
    没变的也只报 unverified,除非是往原生输入框打一个字、文字和光标都读得到却都没动 = 真没进去,照旧 ineffective。"""
    if r.get("outcome") not in ("ineffective", "unverified") or _is_canvas(app):
        return r
    after = _key_state(app)
    plain = (len(key) == 1 or key == "space") and not {"cmd", "ctrl", "alt"} & set(_norm_mods(mods))
    what = _key_change(before, after, text_only=bool(plain and before and before["role"] in ax.TEXT_ROLES))
    if what:
        r.update(outcome="delivered", note=f"画面没看出来,按控件读到的核实:{what}")
        if r.get("tried"):
            r["tried"][-1] = (r["tried"][-1][0], "delivered")
        return r
    if r["outcome"] == "unverified":
        return r
    if plain and before and after and before["focus"] == after["focus"] and before["sel"] == after["sel"] and before["role"] in ax.TEXT_ROLES and not _chromium(_pid(app)) and not _in_web(after["focus"]) \
            and before["text"] is not None and before["sel"] is not None and after["text"] is not None and after["sel"] is not None:
        return r
    r.update(outcome="unverified", reason=KEY_NO_CHANGE)
    if r.get("tried"):
        r["tried"][-1] = (r["tried"][-1][0], "unverified")
    return r


def _norm_mods(mods):
    from seeu import safety
    return safety.norm_mods(mods)


def _in_web(el):
    """焦点在网页视图里吗(那里的文字读数会慢半拍或读不全,不拿「没变」下结论)。"""
    for _ in range(FOCUS_WALK_MAX):
        if el is None:
            return False
        if ax.attr(el, "AXRole") == "AXWebArea":
            return True
        el = ax.attr(el, "AXParent")
    return False


def press(app, key, *mods, window=None, tab=None):
    """tab:调试端口那份浏览器的标签编号(不给 = 最新开的那个;原来不能指定,按键会进错标签页)。"""
    from seeu import safety
    try:
        safety.check_keys(key, mods)
    except safety.Refused as ex:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
    hit = _run.key_hit(_run_family(app), "mac", safety.norm_key(key), safety.norm_mods(mods))
    if hit:                                             # 编辑器里的运行 / 调试键(F5、⌘R…)不按
        return _run_refused(_run.key_text(safety.norm_key(key), safety.norm_mods(mods)))
    h = _cdp_handle(app)
    if h:
        from seeu import cdp
        if tab in (None, ""):
            try:
                tab = _cdp_tab_for(h, app, window)      # 指明了窗口(标题)就按进那个页面,原来进最新那个
            except ax.AXRetry as ex:
                return dict(outcome=ex.outcome, route="调试端口", tried=[], png=None, reason=str(ex), code=ex.code)
            except Exception:   # noqa: BLE001 —— 列不出页面:交给 cdp.key 自己报
                tab = None
        if _cdp_terminal(h, tab):                       # Cursor 这类(不只 VS Code)的内置终端
            return dict(outcome="refused", route="调试端口", tried=[], png=None, reason=TERMINAL_FOCUS)
        return cdp.key(h, key, *mods, tab=tab)
    # 原生浏览器路线,键落在当前显示的标签页 —— 它的网站不在允许名单就不按(给了 tab 这条路也指定不了标签,照样查当前的)
    # 密码框先报(原来名单外网站的密码框先报「不在名单」,AI 去问加网站,加完照样被密码框拦)
    # 只有会往框里放东西 / 提交的键才提前查(原来 Tab / Esc / 方向键在密码框里也被拒,连离开这个框都做不到)
    sb = None
    if _key_enters(key, mods) and _is_browser_app(app):     # 别的 App 后面 _press_native 照常查
        paste = safety.norm_key(key) in ("v", "y") and {"cmd", "ctrl"} & set(safety.norm_mods(mods))
        sb = _secret_block(app, "粘贴" if paste else "按键")
    if sb:
        return sb
    blk = _browser_allow_block(app, key, mods)
    if blk:
        return blk
    if tab not in (None, ""):          # 原来照按(键进了最前面那页)再附一句 TAB_IGNORED
        from seeu import web
        if web.is_browser(web.canon(bg.split_target(app)[0])) and web.tab_in_front(bg.split_target(app)[0], tab) is False:
            return dict(outcome="refused", route=None, tried=[], png=None, reason=web.BACK_TAB, code="background_tab")
    r = _press_native(app, key, *mods, window=window)
    if tab not in (None, "") and isinstance(r, dict) and r.get("outcome") not in ("refused", "failed"):
        # 标签编号只有调试端口那份浏览器认;隐身 Safari / 插件路线的按键发给窗口,落在它当前显示的那个标签页,原来不吭声
        from seeu import web
        msg = TAB_IGNORED if web.is_browser(web.canon(bg.split_target(app)[0])) else TAB_NOT_BROWSER
        r["note"] = ((r.get("note") or "") + ";" + msg).lstrip(";")
    return r


# 原生浏览器路线(隐身 Safari、用户的 Chrome)按键不查允许名单 —— 名单外网站的表单有焦点时一个回车就提交了。
#   没给 tab 时按键落在键盘焦点窗口当前显示的那个标签页:从焦点往上找网页区读它的地址,找不到再在焦点窗口里找第一个网页区。
#   只管 http / https(有「网站」可言);浏览器自己的页、空白页不归名单管(回车 / 空格另由 _browser_ui_focus 把关)。
#   读不到地址:会往框里放东西 / 提交 / 按下的键不按,别的键(Tab、Esc、方向键…)照旧。I See 开着不查(跟网页层一样)。
PAGE_FOCUS_UNKNOWN = "查不出光标在哪个框里(可能是密码框),这一步没做;先点一下要写的地方再试"
PAGE_URL_UNKNOWN = "读不出这个标签页现在的网址,这一步没做;先 see 一次再试"


def _is_browser_app(app):
    try:
        from seeu import web
        return web.is_browser(web.canon(bg.split_target(app)[0]))
    except Exception:   # noqa: BLE001
        return False


def _focus_in_webarea(app):
    """键盘焦点在不在网页区里:True / False;焦点读不到、父链半路断了 → None(拿不准)。"""
    try:
        app_el = ax.app_element(_pid(app))[0]
        cur = ax.attr(app_el, "AXFocusedUIElement")
        if cur is None:
            return None
        for _ in range(FOCUS_WALK_MAX):
            if cur is None:
                return None
            role = ax.attr(cur, "AXRole")
            if role == "AXWebArea":
                return True
            if role == "AXApplication":
                return False
            cur = ax.attr(cur, "AXParent")
    except Exception:   # noqa: BLE001
        return None
    return None


def _browser_page_url(app):
    """原生浏览器:键盘焦点所在标签页的网址(辅助功能读,不跑 AppleScript、不弹授权框);读不到 None。"""
    try:
        app_el = ax.app_element(_pid(app))[0]
        f = ax.attr(app_el, "AXFocusedUIElement")
        cur = f
        for _ in range(FOCUS_WALK_MAX):
            if cur is None:
                break
            if ax.attr(cur, "AXRole") == "AXWebArea":
                u = str(ax.attr(cur, "AXURL") or "").strip()
                if u and _web_scheme(cur) not in NEUTRAL_SCHEMES:
                    return u
            cur = ax.attr(cur, "AXParent")
        w = _key_window(app_el)
        stack, n = ([(w, 0)] if w is not None else []), 0
        while stack and n < FOCUS_SCAN_NODES:
            e, d = stack.pop(0)
            n += 1
            if ax.attr(e, "AXRole") == "AXWebArea":
                u = str(ax.attr(e, "AXURL") or "").strip()
                if u:
                    return u
                continue
            if d < 25:
                stack.extend((c, d + 1) for c in (ax.attr(e, "AXChildren") or []))
    except Exception:   # noqa: BLE001
        return None
    return None


def _browser_url_by_script(app):
    """辅助功能一直读不到网页区时的退路(Safari 藏着时开的标签,网页区那个节点可能是坏的,等多久都读不到)。
    只在「开关那条路早就开着」(不会弹授权框)、而且只有一个窗口(按键必然进它当前显示的标签)时,用浏览器自己报的当前网址。别的情况 None。"""
    try:
        from seeu import web
        from seeu.web import aejs
        nm = web._name(web.canon(bg.split_target(app)[0]))
        if not web._ae_on(nm):
            return None
        ts = aejs.tabs(nm)
        if len({t.get("window") for t in ts}) != 1:
            return None
        return next((str(t.get("url") or "") or None for t in ts if t.get("active")), None)
    except Exception:   # noqa: BLE001
        return None


def _browser_allow_block(app, key=None, mods=()):
    """原生浏览器按键 / 打字前查允许名单:不让做返回 refused 结果,能做返回 None。不是浏览器、I See 开着都放过。"""
    try:
        from seeu import web
        if not web.is_browser(web.canon(bg.split_target(app)[0])):
            return None
        from seeu import isee
        if isee.active():
            return None
        from seeu.web import aejs
    except Exception:   # noqa: BLE001
        return None
    # 按键只在会提交 / 按下的键(往框里放东西、回车、空格)时查名单;Esc、Tab、方向键、⌘L、⌘W 这类
    #   不改网页内容的键照旧(原来名单外网站所有键都拒,连关掉标签页、离开都做不到)。打字(key=None)照查
    if key is not None:
        from seeu import safety
        if not _key_enters(key, mods) and safety.norm_key(key) not in ACTIVATE_KEYS:
            return None
    # 焦点读得到、而且不在网页区里(地址栏、搜索框这类浏览器自己的界面)→ 不归名单管
    # (原来退回去读当前标签页的网址:停在名单外的页时连在地址栏输网址离开都被拦)。跳到新页后的下一步照样查。
    if _focus_in_webarea(app) is False:
        return None
    url = _browser_page_url(app)
    if url is None:
        try:
            _focus_secret(app)          # Chrome 这类要先开「网页结构」开关才读得到网页区(有间隔限制,只读、不按)
        except Exception:   # noqa: BLE001
            pass
        url = _browser_page_url(app)
    if url is None:
        url = _browser_url_by_script(app)
        if url is not None:
            # 走到这里 = 辅助功能什么都读不到,前面那道密码框检查也等于没查 → 在网页里再查一次;查不出也不打
            from seeu import web as _w
            if not re.match(r"https?://", url, re.I):
                return None
            ok_site = aejs.is_allowed(url)            # 名单外的先按名单说清,别在人家网页里跑程序
            kind = _w.focus_secret(_w.canon(bg.split_target(app)[0])) if ok_site else ""
            if kind is None:
                return dict(outcome="refused", route=None, tried=[], png=None, reason=PAGE_FOCUS_UNKNOWN, code="not_allowed")
            if kind:
                return dict(outcome="refused", route=None, tried=[], png=None, reason=f"光标在{kind}里,SeeU 不碰(这一步请你自己来)", code="refused")
    if url is None:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=PAGE_URL_UNKNOWN, code="not_allowed")
    if not re.match(r"https?://", url, re.I):
        return None
    if aejs.is_allowed(url):
        return None
    o = aejs.origin(url) or url
    return dict(outcome="refused", route=None, tried=[], png=None, code="not_allowed",
                reason=f"这个网站({o})不在 SeeU 允许名单里,不往里按键 / 打字(AI 问你时答应就行;也可以终端 python3 -m seeu allow {o})")


TAB_IGNORED = "给了 tab,但这条路线指定不了标签页:键发给了浏览器窗口当前显示的那个标签页(不一定是 tab 指的那个),先 see 核对"
TAB_NOT_BROWSER = "给了 tab,但 tab 只对浏览器有用,这个 App 不是浏览器:没用上,键照常发给了这个 App"


# 带 ⌘ 的快捷键先按「快捷键正好是它」的菜单项。
#   DeepSeek Harness(网页壳)后台发 ⌘A 不全选(只有删除生效,只删了一个字)—— 网页壳 App 的 ⌘ 快捷键靠菜单栏接,
#   后台发给进程的键盘事件进不了菜单。按菜单项是辅助功能直接按下,后台可用、能确认按到;菜单里没有这个快捷键就照旧发按键。
#   只管:单个字符的键 + 带 ⌘、没指明窗口(菜单只作用于 App 的当前窗口)、不是浏览器 / 镜像 / 模拟器。SEEU_NO_MENU_KEY=1 关掉。
MENU_KEY_CACHE_S = 60.0       # 一个 App 的「快捷键 → 菜单路径」记这么久
MENU_KEY_MAX_ITEMS = 1500     # 一次最多看这么多个菜单项(防菜单巨大的 App 拖慢)
MENU_KEY_DEPTH = 2            # 顶层菜单 + 一层子菜单(「格式 › 字体 › 粗体」这种)
_MENU_KEYS = {}               # 进程号 → (时间, {(字符, 修饰位): 菜单路径})
MENU_KEY_NOTE = "这个快捷键 SeeU 是按菜单「{path}」做的(效果相同,后台更可靠)"
MENU_KEY_TIMEOUT = "按了对应的菜单项,但 App 迟迟没回话(多半弹了对话框或正忙),动作可能已经生效;没有再发一次按键(免得做两遍)。先 see 看一眼"
# v2.0.0:App 不在前台时,菜单里的「全选」可能发不到网页输入框 —— 菜单按下去了,框里却没选中;
#   原来照样报 delivered,AI 接着按删除只删了一个字。按完读回当前输入框的选区,不是整段就改报 unverified。
SELECT_ALL_NOT_SELECTED = ("按了菜单里的「全选」,但输入框里的字没被全选(App 不在前台时,网页做的输入框常收不到菜单的全选);"
                           "接着按删除只会删掉光标旁边的字。先 see 看一眼")
SELECT_ALL_CHECK_S = 0.6       # 菜单全选按完,等选区变过来的上限
_MOD_BITS = {"shift": 1, "alt": 2, "ctrl": 4}     # 跟 AXMenuItemCmdModifiers 一样(8 = 不带 ⌘)


def _menu_key_bits(mods):
    """press 的修饰键 → (带不带 ⌘, 菜单那套修饰位)。"""
    from seeu import safety
    m = set(safety.norm_mods(mods))
    return "cmd" in m, sum(b for n, b in _MOD_BITS.items() if n in m)


def _menu_shortcuts(pid):
    """这个 App 菜单栏里「(小写字符, 修饰位) → 菜单路径(标题元组)」。跳过苹果菜单(第一个)。读不出返回 {}。纯读,不按。"""
    now = time.time()
    hit = _MENU_KEYS.get(pid)
    if hit and now - hit[0] < MENU_KEY_CACHE_S:
        return hit[1]
    out, n = {}, [0]
    try:
        bar = ax.attr(ax.app_element(pid)[0], "AXMenuBar")
    except Exception:   # noqa: BLE001
        bar = None

    def walk(box, path, depth):
        items = ax.attr(box, "AXChildren") or []
        if len(items) == 1 and ax.attr(items[0], "AXRole") == "AXMenu":
            items = ax.attr(items[0], "AXChildren") or []
        for it in items:
            n[0] += 1
            if n[0] > MENU_KEY_MAX_ITEMS:
                return
            title = str(ax.attr(it, "AXTitle") or "")
            if not title:
                continue
            ch = str(ax.attr(it, "AXMenuItemCmdChar") or "")
            if len(ch) == 1 and ch.isprintable() and not ch.isspace():
                try:
                    bits = int(ax.attr(it, "AXMenuItemCmdModifiers") or 0)
                except (TypeError, ValueError):
                    bits = 0
                if not bits & 8:
                    out.setdefault((ch.lower(), bits & 7), path + (title,))
            if depth < MENU_KEY_DEPTH and ax.attr(it, "AXChildren"):
                walk(it, path + (title,), depth + 1)

    if bar is not None:
        for top in (ax.attr(bar, "AXChildren") or [])[1:]:       # [0] 是苹果菜单(锁屏、关机、强制退出这些),不碰
            t = str(ax.attr(top, "AXTitle") or "")
            if t:
                walk(top, (t,), 1)
    _MENU_KEYS[pid] = (now, out)
    return out


def _press_via_menu(app, key, mods, check):
    """能按对应菜单项就按,返回结果;不归这条路管 / 菜单里没有 / 菜单按之前就失败 → None(调用方照旧发按键)。
    菜单已经按下去的(哪怕画面没变)不再退回发按键,免得 ⌘V 这类按两次。"""
    from seeu import safety
    if os.environ.get("SEEU_NO_MENU_KEY") == "1" or check is not None or _is_canvas(app):
        return None
    k = safety.norm_key(key)
    has_cmd, bits = _menu_key_bits(mods)
    if not has_cmd or len(k) != 1:
        return None
    try:
        from seeu import web
        if web.is_browser(web.canon(bg.split_target(app)[0])):
            return None
        path = _menu_shortcuts(_pid(app)).get((k.lower(), bits))
    except Exception:   # noqa: BLE001
        return None
    if not path:
        return None
    r = menu(app, *path)
    oc = r.get("outcome")
    # 菜单项打开的是独占对话框 / App 正卡着时,按下去要等超时才返回 -25204(做不完),
    #   但动作多半已经发生 → 不再退回发按键(免得同一个快捷键做两遍),报 unverified 让 AI 先看一眼
    if oc == "failed" and any("-25204" in str(s) for _, s in (r.get("tried") or [])):
        r.update(outcome="unverified", reason=MENU_KEY_TIMEOUT)
    elif oc == "failed" and not any(str(s).startswith("delivered") or s == "unverified" for _, s in (r.get("tried") or [])):
        _MENU_KEYS.pop(_pid(app), None)          # 菜单变了(灰了、没了):下次重新找,这次照旧发按键
        return None
    if oc == "ineffective":
        r.update(outcome="unverified", reason=KEY_NO_CHANGE)
    # 只核实真是「全选」菜单的单独 ⌘A;App 卡着没回话(MENU_KEY_TIMEOUT)那种不核实:那句说明更准,也免得多等
    if k.lower() == "a" and bits == _menu_key_bits(("cmd",))[1] and r.get("outcome") in ("delivered", "unverified") \
            and r.get("reason") != MENU_KEY_TIMEOUT and str(path[-1]).strip().lower() in SELECT_ALL_TITLES \
            and _select_all_done(app) is False:
        r.update(outcome="unverified", reason=SELECT_ALL_NOT_SELECTED)
    note = MENU_KEY_NOTE.format(path=" › ".join(path))
    r["note"] = ((r.get("note") or "") + ";" + note).lstrip(";")
    return r


SELECT_ALL_TITLES = {"全选", "全選", "全部选择", "全部選取", "select all"}   # 菜单最后一级是这些才核实(少数 App 的 ⌘A 是别的功能)


def _utf16_len(s):
    """辅助功能的文字位置按 UTF-16 计数(emoji 占 2 个),Python 的 len 按字符数,两边要对齐。"""
    return len(s.encode("utf-16-le")) // 2 if isinstance(s, str) else 0


def _focused_text_now(app):
    """当前有焦点的输入框:先直接问 App 的焦点控件(一次调用;后台的网页壳 App 里输入框常不标 AXFocused),
    不是输入框再退回遍历控件树找标着有焦点的(原来的找法)。"""
    try:
        el, _ = ax.app_element(_pid(app))
        f = ax.attr(el, "AXFocusedUIElement")
        if f is not None and ax.attr(f, "AXRole") in ax.TEXT_ROLES:
            return f
    except Exception:   # noqa: BLE001
        pass
    return _focused_text_el(app)


def _select_all_done(app):
    """菜单「全选」按完后,当前有焦点的输入框是不是整段选中了:True / False;
    找不到有焦点的输入框、框是空的、读不出选区 → None(核实不了,照原来的结果报)。"""
    try:
        f = _focused_text_now(app)
        if f is None:
            return None
        n = _utf16_len(ax.attr(f, "AXValue") or "")
        if n == 0:
            return None
        t0, got = time.time(), None
        while True:
            got = ax._axvalue(ax.attr(f, "AXSelectedTextRange"), ["location", "length"])
            if got and int(got[0]) == 0 and int(got[1]) >= n:
                return True
            if time.time() - t0 > SELECT_ALL_CHECK_S:
                break
            time.sleep(0.1)
        return False if got else None
    except Exception:   # noqa: BLE001
        return None


AX_SELECT_ALL_APPS = _apps.AX_SELECT_ALL_APPS      # 名单在 seeu/apps.py
AX_SELECT_ALL_WAIT_S = 2.5       # 开关写下去后,文本框出现在树里要 1~2 秒
AX_SELECT_ALL_READBACK_S = 1.0   # 写完立刻读回可能还是旧值
AX_SELECT_ALL_NOTE = "全选是 SeeU 直接把输入框里的文字设成选中做的(这个 App 在后台时 ⌘A 不生效)"
# 文本编辑隐藏时:App 隐藏时没有当前窗口,「编辑 → 全选」是灰的、直接发 ⌘A 也不认。
#   → 菜单那条路走不通时,原生 App 也直接设选中范围(fallback=True):不开 AXManualAccessibility(VS Code 会进读屏模式),
#   找不到有焦点的文本框就算了;浏览器、画布类不走(照旧发键)。读回核对上才算 delivered。
AX_SELECT_ALL_FALLBACK_NOTE = "全选是 SeeU 直接把输入框里的文字设成选中做的(这时菜单里的「全选」是灰的,⌘A 不生效)"
_AX_SELALL_ON = set()            # 已经开过开关的进程号
AX_SELECT_ALL_WINDOW_NOTE = "全选是 SeeU 直接把输入框里的文字设成选中做的(先核对过键盘焦点就在指明的窗口里)"


def _bundle_of(pid):
    from AppKit import NSRunningApplication
    ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return str(ra.bundleIdentifier() or "") if ra is not None else ""


def _focused_text_el(app):
    for e in ax.elements(app, include_menu=False):
        if e["role"] in ax.TEXT_ROLES and ax.attr(e["el"], "AXFocused"):
            return e["el"]
    return None


def _select_all_ax(app, key, mods, check, fallback=False):
    """⌘A 在名单里的 App 上:直接设选中范围,核对过返回 delivered;不归这条路管 / 找不到框 / 没核对上 → None(照旧走菜单 / 发键)。
    fallback=True:菜单那条路没走成时给所有原生 App 用(不看名单、不开辅助功能树开关、不等框出现)。"""
    from seeu import safety
    if os.environ.get("SEEU_NO_AX_SELECT_ALL") == "1" or check is not None:
        return None
    if safety.norm_key(key).lower() != "a" or set(safety.norm_mods(mods)) != {"cmd"}:
        return None
    try:
        safety.check_app(app)              # 宿主 / 终端这些照旧由后面的正常流程拒绝
        el, pid = ax.app_element(_pid(app))
        if fallback:
            from seeu import web
            if web.is_browser(web.canon(bg.split_target(app)[0])) or _is_canvas(app):
                return None
        elif _bundle_of(pid) not in AX_SELECT_ALL_APPS:
            return None
        if not fallback and pid not in _AX_SELALL_ON:
            try:
                ax.set_attr(el, "AXManualAccessibility", True)
            except Exception:   # noqa: BLE001
                pass
            _AX_SELALL_ON.add(pid)
        t0 = time.time()
        f = _focused_text_el(app)
        while f is None and not fallback and time.time() - t0 < AX_SELECT_ALL_WAIT_S:
            time.sleep(0.25)
            f = _focused_text_el(app)
        if f is None:
            return None
        n = _utf16_len(ax.attr(f, "AXValue") or "")     # 按 UTF-16 计数,框里有 emoji 时原来会少选末尾几个字
        ax.set_attr(f, "AXSelectedTextRange", ax._AX["AXValueCreate"](ax.kAXValueCFRangeType, (0, n)))
        t0 = time.time()
        while True:
            got = ax._axvalue(ax.attr(f, "AXSelectedTextRange"), ["location", "length"])
            if got and int(got[0]) == 0 and int(got[1]) == n:
                break
            if time.time() - t0 > AX_SELECT_ALL_READBACK_S:
                return None
            time.sleep(0.1)
    except Exception:   # noqa: BLE001
        return None
    return dict(outcome="delivered", route="辅助功能全选", tried=[("辅助功能全选", "delivered")], png=None,
                note=AX_SELECT_ALL_FALLBACK_NOTE if fallback else AX_SELECT_ALL_NOTE)


def _select_all_in_window(app, key, mods, check):
    """指明了窗口(「文本编辑「a.txt」」)的单独 ⌘A。上面两条路见 check 都不走,只剩后台按键,
    而文本编辑这类 App 在后台不认 ⌘A → 没全选。
    这里先用 check 核对键盘焦点就在指明的窗口,过了再直接设选中;核对没过 / 不归这条路管 / 设不上 → None,
    照旧走后台按键(那里会再核一次窗口,wrong_window、no_reply 照常报)。菜单那条照旧不走。"""
    from seeu import safety
    if check is None or os.environ.get("SEEU_NO_AX_SELECT_ALL") == "1":
        return None
    if safety.norm_key(key).lower() != "a" or set(safety.norm_mods(mods)) != {"cmd"}:
        return None
    try:
        check(_pid(app))
    except Exception:   # noqa: BLE001
        return None
    r = _select_all_ax(app, key, mods, None) or _select_all_ax(app, key, mods, None, fallback=True)
    if r:
        r["note"] = AX_SELECT_ALL_WINDOW_NOTE     # 这条路没去看菜单:别借 fallback 那句「菜单里的全选是灰的」
    return r


def _press_native(app, key, *mods, window=None):
    """press 去掉调试端口那条路之后的部分(按键发给 App 的进程 / 窗口)。"""
    from seeu import safety
    # 原来只有 type() 查密码框 / 验证码框,逐个按键或 ⌘V 粘贴能绕过去
    box, check = {}, _key_window_check(app, window)
    if check and _no_reply(app):      # App 卡着时截图、找窗口每一步都要等满 2 秒,最后反正不按 → 先问一句
        want = bg.split_target(app)[1] or window   # 放在密码框检查前面,不然卡着时那几步先各等 2 秒
        return dict(outcome="failed", code="no_reply", route=None, tried=[], png=None, reason=KEY_NO_REPLY.format(want=want))
    r = _key_danger_block(app, key)
    if r:
        return r
    if _focus_terminal(app):          # 编辑器内置终端(辅助功能 / 后台按键这条路原来不查)
        return dict(outcome="refused", route=None, tried=[], png=None, reason=TERMINAL_FOCUS)
    what = "按键"
    if _key_enters(key, mods):
        paste = safety.norm_key(key) in ("v", "y") and {"cmd", "ctrl"} & set(safety.norm_mods(mods))
        what = "粘贴" if paste else "按键"
        r = _secret_block(app, what)
        if r:
            return r
    from seeu import web
    nk = safety.norm_key(key)
    if nk in ACTIVATE_KEYS and web.is_browser(web.canon(app)):
        why = _browser_ui_why(app, nk)       # 放在密码框检查后面:那一步已经替 Chrome 开过「网页结构」开关
        if why:
            return dict(outcome="refused", route=None, tried=[], png=None, reason=why)
    sr = _select_all_ax(app, key, mods, check)      # 名单里的网页壳 App,⌘A 直接设选中范围
    if sr:
        return sr
    fmt = None
    if _is_format_key(nk, mods) and not _run_family(app):      # 编辑器里 ⌘B 是别的功能
        try:
            fmt = _format_ready(app, check)          # 选着字按 ⌘B 这类:窗口不是键盘窗口时菜单是灰的、发键也不认
        except ax.AXRetry as ex:
            return dict(outcome=ex.outcome, route=None, tried=[], png=None, reason=str(ex))
    mr = _press_via_menu(app, key, mods, check)      # ⌘ 快捷键先按对应菜单项(上面那些安全检查都过了才到这)
    if mr:
        return _format_key_done(mr, fmt)
    sr = _select_all_ax(app, key, mods, check, fallback=True)   # 菜单灰了(App 隐藏)/ 没有全选菜单 → 直接设选中
    if sr:
        return sr
    sr = _select_all_in_window(app, key, mods, check)   # 指明了窗口的 ⌘A:核对焦点在那个窗口后直接设选中
    if sr:
        return sr

    def act():
        g = _geo(app, by_title=True) if check else _geo(app)
        cx, cy = g["x"] + g["w"] / 2, g["y"] + g["h"] / 2
        hit = bg.window_of(app, cx, cy) if check else None
        if check:
            check(hit[0] if hit else _pid(app))      # 🔴 在 _prepare 之前:它会给窗口发「获得焦点」记录,发了再拒绝就晚了
        if hit and g.get("id") and hit[1] != g["id"]:
            # 中心点上盖着同 App 的另一个窗口:不给它发焦点记录(焦点本来就在要按的窗口里,不用再聚焦)
            pid = hit[0]
            bg.check_called_out(pid)
            bg._safety(pid)
        else:
            pid, wid, _ = bg._prepare(app, cx, cy, keys=True)
            bk.revive_safari(pid, wid, key, mods)        # Safari 不收键时先垫一下,在下面那几项核对之前
        # 按键前的样子要在聚焦之后读,不然 SeeU 自己换的焦点会被当成「按键生效」
        if check:
            time.sleep(0.15)
            _rebase()                     # 窗口聚焦会变亮:画面对比的「按键前」也从这时算起
        elif not _is_canvas(app):
            time.sleep(0.15)              # 没指明窗口也等焦点换完再读「按键前」
        box["before"] = _key_state(app)
        if _key_enters(key, mods):        # 开头那次查完又截图又聚焦,焦点可能已经到密码框里了 → 发键前再查一次
            b = _secret_block(app, what, pid, max_age=RECHECK_MAX_AGE_S)   # 认字那条也重认,不用开头的缓存
            if b:
                raise ax.AXRefused(b["reason"])
        if _focus_terminal(app, pid):
            raise ax.AXRefused(TERMINAL_FOCUS)
        if check:
            check(pid)                    # 紧贴着发键再核一次
        bk.press(pid, key, mods)
    r = _ladder(app, [("后台按键", act)], min_change=0.001, expect_factory=_fine_expect(app, min_change=0.001))
    try:
        return _format_key_done(_key_verify(app, r, box.get("before"), nk, mods), fmt)
    except Exception as ex:   # noqa: BLE001      键已经发出去了:核实出错不能报 failed(AI 会重按)
        if r.get("outcome") == "ineffective":
            r.update(outcome="unverified", reason=KEY_NO_CHANGE)
            print(f"[SeeU] 按键核实出错:{ex!r}", file=sys.stderr)
        return r


def menu(app, *path):
    from seeu import safety
    try:
        safety.check_menu(path)
    except safety.Refused as ex:
        return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
    hit = _run.menu_hit(_run_family(app), path)         # 编辑器的 Run / Debug 菜单、Run Task 这类菜单项不点
    if hit:
        return _run_refused(hit)
    # 菜单里的「粘贴」跟 ⌘V 是同一件事。先按文字认(哪一级写着粘贴都算)……
    if any(PASTE_MENU.search(str(p)) for p in path):
        r = _secret_block(app, "粘贴")
        if r:
            return r

    def guard(item):
        # 危险菜单项(清倒废纸篓 ⌘⇧⌫、注销 ⌘⇧Q…)词表只认中英文,别的语言界面再按它自己的快捷键认
        safety.check_menu_shortcut(ax.attr(item, "AXMenuItemCmdChar"), ax.attr(item, "AXMenuItemCmdModifiers"),
                                   ax.attr(item, "AXMenuItemCmdGlyph"), ax.attr(item, "AXMenuItemCmdVirtualKey"))
        # ……再按菜单项自己的快捷键认(文字只认中英文,日文、德文界面的「粘贴」认不出;快捷键跟语言无关)。⌘X 剪切同理。
        what = _edit_shortcut(item)
        if what:
            r = _secret_block(app, what)
            if r:
                raise ax.AXRefused(r["reason"])

    who = _pid(app) if bg.split_target(app)[1] else app   # 带「标题」的按进程号找菜单栏(同名多实例)
    return _ladder(app, [("菜单", lambda: _keep_front(app, lambda: ax.menu(who, *path, guard=guard)))], min_change=0.001)


MENU_FRONT_WATCH_S = 1.2   # 菜单按下后盯多久前台(App 自己激活常晚几百毫秒)


def _keep_front(app, fn):
    """备忘录「New Note」菜单会把备忘录拉到前台,用户打的字被抢走。
    做菜单前记下前台和目标藏没藏;做完盯一会儿,目标被拉到前台就马上把前台还给原来的程序,原来藏着的再藏回去。"""
    from AppKit import NSRunningApplication
    from seeu_lib import input_guard as ig
    pid = _pid(app)
    before = ig.frontmost_app()
    ra = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None
    was_hidden = bool(ra and ra.isHidden())
    # 目标窗口在别的桌面 → 菜单一把它带到前面,人就被切到那个桌面。事先知道,先弹悬浮标再做;
    # 在同一个桌面的,等真看到它跑到前面那一刻再弹(多数菜单不会把程序带到前面,不白弹)
    desk = bool(before and before["pid"] != pid and _other_desktop(app))
    told = desk and jump_notice(app, desk=True, wait=True)
    try:
        return fn()
    finally:
        # 菜单动作抛错(按到一半菜单项没了、被安全底线拦下…)时 App 也可能已经被拉到前台 → 照样还前台
        if before and before["pid"] != pid:        # 本来就在前台(用户自己在用它),不管
            t0 = time.time()
            while time.time() - t0 < MENU_FRONT_WATCH_S:
                fa = ig.frontmost_app()
                if fa and fa["pid"] == pid:
                    if not told:
                        jump_notice(app, desk=desk)
                    try:
                        ig._activate_pid(before["pid"], before.get("bundle"))
                        if was_hidden and ra:
                            ra.hide()
                    except Exception:   # noqa: BLE001 —— 还不回去也别盖掉原来的错
                        pass
                    print(f"[SeeU] 「{app}」做菜单时自己跑到了前台,已把前台还给「{before['name']}」", file=sys.stderr)
                    break
                time.sleep(0.05)


DRAG_SAME_PT = 5     # 起点终点相差几点以内算「同一处」(松手时还在按钮上 = 点了它)


def drag(app, pts, hold_ms=0, allow=None):
    """拖动。pts = 屏幕点列表。
    iPhone 镜像先后台拖(bgclick.drag 私有接口;镜像里后台画手势解锁、翻面板 11 月起一直在用),
    画面没变 / 私有接口失效再借真鼠标,跟 Windows 一样。别的 App 后台拖不动,照旧直接真鼠标。"""
    x0, y0 = pts[0]
    from seeu import web as _web
    if _web.is_browser(_web.canon(app)):     # 跟长按同一个口子(起点终点同一处的拖动就是按屏幕位置点一下,绕开允许名单)
        return dict(outcome="refused", route=None, tried=[], png=None,
                    reason="浏览器里不能拖动(拖动是按屏幕位置点,会绕开网页的允许名单);点网页上的东西用 tap,按编号")
    bad = _stale_pixel(app)          # 拖动全靠截图位置
    if bad:
        return bad
    blocked = _tap_secret_block(app, None, x0, y0)     # 起点终点同一处的拖动也是一次点击
    if blocked:
        return blocked
    x1, y1 = pts[-1]
    if abs(x1 - x0) <= DRAG_SAME_PT and abs(y1 - y0) <= DRAG_SAME_PT:
        blocked = _tap_danger_block(None, app, x0, y0)     # 同上,点到「清倒废纸篓」这类按钮也拦
        if blocked:
            return blocked

    def act(ig):
        _cursor(app, "move", x0, y0, mode="real", force=True)
        from seeu import safety
        safety.check_point(x0, y0)
        safety.check_point(x1, y1)        # 终点也查(原来只查起点:松手落在 SeeU 自己的浮标上)
        # 起点、终点、中间点全在同一个 AI 看过的弹窗里面(拖对话框里的滑块)才放开;拖进 / 拖出弹窗照旧拦
        inside = _has_modal(app) and _in_modal(app, list(pts))

        def do():
            if inside:
                _modal_recheck(app, list(pts))
                _seen_modals.pop(app, None)
            # 去掉「终点必须落在本 App 窗口」(拖窗口边、拖到桌面 / 别的 App / 程序坞都被拒);
            #   终点只过上面的 safety.check_point(不落在 SeeU 自己的浮标上)
            mi.qdrag(pts, hold_ms=hold_ms)
        ig.guarded(x0, y0, ax.local_name(bg.split_target(app)[0]), do=do, check_modal=not inside)
        _cursor(app, "move", *pts[-1], mode="real", force=True)
    r = None
    if _bg_drag_ok(app):
        rel = [_rel(app, x, y) for x, y in pts]

        def bg_drag():
            ab = [_abs(app, rx, ry) for rx, ry in rel]      # 按窗口当时位置换算(排队时窗口可能被挪)
            _cursor(app, "move", *ab[0])
            try:
                bg.drag(app, ab, hold_ms=hold_ms)
            finally:
                _cursor(app, "move", *ab[-1])
        r = _ladder(app, [("后台拖动", bg_drag)])
        # 同点击:全是出错(私有接口失效)才算「后台走不通」;画面变了、拿不准、被拒都不再借真鼠标拖第二遍
        broke = (r["outcome"] == "failed" and r["tried"] and all(str(t[1]).startswith("error:") for t in r["tried"]))
        if r["outcome"] != "ineffective" and not broke:
            return r
    if not real_allowed(allow):
        if r is not None:          # 后台拖过了、没效果
            if real_mode() == "ask":
                return _ask_user(r, "ask.drag", app)
            r["reason"] = NO_REAL_NOTE
            r.setdefault("code", REAL_OFF)
            return r
        r = dict(outcome="refused", route=None, tried=[], png=None,
                 reason="拖动要借用户的鼠标(这个 App 后台拖不动;只有 iPhone 镜像能后台拖),设置.json「借用鼠标」= 关,没做。要拖请用户自己拖,或请用户把设置改成开")
        return _ask_user(r, "ask.drag", app) if real_mode() == "ask" else r
    r2 = _ladder(app, [("真鼠标拖动", _real_mouse(app, act, modal=lambda: (list(pts), None)))])
    if r is not None:
        r2["tried"] = r["tried"] + r2["tried"]
        _busy_after_bg(r, r2)
    return r2


def _bg_drag_ok(app):
    """这个 App 先试后台拖吗:只有 iPhone 镜像(bgclick.PRIME_APPS)。SEEU_NO_BG_DRAG=1 关掉(直接真鼠标,老做法)。"""
    if os.environ.get("SEEU_NO_BG_DRAG") == "1":
        return False
    return bg.split_target(app)[0] in bg.PRIME_APPS


# ---------------------------------------------------------------- 镜像固定动作(自带状态检查)
# ⌘1~⌘4 都是开关,状态会被上一次带过来;从 Spotlight 开的 App 按 Home 会落回 Spotlight 结果页。
SPOTLIGHT_MARKS = ("Top Hit", "Suggestions", "Siri Suggestions", "Search in App")


def _mirror_texts(app):
    return [i["text"] for i in see(app)["items"]]


def _in_spotlight(t):
    return any(m in x for x in t for m in SPOTLIGHT_MARKS)      # 认字常带尾巴(如「Search in App G」),按包含比


def _typed_in_spotlight(app, name):
    """字进搜索框了吗:打进去后会出搜索结果(空 Spotlight 只有一个 Search 框,没有这些字)。"""
    t = _mirror_texts(app)
    return _in_spotlight(t) or any(name.lower() in x.lower() for x in t)


# 镜像「显示」菜单:英文名读过;简体中文的菜单项从系统自带的语言表核对过(Home Screen = 主屏幕、Spotlight = 聚焦,
# 镜像程序包里 ScreenContinuityUI.framework 的 Localizable.loctable);顶层「显示」是 macOS 标准菜单名
MIRROR_MENU = {"Home Screen": (("View", "Home Screen"), ("显示", "主屏幕")),
               "Spotlight": (("View", "Spotlight"), ("显示", "聚焦"), ("显示", "聚焦搜索"), ("显示", "Spotlight"))}


def _mirror_menu(app, item):
    """按镜像菜单,英文名找不到菜单项再试中文名。返回最后一次 menu() 的结果。"""
    r = {"outcome": "failed", "tried": []}
    for path in MIRROR_MENU[item]:
        r = menu(app, *path)
        if r.get("outcome") != "failed" or "菜单里没有" not in str(r.get("tried")):
            return r        # 按到了(画面没变也算按到),或者是别的原因失败,不再换名字
    return r


def _menu_failed(r):
    return r.get("outcome") in ("failed", "refused")


def mirror_home(app="iPhone Mirroring", tries=3):
    """回主屏并确认不在 Spotlight 上。返回 {outcome, texts}。"""
    t = []
    for _ in range(tries):
        r = _mirror_menu(app, "Home Screen")
        if _menu_failed(r):         # 原来不看菜单结果,菜单没按成、画面里又没 Spotlight 字样就报了 delivered
            why = r.get("reason") or (r.get("tried") or [("", "")])[-1][1]
            return {"outcome": "failed", "reason": f"镜像菜单「主屏幕」没按成,没回到主屏:{why}", "tried": r.get("tried")}
        time.sleep(1.2)
        t = _mirror_texts(app)
        if _in_spotlight(t):
            _mirror_menu(app, "Spotlight")
            time.sleep(1.2)
            t = _mirror_texts(app)
        if not _in_spotlight(t):
            return {"outcome": "delivered", "texts": t}
    return {"outcome": "ineffective", "texts": t}


def mirror_open_app(name, app="iPhone Mirroring"):
    """镜像里开 App,全程后台:回主屏 → 开 Spotlight(确认开了)→ 打名字回车(确认离开 Spotlight)。
    名字中英文都行(后台直接塞字,不走剪贴板)。"""
    h = mirror_home(app)
    if h["outcome"] != "delivered":
        return {"outcome": "failed", "step": "回主屏", "reason": h.get("reason")}
    home = _mirror_texts(app)
    _mirror_menu(app, "Spotlight")
    time.sleep(1.2)
    t = _mirror_texts(app)
    if t == home or ("Calendar" in t and "Calendar" in home):
        return {"outcome": "failed", "step": "开 Spotlight(画面没变)"}
    r = type(app, name)
    time.sleep(1.0)
    if not _typed_in_spotlight(app, name):      # Spotlight 开着但框没聚焦(没光标)时打不进,点一下再打一次
        hit = [i for i in see(app)["items"] if i["text"].endswith("Search")]
        if not hit:
            return {"outcome": "ineffective", "step": "打不进搜索框,也没找到搜索框", "type": r}
        bg.tap(app, hit[-1]["x"], hit[-1]["y"])      # bg.tap 要屏幕点(原来传了相对窗口的偏移)
        time.sleep(0.8)
        r = type(app, name)
        time.sleep(1.0)
        if not _typed_in_spotlight(app, name):
            return {"outcome": "ineffective", "step": "点过搜索框还是打不进字", "type": r}
    press(app, "return")
    time.sleep(1.5)
    t = _mirror_texts(app)
    if _in_spotlight(t):
        return {"outcome": "ineffective", "step": "回车后还在 Spotlight", "type": r}
    return {"outcome": "delivered", "texts": t[:10]}


# ---------------------------------------------------------------- 命令行

def _report(r):
    if isinstance(r, Exception):
        if isinstance(r, ax.AXRefused):         # 安全底线拦的(含 see 被拦)报 refused、退出码 3
            print(f"refused  {r}")
            return 3
        print(f"failed  {r}")
        return 1
    print(f"{r['outcome']}  路线={r.get('route')}  试过={r.get('tried')}  截图={r.get('png')}")
    if r.get("hit"):                    # 按到的是哪个控件
        print(f"按到  {r['hit']}")
    if r.get("reason"):                 # Skill:被拦/做不到时把「卡在…原因…怎么办」也打出来,给 AI 照着转述
        print(f"原因  {r['reason']}")
    return 0 if r["outcome"] == "delivered" else (3 if r["outcome"] == "refused" else 1)


# ---------------------------------------------------------------- 多任务调度(见 sched.py)
# 对外动作统一包一层:同一个 App 一次一个任务(排队、动完接着占几秒)、排太久按位置点先核画面、记录用时。
# 内部互相调用(mirror_open_app 里调 tap / type)走的也是包过的名字,sched 按「同一进程嵌套」只在最外层占 / 让 / 记。
try:
    from seeu import sched as _sched

    def _by_pos(args, kwargs):
        """按位置点 → 返回那个屏幕点(防过时只比它附近);按编号 / 名字 → None(轮到时会重新找控件)。"""
        t = args[0] if args else kwargs.get("target")
        return tuple(t[:2]) if isinstance(t, (tuple, list)) and len(t) >= 2 else None

    _raw_shoot = shoot

    def shoot(app):                                   # noqa: F811 —— 记截图用时(任务窗口协议的数据)
        t0 = time.time()
        try:
            return _raw_shoot(app)
        finally:
            _sched.add_heavy("shot", time.time() - t0)

    see = _sched.scheduled("see", lease=False)(see)
    tap = _sched.scheduled("tap", positional=_by_pos, lease="focus", focus=True)(tap)
    context_at = _sched.scheduled("tap", positional=lambda a, k: (a[0], a[1]) if len(a) > 1 else None, lease="focus", focus=True)(context_at)
    select_text = _sched.scheduled("select_text", focus=True)(select_text)
    long_press = _sched.scheduled("long_press", positional=_by_pos, lease="focus", focus=True)(long_press)
    # 带 at(在某一项上滚)时跟按位置点一样:排队久了才轮到,先比那一点附近的画面,变了就不滚(位置是排队前算的)
    scroll = _sched.scheduled("scroll", lease="focus",
                              positional=lambda a, k: (lambda p: tuple(p[:2]) if p else None)(
                                  k.get("at") if "at" in k else (a[2] if len(a) > 2 else None)))(scroll)
    # 打字 / 按键是往「当前焦点」里送 → 上一步之后别的任务动过焦点就不做(MCP 带输入框时整段占着,不查)
    type = _sched.scheduled("type", focus=True, focus_check=lambda a, k: True)(type)          # noqa: A001
    press = _sched.scheduled("press", focus=True, focus_check=lambda a, k: True)(press)
    menu = _sched.scheduled("menu", focus=True)(menu)
    drag = _sched.scheduled("drag", positional=lambda a, k: (lambda p: tuple(p[0][:2]) if p else True)(a[0] if a else k.get("pts")),
                            focus=True)(drag)
    mirror_home = _sched.scheduled("mirror_home", focus=True)(mirror_home)
    _raw_mirror_open = mirror_open_app
    _mirror_open_s = _sched.scheduled("mirror_open_app", focus=True)(lambda app, name: _raw_mirror_open(name, app=app))

    def mirror_open_app(name, app="iPhone Mirroring"):      # noqa: F811 —— 第一个参数是要开的 App 名,目标是镜像
        return _mirror_open_s(app, name)
except Exception:   # noqa: BLE001 —— 调度模块出问题不影响 SeeU 本身
    pass


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) < 2:
        print(__doc__)
        return 2
    cmd, app, rest = a[0], a[1], a[2:]
    bad = _bad_args(cmd, rest)       # 参数不全 / 不是数字时给用法、退出码 2(原来 tap 不写点哪里直接 traceback;同 Windows)
    if bad:
        print(bad)
        print(__doc__)
        return 2
    try:
        return _main(cmd, app, rest)
    except (RuntimeError, ax.AXError) as ex:
        return _report(ex)


def _bad_args(cmd, rest):
    """命令行参数够不够、该是数字的是不是数字。有问题返回一句说明(跟系统语言走),没问题返回 None。"""
    try:
        from seeu.i18n import lang
        en = lang() == "en"
    except Exception:   # noqa: BLE001
        en = False
    num = lambda x: x.replace(".", "", 1).lstrip("-").isdigit()       # noqa: E731
    plain = [x for x in rest if x not in ("--enter", "--force")]
    need = {"tap": ("tap 要写点哪里(see 清单里的编号、控件上的字,或屏幕点 x y)", "tap needs a target (a number from see, a control's text, or x y)"),
            "type": ("type 要写打什么字", "type needs the text to type"),
            "press": ("press 要写按哪个键(可再跟修饰键,如 press 备忘录 n cmd)", "press needs a key (optionally modifiers, e.g. press Notes n cmd)"),
            "menu": ("menu 要写菜单路径(如 menu 备忘录 文件 新建备忘录)", "menu needs a menu path (e.g. menu Notes File \"New Note\")"),
            "open": ("open 要写打开哪个 App", "open needs the app to open")}
    if cmd in need and not plain:
        zh, e = need[cmd]
        return ("Missing argument: " + e) if en else ("参数不全:" + zh)
    if cmd == "select" and len(rest) < 2:
        from seeu.common import pick_text as pt
        return ("Missing argument: select needs the field (number or text) and the text to select, plus which match if there are several" if en
                else pt.BAD_ARGS)
    if cmd == "scroll" and not (rest and all(num(x) for x in rest[:2])):
        return "Wrong argument: scroll needs numbers (dy [dx])" if en else "参数不对:scroll 后面要写数字(dy [dx])"
    return None


def _main(cmd, app, rest):
    if cmd == "home":
        r = mirror_home(app)
        print(r["outcome"])
        return 0 if r["outcome"] == "delivered" else 1
    if cmd == "open":
        r = mirror_open_app(rest[0], app)
        print(r)
        return 0 if r["outcome"] == "delivered" else 1
    if cmd == "base":
        print(mirror_baseline(app, force="--force" in rest))
        return 0
    if cmd == "see":
        v = see(app)
        if v.get("url"):                   # 浏览器 / 网页壳(转给 seeu.web):没截图,给标题和网址
            print(f"页面: {v.get('title')}  {v.get('url')}  路线={v.get('route')}")
        if "route" not in v:                # 原生/镜像(藏着的原生 App 没截图)
            print(describe(v["items"]))
        else:
            from seeu import web
            print(web.describe(v["items"]))
        if v.get("png"):
            print("截图:", v["png"])
        if v.get("stale"):
            print("⚠️ 截图可能是旧画面:" + v["stale"] + "。按编号、菜单、按键照常能做,但效果在截图上看不出来(看列表文字核对);按截图位置点会先被拦下。"
                  + {DESK_WHY: "请切到那个桌面再 see", LOCK_WHY: "请解锁 Mac、唤醒显示器再 see"}.get(v["stale"], "请让窗口露出来一块(比如一个角)再 see"))
        return 0
    if cmd == "tap":
        t = (float(rest[0]), float(rest[1])) if len(rest) == 2 and all(
            x.replace(".", "").lstrip("-").isdigit() for x in rest) else rest[0]
        return _report(tap(app, t))
    if cmd == "select":                      # select <App> <输入框编号或名字> "要选的字" [第几处]
        return _report(select_text(app, rest[0], rest[1], nth=rest[2] if len(rest) > 2 else None))
    if cmd == "type":
        return _report(type(app, rest[0], enter="--enter" in rest))
    if cmd == "scroll":
        return _report(scroll(app, dy=float(rest[0]), dx=float(rest[1]) if len(rest) > 1 else 0))
    if cmd == "press":
        return _report(press(app, rest[0], *rest[1:]))
    if cmd == "menu":
        return _report(menu(app, *rest))
    print("不认识的命令:", cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
