# -*- coding: utf-8 -*-
"""SeeU Windows 版 · 动作层(跟 Mac 版 seeu/act.py 同样的用法和返回格式)。

    import seeu
    v = seeu.see("Notepad")                  # 截图 + 编号清单(UIA 控件)
    seeu.tap("Notepad", "添加新标签页")       # 按名字 / 编号(上一次 see 的)/ 屏幕点 (x, y)
    seeu.type("Notepad", "你好", enter=True)
    seeu.scroll("Notepad", dy=-600)          # dy 负 = 往下翻
    seeu.press("Notepad", "a", "ctrl")

每个动作返回 dict:outcome = delivered(核实生效)| unverified(做了,没法核实)| ineffective(做了但没变化)
| refused(安全底线 / 设置不让)| failed(出错);route = 最后走的那条路;tried = 依次试过的路和结果;png = 最后一张截图。

退路(前一条没生效自动试下一条):
  点击:后台点击 → 借前台按下(UIA 按按钮会把目标拉到前台,马上还回去,约 0.1~0.2 秒;归「借用鼠标」设置管)
  打字、按键、滚动:后台(往窗口发消息)
坐标一律是屏幕物理像素。真鼠标那一档(SendInput + 让路)第 1 段还没做。
"""
import ctypes
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter as _Counter

from seeu.win import inputs, safety, uia, window as W

ORDER_HINT = ("打进去了,但读回的字跟要打的顺序对不上(可能有相邻的字对调了);没按回车。先 see 看一眼,"
              "错了就删掉那段重打")

_last = {}
_TMP = [None]
KEEP_SHOTS = 200
MIN_CHANGE = 0.05       # 整个窗口变了百分之几算「有变化」(探路:几个字只占 0.1%,按键 0.01%,所以还要看读回和点击处附近)
NEAR_CHANGE = 1.0       # 点击处附近 ±60 像素变了百分之几算有变化(光标、高亮这种小变化)
# 画面是视频流、读不到控件的程序(按程序名):靠截图认字出清单。BlueStacks / MuMu / 雷电 / 夜神 模拟器
_LAG = {}               # 窗口号 → (记下的时间, 那时的小截图):做完一步「控件变了、画面没变」,截图暂时不可信
LAG_TTL = 60            # 最多记 1 分钟(原 10 分钟,误挂了卡太久)
LAG_CLEAR = 3.0         # 新截图跟记下那张差多少百分比算「画面跟上了」(转圈、闪烁的光标、按钮高亮不算;原 1%,高亮就有 2%)
LAG_WHY = "上一步之后它的控件已经变了、画面还没跟上(程序画得慢,或者机器太忙)"
COVER_WHY = "它整个被别的窗口盖住了,Chrome / Electron 这类程序被盖住时不重画"
DESK_WHY = "它在另一个虚拟桌面上,Chrome / Electron 这类程序在别的桌面上可能不重画"
STALE_PIXEL = ("这个窗口的截图现在不可信:{why}。按截图位置操作会照着旧画面点到别的东西"
               "(Win10 上照旧图点,点中了另一张卡片的「连接」),SeeU 没做。{tip}")
LAG_TIP = "改用 see 列表里控件的编号操作(截图认字得来的编号同样不行);列表里没有的,等几秒再 see 一次,画面跟上了再按位置点"
COVER_TIP = "改用 see 列表里控件的编号操作(截图认字得来的编号同样不行);列表里没有的,请用户把这个窗口露出来一点,再 see"
DESK_TIP = "改用 see 列表里控件的编号操作(截图认字得来的编号同样不行);列表里没有的,请用户切到那个桌面或把窗口挪过来,再 see"
FRAME_NAMES = {"最小化", "最大化", "还原", "关闭", "系统", "Minimize", "Maximize", "Restore", "Close", "System"}
CANVAS_EXES = {"hd-player.exe", "mumuplayer.exe", "nemuplayer.exe", "dnplayer.exe", "nox.exe", "ldplayer.exe"}
# 环境变量 SEEU_SETTINGS_FILE:开发测试时把设置换到别的文件(虚拟机里的代码是共享目录,不设会改到开发机上真的设置;同 isee.SETTINGS)
from seeu.where import settings_file as _sf
from seeu.common import settings as _cfg     # A3:设置文件的读写三个系统共用一份
from seeu.common import borrow as _borrow     # v2.0.0:借真键盘打字前「字多先问」
from seeu.common import run_rules as _run     # 编辑器里的运行 / 调试入口、内置终端的名字(三个系统共用一份表)
_SETTINGS = _sf()   # SEEU_SETTINGS_FILE 优先(在 where 里);插件版存用户文件夹


# ─────────────────────────────── 小工具 ───────────────────────────────

def _pid_alive(pid):
    """进程还在不在(问不出来当还在,不删它的东西)。🔴 Windows 上不能用 os.kill(pid, 0),那会把对方杀掉;用 sched._alive。"""
    try:
        from seeu import sched as _sc
        return bool(_sc._alive(pid))
    except Exception:   # noqa: BLE001
        return True


def _tmp():
    """截图临时目录。照 Mac act._tmp:目录名带进程号,主人进程还活着的不删
    (原来超一天就删、不看主人:长驻的 MCP 服务一天没截图,目录被别的 SeeU 进程删掉,此后 see 一直报错);
    自己的目录万一被删了(系统清临时文件等)就重建。"""
    if _TMP[0] is None:
        root = tempfile.gettempdir()
        now = time.time()
        try:
            names = os.listdir(root)
        except OSError:
            names = []
        for n in names:                   # 顺手删一天前别的进程留下的(命令行打印的截图路径 AI 还要读,所以退出时不删)
            p = os.path.join(root, n)
            if n.startswith("seeu_win_") and os.path.isdir(p):
                try:
                    if now - os.path.getmtime(p) <= 86400:
                        continue
                    m = re.match(r"seeu_win_(\d+)_", n)
                    if m and _pid_alive(int(m.group(1))):
                        continue
                    import shutil
                    shutil.rmtree(p, ignore_errors=True)
                except OSError:
                    pass
    if _TMP[0] is None or not os.path.isdir(_TMP[0]):
        _TMP[0] = tempfile.mkdtemp(prefix=f"seeu_win_{os.getpid()}_")
    return _TMP[0]


def _save_png(w, h, data):
    d = _tmp()
    shots = sorted(f for f in os.listdir(d) if f.endswith(".png"))
    for old in shots[:-KEEP_SHOTS]:
        try:
            os.remove(os.path.join(d, old))
        except OSError:
            pass
    p = os.path.join(d, "shot_%d_%03d.png" % (int(time.time() * 1000), len(shots) % 1000))
    with open(p, "wb") as f:
        f.write(W.png_bytes(w, h, data))
    return p


def _settings():
    """读 设置.json。没有这个文件 = 全用默认;文件在但读不出来(格式坏了、不是一组设置)→ 借用鼠标按「问我」算
    (原来一律当成空,用户手改成「关」但存坏了的话会被当成「开」)。记事本存的带 BOM 的也认。"""
    try:
        return _cfg.load(_SETTINGS)
    except FileNotFoundError:
        return {}
    except Exception:
        return {"借用鼠标": "问我"}


def _mode_of(v):
    v = str(v if v is not None else "开").strip().lower() or "开"
    if v in ("关", "off", "0", "false", "no"):
        return "off"
    if v in ("问我", "ask"):
        return "ask"
    return "on"


SETTABLE = {"借用鼠标": {"开": "开", "on": "开", "问我": "问我", "ask": "问我", "关": "关", "off": "关"}}   # 同 Mac 版 act.SETTABLE
SET_ALIAS = {"borrow-mouse": "借用鼠标"}
EN_VAL = {"开": "on", "问我": "ask", "关": "off"}


def settings_cmd(args):
    """python -m seeu 设置 [借用鼠标 开|问我|关]:不带参数列出现在的值;带了就改 设置.json(只认 SETTABLE 里的键和值)。同 Mac 版。"""
    from collections import OrderedDict
    try:
        from seeu.i18n import lang
        en = lang() == "en"
    except Exception:
        en = False
    if not args:
        v = {"on": "开", "ask": "问我", "off": "关"}[_mode_of(_settings().get("借用鼠标"))]     # 跟 real_mode 一个认法,显示的就是生效的
        print(f"borrow-mouse: {EN_VAL[v]}  (on / ask / off)" if en else f"借用鼠标: {v}  (开 = on / 问我 = ask / 关 = off)")
        try:                                             # 文件在但读不出来:上面显示的是兜底的「问我」,说一声为什么
            _cfg.load(_SETTINGS)
        except FileNotFoundError:
            pass
        except Exception as ex:   # noqa: BLE001
            print(f"(the settings file can't be read, so \"ask\" is used until it is fixed: {_SETTINGS} · {ex})" if en else
                  f"(设置文件读不出来,修好之前先按「问我」算:{_SETTINGS} · {ex})")
        if _cfg.env("SEEU_REAL_MOUSE") is not None:
            print("(SEEU_REAL_MOUSE is set and wins: now " + real_mode() + ")" if en else
                  "(设了环境变量 SEEU_REAL_MOUSE,以它为准:现在是 " + real_mode() + ")")
        try:                                             # 自动检查更新(同 Mac)
            from seeu import upcheck
            print(upcheck.settings_line(en))
        except Exception:   # noqa: BLE001
            pass
        try:                                             # 语言(三个系统共用)
            from seeu import i18n
            print(i18n.settings_line(en))
        except Exception:   # noqa: BLE001
            pass
        return 0
    from seeu import i18n                                # 设置 语言 中文|English|自动(三个系统共用)
    rc = i18n.settings_set(list(args), _SETTINGS, en)
    if rc is not None:
        return rc
    try:                                                 # 设置 自动检查更新 开|关(三个系统共用 upcheck.settings_set)
        from seeu import upcheck
        rc = upcheck.settings_set(list(args), _SETTINGS, en)
        if rc is not None:
            return rc
    except ImportError:
        pass
    args = [SET_ALIAS.get(args[0].lower(), args[0])] + list(args[1:])
    if len(args) != 2 or args[0] not in SETTABLE or args[1].lower() not in SETTABLE[args[0]]:
        print("Usage: python -m seeu set borrow-mouse on|ask|off | update-check on|off | language zh|en|auto" if en
              else "用法:python -m seeu 设置 借用鼠标 开|问我|关 | 自动检查更新 开|关 | 语言 中文|English|自动")
        return 2
    try:
        d = _cfg.load(_SETTINGS, ordered=True)
    except FileNotFoundError:
        d = OrderedDict()
    except (OSError, ValueError) as ex:              # 读不出来就不写:别把用户别的设置盖掉
        print(f"Not changed: can't read the settings file ({ex}): {_SETTINGS}" if en else f"没改:设置文件读不出来({ex}):{_SETTINGS}")
        return 1
    d[args[0]] = SETTABLE[args[0]][args[1].lower()]
    tmp = f"{_SETTINGS}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, _SETTINGS)
    except OSError as ex:
        try:
            os.remove(tmp)
        except OSError:
            pass
        print(f"Not changed: can't write the settings file ({ex})" if en else f"没改:设置文件写不进去({ex})")
        return 1
    print(f"Set: borrow-mouse = {EN_VAL[d[args[0]]]}" if en else "已改:借用鼠标 = " + d[args[0]])
    return 0


def real_mode():
    """借用鼠标(Windows 上也管「借前台」):on(默认)| off | ask。环境变量 SEEU_REAL_MOUSE 优先。"""
    v = _cfg.env("SEEU_REAL_MOUSE")      # v2.0.0 4.7:写了名字、值是空的当没设
    if v is None:
        v = _settings().get("借用鼠标")
    return _mode_of(v)


_SESSION_AUTO = [False]


def real_allowed(allow=None):
    if real_mode() == "off":       # 「关」就是关 —— 之前问过得到的「就这一次 / 本轮不再问」一起作废(原来带着它照样能借)
        _SESSION_AUTO[0] = False
        return False
    a = str(allow or "").strip().lower()
    if a in ("auto", "自动使用"):
        _SESSION_AUTO[0] = True
    if a in ("once", "仅此一次", "auto", "自动使用"):
        return True
    m = real_mode()
    return m == "on" or (m == "ask" and _SESSION_AUTO[0])


def _win(app, look=False):
    """找窗口 + 过安全底线 + 管理员窗口。返回 window.info。look=True = 只是看画面(启动器 / 自动化工具能看不能动)。"""
    safety.check_unlocked()          # 锁屏时什么都不做(原来没查;判断出错当没锁)
    win = W.find(app)
    safety.check_window(win, look)
    if win.get("elevated") and not W.self_elevated():
        # 系统规定:普通程序发不进管理员窗口(UIPI),后台消息、真输入都会被吞掉,干脆先说清楚
        raise safety.Refused(f"「{win['title'][:30]}」是以管理员身份运行的窗口,SeeU 没有管理员权限、碰不了(这一步请你自己来)")
    if win.get("elevated") is None and not W.self_elevated():
        # 原来读不出是不是管理员就当不是;读不出多半是系统 / 管理员程序 → 不碰
        raise safety.Refused(f"读不出「{win['title'][:30]}」是不是以管理员身份运行,SeeU 不碰(这一步请你自己来)")
    return win


# ─────────────────────────────── 代理光标(纯显示,照 Mac act._cursor) ───────────────────────────────
# 动手前在那个位置画一个箭头给人看:后台模式 = 紫色「SeeU」;借了用户的鼠标 / 前台 = 亮橙 + 署名。
# 位置被别的窗口挡住、或窗口在别的虚拟桌面上,就不画。出任何错都吞掉,绝不影响动作。SEEU_NO_CURSOR=1 不画。

def _hex(v, default):
    try:
        v = str(v).lstrip("#")
        return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except Exception:   # noqa: BLE001
        return default


def _cursor_style(mode):
    """mode = bg | real → (名牌, 颜色)。每次现读设置(署名 / 让路模式颜色 / 后台模式颜色,同 Mac)。"""
    from seeu.win import cursor as C
    st = _settings()
    if mode == "real":
        sign = str(st.get("署名") or "").strip() or ("@" + os.environ.get("USERNAME", "").strip() if os.environ.get("USERNAME") else "SeeU")
        return sign, _hex(st.get("让路模式颜色", ""), C.ORANGE)
    return "SeeU", _hex(st.get("后台模式颜色", ""), C.PURPLE)


def _task_key():
    """这个任务的光标名(sched 起的显示名:Claude、Claude2…;项目名照旧)。拿不到 = None(跟老写法共用一只)。"""
    try:
        from seeu import sched as _sc
        return _sc.cursor_key()
    except Exception:   # noqa: BLE001
        return None


def _cursor(h, kind, x, y, mode="bg"):
    """画光标并等它走到位(最多 1 秒,让波纹跟动作对上)。看不见就不画。"""
    if os.environ.get("SEEU_NO_CURSOR"):
        return
    try:
        from seeu.win import cursor as C
        if W.other_desktop(h):
            return
        if mode not in ("real", "front"):     # 借真鼠标 / 借前台时窗口马上会到最上面,不用查挡没挡
            import ctypes.wintypes as _wt
            from seeu.win import api
            top = W.top_of(int(api.user32.WindowFromPoint(_wt.POINT(int(x), int(y))) or 0))
            if top and int(top) != int(h) and W.cls(top) not in ("SeeUFloat", "SeeUCursor", "SeeUToast"):
                C.hide(_task_key())          # 只藏自己这只(别的任务的光标不受影响)
                return
        # 借前台(mode="front")不碰用户鼠标 → 光标跟后台一样(名字、颜色都照当前),名牌后面加「 · 借前台」;
        #   橙色 + 署名只留给借真鼠标(mode="real")。
        label, color = _cursor_style("bg" if mode == "front" else mode)
        # 照 Mac:一个任务一只光标,key = 任务显示名;后台模式名牌按规则(只剩一只写 SeeU,多只写任务名)、颜色用任务色
        key = _task_key()
        if key and mode != "real":
            try:
                from seeu import sched as _sc
                label, color = key, _sc.cursor_color(color)
            except Exception:   # noqa: BLE001
                pass
        suffix = ""
        if mode == "front":
            try:
                from seeu.i18n import lang as _lg
                suffix = " · borrowing focus" if _lg() == "en" else " · 借前台"
            except Exception:   # noqa: BLE001
                suffix = " · 借前台"
        kw = {"suffix": suffix} if suffix and "suffix" in C.show.__code__.co_varnames else {}
        t = C.show(kind, x, y, label, color, owner=int(h), key=key, auto=mode != "real", **kw)
        time.sleep(min(1.0, t))
    except Exception:   # noqa: BLE001
        pass


def _refused(reason, route=None):
    return dict(outcome="refused", route=route, tried=[], png=None, reason=str(reason))


def _run_family(win):
    """这个窗口是哪一家编辑器(不是编辑器 → None)。"""
    try:
        exe = str(win.get("exe") or "")
        return _run.family(os.path.basename(exe.replace("\\", "/")), exe)
    except Exception:   # noqa: BLE001
        return None


def _run_refused(what=None):
    """编辑器里的运行 / 调试不按。what 给了 = 键 / 按钮 / 菜单项;不给 = 往命令面板里打的命令名。"""
    return dict(_refused(_run.REASON.format(what=what) if what else _run.REASON_PALETTE), code=_run.CODE)


def _run_at(win, e, x, y):
    """编辑器里点 / 长按的这个控件(e;按位置点的 e=None → 从控件清单里找这一点上最小的按钮、菜单项)叫 Run / Debug / 运行 / 调试 → refused。
    _button_at 只认露在最上面的窗口,编辑器被挡着时后台照样能按位置点,所以这里读清单、不问屏幕。"""
    if not _run_family(win):
        return None
    if e is None:
        try:
            on = [i for i in uia.elements(win["hwnd"]) if i["type"] in TAP_CHECK_TYPES
                  and i["rect"][0] <= x < i["rect"][0] + i["rect"][2] and i["rect"][1] <= y < i["rect"][1] + i["rect"][3]]
        except Exception:   # noqa: BLE001
            return None
        e = min(on, key=lambda i: i["rect"][2] * i["rect"][3]) if on else None
    hit = _run.name_hit(e.get("name")) if e is not None and e.get("type") in TAP_CHECK_TYPES else None
    return _run_refused(hit) if hit else None


def _term_block(win, e):
    """编辑器里嵌着的终端(控件名形如「Terminal 1, cmd …」):不点、不打字、不按键。是 → 返回 refused;不是 → None。
    不拦的话,带着终端输入框的编号打「echo …」加回车,命令会真执行。"""
    if e is not None and _run_family(win) and _run.looks_terminal_name(e.get("name")):
        return dict(_refused(_run.TERMINAL_REASON), code=_run.TERMINAL_CODE)
    return None


def _term_focus_block(win):
    """没指定目标时:窗口里有键盘焦点的控件读得出、而且是内置终端 → refused。读不出照旧(不拦)。"""
    if not _run_family(win):
        return None
    try:
        f = uia.focused_in(win["hwnd"])
    except Exception:   # noqa: BLE001
        f = None
    return _term_block(win, f)


def _shot(hwnd):
    try:
        return W.capture(hwnd)
    except RuntimeError:
        return None


def _changed(a, b, near=None):
    """(有没有变化, 整窗变化百分比)。near = 屏幕点在窗口里的相对位置 (x, y),也看那附近。"""
    if not a or not b:
        return False, 0.0
    whole = W.diff_percent(a[2], b[2])
    if whole >= MIN_CHANGE:
        return True, whole
    if near and a[0] == b[0]:
        x, y = near
        box = (int(x) - 60, int(y) - 60, int(x) + 60, int(y) + 60)
        if W.diff_percent(a[2], b[2], box=box, w=a[0], step=2) >= NEAR_CHANGE:
            return True, whole
    return False, whole


def _small(cap):
    return W.shrink(*cap, max_side=320) if cap else None


def stale_why(h, cap=None):
    """这个窗口的截图现在可不可信:不可信返回原因,可信返回 None。cap = 刚截的图(没有就现截一张)。
    ① 做完一步只有控件变了、画面没变 → 记下;之后截图跟那时比明显变了(画面跟上了)或过了 1 分钟才放下。
    ② Chrome / Electron 窗口整个被盖住(不重画)。"""
    h = int(h)
    v = _LAG.get(h)
    if v and time.time() - v[0] > LAG_TTL:
        _LAG.pop(h, None)
        v = None
    if v:
        new = _small(cap if cap is not None else _shot(h))
        old = v[1]
        if new and old and (new[0] != old[0] or new[1] != old[1] or W.diff_percent(old[2], new[2]) >= LAG_CLEAR):
            _LAG.pop(h, None)
            v = None
    if v:
        return LAG_WHY
    if _is_chrome(h) and W.other_desktop(h):      # 别的桌面上的 Chrome 类窗口当不可信(保守)
        return DESK_WHY
    return COVER_WHY if W.stale_shot(h) else None


def _stale_pixel(h):
    """按截图位置操作之前查一次;截图不可信就返回一个不做的结果(failed + 原因),可信返回 None。"""
    why = stale_why(h)
    if not why:
        return None
    tip = {COVER_WHY: COVER_TIP, DESK_WHY: DESK_TIP}.get(why, LAG_TIP)
    # v2.0.0 结果约定 2.3:带子码 shot_untrusted(Mac / Windows 一样;Linux 没有这道检查)
    return dict(outcome="failed", route=None, tried=[], png=None, stale=True, code="shot_untrusted",
                reason=STALE_PIXEL.format(why=why, tip=tip))


def _sig(hwnd):
    """窗口标题 + 控件名字和值的指纹。🔴 Chrome 窗口被完全挡住时不重画,截到的是旧图(点成功了却判没变,
    换下一档又点一次,按钮被点了 3 下)—— 所以画面没变时还要看这个。"""
    try:
        parts = [W.text(hwnd)] + [f"{e['name']}={e.get('value') or ''}" for e in uia.elements(hwnd, limit=400)]
        return hash("\n".join(parts))
    except Exception:
        return None


PAGE_SWAP = 0.3         # 控件名字有三成以上换了 = 换页了
PAINT_SMALL = 3.0       # 换页了画面却只变了不到这么多百分比 = 画面没跟上(鼠标移过去的高亮这种小变化)


NAMES_CAP = 400


def _is_chrome(hwnd):
    try:
        return W.cls(hwnd).startswith(W.STALE_CLASSES)
    except Exception:   # noqa: BLE001
        return False


def _snap(hwnd, chrome):
    """一次遍历出两样:指纹(同 _sig)和控件名字集合(只给 Chrome / Electron,看「换没换页」;取满上限的不给 —— 截断了比不准)。"""
    try:
        es = uia.elements(hwnd, limit=NAMES_CAP)
        parts = [f"{e['name']}={e.get('value') or ''}" for e in es]
        sig = hash("\n".join([W.text(hwnd)] + parts))
        names = frozenset(parts) if chrome and len(es) < NAMES_CAP else None
        return sig, names
    except Exception:   # noqa: BLE001
        return None, None


def _names(hwnd):
    return _snap(hwnd, True)[1]


def _swapped(a, b):
    if not a and not b:
        return 0.0
    return 1.0 - len(a & b) / float(len(a | b))


def _tops(hwnd):
    """同一个程序现在的顶层窗口 + 前台窗口 + 其中 owner 链到目标的那些(核实点完的效果是不是出现在别的窗口里用)。
    读不出 None。只留跟目标窗口有关的(owner 链到它,或同一个界面线程),见 W.process_windows。"""
    try:
        own = set()
        return W.process_windows(W.pid_tid(hwnd)[0], hwnd, own), W.foreground(), own
    except Exception:   # noqa: BLE001
        return None


NEW_WIN = "弹出了同一个程序的新窗口「\u2068{t}\u2069」"
OTHER_WIN_TITLE = "同一个程序的另一个窗口标题变了「\u2068{t}\u2069」"
OTHER_WIN_FRONT = "同一个程序的另一个窗口到了最前面「\u2068{t}\u2069」"


def window_effect(hwnd, t0, t1):
    """t0 / t1 = _tops 的结果(动作前 / 后)。效果出现在同一个程序的别的窗口里(弹出对话框、右键菜单、另一个窗口换了标题或到了前台)
    → 返回说明;没有 / 读不出 → None。纯计算,离线可测。"""
    if not t0 or not t1:
        return None
    w0, fg0 = t0[0], t0[1]
    w1, fg1 = t1[0], t1[1]
    own1 = t1[2] if len(t1) > 2 else set(w1)      # owner 链到目标的那些(旧的两项写法:全算)
    h = int(hwnd)
    # 动手前就在前台的那个窗口(用户正在里面打字)不算;_tops 已只留跟 h 有关的窗口(owner 链 / 同界面线程)
    for x in w1:
        if x != h and x != fg0 and x not in w0:
            return NEW_WIN.format(t=(w1[x] or "")[:40])
    # 「标题变了」只认 owner 链到 h 的(同线程的别的主窗口换标题多半是用户在那边打字)
    for x in w1:
        if x != h and x != fg0 and x in w0 and x in own1 and w1[x] != w0[x]:
            return OTHER_WIN_TITLE.format(t=(w1[x] or "")[:40])
    if fg1 and fg1 != fg0 and fg1 != h and fg1 in w1:
        return OTHER_WIN_FRONT.format(t=(w1[fg1] or "")[:40])
    return None


def _verify(hwnd, act, near=None, read=None, timeout=2.5):
    """做 act,前后比画面、窗口标题和控件内容(和读回文字);返回 (outcome, png, 说明)。read = 无参函数,返回读回的文字或 None。
    也看同一个程序有没有弹出新窗口 / 别的窗口变了(见 window_effect)。"""
    before = _shot(hwnd)
    txt0 = read() if read else None
    title0 = W.text(hwnd)
    chrome = _is_chrome(hwnd)
    sig0, names0 = _snap(hwnd, chrome)
    tops0 = _tops(hwnd)

    def rebase():       # 借前台 / 借真鼠标排完队、等完用户停手,真动手前重拍「动作前」(原来那张是排队前的)
        nonlocal before, txt0, title0, sig0, names0, tops0
        b = _shot(hwnd)
        if b is None:
            return
        before, title0 = b, W.text(hwnd)
        txt0 = read() if read else None
        sig0, names0 = _snap(hwnd, chrome)
        tops0 = _tops(hwnd)
    from seeu.win import real as _rl
    _rl.REBASE.f = rebase
    try:
        act()
    finally:
        _rl.REBASE.f = None
    # 照 Mac act._try 的 done:动作已经发出去了,之后核实 / 存截图出错(临时目录被删、窗口没了…)
    # 不能当成「这条路没走通」—— 那样 _ladder 会换下一档把同一个动作再做一遍(按钮最多被点 3 次)。一律按 unverified 返回。
    try:
        return _after(hwnd, before, near, read, timeout, txt0, title0, chrome, sig0, names0, tops0)
    except Exception as ex:   # noqa: BLE001
        return "unverified", None, f"{SENT_BUT}({ex})"


NO_CAP_WHY = "这个窗口不让截图(程序自己打开了 Windows 的防截图保护),结果没法核实;请用户看一眼"
SENT_BUT = "动作已经发出去了,但核实时出了错;先 see 看一眼有没有生效,别直接重做"


def _safe_png(cap):
    """存截图;存不了(临时目录出问题)返回 None,不影响已经核实出来的结果。"""
    try:
        return _save_png(*cap)
    except Exception:   # noqa: BLE001
        return None


def _after(hwnd, before, near, read, timeout, txt0, title0, chrome, sig0, names0, tops0=None):
    """_verify 的后半段:动作做完之后比画面、标题、控件内容,和同一个程序的别的窗口(tops0 = 动作前的 _tops)。"""
    if before is None:
        try:
            nc = W.no_capture(hwnd)
        except Exception:   # noqa: BLE001
            nc = False
        return "unverified", None, NO_CAP_WHY if nc else "窗口截不到(最小化了?)"
    t0 = time.time()
    after = before
    while time.time() - t0 < timeout:
        time.sleep(0.25)
        after = _shot(hwnd) or after
        ok, pct = _changed(before, after, near)
        if ok:
            note = f"画面变了 {pct}%"
            if names0 is not None and pct < PAINT_SMALL:
                # Win10:真鼠标点「定时任务」,按钮高亮画面变了 2%,控件整页换了,画面却还是老页面 → 也算没跟上
                time.sleep(0.5)
                n1 = _names(hwnd)
                if n1 is not None and _swapped(names0, n1) >= PAGE_SWAP:
                    _LAG[int(hwnd)] = (time.time(), _small(_shot(hwnd) or after))
                    return "delivered", _safe_png(after), note + ";控件大半换了、画面只变了一点(画面可能没跟上)"
            if pct >= LAG_CLEAR:             # 画面明显跟着变了(≥3%),说明跟得上;按钮高亮这种小变化不算
                _LAG.pop(int(hwnd), None)
            return "delivered", _safe_png(after), note
        if read:
            txt1 = read()
            if txt1 is not None and txt1 != txt0:
                return "delivered", _safe_png(after), ("选中 / 勾选状态变了" if str(txt1).startswith("state:") else "读回的文字变了")
        if W.text(hwnd) != title0:
            return "delivered", _safe_png(after), "窗口标题变了"
        fx = window_effect(hwnd, tops0, _tops(hwnd)) if tops0 else None
        if fx:              # 效果在别的窗口(弹出对话框)→ 原来判「没变」,逐档再点一次
            return "delivered", _safe_png(after), fx
        if sig0 is not None and time.time() - t0 > 0.5:
            s1 = _sig(hwnd)
            if s1 is not None and s1 != sig0:
                if chrome:      # 之后按截图位置点要先拦(见 stale_why);只对 Chrome / Electron(普通程序勾个框也是这样,不是没跟上)
                    _LAG[int(hwnd)] = (time.time(), _small(after))
                return "delivered", _safe_png(after), "控件内容变了(画面可能没重画)"
    return "ineffective", _safe_png(after), "画面、标题、控件内容都没变"


def _keep_front(hwnd, act, info):
    """后台动作做完盯 0.5 秒:前台被目标窗口拿走了就还回去。
    例:用户在 Chrome 窗口 A 里,后台点 Chrome 窗口 B,Chrome 自己把 B 换到前台(同一个程序的窗口之间系统不拦)。"""
    def run():
        fg0 = W.foreground() or inputs._front_before(hwnd)     # 一时读成 0 也找个能还的
        act()
        if not fg0 or fg0 == hwnd:
            return
        try:        # 动作已发出,盯前台这段出错不能让 _ladder 换下一档重做
            t0 = time.time()
            while time.time() - t0 < 0.5:
                if W.foreground() == hwnd:
                    ok, how = inputs.give_back(fg0)
                    try:                         # 目标窗口自己跑到了前台 → 先还回去,再让浮标说一声(v2.1.1:提示不挡在还前台前面)
                        from seeu.win import real as _rl
                        _rl._tell_float(hwnd, "front")
                    except Exception:   # noqa: BLE001
                        pass
                    info.update(front_taken=True, front_back=ok, front_how=how)
                    return
                time.sleep(0.01)
        except Exception:   # noqa: BLE001
            pass
    return run


def _ladder(hwnd, steps, near=None, read=None):
    tried, png, note = [], None, ""
    for name, act in steps:
        info = {}
        if name.startswith("后台"):
            act = _keep_front(hwnd, act, info)
        try:
            out, png, note = _verify(hwnd, act, near, read)
            if info:
                note = (note + ";" if note else "") + ("目标窗口自己跑到了前台,已还回去" if info.get("front_back")
                                                       else "目标窗口自己跑到了前台,没还回去")
        except safety.Refused as ex:
            tried.append((name, f"refused:{ex}"))
            return dict(outcome="refused", route=name, tried=tried, png=png, reason=str(ex))
        except Exception as ex:          # noqa: BLE001 这条路走不通 → 下一条
            tried.append((name, f"error:{ex}"))
            if isinstance(ex, inputs.KeysBusy):      # 没轮到:停在这里,不换下一档
                break
            continue
        tried.append((name, out))
        if out in ("delivered", "unverified"):
            return dict(outcome=out, route=name, tried=tried, png=png, note=note)
    last = tried[-1][1] if tried else "failed"
    out = "ineffective" if last == "ineffective" else "failed"
    return dict(outcome=out, route=tried[-1][0] if tried else None, tried=tried, png=png, note=note)


# ─────────────────────────────── 看 ───────────────────────────────

def see(app):
    """返回 {png, items, windows}。items 每项:id、kind(uia)、text、role、x/y(屏幕点中心)、actions、uia(元素信息)。"""
    win = _win(app, look=True)
    h = win["hwnd"]
    cap = _shot(h)
    png = _save_png(*cap) if cap else None
    items = []
    elems = uia.elements(h)
    if win["class"] == "Chrome_WidgetWin_1" and not any(e["type"] == 50030 for e in elems):
        time.sleep(1.5)             # Chrome / Electron 第一次被 UIA 查时网页那部分是空的,隔一两秒才有
        elems = uia.elements(h)
    for e in elems:
        x, y, w, hh = e["rect"]
        # 多行框的换行显示成 ⏎(同 Linux;原来压成空格,AI 看不出换没换行)
        val = " ⏎ ".join(" ".join(ln.split()) for ln in str(e.get("value") or "").splitlines() if ln.strip())
        if len(val) > 80:                       # 文档、长输入框的内容只给开头(记事本整篇 2 万字塞进了清单)
            val = val[:80] + f"…(共 {len(str(e['value']))} 字)"
        name = " ".join(e["name"].split())
        # 卡号 / 验证码 / 新密码框(UIA 没标「是密码」的普通框)的值不给 AI,行尾标种类(同 Linux)
        try:
            kind = safety.field_secret(e)
        except Exception:   # noqa: BLE001
            kind = "密码框" if e.get("password") else None
        if kind and val:
            val = "•••"
        text = name if not val else f"{name} = {val}" if name else val
        items.append(dict(kind="uia", text=text, role=e["role"], x=x + w / 2, y=y + hh / 2, actions=e["actions"],
                          password=bool(e["password"] or kind), secret=kind, uia=e))
    ocr_note = None
    canvas = win["exe"].lower() in CANVAS_EXES
    real_ = [i for i in items if i["role"] not in ("文字", "标题栏") and i["text"] not in FRAME_NAMES]
    if cap and (canvas or len(real_) < 3):
        # 窗口边框上的最小化 / 最大化 / 关闭不算(Win10 上 Trae、豆包只读得到这 3 个,原来正好够数、认字被跳过)
        # 读不到控件(模拟器、游戏、自绘界面):截图认字补清单(Windows 自带识字,要装语言包)
        from seeu.win import ocr
        r = ocr.recognize(W.png_bytes(*cap))
        if r["available"]:
            for ln in r["lines"]:
                items.append(dict(kind="ocr", text=ln["text"], role="认字", x=win["rect"][0] + ln["x"] + ln["w"] / 2,
                                  y=win["rect"][1] + ln["y"] + ln["h"] / 2, actions=[], password=False, uia=None,
                                  wrect=list(win["rect"])))     # 记下 see 时窗口在哪,点之前跟着窗口挪
        elif canvas:
            ocr_note = r.get("note")
    for i, it in enumerate(items, 1):
        it["id"] = i
        it["hwnd"] = int(h)          # 记下这一项是哪个窗口的(同程序两个窗口时,动作那次找到的可能是另一个)
    _last[app] = items
    same = [w for w in W.list_windows() if w["exe"].lower() == win["exe"].lower()]
    # 安全底线不让碰的同程序窗口(「运行」框、设置…)不列出来引 AI 去试;当前这个照列
    try:
        same = [w for w in same if int(w["hwnd"]) == int(h) or not safety.why_not(w, look=True)]
    except Exception:   # noqa: BLE001
        pass
    wins = [w["title"] for w in same] if len(same) > 1 else []
    win_ids = [int(w["hwnd"]) for w in same] if len(same) > 1 else []     # 每个窗口带上窗口号(两个窗口标题一样时,AI 只能靠 #窗口号 分清;原来只列标题)
    note = None
    stale = stale_why(h, cap) if cap else None
    if win.get("other_desktop"):
        note = ("这个窗口在另一个虚拟桌面上,控件可能读不全(有些程序只剩窗口边框那几项);可以看截图、按截图位置点(Chrome / Electron 类窗口除外)、"
                "直接打字和按键,清单里有的输入框也能按编号打字;但后台点不动时 SeeU 不借鼠标(会把用户切过去)。清单里没有要操作的东西时,请用户切到那个桌面或把窗口挪过来。")
    return {"png": png, "items": items, "windows": wins, "window_ids": win_ids, "window": {k: win[k] for k in ("hwnd", "title", "exe", "rect")},
            "cap": cap, "ocr_note": ocr_note, "note": note, "stale": stale, "no_shot": not cap and W.no_capture(h)}


def windows_line(v):
    """see 结果里「同一个程序的几个窗口」那一行:#窗口号 标题 | …(最上面的在前)。"""
    ids = v.get("window_ids") or []
    ts = v.get("windows") or []
    return " | ".join(f"#{ids[i]} {t}" if i < len(ids) else t for i, t in enumerate(ts))


def describe(items):
    return "\n".join(f"{it['id']:>3}. {it.get('role', '')}  {it['text']}  ({it['x']:.0f},{it['y']:.0f})"
                     + (f"  [{it.get('secret') or '密码框'}]" if it.get("password") else "") for it in items)


class Stale(RuntimeError):
    """按编号操作时发现画面已经不是 see 那时候的样子(那个控件不在了)。不点,让调用方重新 see。"""
    code = "stale"      # v2.0.0 结果约定 2.8:跟 Linux 一样带在异常上,程序直接调用时也能认(MCP 层原来就按类名认)


def _still_there(it, hwnd=None):
    """按编号点之前核对(规则同 Mac 的 act._still_there):see 的时候那个控件还在不在、现在在哪。
    返回现在的中心点 (x, y);不在了抛 Stale(不退回去点老位置)。
      - 控件还在:用它现在的位置(滚动、挪窗口后也点得准),顺手更新清单里记的位置。
      - 控件对象失效:看原位置上现在是不是同一种、同名、还在这个窗口里的控件,是就照点(窗口被盖着时问不到,算不在)。
    认字得来的项(模拟器、自绘界面)没有控件可问,不核对。
    先核对这一项是不是这次找到的这个窗口的(see 时记了窗口号)。同一个程序开着两个窗口、see 之后
    另一个窗口到了上面,同一个 App 名这次找到的就是另一个 —— 原来「控件对象还有效」就照点,点进了 see 的那个窗口。"""
    if hwnd is not None and it.get("hwnd") is not None and int(it["hwnd"]) != int(hwnd):
        raise Stale(WRONG_WINDOW.format(a=int(it["hwnd"]), b=int(hwnd)))
    e = it.get("uia")
    if not e:
        # 认字得来的项没有控件可问 → 看窗口:大小变了画面就不一样了,不点;只是挪了位置就跟着挪
        wr, hw = it.get("wrect"), it.get("hwnd")
        if wr and hw:
            try:
                now = list(W.rect(int(hw)))
            except Exception:   # noqa: BLE001
                now = None
            if now and (abs(now[2] - wr[2]) > 2 or abs(now[3] - wr[3]) > 2):
                raise Stale(f"窗口大小变了,截图认字得来的第 {it['id']} 项位置已经不准,先 see 一次再操作")
            if now and (now[0] != wr[0] or now[1] != wr[1]):
                it["x"], it["y"] = it["x"] + now[0] - wr[0], it["y"] + now[1] - wr[1]
                it["wrect"] = now
        return it["x"], it["y"]
    cur = uia.current(e)
    if cur and cur[0] == e["type"]:
        x, y, w, h = cur[1]
        e["rect"] = cur[1]
        it["x"], it["y"] = x + w / 2, y + h / 2
        return it["x"], it["y"]
    now = uia.at_point(it["x"], it["y"]) if e.get("name") else None      # 没名字的控件认不出「是不是同一个」
    if now and now[0] == e["type"] and now[1] == e["name"] and (hwnd is None or _in_window(now[2], hwnd)):
        e["el"] = now[2]
        return it["x"], it["y"]
    raise Stale(f"画面变了:第 {it['id']} 项「{(it.get('text') or '')[:20]}」已经不在 see 时的位置,先 see 一次再操作")


WRONG_WINDOW = ("这次找到的窗口(#{b})不是上次 see 的那个(#{a}):这个程序开着好几个窗口,最上面的换了。"
                "先 see 一次再操作;要固定操作某一个窗口,App 写成「#窗口号」")


def _in_window(el, hwnd):
    """这个控件是不是 hwnd 这个窗口里的。目标窗口被别的窗口盖着时,那一点上问到的是别人的控件,同名也不算数。"""
    try:
        return uia.inside(el, uia.element(hwnd))
    except Exception:   # noqa: BLE001
        return False


def _resolve(app, target, hwnd):
    """target → (x, y, uia项或None)。"""
    if isinstance(target, (tuple, list)) and len(target) == 2:
        return float(target[0]), float(target[1]), None
    if isinstance(target, int) or (isinstance(target, str) and target.strip().isdigit()):
        items = _last.get(app) or see(app)["items"]
        n = int(target)
        it = next((i for i in items if i["id"] == n), None)
        if not it:
            raise RuntimeError(f"没有编号 {n},先 see 一次")
        x, y = _still_there(it, hwnd)
        return x, y, it.get("uia")
    try:
        e = uia.find(hwnd, str(target))
    except RuntimeError:
        # 控件里没有:按名字在认字的结果里找(模拟器、自绘界面)
        items = see(app)["items"]
        t = str(target)
        hits = [i for i in items if i["kind"] == "ocr" and i["text"] == t] or \
            [i for i in items if i["kind"] == "ocr" and t in i["text"]]
        if not hits:
            raise
        return hits[0]["x"], hits[0]["y"], None
    x, y, w, h = e["rect"]
    return x + w / 2, y + h / 2, e


def _rel(win, x, y):
    return x - win["rect"][0], y - win["rect"][1]


# ─────────────────────────────── 动作 ───────────────────────────────

ASK_REASON = ("后台没效果,要借用户的{what}(设置「借用鼠标」= 问我)。请问用户三选一:仅此一次 / 自动使用(这一轮都不再问)/ 拒绝;"
              "选前两个就带上 allow_real=once 或 auto 再做一次这一步,拒绝就停手告诉用户卡在哪")
OFF_REASON = "后台做了但没效果;按设置(借用鼠标 = 关)没借用户的鼠标键盘。先 see 看是不是其实生效了,真没生效就停手告诉用户卡在哪"


def _gate(r, allow, what, h=None):
    """后台不行时,能不能往下借。能借返回 None;不能借返回填好原因的结果。
    h:目标窗口。在别的虚拟桌面上 → 借了也做不了(借鼠标 / 借前台都拒),别先问用户、等答应了才说做不了。"""
    try:
        if h and W.other_desktop(h):
            # 报 refused(停下告诉用户),不是 ineffective(那会让 AI 换个目标白试一次)
            r.update(outcome="refused", code="other_desktop", reason=W.OTHER_DESKTOP)
            return r
    except Exception:   # noqa: BLE001
        pass
    if real_allowed(allow):
        return None
    if real_mode() == "ask":
        r.update(outcome="ask_user", reason=ASK_REASON.format(what=what))
        try:
            from seeu.i18n import T
            from seeu.win import cursor, lang
            # what 是中文原句,lang.tx 的通用表没收录 → 英文模式中英夹杂;认得的整句换成英文,其余照旧走 tx
            shown = ASK_WHAT_EN.get(what, lang.tx(what)) if lang.is_en() else what
            cursor.toast(T("ask.title"), T("ask.body", what=shown), 12, color=cursor.ORANGE)
        except Exception:   # noqa: BLE001
            pass
    else:
        r["reason"] = OFF_REASON
        r.setdefault("code", "real_off")      # v2.0.0 结果约定 2.2:三个系统同一个子码
    return r


SEEU_BUSY_MARK = "别的 SeeU 任务正在借用户的鼠标键盘"     # = sched.REAL_WHY 开头
KEYS_BUSY_MARK = "别的 SeeU 任务正在往这个程序按组合键"     # = inputs.KEYS_BUSY 开头


def _is_busy(why):
    """_ladder 记下的错(「error:…」)是不是「用户在用电脑」/「别的 SeeU 任务在借鼠标」。"""
    w = str(why)
    return "用户正在用电脑" in w or SEEU_BUSY_MARK in w or KEYS_BUSY_MARK in w


AFTER_TRY_NOTE = "后台已经试过一次(可能已经生效、只是画面没变),借真鼠标那一步排不上;先看一眼(see)再决定要不要再做"   # 同 Mac act.AFTER_TRY_NOTE


def _tried_before(r):
    """这一步里,排不上队之前有没有哪条路已经真的做过(记的不是出错、也不是排不上队那条)。"""
    for t in (r.get("tried") or []):
        w = str(t[1]) if isinstance(t, (tuple, list)) and len(t) > 1 else ""
        if w and not w.startswith(("error:", "refused:")) and not _is_busy(w):
            return True
    return False


def _keys_busy(r):
    """后台那一步是不是因为按键锁没轮到才没做(这时不能往下借前台 / 借真鼠标)。是就返回 busy 结果,不是 None。"""
    b = [t for t in (r.get("tried") or []) if KEYS_BUSY_MARK in str(t[1])]
    return _busy(r, b[0][1][len("error:"):]) if b else None


def _busy(r, ex):
    from seeu.win import real as _rl
    if isinstance(ex, getattr(_rl, "SeeUBusy", ())) or SEEU_BUSY_MARK in str(ex) or KEYS_BUSY_MARK in str(ex):   # 别的 SeeU 任务在借鼠标,排不上 → busy(稍后重试),不是被拦
        # 同 Mac:前面后台那一下已经发出去了(只是没看出变化)→ 报 busy 会让 AI 整个重来,同一个按钮点两次;
        # 改报 ineffective + busy_after_try,让它先看一眼
        if _tried_before(r):
            r.update(outcome="ineffective", code="busy_after_try", reason=str(ex),
                     note=";".join(x for x in (r.get("note"), AFTER_TRY_NOTE) if x))
            return r
        r.update(outcome="busy", code="busy", reason=str(ex))
        return r
    r.update(outcome="refused", code="user_busy", reason=str(ex))
    return r


# 点这几种有名字的控件前查危险名字(清空回收站 / 关机 / 注销 / 重启…,safety.check_menu);
# 按钮、菜单项、拆分按钮。列表项不查(资源管理器里的文件名会被误伤);按截图位置 / 认字得来的项没有控件名,查不了。
TAP_CHECK_TYPES = {50000, 50011, 50031}


def _check_name(e, win):
    if e is not None and e.get("type") in TAP_CHECK_TYPES and (e.get("name") or "").strip():
        safety.check_menu([e["name"]], win.get("exe") or "")


# 以按钮自己的回执为准 —— 按钮按下去(UIA 按成功)但画面没变,
# 不再借真鼠标把同一个键再按一次(计算器显示 0 时按 CE 本来就不变),报 unverified 让 AI 先看;
# 同一个按钮 PRESS_RETRY_S 秒内 AI 再点 = 它看过了、确实没生效 → 这次跳过「借前台按下」,照老路借真鼠标。
PRESS_RETRY_S = 20
_press_no_change = {}          # (窗口, 按钮位置) -> 上次「按到了但画面没变」的时间
# Windows 是后台点击没效果之后才借前台按这个按钮,所以说法跟 Mac 不同(不能说「没有再换后台点击」)
PRESS_NO_CHANGE = ("借前台按下了这个按钮,但画面几乎没变(有的按钮按了本来就没变化)。没有再借你的鼠标点一遍(免得按两次);"
                   "先 see 看一眼:生效了就别再点,没生效再点一次,SeeU 会换别的办法")


def _button_at(h, x, y):
    """按位置点:这一点最上面是目标窗口、而且正好是个能按的按钮 → 那个按钮;否则 None(照老路按位置点)。"""
    try:
        import ctypes.wintypes as _wt
        from seeu.win import api
        top = W.top_of(int(api.user32.WindowFromPoint(_wt.POINT(int(x), int(y))) or 0))
        if not top or int(top) != int(h):
            return None
        return uia.button_at(x, y)
    except Exception:   # noqa: BLE001
        return None


import threading as _threading
_HIT = _threading.local()


def _hit_label(e, app, target):
    """照 Mac act._hit_label:按到的是哪个控件,写进结果(hit),AI 读错编号时当场看得出。名字最多 40 字。"""
    n = int(target) if isinstance(target, int) or (isinstance(target, str) and target.strip().isdigit()) else None
    role = name = None
    if n is not None:
        it = next((i for i in (_last.get(app) or []) if i["id"] == n), None)
        if not it:
            return None
        role = it.get("role") or ""
        name = (it.get("uia") or {}).get("name") if it.get("uia") else it.get("text")
    elif e:
        role, name = e.get("role") or "", e.get("name")
    else:
        return None
    name = " ".join(str(name or "").split())[:40]
    return (f'{role} "{name}"' if name else role) + (f" (#{n})" if n is not None else "")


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


def _drop_resel(app=None):
    """这个窗口点过、滚过、长按 / 拖动过 → 刚才的全选作废(只去掉这个窗口的,别的任务在别的窗口做的不动)。找不到窗口就全去掉。"""
    if not _RESEL:
        return
    try:
        _RESEL.pop(int(_win(app)["hwnd"]), None)
    except Exception:   # noqa: BLE001
        _RESEL.clear()


FILE_SELECTED = "这个文件本来就选中着,没再点(再点一次会把它打开);要打开文档或文件夹就按回车,程序和脚本请用户自己打开"
FILE_ITEM_TYPES = {50007, 50029}         # 列表项、数据项(详细信息视图)


def _file_item(win, e):
    """资源管理器 / 桌面 / 打开文件对话框里的文件项:对它「执行默认动作」= 打开(脚本、程序就是运行)。"""
    return bool(e is not None and e.get("type") in FILE_ITEM_TYPES
                and ((win.get("exe") or "").lower() == "explorer.exe"        # 开了「项目复选框」时文件也可能带勾,照样算文件
                     or (win.get("class") == "#32770" and "toggle" not in (e.get("actions") or []))))      # 普通对话框里带勾的列表项不是文件


def _selected(e):
    try:
        return e["el"].GetCurrentPropertyValue(P_IS_SELECTED) is True or e["el"].GetCurrentPropertyValue(P_IS_SELECTED) == 1
    except Exception:   # noqa: BLE001
        return False


@_with_hit
def tap(app, target, allow=None, real=True, stale_check=True):
    _drop_resel(app)         # 点过别处:刚才的全选不算了
    return _tap(app, target, allow=allow, real=real, stale_check=stale_check)


def _tap(app, target, allow=None, real=True, stale_check=True):
    """点:后台点击 → 借前台按下(控件能按时,约 0.03~0.2 秒)→ 真鼠标(让路后约 0.2 秒,点完还原)。后两档归「借用鼠标」设置管。"""
    try:
        win = _win(app)
    except safety.Refused as ex:
        return _refused(ex)
    if _is_browser(win):
        return _refused(NO_USER_BROWSER)
    h = win["hwnd"]
    x, y, e = _resolve(app, target, h)
    if e is None and isinstance(target, (tuple, list)):
        e = _button_at(h, x, y)          # 按位置点到的正好是按钮 → 当成按这个按钮(危险名字照样查)
    _HIT.v = _hit_label(e, app, target)
    try:
        _check_name(e, win)
    except safety.Refused as ex:
        return _refused(ex)
    blocked = _term_block(win, e)                # 编辑器里的内置终端不点
    if blocked:
        return blocked
    blocked = _run_at(win, e, x, y)              # 编辑器里叫 Run / Debug / 运行 / 调试 的按钮、菜单项不点
    if blocked:
        return blocked
    blocked = _open_item_at(win, e, x, y)      # 资源管理器里对程序 / 脚本点「打开」「运行」不点
    if blocked:
        return blocked
    # 按 px/py 点的也查这一点是不是「粘贴」;开菜单前记下的焦点框种类也算
    paste = (e is not None and safety.is_paste_name(e.get("name"))) or (e is None and _paste_at(x, y))
    if paste:
        kind = _paste_secret(h) or _remembered_secret(h)     # 右键 / 编辑菜单的「粘贴」,光标在密码这类框里就不点
        if kind:
            return _refused(safety.SECRET_PASTE.format(kind=kind))
    elif real and _opens_menu(e):        # real=False 是打字 / 按键前点进框里,不是开菜单,省一次查焦点
        _note_menu_secret(h)
    if e is None and stale_check:    # 按截图位置(或截图认字)点:截图不可信就不点
        bad = _stale_pixel(h)
        if bad:
            return bad
    _FIELD.pop(h, None)          # 点了别的地方,焦点可能已经不在原来的框里;要改内容得重新指定
    near = _rel(win, x, y)
    try:                         # 浮标「看画面」时在小画面上标出点的位置(只是显示,出错不管)
        from seeu.win import floatwin
        floatwin.mark(near[0] / float(win["rect"][2]), near[1] / float(win["rect"][3]), h)
    except Exception:   # noqa: BLE001
        pass
    _cursor(h, "click", x, y)
    st_read = _state_reader(h, e, x, y)          # 单选 / 勾选框按「选没选中」核实(见 _state_reader)
    r = _ladder(h, [("后台点击", lambda: inputs.click(h, round(x), round(y)))], near=near, read=st_read)
    r["xy"] = (round(x), round(y))
    waiting = _keys_busy(r)
    if waiting:
        return waiting
    if r["outcome"] not in ("ineffective", "failed") or not real:
        # real=False:只走后台(打字前点输入框用。点空输入框画面只多一个光标,常判「没变」,不能因此借用户的鼠标,否则每次打字都会借一次)
        return r
    # Win11 真机:文件已经选中时后台点击画面不变 → 往下「借前台按下」对列表项是「执行默认动作」= 双击打开
    # (测试用的 .cmd 真被运行了)。只要它现在是选中的就算点成了(放在问用户要不要借鼠标之前);没选中就只「选中」,不执行
    if _file_item(win, e) and _selected(e):
        r.update(outcome="delivered", note=FILE_SELECTED)
        return r
    blocked = _gate(r, allow, "前台约 0.2 秒按下这个控件,或借鼠标点一下", h)
    if blocked:
        return blocked
    if _file_item(win, e):
        e = dict(e, actions=[a for a in e["actions"] if a == "select"], only="select")
    info = {}
    steps = []
    front_lost = []
    key = (int(h), tuple(round(v) for v in (e.get("rect") or (x, y)))) if e is not None and e.get("type") == 50000 else None
    if key is not None and time.time() - _press_no_change.get(key, 0) <= PRESS_RETRY_S:
        e = dict(e, actions=[])          # 刚按过、AI 看了说没生效 → 这次不再借前台按,照老路借真鼠标
    if e is not None and any(a in e["actions"] for a in ("invoke", "toggle", "select", "expand")):
        def borrow():
            if not W.other_desktop(h):
                _cursor(h, "click", x, y, "front")   # 借前台不碰鼠标,光标照当前样子 + 「 · 借前台」
            from seeu.win import real as _rl
            with _rl.slot():                     # 借前台也会动前台窗口,跟借真鼠标一起排队
                _rl.wait_idle_front()            # 先等用户停手打字(1 秒,最多等 3 秒,还在用 → user_busy)
                _rl.rebase()                     # 排完队、等完停手,重拍「动作前」
                _rl._tell_float(h, "front")      # 借前台:窗口要到前面一下 → 浮标弹开说一声(放旁边发、不等;不变橙)
                info.update(inputs.borrow_front(h, lambda: uia.press(e)))
            if info.get("stolen") and not info.get("back"):
                # 原来在这抛错 → _ladder 当成这条路没走通,换真鼠标把同一个按钮再点一次。
                # 按下已经做成了:照常核实,只在 note 里说前台没还回去
                front_lost.append(1)
        steps.append(("借前台按下", borrow))

    def real_tap():
        from seeu.win import real
        if not W.other_desktop(h):
            _cursor(h, "click", x, y, "real")
        info.update(real.click(h, round(x), round(y)))
    steps.append(("真鼠标", real_tap))
    from seeu.win import real
    tried = list(r["tried"])
    for name, fn in steps:
        try:
            r2 = _ladder(h, [(name, fn)], near=near, read=st_read)
        except real.UserBusy as ex:
            return _busy(r, ex)
        tried += r2["tried"]
        busy = [t for t in r2["tried"] if _is_busy(t[1])]
        if busy:
            r2.update(tried=tried, xy=r["xy"])
            return _busy(r2, busy[0][1][len("error:"):])
        if r2["outcome"] in ("delivered", "unverified"):
            break
        if name == "借前台按下" and key is not None and r2["outcome"] == "ineffective":
            _press_no_change[key] = time.time()      # 按到了(UIA 没报错)但画面没变:不再借真鼠标重按
            r2.update(outcome="unverified", note=PRESS_NO_CHANGE)
            break
    r2.update(tried=tried, xy=r["xy"])
    if info:
        r2["borrow"] = info
    if front_lost:
        r2["note"] = (r2["note"] + ";" if r2.get("note") else "") + FRONT_LOST
    return r2


FRONT_LOST = "按下了,但前台没还回去(目标窗口留在了最前面)"


NO_BROWSER = ("浏览器里不长按 / 不拖动(这两样按屏幕位置操作,会绕开网页的允许名单);"
              "网页请用 SeeU 专用浏览器(seeu_web_open)按编号点")


def select_text(app, target, text, nth=None):
    """在输入框里选中其中一段字(后台,不借鼠标;写法同 Mac)。用控件自己的「文字」接口,没有这个接口的程序选不了。"""
    from seeu.common import pick_text as pt
    try:
        win = _win(app)
    except safety.Refused as ex:
        return _refused(ex)
    if _is_browser(win):
        return _refused(NO_USER_BROWSER)
    h = win["hwnd"]
    try:
        x, y, e = _resolve(app, target, h)
    except Stale as ex:
        return pt.failed(str(ex), "stale")
    if e is None or e.get("type") not in (50004, 50030):       # 输入框、文档
        return pt.failed(pt.NOT_FIELD, "bad_target")
    if e["type"] == 50030 and W.cls(h) in inputs.CHROMIUM_TOPS:       # 网页壳程序的「文档」是整张网页,不是输入框(先点它会点到页面中间的东西)
        return pt.failed(pt.NOT_FIELD, "bad_target")
    blocked = _term_block(win, e)
    if blocked:
        return blocked
    kind = safety.field_secret(e)
    if kind:
        return _refused(safety.SECRET_TYPE.format(kind=kind))
    val = uia.pattern_text(e["el"])
    if not pt.readable(val):
        return pt.failed(pt.NO_READ)
    try:
        s, t = pt.locate(val, text, nth)
    except pt.Pick as ex:
        return pt.failed(str(ex), ex.code)
    _drop_resel(app)
    if e["type"] != 50030 and not uia.same_focus(h, e["el"]):      # 「文档」不点:点的是正中间,可能是链接
        r = _tap(app, target, real=False)        # 后台点一下:接着的打字 / 快捷键才落进这个框(没点上也照选,下面核焦点)
        if r.get("outcome") in ("refused", "busy"):
            return r
        if uia.pattern_text(e["el"]) != val:
            return pt.failed(pt.CHANGED, touched=True)
    if not uia.select_range(e["el"], val, s, t):
        return pt.failed(pt.NO_TAKE, touched=True)
    _FIELD[h] = e
    return pt.done(uia.same_focus(h, e["el"]), (x, y))


def _real_step(r, h, name, fn, near, allow, what):
    """后台没效果时借真鼠标那一档(长按、拖动共用):过设置 → 让路 → 做 → 合并 tried。"""
    blocked = _gate(r, allow, what, h)
    if blocked:
        return blocked
    from seeu.win import real
    info = {}
    try:
        r2 = _ladder(h, [(name, lambda: info.update(fn()))], near=near)
    except real.UserBusy as ex:
        return _busy(r, ex)
    busy = [t for t in r2["tried"] if _is_busy(t[1])]
    r2["tried"] = list(r["tried"]) + r2["tried"]
    if busy:
        return _busy(r2, busy[0][1][len("error:"):])
    if info:
        r2["borrow"] = info
    return r2


@_with_hit
def long_press(app, target, ms=1000, allow=None):
    """长按:后台按住 ms 毫秒 → 没效果再借真鼠标(归「借用鼠标」设置管)。浏览器里不做(跟 Mac 版一样)。"""
    _drop_resel(app)
    try:
        win = _win(app)
    except safety.Refused as ex:
        return _refused(ex)
    if _is_browser(win):
        return _refused(NO_BROWSER)
    h = win["hwnd"]
    x, y, _e = _resolve(app, target, h)
    _HIT.v = _hit_label(_e, app, target)
    under = _e if _e is not None else _button_at(h, x, y)      # 按位置长按到的正好是按钮,一样查(同 tap)
    try:
        _check_name(under, win)      # 长按也是点,同样查危险名字
    except safety.Refused as ex:
        return _refused(ex)
    blocked = _run_at(win, under, x, y)
    if blocked:
        return blocked
    blocked = _open_item_at(win, under, x, y)      # 资源管理器里对程序 / 脚本点「打开」「运行」不点
    if blocked:
        return blocked
    if _e is None:
        bad = _stale_pixel(h)
        if bad:
            return bad
    near = _rel(win, x, y)
    _cursor(h, "click", x, y)
    r = _ladder(h, [("后台长按", lambda: inputs.long_press(h, round(x), round(y), ms))], near=near)
    waiting = _keys_busy(r)
    if waiting:
        return waiting
    r["xy"] = (round(x), round(y))
    if r["outcome"] not in ("ineffective", "failed"):
        return r
    from seeu.win import real
    r2 = _real_step(r, h, "真鼠标长按", lambda: (_cursor(h, "click", x, y, "real"), real.long_press(h, round(x), round(y), ms))[1],
                    near, allow, "鼠标长按一下")
    r2["xy"] = r["xy"]
    return r2


def drag(app, pts, hold_ms=0, allow=None):
    """拖动:pts = 屏幕点列表(至少两个,起点在前),每个点都要在窗口里。后台拖 → 没效果再借真鼠标拖。浏览器里不做。"""
    _drop_resel(app)
    try:
        win = _win(app)
    except safety.Refused as ex:
        return _refused(ex)
    if _is_browser(win):
        return _refused(NO_BROWSER)
    pts = [(float(p[0]), float(p[1])) for p in pts]
    if len(pts) < 2:
        return dict(outcome="failed", route=None, tried=[], png=None, reason="拖动至少要起点、终点两个点")
    x0, y0, x1, y1 = win["rect"][0], win["rect"][1], win["rect"][0] + win["rect"][2], win["rect"][1] + win["rect"][3]
    out = [p for p in pts if not (x0 <= p[0] < x1 and y0 <= p[1] < y1)]
    if out:
        return dict(outcome="failed", route=None, tried=[], png=None, reason=f"有点不在窗口里:{out[0]},SeeU 只在这个窗口里拖")
    h = win["hwnd"]
    bad = _stale_pixel(h)        # 拖动全靠截图位置
    if bad:
        return bad
    why = _drop_run_why(win, pts[-1])
    if why:
        return _refused(why)
    near = _rel(win, *pts[-1])
    _cursor(h, "move", *pts[0])
    r = _ladder(h, [("后台拖动", lambda: inputs.drag(h, pts, hold_ms))], near=near)
    _cursor(h, "move", *pts[-1])
    waiting = _keys_busy(r)
    if waiting:
        return waiting
    if r["outcome"] not in ("ineffective", "failed"):
        return r
    from seeu.win import real

    def real_drag():
        _cursor(h, "move", *pts[0], "real")
        out = real.drag(h, pts, hold_ms)
        _cursor(h, "move", *pts[-1], "real")
        return out
    return _real_step(r, h, "真鼠标拖动", real_drag, near, allow, "鼠标拖一下")


BROWSER_EXES = {"chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe", "opera.exe", "chromium.exe"}
# 原来只认上面几家,Firefox、360、QQ 浏览器、夸克、Arc、Yandex 漏了 → 补在下面这份(按程序名整串比)。
# 程序名跟显示名对不上的也在这里:Yandex 叫 browser.exe,夸克叫 quark.exe
BROWSER_EXE_EXTRA = {"browser.exe", "quark.exe", "firefox.exe", "arc.exe",
                     # 下面这些原来靠 openapp 那份显示名的规则按「含有某个词」认,子串太宽(yandex 把 YandexDisk、Yandex Music 也算进来了),
                     # 改成按程序名整串比,常见的列全
                     "360se.exe", "360chrome.exe", "360chromex.exe", "qqbrowser.exe", "sogouexplorer.exe", "iexplore.exe",
                     "liebao.exe", "2345explorer.exe", "maxthon.exe", "ucbrowser.exe", "avastbrowser.exe", "avgbrowser.exe",
                     "centbrowser.exe", "floorp.exe", "waterfox.exe", "librewolf.exe", "zen.exe", "comet.exe", "dia.exe",
                     "yandex.exe", "115chrome.exe", "thorium.exe", "supermium.exe", "slimjet.exe", "seamonkey.exe", "palemoon.exe",
                     "qutebrowser.exe", "otter-browser.exe"}
BROWSER_WIN_CLASSES = {"Chrome_WidgetWin_1", "MozillaWindowClass", "IEFrame"}
_FIELD = {}         # 窗口号 → SeeU 最近一次按 at 点进去的那个输入框(UIA 信息)
# 用户自己开着的浏览器只看不动(跟 Linux 一个口径):点、打字、按键、滚动都不做,免得绕开网页的允许名单、动到登录着的网站;
# 网页一律走 SeeU 专用的后台浏览器。看(see)照常。下面 NEED_FIELD / WEB_HINT 那几处浏览器分支因此走不到了,先留着。
NO_USER_BROWSER = ("这是你自己开着的浏览器:SeeU 不在里面点、打字、按键、滚动(会绕开网页的允许名单,还带着你的登录);"
                   "网页请用 SeeU 专用的后台浏览器(seeu_web_open),要登录时再叫出来让用户自己登")
NEED_FIELD = ("这是用户自己的浏览器:后台时 SeeU 读不出光标在哪个框里(可能是密码框),所以网页里打字 / 按会改内容的键,"
              "要先用 at / target 指定输入框(SeeU 会先查它是不是密码框)。网页优先用 SeeU 专用浏览器(seeu_web_open)")
WEB_HINT = ("这是用户自己的浏览器:它没开网页内容的辅助功能时,后台打字 / 滚动它常常不认(Chrome 157 上如此)。"
            "网页请改用 SeeU 专用浏览器(seeu_web_open),那条路稳")


def _is_browser(win):
    """按程序名整串认浏览器(不分大小写,带不带 .exe 都行)。名单外的只认名字以 browser / 浏览器 结尾的(UC、Avast 这类叫 xxxbrowser.exe)。"""
    e = (win.get("exe") or "").strip().lower()
    stem = e[:-4] if e.endswith(".exe") else e
    exe = stem + ".exe"
    if exe in BROWSER_EXES or exe in BROWSER_EXE_EXTRA:
        return True
    # 名单外的:名字以 browser / 浏览器 / chrome 结尾(如 115chrome.exe)、而且窗口是浏览器内核画的(Chromium / Firefox / IE 的顶层窗口类)
    # 才算;FileBrowser.exe、ObjectBrowser.exe 这类普通工具的窗口类不是这几个,不误认
    return stem.endswith(("browser", "浏览器", "瀏覽器", "chrome")) and win.get("class") in BROWSER_WIN_CLASSES


def _address_el(win):
    """资源管理器窗口里正拿着键盘焦点的地址栏(UIA 元素);不是 / 找不到 None。
    Win11 资源管理器的地址栏在新式界面框架里,点进去后 focused_in 只读到一个没名字的容器,
    但「地址栏」这个输入框自己标着有键盘焦点(30008)、值就是里面的路径 → 直接找它。"""
    try:
        for it in uia.elements(win["hwnd"]):
            if it.get("type") == 50004 and safety.is_address(it.get("name")) and it["el"].GetCurrentPropertyValue(30008):
                return it["el"]
    except Exception:   # noqa: BLE001
        pass
    return None


def _in_address(win, field):
    """要打字 / 按回车的地方是不是资源管理器的地址栏。at 点的那个框直接看名字;没给 at 就看地址栏有没有焦点;
    资源管理器里焦点完全读不出来 = 按地址栏算(宁可多拦)。别的程序一律 False。"""
    if (win.get("exe") or "").lower() != "explorer.exe":
        return False
    if field is not None and safety.is_address(field.get("name") or field.get("text")):
        return True
    # at 指的控件名字不像地址栏(面包屑、「上一个位置」按钮…)也可能把地址栏点进编辑状态 → 接着看焦点
    if _address_el(win) is not None:
        return True
    try:
        f = uia.focused_in(win["hwnd"])
    except Exception:   # noqa: BLE001
        f = None
    return True if f is None else safety.is_address(f.get("name"))


EXPLORER_VIEWS = {"CabinetWClass", "ExploreWClass", "Progman", "WorkerW"}      # 资源管理器窗口、桌面


def _in_file_list(win):
    """资源管理器 / 桌面里,光标在文件那一片(不是地址栏、改名框、搜索框这类输入框,也不是左边的文件夹树)。读不出 = 算在。"""
    if (win.get("exe") or "").lower() != "explorer.exe" or win.get("class") not in EXPLORER_VIEWS:
        return False
    try:
        f = uia.focused_in(win["hwnd"])
    except Exception:   # noqa: BLE001
        f = None
    if f and f.get("type") == 50033 and not f.get("name"):      # Win11 只报没名字的外框:搜索框、改名框自己标着有没有光标
        try:
            if any(i.get("type") == 50004 and i["el"].GetCurrentPropertyValue(30008) for i in uia.elements(win["hwnd"])):
                return False
        except Exception:   # noqa: BLE001
            pass
    return not (f and f.get("type") in (50004, 50024))


def _run_file_why(win):
    """现在按回车会不会运行程序 / 脚本:会就返回说明,不会返回 None(定下「拦程序和脚本」)。"""
    if not _in_file_list(win) and not _is_menu_win(win):
        return None
    st = _sel_runs(win)
    return safety.RUN_FILE_UNKNOWN if st is None else (safety.RUN_FILE if st else None)


FILE_OPENED = "对选中的这一项做了「打开」,这个窗口的画面没变(文档会在别的窗口里打开);要确认就 see 一下"


def _has_focus(e):
    """这个控件自己标着有键盘焦点(读不出 = 当有,宁可不走「直接打开」那条)。"""
    try:
        return bool(e["el"].GetCurrentPropertyValue(30008))
    except Exception:   # noqa: BLE001
        return True


INVOKE_WAIT = 4.0


def _invoke_capped(it, why):
    """对文件做「打开」,最多等 INVOKE_WAIT 秒:弹出要人回答的框时这一下会一直不返回(其实已经打开了),报错会让 AI 再开一遍。
    动手前再查一次选中的是不是程序(查完到真做,中间用户可能点了别的)。"""
    w = why()
    if w:
        raise safety.Refused(w)
    err = []

    def run():
        try:
            uia.press(dict(it, only="invoke"))
        except Exception as ex:   # noqa: BLE001
            err.append(ex)
    import threading
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(INVOKE_WAIT)
    if err:
        raise err[0]


def _file_no_focus(win):
    """资源管理器在后面、系统记的焦点是窗口外壳时(Win10 / Win11 真机:退到后面后都这样),
    选中着的那一个文件夹 / 文档 → 返回它的控件;别的情况一律 None(照旧按地址栏的规矩拦)。
    回车发给外壳或文件列表都没反应,直接对这一项「执行默认动作」(= 打开),点的是文件本身,碰不到地址栏。"""
    if (win.get("exe") or "").lower() != "explorer.exe" or win.get("class") not in ("CabinetWClass", "ExploreWClass"):
        return None
    try:
        h = win["hwnd"]
        if W.other_desktop(h) or W.focus_of(h) != int(h) or _address_el(win) is not None:     # 在别的虚拟桌面上打开会把用户切过去
            return None
        f = uia.focused_in(h)           # Win10 读不出;Win11 是个没名字的外框(50033)
        if f is not None and f.get("type") not in FILE_ITEM_TYPES and not (f.get("type") == 50033 and not f.get("name")):
            return None
        sel = uia.explorer_selection(h)
        if not sel or len(sel) != 1 or safety.runs_program(*sel[0]):
            return None
        its = uia.elements(h)
        if any(i.get("type") == 50004 and _has_focus(i) for i in its):      # 搜索框、改名框拿着光标:Win11 上外面也只报那个外框
            return None
        on = [i for i in its if i.get("type") in FILE_ITEM_TYPES and _selected(i)]
        if len(on) != 1:
            return None
        base = str(sel[0][0]).rstrip("\\").rsplit("\\", 1)[-1].lower()      # 界面上选中的跟系统说选中的要是同一个(界面可能藏着后缀)
        return on[0] if str(on[0].get("name") or "").strip().lower() in (base, base.rsplit(".", 1)[0]) else None
    except Exception:   # noqa: BLE001
        return None


# 资源管理器弹出来的菜单:老式菜单、Win11 新式菜单(后者跟悬停提示是同一个窗口类,分不开,都算)
EXPLORER_MENUS = {"#32768", "Microsoft.UI.Content.PopupWindowSiteBridge", "Xaml_WindowedPopupClass"}


def _is_menu_win(win):
    return (win.get("exe") or "").lower() == "explorer.exe" and win.get("class") in EXPLORER_MENUS


def _sel_runs(win):
    """资源管理器里选中的有没有程序 / 脚本:True / False,读不出 None。win 是菜单窗口时,找它属于哪个资源管理器窗口;
    找不到就把开着的资源管理器窗口和桌面都算上(宁可多拦)。"""
    hs = [win["hwnd"]]
    if win.get("class") not in EXPLORER_VIEWS:
        try:
            cur, hs = win["hwnd"], []
            for _ in range(8):
                cur = inputs.u.GetWindow(cur, 4)            # GW_OWNER
                if not cur:
                    break
                if W.cls(cur) in EXPLORER_VIEWS:
                    hs = [int(cur)]
                    break
            if not hs:
                hs = [w["hwnd"] for w in W.list_windows() if (w.get("exe") or "").lower() == "explorer.exe" and w.get("class") in EXPLORER_VIEWS]
        except Exception:   # noqa: BLE001
            return None
    got = [uia.explorer_selection(h) for h in hs]
    if any(safety.runs_program(*x) for g in got if g for x in g):
        return True
    return None if not got or None in got else False


def _drop_run_why(win, p):
    """资源管理器 / 桌面里拖动的终点落在程序、脚本图标上 = 用它打开拖过去的文件(也就是运行它)→ 返回说明;落在文件夹、文档、空白处 None。"""
    if (win.get("exe") or "").lower() != "explorer.exe" or win.get("class") not in EXPLORER_VIEWS:
        return None
    try:
        on = [i for i in uia.elements(win["hwnd"], 3000) if i.get("type") in FILE_ITEM_TYPES and i.get("rect")
              and i["rect"][0] <= p[0] < i["rect"][0] + i["rect"][2] and i["rect"][1] <= p[1] < i["rect"][1] + i["rect"][3]]
        if not on:
            return None
        got = uia.explorer_lookup(win["hwnd"], min(on, key=lambda i: i["rect"][2] * i["rect"][3])["name"])
    except Exception:   # noqa: BLE001
        return safety.DROP_RUN
    return safety.DROP_RUN if not got or any(safety.runs_program(*x) for x in got) else None


def _open_item_at(win, e, x, y):
    """资源管理器(窗口、桌面、右键菜单)里点「打开」「以管理员身份运行」「安装」这类项、而选中的是程序 / 脚本 → refused(定下「一起拦」)。
    按位置点的(e=None)从控件清单里找这一点上是谁。"""
    if (win.get("exe") or "").lower() != "explorer.exe" or not (win.get("class") in EXPLORER_VIEWS or _is_menu_win(win)):
        return None
    if e is None or e.get("type") == 50020:       # 50020 = 按钮、菜单项里单独列出来的文字:看它落在哪个按钮上
        try:
            on = [i for i in uia.elements(win["hwnd"]) if i["type"] in TAP_CHECK_TYPES
                  and i["rect"][0] <= x < i["rect"][0] + i["rect"][2] and i["rect"][1] <= y < i["rect"][1] + i["rect"][3]]
        except Exception:   # noqa: BLE001
            return None if _sel_runs(win) is False else _refused(safety.RUN_FILE_UNKNOWN)
        e = min(on, key=lambda i: i["rect"][2] * i["rect"][3]) if on else None
    if e is None or e.get("type") not in TAP_CHECK_TYPES or not safety.opens_item(e.get("name")):
        return None
    st = _sel_runs(win)
    if st is False:
        return None
    return _refused(safety.RUN_FILE_UNKNOWN if st is None else safety.RUN_MENU_ITEM.format(name=str(e["name"]).strip()[:30]))


def _menu_letter_why(win):
    """菜单开着、选中的是程序 / 脚本:按字母(O = 打开、A = 以管理员身份运行)、空格就等于点菜单项 → 返回说明;不是返回 None。"""
    if (win.get("exe") or "").lower() != "explorer.exe":
        return None
    if not _is_menu_win(win):
        if win.get("class") not in EXPLORER_VIEWS:
            return None
        try:
            if not any(W.cls(h) in EXPLORER_MENUS for h in W.process_windows(W.pid_tid(win["hwnd"])[0])):
                return None
        except Exception:   # noqa: BLE001
            return None
    st = _sel_runs(win)
    return None if st is False else (safety.RUN_FILE_UNKNOWN if st is None else safety.RUN_MENU_KEY)


def _space_button_why(win):
    """光标在工具栏「打开」「运行」这类按钮上、选中的是程序 / 脚本:按空格 = 点它。"""
    if (win.get("exe") or "").lower() != "explorer.exe" or win.get("class") not in EXPLORER_VIEWS:
        return None
    try:
        f = uia.focused_in(win["hwnd"])
    except Exception:   # noqa: BLE001
        return None
    if not f or f.get("type") not in TAP_CHECK_TYPES or not safety.opens_item(f.get("name")):
        return None
    st = _sel_runs(win)
    return None if st is False else (safety.RUN_FILE_UNKNOWN if st is None else safety.RUN_FILE)


def _known_field(win, field):
    """浏览器里要改内容时,光标所在的框:这次 at 点的,或者上次 at 点的。都没有 → 认不出 → None。"""
    if field is not None:
        _FIELD[win["hwnd"]] = field
        return field
    return _FIELD.get(win["hwnd"])


def _secret_focus(h, target):
    """光标是不是在不碰的框里:UIA 有焦点的控件标了「是密码」,或老式输入框带密码样式;
    验证码 / 新密码 / 银行卡框(普通输入框,看名字、自动化编号、说明文字)同样算。
    返回是哪种框(「密码框」…),不是返回 None(老调用方按真假用,照旧)。"""
    try:
        if target and W.cls(target).lower().startswith("edit"):
            if inputs.u.GetWindowLongW(target, -16) & 0x20:     # ES_PASSWORD
                return "密码框"
    except Exception:
        pass
    try:
        return safety.field_secret(uia.focused_in(h))
    except Exception:
        return None


def _paste_secret(h):
    """要点「粘贴」菜单项时,光标是不是在不碰的框里。右键菜单是同一个程序的另一个顶层窗口,
    所以同程序看得见的顶层窗口(含目标自己)挨个查焦点。返回框的种类或 None。"""
    try:
        pid = W.pid_tid(h)[0]
        hs = [int(h)] + [w["hwnd"] for w in W.list_windows() if w.get("pid") == pid and w["hwnd"] != int(h)]
    except Exception:   # noqa: BLE001
        hs = [int(h)]
    for x in hs[:8]:
        try:
            k = _secret_focus(x, inputs.type_target(x))
        except Exception:   # noqa: BLE001
            k = None
        if k:
            return k
    return None


# 菜单开着时焦点在菜单项上,_paste_secret 现查常查不到原来那个框 → 开菜单前(按位置点、点菜单 / 能展开的控件、
# Shift+F10 / Alt 组合 / F10)记下当时焦点框的种类,MENU_SECRET_S 秒内点「粘贴」类菜单项时对照它
MENU_SECRET_S = 15          # 60 → 15 秒(记得太久会误拒之后往别的普通框里的正常粘贴)
_menu_secret = {}        # 进程号 → (时间, 框的种类)
MENU_TYPES = {50010, 50011, 50003}       # 菜单栏、菜单项、下拉框


def _note_menu_secret(h):
    """记下 h 里现在焦点框的种类(不碰的框才记;普通框把旧的清掉)。出错不记。"""
    try:
        pid = W.pid_tid(h)[0]
    except Exception:   # noqa: BLE001
        return
    try:
        kind = _secret_focus(h, inputs.type_target(h))
    except Exception:   # noqa: BLE001
        kind = None
    if kind:
        _menu_secret[pid] = (time.time(), kind)
        return
    # 只有焦点确实在一个普通可编辑框里才清掉旧记录。焦点在菜单 / 菜单项上(开着菜单再展开二级菜单、
    #   在菜单栏上换一个菜单)或读不出时留着 —— 原来这时一清,接着点「粘贴」就查不到密码框了
    try:
        f = uia.focused_in(h)
    except Exception:   # noqa: BLE001
        f = None
    if f and f.get("type") in (50004, 50030):       # Edit / Document
        _menu_secret.pop(pid, None)


def _remembered_secret(h):
    try:
        t, kind = _menu_secret.get(W.pid_tid(h)[0], (0, None))
    except Exception:   # noqa: BLE001
        return None
    return kind if time.time() - t <= MENU_SECRET_S else None


def _opens_menu(e):
    """点这一项可能打开菜单:按位置点(e 是 None)、菜单栏 / 菜单项 / 下拉框、能展开的控件。"""
    return e is None or e.get("type") in MENU_TYPES or "expand" in (e.get("actions") or [])


def _menu_key(key, mods):
    k, m = safety.norm_key(key), set(safety.norm_mods(mods))
    return k in ("apps", "f10", "alt", "menu") or ("alt" in m and len(k) == 1)


def _paste_at(x, y):
    """按位置点:这一点上的控件名字是不是「粘贴」类(右键菜单是别的顶层窗口,不走 _button_at)。问不到 False。"""
    try:
        got = uia.at_point(x, y)
        return bool(got) and safety.is_paste_name(got[1])
    except Exception:   # noqa: BLE001
        return False


# UIA 属性号:选中项是否选中、勾选状态,以及这两种能力有没有
P_IS_SELECTED, P_TOGGLE_STATE, P_HAS_SEL, P_HAS_TOG = 30079, 30086, 30036, 30041


def _state_reader(h, e, x, y):
    """单选按钮、勾选框点中了,画面只变一小点(老程序在 200% 缩放下更明显),
    截图比对判「没变」→ 换真鼠标再点一次 = 按了两下(勾选框就是勾上又取消)。
    点的是这两种控件时,改成读它「选没选中」:点前点后不一样就算点成了(照 Mac 勾选框自我核实)。
    按编号点的直接用那个控件;按位置点的问一下那一点上是什么控件(只认这个窗口里的)。不是这两种 → None(照旧比截图)。"""
    try:
        el = (e or {}).get("el")
        if el is None:
            hit = uia.at_point(x, y)
            el = hit[2] if hit and _in_window(hit[2], h) else None
        if el is None:
            return None
        props = [p for p, has in ((P_IS_SELECTED, P_HAS_SEL), (P_TOGGLE_STATE, P_HAS_TOG)) if el.GetCurrentPropertyValue(has)]
        if not props:
            return None
    except Exception:   # noqa: BLE001
        return None

    def read():
        try:
            return "state:" + ",".join(str(el.GetCurrentPropertyValue(p)) for p in props)
        except Exception:   # noqa: BLE001
            return None
    return read


def _reader(h):
    def read():
        try:
            return uia.read_text(h)
        except Exception:
            return None
    return read


DIALOG_BLOCKS = ("挡着,字会打进弹窗、到不了后面的输入区,SeeU 没打。先 see 看弹窗内容,按用户的意思处理或关掉它"
                 "(登录、同意条款这类要先问用户),再打字")


def _blocking_dialog(h, field=None):
    """有模态弹窗挡着、而要打字的地方不在弹窗里 → 返回弹窗;否则 None。
    要打字的地方:先点过的输入框(field),没有就看窗口记的焦点。焦点读不出 = 按「不在弹窗里」算(弹窗挡着时字本来就进不去)。
    Win10:VS Code 欢迎弹窗挡着,后台打字画面变了报 delivered,文件却是空的。"""
    try:
        dlg = uia.blocking_dialog(h)
    except Exception:
        return None
    if dlg is None:
        return None
    el = field.get("el") if field else None
    if el is None:
        f = uia.focused_in(h)
        el = f["el"] if f else None
    if el is not None and uia.inside(el, dlg["el"]):
        return None
    return dlg


_RESEL = {}              # 窗口号 → 全选(Ctrl+A)按成、但选中被它自己取消了的时刻
RESEL_S = 30             # 这么久以内、用户又没碰过电脑,下一步才替它重新全选
RESEL_OLD_S = 600        # 再久一点:不重新全选,也不照旧做(选中早没了,照做会只删一个字 / 接在旧字后面),说清楚让 AI 重来
RESEL_NOTE = "这个程序一切回后台就取消选中;接着按退格 / 删除、或直接打字,SeeU 会先重新全选再做"
RESEL_DONE = "先重新全选了一次"
RESEL_LOST = ("没做:刚才全选的内容已经不是选中的了(这个程序一切回后台就取消选中,之后用户动过电脑、或隔得太久),照做会删错、接错地方。"
              "先 see 确认现在是哪个框、里面是什么,再按一次 Ctrl+A、紧接着做这一步")
EMOJI_LOST = "表情或生僻字没打进去(这个程序后台收不到),别的字都打了:没打的是「{e}」。{enter}需要的话请用户自己加,表情也可以点它自己的表情按钮"
EMOJI_ALSO = "另外「{e}」没打(这个程序后台收不到表情和生僻字)"
EMOJI_ONLY = "没打:要打的只有「{e}」,这个程序后台收不到表情和生僻字。请用户自己加,表情也可以点它自己的表情按钮"


def _resel(h, at):
    """微信 Windows 版这类(Qt 5):后台一收到按键就自己跳到前面;SeeU 还前台时它把选中取消了,接着按退格只删一个字。
    → 刚全选过的下一步(退格 / 删除 / 打字)前重新全选一次、连着做。只用一次;中间点过、滚过、按过别的就作废。
    回:全选那一刻的时间 = 可以重新全选;None = 没这回事,照常做;False = 用户动过电脑 / 隔得太久 → 别做(用户可能换了框、刚写了字,全选会连它一起盖掉)。"""
    t = _RESEL.pop(int(h), None)
    if at is not None or t is None or time.time() - t > RESEL_OLD_S:
        return None
    try:
        calm = W.foreground() != int(h) and inputs.idle_seconds() >= time.time() - t - 0.3
    except Exception:   # noqa: BLE001 —— 查不出当动过
        calm = False
    return t if calm and time.time() - t < RESEL_S else False


def _resel_lost():
    return dict(outcome="ineffective", route=None, tried=[], png=None, code="selection_lost", reason=RESEL_LOST)


def _select_all(h, target):
    inputs.key(h, "a", ["ctrl"], target=target)
    time.sleep(0.2)


def _qt5(h):
    return str(W.cls(h)).startswith("Qt5")


def _split_wide(text):
    """→ (打得进去的, 打不进去的)。用零宽连接符连着的一整串(🤷‍♂️)当一个:拆开会漏出半个「♂」。"""
    keep, lost = [], []
    for t in re.findall("[^\u200d](?:[\ufe0f\u20e3\U0001F3FB-\U0001F3FF]|\u200d.)*|\u200d", str(text), re.S):
        (lost if any(ord(c) > 0xFFFF for c in t) else keep).append(t)
    return "".join(keep), "".join(lost)


def type(app, text, enter=False, at=None, allow=None):
    """见 _type_one。Qt 5 的程序(微信)后台收不到表情这类占两个单元的字:先把别的字打完,再如实说哪些没打。"""
    rest, lost = _split_wide(text)
    qt = False
    if lost:
        try:
            qt = _qt5(_win(app)["hwnd"])
        except Exception:   # noqa: BLE001 —— 找不到窗口这类:照旧往下走,由下面报
            pass
    if not qt:
        return _type_one(app, text, enter=enter, at=at, allow=allow)
    e = lost[:20]
    if not rest.strip():
        r = dict(outcome="failed", route=None, tried=[], png=None, reason=EMOJI_ONLY.format(e=e))
    else:
        r = _type_one(app, rest, enter=False, at=at, allow=allow)
        if r.get("outcome") == "delivered":
            r.update(outcome="partial", reason=EMOJI_LOST.format(e=e, enter="没按回车。" if enter else ""))
        else:                            # 没核实到、打到一半、用户在忙:原来的原因留着
            r["reason"] = "。".join(x.rstrip("。") for x in (r.get("reason"), EMOJI_ALSO.format(e=e)) if x)
    if enter:
        r["enter"] = "skipped"
    return r


def _type_one(app, text, enter=False, at=None, allow=None):
    """后台打字。at = 先后台点一下的位置(编号 / 名字 / 屏幕点;Electron 程序打字前要先点)。
    核实:读得回文字就看里面有没有打的字,读不回看画面。回车只在核实打进去后单独按。"""
    try:
        win = _win(app)
        safety.check_text(text, win=win)     # sudo 那条按目标程序能不能执行命令判断(照 Mac)
    except safety.Refused as ex:
        return _refused(ex)
    if _is_browser(win):
        return _refused(NO_USER_BROWSER)
    if _run.palette_hit(_run_family(win), text):     # 往编辑器命令面板里打运行 / 调试 / 任务 / 终端类命令名
        return _run_refused()
    h = win["hwnd"]
    r0, field = None, None
    if at is None:
        blocked = _term_focus_block(win)
        if blocked:
            return blocked
    if at is not None:
        ax_, ay_, field = _resolve(app, at, h)
        blocked = _term_block(win, field)
        if blocked:
            return blocked
        kind = safety.field_secret(field)        # 验证码 / 新密码 / 银行卡框同样不打
        if kind:
            return _refused(safety.SECRET_TYPE.format(kind=kind))
        try:
            _check_name(field, win)  # 带 target 打字会先点它,危险名字的按钮同样不点
        except safety.Refused as ex:
            return _refused(ex)
        if field is None:            # at 是截图位置:截图不可信就不点也不打
            bad = _stale_pixel(h)
            if bad:
                return bad
        r0 = tap(app, (ax_, ay_), real=False, stale_check=False)
        if r0["outcome"] in ("refused", "busy"):     # 排不上队也别接着打(框没点上,字会打到别处)
            return r0
        time.sleep(0.2)
    if _is_browser(win):
        f = _known_field(win, field)
        if f is None:
            return _refused(NEED_FIELD)
        kind = safety.field_secret(f)
        if kind:
            return _refused(safety.SECRET_TYPE.format(kind=kind))
    if _in_address(win, field):            # 资源管理器地址栏只打已有文件夹的路径(见 safety.check_address_text)
        try:
            safety.check_address_text(text)
        except safety.Refused as ex:
            return _refused(ex)
    why = _menu_letter_why(win)              # 菜单开着时打字 = 按菜单的快捷字母
    if why:
        return _refused(why)
    if "\n" in str(text).replace("\r", "\n") and _in_file_list(win):
        return _refused(safety.RUN_FILE_UNKNOWN)     # 文件列表里打字是「跳到叫这个名字的文件」,中间的换行就是对跳到的文件按回车
    dlg = _blocking_dialog(h, field)
    if dlg is not None:
        return dict(outcome="failed", route=None, tried=[], png=None,
                    reason=f"窗口里有弹窗「{dlg['name'] or '没名字'}」{DIALOG_BLOCKS}")
    target = inputs.type_target(h)
    kind = _secret_focus(h, target)
    if kind:
        return _refused(safety.SECRET_TYPE.format(kind=kind))
    read = _reader(h)
    if field is not None and "value" in field.get("actions", []):
        def read():                     # 读刚点过的那个输入框本身(按焦点猜,Chrome 里读成了地址栏)
            try:
                return uia.read_element(field["el"])
            except Exception:
                return None
    before_val = read()
    part = {}
    resel = _resel(h, at)
    if resel is False:
        r = _resel_lost()
        if enter:
            r["enter"] = "skipped"
        return r

    def bg():
        if resel:
            _select_all(h, target)
        try:
            inputs.type_text(h, text, target=target)
        except inputs.PartlyTyped as ex:
            part["ex"] = ex
            raise
    r = _ladder(h, [("后台打字", bg)], read=read)
    if r["outcome"] == "ineffective" and at is not None and not part and not _is_browser(win) \
            and "目标窗口自己跑到了前台" not in str(r.get("note")) + str((r0 or {}).get("note")):
        # v2.0.0(同 Mac):带 at 打字后台没打进,读得回、确认一个字都没进 → 先再后台点一下框、再后台打一次,还不行才借真键盘
        got0 = read()
        if got0 is not None and text not in got0:     # 空框读回 "" 也算读得到(原来空框不重试)
            r1 = tap(app, (ax_, ay_), real=False, stale_check=False)
            if r1["outcome"] in ("refused", "busy", "failed"):   # 点框失败也停(同 Mac)
                return r1
            time.sleep(0.2)
            r2 = _ladder(h, [("后台打字", bg)], read=read)
            r2["tried"] = r["tried"] + [("再点一下框", r1["outcome"])] + r2["tried"]
            r = r2
    if _is_browser(win) and ("\n" in str(text) or "\r" in str(text)):
        # 正文里的换行在浏览器里按 Shift+回车,单行框里同样会提交表单、跳页(比如账号页跳到密码页)→ 记住的输入框作废(同下面的回车)
        _FIELD.pop(h, None)
    r["target"] = W.cls(target)
    if r0:
        r["at"] = {k: r0.get(k) for k in ("outcome", "route", "tried", "borrow", "note") if r0.get(k)}
    if part:
        # 打到一半,换行那一下没按成(多半是用户在目标程序里打字):前面的字已经进去了,报 partial,别让 AI 当成没打、整段重打
        ex = part["ex"]
        r.update(outcome="partial", reason=f"打到第 {ex.n} 个字(共 {ex.total} 个)停了:{ex.why}。前面的可能已经打进去,后面的没打、"
                                            "没按回车。先 see 看看打到了哪,只补没打的那部分")
        if _is_busy(ex.why):
            r["code"] = "busy" if KEYS_BUSY_MARK in ex.why else "user_busy"
        if enter:
            r["enter"] = "skipped"
        return r
    if resel and r["outcome"] not in ("failed", "refused", "ineffective"):
        r["note"] = ((r.get("note") or "") + ";" + RESEL_DONE).lstrip(";")
    busy = [t for t in r["tried"] if _is_busy(t[1])]
    if busy and resel:
        _RESEL[int(h)] = resel      # 一个字都没打:AI 等一下重试时还认
    if busy:        # 多行字的换行要带修饰键、目标就是用户正在用的程序时,用户还在打字就一个字都不打(inputs.type_text)
        r = _busy(r, busy[0][1][len("error:"):])
        if enter:
            r["enter"] = "skipped"
        return r
    SAME = ("目标窗口自己跑到了前台" in str(r.get("note")) or "目标窗口自己跑到了前台" in str((r0 or {}).get("note")))
    if r["outcome"] == "ineffective" and SAME:
        r["reason"] = ("用户正在用同一个程序的另一个窗口(比如另一个 Chrome 窗口):后台一点,它自己把目标窗口换到前台,"
                       "SeeU 把前台还给了用户,输入焦点也跟着丢了,所以打不进。先告诉用户这一步后台做不了;"
                       "网页请用浏览器专用的路子(调试端口 / 插件),或等用户切到别的程序再试")
    elif r["outcome"] == "ineffective" and _is_browser(win):
        r["reason"] = WEB_HINT
    elif r["outcome"] == "ineffective" and at is None:
        r["reason"] = ("后台打了,画面和文字都没变:多半是输入框没有焦点(Chrome、VS Code 这类被切过前台后会丢焦点)。"
                       "带上 at=输入框的编号 / 名字再打一次(会先后台点一下),别不带 at 重打")
    if r["outcome"] == "delivered":
        tail = "".join(c for c in text if not c.isspace())[-3:]
        squash = lambda g: "".join(c for c in (g or "") if not c.isspace() and c not in ZERO_W)
        got = read()
        t1 = time.time()
        while got is not None and tail and _tail_missing(tail, got, before_val, text) and time.time() - t1 < 1.2:   # 跟下面判「缺结尾」用同一个条件
            time.sleep(0.3)             # Chrome 的网页结构比打字慢半拍(字对了却会读成「只打进一部分」)
            got = read()
        # 读回空串、或跟打字前一模一样 = 网页结构没跟上(Chrome:会一直读成空 / 读成打字前的旧内容),当「不知道」;
        # 只有内容真变了、却缺最后几个字,才报只打进一部分
        # 原来只核对最后 3 个字 → 中间相邻两个字对调(Win11 新记事本偶发,如「pkg」读回「gpk」)也报 delivered。
        # 读回里字都在、整段却连不上 = 字序乱了,报 unverified 让 AI 看一眼(对调落在最后 3 个字里时原来报「只打进一部分」,原因说错);
        # 读回缺字、被程序改写过(自动格式化)的不在这里判
        # ① 只拿「新增的字」比(原来连框里原有的字一起数,只打进一部分也被说成字序乱);
        # ② 新增字数要正好等于要打的字数(自动加横杠 / 括号的格式化框不算字序乱);③ 比的时候保留换行(字跨行错位原来查不出)
        if got and not _is_browser(win) and _order_swapped(text, got, before_val):
            r.update(outcome="unverified", reason=ORDER_HINT)
            if enter:
                r["enter"] = "skipped"
            return r
        if got and squash(got) != squash(before_val) and tail and _tail_missing(tail, got, before_val, text):
            r.update(outcome="partial", reason="读回的文字里找不到最后几个字,可能只打进去一部分;没按回车。先 see 看看")
            return r
        # 中间漏了字(机器很卡时见过 abc123 → abc23)原来查不出、照报 delivered。读回慢半拍的再读一次,还是少才算
        if got and not _is_browser(win) and _typed_short(text, got, before_val):
            time.sleep(0.4)
            got = read()
            if not got or _typed_short(text, got, before_val):      # 这次读不到了也按少算,别照按回车
                r.update(outcome="partial", reason=SHORT_HINT_ENTER if enter else SHORT_HINT)
                return r
        real_read = before_val is not None and (squash(before_val) or any(c in before_val for c in ZERO_W))
        if real_read and got is not None and tail and squash(got) == squash(before_val) and tail not in squash(got) \
                and not _is_browser(win) and "not accessible" not in got:
            # 只在打字前确实读到了输入框(有字,或网页编辑框空着时特有的隐形字符)时才判;读不到 / 读回空串退回看画面
            # Win10:WorkBuddy 机器满载时字没进输入框,画面却有点小变化 → 原来报「成功」还按了回车。读回跟打字前一样就别说成功
            r.update(outcome="unverified", reason="打了,但读回的内容跟打字前一样,可能没打进去(程序忙、没接住);没按回车。先 see 看一眼,"
                                                   "没进去就等一会儿再打")
            if enter:
                r["enter"] = "skipped"
            return r
    if r["outcome"] == "ineffective" and not SAME:
        # 后台打字落空:读得回文字、确认一个字都没进去,才借真键盘(读不回就不借,免得其实打进去了、再打一遍叠出重复字)
        got = read()
        if got and text not in got:          # 读回是空串分不清是真空还是没读到,不借(免得叠字)
            # 打完字的回车也借真键盘按(见下面 enter 那段),问的时候就写明含回车,答应一次 = 打字 + 回车
            blocked = _gate(r, allow, BORROW_TYPE_ENTER if enter else BORROW_TYPE, h)
            if blocked:
                return blocked
            if _borrow.long_type_ask(text, allow, _SESSION_AUTO[0]):
                # v2.0.0(同 Mac / Linux):借用鼠标 = 开也一样,要借真键盘打的字超过 100 个先问
                r.update(outcome="ask_user", reason=_borrow.LONG_TYPE_REASON, code=_borrow.LONG_TYPE_CODE)
                try:
                    from seeu.i18n import T
                    from seeu.win import cursor, lang
                    shown = ASK_WHAT_EN.get(BORROW_TYPE, lang.tx(BORROW_TYPE)) if lang.is_en() else BORROW_TYPE
                    cursor.toast(T("ask.title"), T("ask.body", what=shown), 12, color=cursor.ORANGE)
                except Exception:   # noqa: BLE001
                    pass
                return r
            from seeu.win import real
            info = {}
            try:
                r2 = _ladder(h, [("真键盘", lambda: info.update(real.type_text(h, text)))], read=read)
            except real.UserBusy as ex:
                return _busy(r, ex)
            r2["tried"] = r["tried"] + r2["tried"]
            stopped = info.pop("stopped", None)
            r2["borrow"] = info
            busy = [t for t in r2["tried"] if _is_busy(t[1])]
            if busy:
                return _busy(r2, busy[0][1][len("error:"):])
            if stopped:             # 打到一半前台换了(用户切走了),后面的没打
                r2.update(outcome="partial", reason=real.STOPPED.format(n=stopped[0], total=stopped[1]))
                if enter:
                    r2["enter"] = "skipped"
                return r2
            r = r2
    if enter:
        if r["outcome"] == "delivered" and _in_address(win, field) and not _address_now_folder(win, field):
            r["enter"] = "skipped"      # 地址栏里整串(不只是这次打的字)不是已有文件夹就不按回车
            r["note"] = safety.NOT_FOLDER_ENTER
        elif r["outcome"] == "delivered" and _run_file_why(win):       # 文件列表里打字会跳到那个文件:是程序就不按回车
            r["enter"] = "skipped"
            r["note"] = _run_file_why(win) or safety.RUN_FILE_UNKNOWN
        elif r["outcome"] == "delivered" and r.get("route") == "真键盘":
            # 字是借真键盘打进去的(后台打不进),回车也借真键盘按,别再走后台键
            from seeu.win import real
            try:
                rr = real.key_return(h)
                r["enter"] = "sent" if rr.get("sent") else "skipped"
                if not rr.get("sent"):
                    r["note"] = ((r.get("note") or "") + ";" + ENTER_REAL_SKIPPED).lstrip(";")
            except safety.Refused as ex:
                r["enter"] = "skipped"
                r["note"] = ((r.get("note") or "") + ";" + str(ex)).lstrip(";")
            except Exception as ex:   # noqa: BLE001  (用户正在用电脑等:字已打进去,回车没按,照实说)
                r["enter"] = "skipped"
                r["note"] = ((r.get("note") or "") + ";" + ENTER_REAL_SKIPPED + f"({ex})").lstrip(";")
            if _is_browser(win):
                _FIELD.pop(h, None)
        elif r["outcome"] == "delivered":
            try:
                inputs.key(h, "return", target=target)
                r["enter"] = "sent"
            except inputs.KeysBusy as ex:       # 字已经进去了,别报成失败让 AI 整段重打
                r["enter"] = "skipped"
                r["note"] = ((r.get("note") or "") + ";" + ENTER_KEYS_BUSY + f"({ex})").lstrip(";")
            if _is_browser(win):
                _FIELD.pop(h, None)     # 回车可能跳了页,记住的输入框作废(同 press 里的回车)
        else:
            r["enter"] = "skipped"
    return r


BORROW_TYPE = "键盘打这几个字(会把窗口拉到前台约 0.2 秒,打完还原)"
BORROW_TYPE_ENTER = "键盘打这几个字、打完按回车(会把窗口拉到前台约 0.2 秒,打完还原)"
# 「问我」提示条上给人看的英文(传给 AI 的 reason 照旧中文)
ASK_WHAT_EN = {
    "前台约 0.2 秒按下这个控件,或借鼠标点一下": "Pressing this control in the foreground for about 0.2 s, or a click with your mouse",
    "鼠标长按一下": "A long press with your mouse",
    "鼠标拖一下": "A drag with your mouse",
    BORROW_TYPE: "Typing these characters with your keyboard (brings the window to the front for about 0.2 s, then puts it back)",
    BORROW_TYPE_ENTER: "Typing these characters and pressing Enter (brings the window to the front for about 0.2 s, then puts it back)",
}
ENTER_KEYS_BUSY = "字打进去了,回车没按:要回车就 see 看一眼,再单独按一次"
ENTER_REAL_SKIPPED = "字是借真键盘打进去的,回车没按成(目标窗口不在最前面了,或用户正在用电脑);要回车就 see 看一眼再按"


def _address_now_folder(win, field):
    """地址栏里现在的整串是不是已有文件夹(读不出来算不是)。"""
    try:
        el = _address_el(win)
        if el is None and field is not None and safety.is_address(field.get("name") or field.get("text")):
            el = field["el"]
        return safety.folder_ok(uia.read_element(el) if el is not None else None)
    except Exception:   # noqa: BLE001
        return False


EM_GETSEL = 0x00B0
CARET_KEYS = {"left", "right", "up", "down", "home", "end", "pageup", "pagedown"}
ZERO_W = "\u200b\u200c\u200d\ufeff"     # 看不见的字符:网页编辑框空着时读回来就是这些(WorkBuddy)


SHORT_HINT = "打进去了,但读回的字比要打的少(中间可能漏了字)。先 see 看一眼,缺了就删掉那段重打"
SHORT_HINT_ENTER = "打进去了,但读回的字比要打的少(中间可能漏了字);没按回车。先 see 看一眼:字是全的就单独按一次回车,缺了就删掉那段重打"
# 拆成两句(同 ORDER_HINT)。原来只有带回车那句,AI 没要回车(写草稿、填表)时也会照提示补按一次回车,把东西发出去(同 Mac)


_LIST_MARK = re.compile(r"(?m)^[ \t]*(?:\d+[.)、]|[-*+•#>]+)[ \t]+")     # 行首的编号 / 项目符号 / 标题记号:带格式的编辑器会自己收走


def _typed_short(text, got, before_val):
    """见 _short_n。行首的「1. 」「- 」「# 」这类被编辑器收成编号 / 标题样式(读回里就没有它们)时不算漏字。
    同 Mac:只在「这次新增的字 = 要打的字去掉部分或全部行首记号、正文一个不少」时才这么认;原来去掉记号再判一遍,纯文本框里编号还在读回里,
    真漏的字被放过(1. hello world → 1. helo world 照按回车)。"""
    n = _short_n(text, got, before_val)
    if n and got and _LIST_MARK.search(str(text)):
        w, have, old = _sq(_LIST_MARK.sub("", str(text))), _sq(got), _sq(before_val)
        new = _new_part(old, have)
        if len(w) >= 4 and _marks_only(text, new, _sq):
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


def _sq(g):
    """只留字母 / 数字 / 汉字(同 _short_n 里的比法)。"""
    return "".join(c for c in (g or "") if c.isalnum())


def _new_part(old, have):
    """打字前 old、读回 have(都已 _sq):这次是单纯往里加字(原有的字都还在)时返回新加的那段,否则 None。"""
    p = 0
    while p < min(len(old), len(have)) and old[p] == have[p]:
        p += 1
    s = 0
    while s < min(len(old), len(have)) - p and old[-1 - s] == have[-1 - s]:
        s += 1
    if p + s < len(old) or len(have) <= len(old):
        return None
    return have[p:len(have) - s]


def _short_n(text, got, before_val):
    """这次新打进去的字比要打的少了几个(同 Mac act._short_n):0 = 没少 / 判不了。
    只在把握大的时候判:这次是单纯往里加字(原有的字都还在)、新增的字都是要打的字(多了别的字 = 程序改写 / 自动补全,不判)、
    比要打的少。只比汉字 / 字母 / 数字(标点、空白不算:数字框去逗号、带格式的编辑器收走 * ` # 这类不是漏字);少于 4 个字不判。"""
    squash = lambda g: "".join(c for c in (g or "") if c.isalnum())
    if not got:
        return 0
    # 打字前读不到的按空框算(空的新式记事本读回来就是 None):这时原有的字要是其实不空,新增那段会带上别的字 / 不比要打的少,下面照样不判
    want, have, old = squash(text), squash(got), squash(before_val)
    if len(want) < 4 or have == old or have.count(want) > old.count(want):
        return 0
    p = 0
    while p < min(len(old), len(have)) and old[p] == have[p]:
        p += 1
    s = 0
    while s < min(len(old), len(have)) - p and old[-1 - s] == have[-1 - s]:
        s += 1
    if p + s < len(old) or len(have) <= len(old):
        return 0
    seg = have[p:len(have) - s]
    if len(seg) >= len(want) or _Counter(seg) - _Counter(want):
        return 0
    if _app_dropped(text, seg, _sq):     # 少掉的都是程序收走的(表情短码、@某人、表格换格……),不算漏字(同 Mac)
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


def _tail_missing(tail, got, before_val, text=None):
    """读回里缺这次打进去的最后几个字 → True。原来只看读回里有没有这几个字 → 框里原本就有同样结尾时,
    只打进一部分也算打全了、还按了回车。现在:打字前读得到、而且这次是单纯往里加字(原有的字都还在)时,只在新增的那段里找
    (或者这几个字比打字前多出现了一次);别的情况(打字前读不到、替换了选中的字…)照旧只看在不在。"""
    squash = lambda g: "".join(c for c in (g or "") if not c.isspace() and c not in ZERO_W)
    have = squash(got)
    if tail not in have:
        return True
    if before_val is None:
        return False
    old = squash(before_val)
    w = squash(text)
    if w and have.count(w) > old.count(w):       # 要打的整段比打字前多出现了一次 = 打全了
        return False                              # (选中旧字后替换、新字正好包着旧字时,下面按「单纯加字」切会切错:report.txt → final_report.txt)
    p = 0
    while p < min(len(old), len(have)) and old[p] == have[p]:
        p += 1
    s = 0
    while s < min(len(old), len(have)) - p and old[-1 - s] == have[-1 - s]:
        s += 1
    if p + s < len(old) or len(have) <= len(old):
        return False
    return not (tail in have[p:len(have) - s] or have.count(tail) > old.count(tail))


def _order_swapped(text, got, before_val):
    """从打字核对里抽出来,方便离线测:打完读回,新增的字正好是要打的那些、顺序却连不上 = 字序乱。
    ① 只拿「新增的字」比(原来连框里原有的字一起数,只打进一部分也被说成字序乱);② 新增字数要正好等于要打的字数
    (自动加横杠 / 括号的格式化框不算);③ 比的时候保留换行(字跨行错位原来查不出);少于 4 个字不判。"""
    squash = lambda g: "".join(c for c in (g or "") if not c.isspace() and c not in ZERO_W)
    keep_nl = lambda g: "".join(c for c in (g or "").replace("\r\n", "\n").replace("\r", "\n")
                                if c not in ZERO_W and (c == "\n" or not c.isspace()))
    if not got or len(squash(text)) < 4 or squash(got) == squash(before_val):
        return False
    w_nl = keep_nl(text)
    # 要打的字在读回里多出了一整段 = 打对了;框里原本就有同一段字时,只看「多出来」没有(原来整段包含就放行,对调漏判)
    if keep_nl(got).count(w_nl) > (keep_nl(before_val).count(w_nl) if before_val is not None else 0):
        return False
    added = _Counter(keep_nl(got)) - _Counter(keep_nl(before_val))
    return not (_Counter(w_nl) - added) and sum(added.values()) == len(w_nl)



def _caret(h, target):
    """光标位置(起点, 选中长度),读不到 None。标准编辑框(老记事本、RichEdit)直接问它选区;别的走 UIA 文本模式。只读。"""
    try:
        if target and W.cls(target).lower().startswith(("edit", "richedit")):
            out = ctypes.c_size_t(0)
            if inputs.u.SendMessageTimeoutW(target, EM_GETSEL, 0, 0, 0x0002, 500, ctypes.byref(out)):   # SMTO_ABORTIFHUNG
                v = out.value & 0xFFFFFFFF
                a, b = v & 0xFFFF, (v >> 16) & 0xFFFF       # 只给低 16 位(超过 6 万多字会绕回,只拿来比前后够用)
                return a, b - a
    except Exception:   # noqa: BLE001
        pass
    try:
        return uia.caret(h)
    except Exception:   # noqa: BLE001
        return None


def press(app, key, *mods, at=None):
    """后台按键。at = 先后台点一下的位置(Chrome / Electron 换了进程或被切过前台后,不先点收不到键)。"""
    try:
        win = _win(app)
        safety.check_keys(key, mods, win["exe"], win)
    except (safety.Refused, ValueError) as ex:
        return _refused(ex)
    if _is_browser(win):
        return _refused(NO_USER_BROWSER)
    if _run.key_hit(_run_family(win), "pc", safety.norm_key(key), safety.norm_mods(mods)):
        return _run_refused(_run.key_text(safety.norm_key(key), safety.norm_mods(mods)))     # 编辑器里的运行 / 调试键(F5、Shift+F10…)不按
    h = win["hwnd"]
    field = None
    if at is None:
        blocked = _term_focus_block(win)
        if blocked:
            return blocked
    if at is not None:
        ax_, ay_, field = _resolve(app, at, h)
        blocked = _term_block(win, field)
        if blocked:
            return blocked
        try:
            _check_name(field, win)  # 带 target 按键会先点它,危险名字的按钮同样不点
        except safety.Refused as ex:
            return _refused(ex)
        if field is None:            # at 是截图位置:截图不可信就不点也不打
            bad = _stale_pixel(h)
            if bad:
                return bad
        r0 = tap(app, (ax_, ay_), real=False, stale_check=False)
        if r0["outcome"] in ("refused", "busy"):     # 排不上队也别接着打(框没点上,字会打到别处)
            return r0
        time.sleep(0.2)
    if _is_browser(win):
        f = _known_field(win, field)
        if safety.key_enters(key, mods):
            if f is None:
                return _refused(NEED_FIELD)
            kind = safety.field_secret(f)
            if kind:
                return _refused(safety.SECRET_KEY.format(kind=kind))
    # 修饰键先归一再判「只带 Shift」(原来写「⇧」这类别名能绕过)
    if (len(str(key)) == 1 or safety.norm_key(key) == "space") and not set(safety.norm_mods(mods)) - {"shift"} \
            and _in_address(win, field):
        return _refused(safety.NOT_ADDRESS_KEY)      # 一个个按字符拼出命令,再打文件夹路径带回车就绕过去了
    if at is None and safety.norm_key(key) in ("return", "enter") and not safety.norm_mods(mods):
        it = _file_no_focus(win)
        if it is not None:
            r = _ladder(h, [("后台打开", lambda: _invoke_capped(it, lambda: _run_file_why(win)))], read=_reader(h))
            if r["outcome"] == "ineffective":
                r.update(outcome="unverified", reason=FILE_OPENED)
            return r
    if safety.norm_key(key) in ("return", "enter") and _in_address(win, field):
        # 地址栏里回车 = 运行里面的东西 → 只在地址栏里现在是已有文件夹时才按(读不出来也不按)
        cur = el = None
        try:
            el = _address_el(win)
            if el is None and field is not None and safety.is_address(field.get("name") or field.get("text")):
                el = field["el"]
            cur = uia.read_element(el) if el is not None else None
        except Exception:   # noqa: BLE001
            cur = None
        if not safety.folder_ok(cur):
            # 光标读不出、选中的是程序 / 脚本 → 同样不按,只是把原因说准
            return _refused(safety.RUN_FILE if el is None and _run_file_why(win) == safety.RUN_FILE else safety.NOT_FOLDER_ENTER)
    def run_why():
        """这个键现在按下去会不会运行选中的程序 / 脚本。"""
        ks, ms = safety.norm_key(key), set(safety.norm_mods(mods))
        if ks in ("return", "enter"):
            # Alt+回车 = 看属性,不拦;菜单开着时不算这个例外(会执行选中的菜单项)
            return _menu_letter_why(win) if ms == {"alt"} else _run_file_why(win)
        if (len(str(key).strip()) == 1 or ks == "space") and not ms - {"shift", "alt"}:
            return _menu_letter_why(win) or (_space_button_why(win) if ks == "space" else None)
        return None
    why = run_why()
    if why:
        return _refused(why)
    target = inputs.type_target(h)
    kind = _secret_focus(h, target) if safety.key_enters(key, mods) else None
    if kind:        # Ctrl+V / Shift+Insert 粘贴也在 key_enters 里,验证码 / 新密码 / 银行卡框同样不按
        return _refused(safety.SECRET_KEY.format(kind=kind))
    if _menu_key(key, mods):
        _note_menu_secret(h)        # Shift+F10 / Alt 组合 / F10 开菜单前记下焦点框种类(见 _remembered_secret)
    # 「打开文件」对话框里的 Shift+Delete 只在开头 check_keys 拦一次就够:type_target 只会挑这个窗口自己或它的子窗口,
    # 键不会发进它弹出的对话框(对话框是另一个顶层窗口);要往对话框里按,目标就得是对话框本身,开头那次已经认出来了
    mods = safety.norm_mods(mods)      # 同 check_keys 的整理(去首尾空格、空白 / null 不算);原来「 ctrl」真按时 KeyError
    # 只给不带修饰键的挪光标键读(省时间;Shift+End 这种改的是选区)
    car0 = _caret(h, target) if safety.norm_key(key) in CARET_KEYS and not mods else None
    nk = safety.norm_key(key)
    resel = _resel(h, at)
    if nk not in ("backspace", "forwarddelete", "delete") or mods:
        resel = None                 # 按的是别的键:全选那回事作废,照常按
    if resel is False:
        return _resel_lost()

    def bg():
        if resel:
            _select_all(h, target)
        w = run_why()           # 查完到真按隔着截图、读控件,用户可能刚点了别的文件 → 按之前再查一次
        if w:
            raise safety.Refused(w)
        inputs.key(h, "backspace" if resel else nk, mods, target=target)      # 全选着时删除 = 退格;微信认「删除」键不稳
    r = _ladder(h, [("后台按键", bg)], read=_reader(h))
    if nk == "a" and list(mods) == ["ctrl"] and _qt5(h) and "目标窗口自己跑到了前台,已还回去" in str(r.get("note")):
        _RESEL[int(h)] = time.time()
        r["note"] = (r.get("note") or "") + ";" + RESEL_NOTE
    elif resel:
        r["note"] = ((r.get("note") or "") + ";" + RESEL_DONE).lstrip(";")
    busy = [t for t in r["tried"] if _is_busy(t[1])]
    if busy and resel:
        _RESEL[int(h)] = resel
    if busy:        # 带修饰键、目标就是用户正在用的程序时,用户还在打字就不按(inputs._with_mods)
        return _busy(r, busy[0][1][len("error:"):])
    if safety.moves_focus(key, mods) or (_is_browser(win) and safety.norm_key(key) in ("return", "enter")):
        # Tab 这类键按完,光标可能已经到了别的框(比如密码框)—— 记住的那个输入框不能再当「光标所在的框」;
        # 之后在用户自己的浏览器里不带 target 打字会被要求重新指定输入框(那时会查它是不是密码框)
        # 浏览器里回车也清 —— 回车常常提交表单、跳到下一页(比如登录页跳到密码页),记住的框已经不在了
        _FIELD.pop(h, None)
    if r["outcome"] == "ineffective" and car0 is not None:
        # End / Home / 方向键只挪光标,画面几乎不变 → 读光标位置核实(Win10 测时各家按 End 全是「核实不了」)
        car1 = _caret(h, target)
        if car1 is not None and car1 != car0:
            r.update(outcome="delivered", note=f"光标从第 {car0[0]} 个字挪到了第 {car1[0]} 个字",
                     tried=r["tried"][:-1] + [(r["tried"][-1][0], "delivered")])
            return r
    if r["outcome"] == "ineffective":
        r.update(outcome="unverified", reason="按了,画面和文字没变(Tab、方向键这类常常就不变);要确认就 see 一下")
    return r


def scroll(app, dy=0, dx=0, at=None):
    _drop_resel(app)
    try:
        win = _win(app)
    except safety.Refused as ex:
        return _refused(ex)
    if _is_browser(win):
        return _refused(NO_USER_BROWSER)
    h = win["hwnd"]
    if at is None:
        x0, y0, w, hh = win["rect"]
        at = (x0 + w / 2, y0 + hh * 0.55)
    elif not isinstance(at, (tuple, list)):
        x, y, _ = _resolve(app, at, h)
        at = (x, y)
    how = []
    _cursor(h, "move", at[0], at[1])
    steps = [("后台滚动", lambda: how.append(inputs.scroll(h, round(at[0]), round(at[1]), dy, dx)))]
    if win["class"] == "Chrome_WidgetWin_1":
        # Chrome 的滚动条消息要真鼠标在它窗口里才认(Win10),不认就改走辅助功能的滚动接口
        def _uia_scroll():
            if not uia.scroll(h, round(at[0]), round(at[1]), dy, dx):
                raise RuntimeError("辅助功能里找不到能滚的区域")
            how.append("辅助功能滚动")
        steps.append(("后台滚动(辅助功能)", _uia_scroll))
    r = _ladder(h, steps)
    waiting = _keys_busy(r)
    if waiting:
        return waiting
    if how:
        r["how"] = how[-1]
    if r["outcome"] == "ineffective" and win["class"] == "Chrome_WidgetWin_1" and not any(
            c["class"] == "Chrome_RenderWidgetHostHWND" for c in W.children(h)):
        r["reason"] = ("这个 Chrome / Edge 窗口现在没开网页内容的辅助功能(没有网页内容子窗口),后台滚动它不认(Chrome 157 "
                       "平时不建这个子窗口)。网页请改用 SeeU 专用浏览器(seeu_web_open),那条路能滚;或者借用户的鼠标滚")
    return r


# ─────────────────────────────── 命令行 ───────────────────────────────

USAGE = """SeeU(Windows 预览):python -m seeu see|tap|type|scroll|press|longpress|drag|windows|探一下 <App> ...
  python -m seeu windows                     列出开着的窗口(App 写程序名就行,如 Notepad、chrome)
  python -m seeu see Notepad                 截图 + 编号清单
  python -m seeu tap Notepad 3               按编号点(也可写名字,或屏幕点 x y)
  python -m seeu select Notepad 3 "一段字" [2] 选中输入框里的一段字(有好几处时写第几处)
  python -m seeu type Notepad "你好" [--enter] [--at 编号]
  python -m seeu scroll Notepad -600         负数 = 往下翻
  python -m seeu press Notepad a ctrl [--at 编号]   按键(可带 ctrl / shift / alt)
  python -m seeu longpress Notepad 3 [毫秒]      长按(编号 / 名字 / 屏幕点 x y,默认 1000 毫秒)
  python -m seeu drag Paint 100 200 400 200 [...] 拖动:屏幕点 x y 依次排(至少两个点)
  python -m seeu 探一下 Notepad              只读看看这个程序 SeeU 能怎么用
  python -m seeu 检查                        看这台电脑上 SeeU 能不能用、缺什么
  python -m seeu 设置 [借用鼠标 开|问我|关]    看 / 改设置
  python -m seeu isee on|off|status|report   I See(我知风险)开关;开只能你自己在 cmd / PowerShell 里敲
  python -m seeu 接入 claude|codex|cursor|trae|vscode   一键接进 AI 客户端(移除:python -m seeu 移除 …)
  python -m seeu 更新 [--check]              更新到 GitHub 上的新版(git clone 装的才行)
  python -m seeu 取证 [--shot]               出事时一键记下现场
  python -m seeu 版本
Chrome、VS Code 这类:打字、按键前先 --at 输入框(被切过前台后不先点收不到)。
App 开着好几个窗口:写成 Notepad「标题里的几个字」。"""


USAGE_EN = """SeeU (Windows preview): python -m seeu see|tap|type|scroll|press|longpress|drag|windows|probe <App> ...
  python -m seeu windows                     list the open windows (App = the program name, e.g. Notepad, chrome)
  python -m seeu see Notepad                 screenshot + numbered list
  python -m seeu tap Notepad 3               click by number (or a name, or a screen point x y)
  python -m seeu select Notepad 3 "some text" [2]  select part of a field's text (which match, if several)
  python -m seeu type Notepad "hello" [--enter] [--at number]
  python -m seeu scroll Notepad -600         negative = scroll down
  python -m seeu press Notepad a ctrl [--at number]   press a key (with ctrl / shift / alt)
  python -m seeu longpress Notepad 3 [ms]    long-press (number / name / screen point x y, default 1000 ms)
  python -m seeu drag Paint 100 200 400 200 [...]  drag through screen points x y (at least two)
  python -m seeu probe Notepad               read-only look at how SeeU can work with this program
  python -m seeu check                       see whether SeeU can run on this PC and what's missing
  python -m seeu set [borrow-mouse on|ask|off]   show / change settings
  python -m seeu isee on|off|status|report   I See (I know the risks); only you can turn it on, typing it in cmd / PowerShell
  python -m seeu install claude|codex|cursor|trae|vscode   connect an AI client (remove: python -m seeu uninstall ...)
  python -m seeu update [--check]            update to the new version on GitHub (git clone installs only)
  python -m seeu evidence [--shot]           record what's on screen when something goes wrong
  python -m seeu version
Chrome, VS Code and the like: pass --at <field> before typing or pressing keys.
Several windows of one app: write Notepad「part of the title」."""


def _say(s):
    """命令行出口:英文界面时转英文(用给 AI 的那张对照表)。"""
    try:
        from seeu.win import lang
        if lang.is_en():
            from seeu.win import mcp_server
            s = mcp_server.en(str(s))
    except Exception:   # noqa: BLE001
        pass
    print(s)


def _usage():
    try:
        from seeu.win import lang
        print(USAGE_EN if lang.is_en() else USAGE)
    except Exception:   # noqa: BLE001
        print(USAGE)


def _report(r):
    if isinstance(r, Exception):
        if isinstance(r, safety.Refused):
            _say(f"refused  {r}")
            return 3
        _say(f"failed  {r}")
        if getattr(r, "code", None):        # v2.0.0 2.8:命令行也带上「编号过期」标签(同 Mac / Linux)
            _say(f"code  {r.code}")
        return 1
    try:
        from seeu.win import lang
        en = lang.is_en()
    except Exception:   # noqa: BLE001
        en = False
    _say(f"{r['outcome']}  route={r.get('route')}  tried={r.get('tried')}" if en else
         f"{r['outcome']}  路线={r.get('route')}  试过={r.get('tried')}")
    print(("screenshot=" if en else "截图=") + str(r.get("png")))        # 路径是数据,不过对照表(中文文件夹名会被换掉)
    for k in ("hit", "note", "reason", "how", "borrow", "enter"):     # hit:按到的控件
        if r.get(k):
            _say(f"{k}  {r[k]}")
    return 0 if r["outcome"] == "delivered" else (3 if r["outcome"] == "refused" else 1)


def _bad_args(cmd, rest):
    """命令行参数够不够、该是数字的是不是数字。有问题返回一句说明,没问题返回 None。"""
    num = lambda x: x.replace(".", "", 1).lstrip("-").isdigit()       # noqa: E731
    if "--at" in rest and rest.index("--at") == len(rest) - 1:
        return "参数不全:--at 后面要写输入框的编号或名字"
    plain = [x for i, x in enumerate(rest) if x not in ("--enter", "--at") and not (i and rest[i - 1] == "--at")]
    if cmd in ("tap", "type", "press", "longpress", "长按") and not plain:
        return "参数不全:" + {"tap": "tap 要写点哪里(编号、名字,或屏幕点 x y)", "type": "type 要写打什么字",
                             "press": "press 要写按哪个键"}.get(cmd, "longpress 要写按哪里(编号、名字,或屏幕点 x y)")
    if cmd == "scroll" and not all(num(x) for x in rest[:2]):
        return "参数不对:scroll 后面要写数字(负数 = 往下翻)"
    if cmd in ("drag", "拖动") and not all(num(x) for x in rest):
        return "拖动要给屏幕点 x y,至少两个点:python -m seeu drag <App> x1 y1 x2 y2 [...]"
    return None


from seeu.common.pick_text import BAD_ARGS as BAD_SELECT      # noqa: E402


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["windows"]:
        for w in W.list_windows():
            why = safety.why_not(w) or ("管理员窗口,SeeU 碰不了" if w.get("elevated") and not W.self_elevated() else None)
            if why:                          # 只转「为什么不碰」那一句:窗口标题是数据,不过对照表(也免得把对齐的空格挤掉)
                try:
                    from seeu.win import lang as _lg
                    if _lg.is_en():
                        from seeu.win import mcp_server as _ms
                        why = _lg.tx(str(why), _ms.WIN_PHRASES)
                except Exception:   # noqa: BLE001
                    pass
            print(f"{w['hwnd']:>9}  {w['exe']:<24} {w['title'][:60]}" + (f"   ⛔ {why}" if why else ""))
        return 0
    if len(a) < 2:
        _usage()
        return 2
    cmd, app, rest = a[0], a[1], a[2:]
    bad = _bad_args(cmd, rest)       # 参数不全 / 不是数字时给用法,不出 traceback
    if bad:
        _say(bad)
        _usage()
        return 2
    try:
        if cmd == "see":
            v = see(app)
            from seeu.win import lang as _lg
            print(_lg.L("窗口: ", "Window: ") + f"{v['window']['title']}  ({v['window']['exe']}, #{v['window']['hwnd']})")
            print(describe(v["items"]))
            if v["windows"]:
                print(_lg.L("这个程序开着好几个窗口:", "This program has several windows open:"), windows_line(v))
            if v.get("note"):
                _say(v["note"])
            if v.get("stale"):
                _say("截图可能是旧画面:" + v["stale"] + "。按编号操作照常;按截图位置点会先被拦下。"
                     + {COVER_WHY: "请让窗口露出来一点再 see", DESK_WHY: "请切到那个桌面再 see"}.get(v["stale"], "等几秒再 see"))
            print(_lg.L("截图:", "Screenshot:"), v["png"])
            return 0
        if cmd == "select":                      # select <App> <输入框编号或名字> "要选的字" [第几处]
            if len(rest) < 2:
                raise RuntimeError(BAD_SELECT)
            return _report(select_text(app, rest[0], rest[1], nth=rest[2] if len(rest) > 2 else None))
        if cmd == "tap":
            t = (float(rest[0]), float(rest[1])) if len(rest) == 2 and all(
                x.replace(".", "").lstrip("-").isdigit() for x in rest) else rest[0]
            return _report(tap(app, t))
        if cmd == "type":
            at = rest[rest.index("--at") + 1] if "--at" in rest else None
            words = [x for i, x in enumerate(rest) if x not in ("--enter", "--at") and not (i and rest[i - 1] == "--at")]
            return _report(type(app, " ".join(words), enter="--enter" in rest, at=at))
        if cmd == "scroll":
            return _report(scroll(app, dy=float(rest[0]) if rest else -300, dx=float(rest[1]) if len(rest) > 1 else 0))
        if cmd in ("longpress", "长按"):
            num = lambda x: x.replace(".", "").lstrip("-").isdigit()       # noqa: E731
            if len(rest) >= 2 and num(rest[0]) and num(rest[1]):     # 屏幕点 x y [毫秒]
                t, more = (float(rest[0]), float(rest[1])), rest[2:]
            else:
                t, more = rest[0], rest[1:]
            ms = int(more[0]) if more and more[0].isdigit() else 1000
            return _report(long_press(app, t, ms))
        if cmd in ("drag", "拖动"):
            nums = [float(x) for x in rest]
            if len(nums) < 4 or len(nums) % 2:
                _say("拖动要给屏幕点 x y,至少两个点:python -m seeu drag <App> x1 y1 x2 y2 [...]")
                return 2
            return _report(drag(app, list(zip(nums[::2], nums[1::2]))))
        if cmd == "press":
            at = rest[rest.index("--at") + 1] if "--at" in rest else None
            keys = [x for i, x in enumerate(rest) if x != "--at" and not (i and rest[i - 1] == "--at")]
            return _report(press(app, keys[0], *keys[1:], at=at))
    except (RuntimeError, safety.Refused) as ex:
        return _report(ex)
    _usage()
    return 2


# ─────────────────────────────── 多任务调度(照 Mac act.py 末尾;见 seeu/sched.py) ───────────────────────────────
# 对外动作统一包一层:同一个窗口一次一个任务(排队、动完接着占几秒)、排太久按位置点先核画面、记录用时。
# Windows 按窗口分(打字、点击直投目标窗口,不同窗口互不干扰);内部互相调用(type 里先点框)按同一进程嵌套只在最外层占 / 让。

def shoot(app):
    """排队前先截一张(轮到时比画面用)。返回 W.capture 的 (w, h, BGRA);截不到 None。"""
    try:
        return _shot(_win(app, look=True)["hwnd"])
    except Exception:   # noqa: BLE001
        return None


STALE_BOX_PX = 60       # 防过时只比点击点上下左右这么多像素(同 _changed 的 near)


def _stale_change(app, before, pt=None):
    """排队前后这个窗口变了多少(0~1)。pt = 点击的屏幕点 → 只比它附近,别处一直在动(视频、转圈)不算。
    窗口大小变了算全变;截不到返回 None(不拦)。"""
    if not before:
        return None
    try:
        win = _win(app)
        after = _shot(win["hwnd"])
    except Exception:   # noqa: BLE001
        return None
    if not after:
        return None
    if before[0] != after[0] or before[1] != after[1]:
        return 1.0
    box = None
    if isinstance(pt, (tuple, list)) and len(pt) >= 2:
        rx, ry = _rel(win, float(pt[0]), float(pt[1]))
        r = STALE_BOX_PX
        box = (int(rx - r), int(ry - r), int(rx + r), int(ry + r))
    return W.diff_percent(before[2], after[2], box=box, w=after[0] if box else 0, step=2) / 100.0


try:
    from seeu import sched as _sched

    def _by_pos(args, kwargs):
        """按位置点 → 返回那个屏幕点(防过时只比它附近);按编号 / 名字 → None(轮到时会重新找控件)。"""
        t = args[0] if args else kwargs.get("target")
        return tuple(t[:2]) if isinstance(t, (tuple, list)) and len(t) >= 2 else None

    _raw_shot = _shot

    def _shot(hwnd):                                   # noqa: F811 —— 记截图用时(任务窗口协议的数据)
        t0 = time.time()
        try:
            return _raw_shot(hwnd)
        finally:
            _sched.add_heavy("shot", time.time() - t0)

    see = _sched.scheduled("see", lease=False)(see)
    tap = _sched.scheduled("tap", positional=_by_pos, focus=True)(tap)
    select_text = _sched.scheduled("select_text", focus=True)(select_text)
    long_press = _sched.scheduled("long_press", positional=_by_pos, focus=True)(long_press)
    drag = _sched.scheduled("drag", positional=lambda a, k: (lambda p: tuple(p[0][:2]) if p else True)(a[0] if a else k.get("pts")),
                            focus=True)(drag)
    # 不带输入框(at)的打字 / 按键往「当前焦点」里送 → 上一步之后别的任务动过焦点就不做;带 at 的一次占用里先点框再打
    # at 是屏幕点(按截图位置先点框)的打字 / 按键,排队太久才轮到也先核画面(跟单独按位置点一样;
    # Mac 是 mcp_server 里 sched.hold(app, pt=…) 做的)。at 是编号 / 名字 → None(轮到时重新找控件)
    def _at_pos(v):
        return tuple(v[:2]) if isinstance(v, (tuple, list)) and len(v) >= 2 else None

    type = _sched.scheduled("type", positional=lambda a, k: _at_pos(k.get("at", a[2] if len(a) > 2 else None)), focus=True,   # noqa: A001
                            focus_check=lambda a, k: k.get("at", a[2] if len(a) > 2 else None) is None)(type)
    press = _sched.scheduled("press", positional=lambda a, k: _at_pos(k.get("at")), focus=True,
                             focus_check=lambda a, k: k.get("at") is None)(press)
    scroll = _sched.scheduled("scroll")(scroll)
except Exception:   # noqa: BLE001 —— 调度模块出问题不影响 SeeU 本身
    pass
