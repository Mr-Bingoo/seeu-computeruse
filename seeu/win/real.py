# -*- coding: utf-8 -*-
"""SeeU Windows 版 · 最后一档退路:借用户的真鼠标 / 真键盘(跟 Mac 版「借用鼠标」一个档次,归同一个设置管)。

后台(发消息)和借前台按下(UIA)都不行时才走这里:
  1. 让路:用户最近 1 秒内动过鼠标键盘就先等,最多等 6 秒;一直在用就不借,报「用户正在用电脑」(user_busy)。
  2. 把目标窗口拉到前台(空键 + SetForegroundWindow,见 inputs.give_back),核对那一点最上面的确实是目标窗口(没被挡、不是别的程序)。
  3. 真鼠标点 / 真键盘打(SendInput),整个过程约 0.2 秒。
  4. 还原:鼠标放回原处、前台还给原来的程序。
最小化的窗口不拉出来(会改窗口状态),直接报做不了。
"""
import ctypes
import ctypes.wintypes as wt
import threading
import time

from seeu.win import api, inputs, safety, window as W

u = api.user32
IDLE_NEED = 1.0       # 用户停手多久才借
WAIT_MAX = 6.0        # 最多等用户停手这么久


class UserBusy(RuntimeError):
    """用户正在用电脑,SeeU 不借。"""


class SeeUBusy(UserBusy):
    """别的 SeeU 任务正在借鼠标键盘,排队等到上限还没轮到(多任务调度)。不是被拦:稍后重试。"""


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _U(ctypes.Union):
    # 原来用 32 字节垫片撑大小,只在 64 位 Python 上对(INPUT 40 字节);照系统定义放三种成员,32 / 64 位都对
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


u.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
u.SendInput.restype = wt.UINT
u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u.WindowFromPoint.argtypes = [wt.POINT]
u.WindowFromPoint.restype = wt.HWND
u.BringWindowToTop.argtypes = [wt.HWND]

LEFTDOWN, LEFTUP, RIGHTDOWN, RIGHTUP = 0x0002, 0x0004, 0x0008, 0x0010
KEYUP, UNICODE = 0x0002, 0x0004


def _send(*items):
    arr = (INPUT * len(items))(*items)
    n = u.SendInput(len(items), arr, ctypes.sizeof(INPUT))
    if n != len(items):
        raise RuntimeError("系统没收下这次输入(可能被别的程序拦了,或目标是管理员窗口)")


def _mouse(flags):
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
    return i


MOVE, ABSOLUTE, VIRTUALDESK = 0x0001, 0x8000, 0x4000


def _move_abs(sx, sy):
    """真的鼠标移动到屏幕点(SendInput 绝对坐标)。"""
    vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)          # 虚拟桌面左上角
    vw, vh = max(1, u.GetSystemMetrics(78) - 1), max(1, u.GetSystemMetrics(79) - 1)
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(round((sx - vx) * 65535 / vw), round((sy - vy) * 65535 / vh), 0, MOVE | ABSOLUTE | VIRTUALDESK, 0, 0)
    return i


def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=1)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return i


FRONT_IDLE_NEED = 1.0  # 借前台前用户停手多久。先定 0.5 秒,打字中间停半秒就被放行 →提到 1 秒(同借真鼠标)
FRONT_WAIT_MAX = 3.0
FRONT_BUSY = "用户正在用电脑,SeeU 先不借前台(等用户停手再试)"


def wait_idle(need=IDLE_NEED, wait_max=WAIT_MAX, why="用户正在用电脑,SeeU 先不借鼠标键盘(等用户停手再试)"):
    """等用户停手(最多 wait_max 秒)。一直在用抛 UserBusy(why 要以「用户正在用电脑」开头,act._is_busy 认这个)。"""
    t0 = time.time()
    while time.time() - t0 < wait_max:
        if inputs.idle_seconds() >= need:
            return
        time.sleep(0.05)
    raise UserBusy(why)


def wait_idle_front():
    """借前台前等用户停手打字:最近 1 秒没动键盘鼠标才借,最多等 3 秒,还在用报 user_busy。
    借前台按下那一瞬目标窗口会到前台,用户正打字的话会有一两个字打进目标窗口。"""
    wait_idle(FRONT_IDLE_NEED, FRONT_WAIT_MAX, FRONT_BUSY)


def _bring(top):
    if u.IsIconic(top):
        raise RuntimeError("窗口最小化了,SeeU 不把它拉出来(请先把窗口打开)")
    if W.other_desktop(top):        # 拉别的虚拟桌面上的窗口,系统会把用户切过去
        raise RuntimeError(W.OTHER_DESKTOP)
    if W.foreground() == top:
        return
    u.keybd_event(inputs.EMPTY_VK, 0, 0, 0)
    u.keybd_event(inputs.EMPTY_VK, 0, 2, 0)
    u.SetForegroundWindow(top)
    u.BringWindowToTop(top)
    t0 = time.time()
    while time.time() - t0 < 1.0:
        if W.foreground() == top:
            return
        time.sleep(0.02)
    raise RuntimeError("没能把目标窗口拉到前台")


def _check_point(top, sx, sy):
    h = u.WindowFromPoint(wt.POINT(int(sx), int(sy)))
    root = W.top_of(int(h)) if h else 0
    if root and root != int(top) and W.cls(root) == "SeeUFloat":    # 挡在上面的是 SeeU 自己的浮标 → 让它先收起来再看
        from seeu.win import floatwin
        floatwin.send("hide")
        time.sleep(0.25)
        h = u.WindowFromPoint(wt.POINT(int(sx), int(sy)))
        root = W.top_of(int(h)) if h else 0
    if root and root != int(top) and W.cls(root) == "SeeUToast":    # 挡在上面的是 SeeU 自己的提示条 → 收掉再看
        from seeu.win import cursor
        cursor.send("untoast")
        time.sleep(0.25)
        h = u.WindowFromPoint(wt.POINT(int(sx), int(sy)))
        root = W.top_of(int(h)) if h else 0
    if root != int(top):
        who = W.info(root) if root else {}
        why = safety.why_not(who) if who else None
        raise RuntimeError("那个位置最上面不是目标窗口" + (f"(是「{who.get('title', '')[:20]}」)" if who else "")
                           + (f";而且{why}" if why else "") + ",SeeU 不点")


def _tell_float(top, kind):
    """告诉浮标「正在借用户的鼠标 / 键盘」(变橙、提示别动、这几秒不接鼠标)。浮标只是显示,出错不能耽误干活。
    kind = "front":借前台(目标窗口到前面一下再还回去)→ 浮标写「正在把应用切到最前面」。
    借前台那句放到旁边去发、不等它(v2.1.1):浮标进程没起来时发一条要先等它起来,最多 4 秒;借前台一共才 0.1 秒上下,
    程序自己跳到前面时更要马上还回去 —— 这几秒里用户打的字会落进那个程序。借鼠标 / 键盘照旧先发完再动手。"""
    try:
        import os
        from seeu.win import floatwin
        name = os.path.splitext(W.info(int(top)).get("exe") or "")[0]
        if kind == "front":
            _float_soon(floatwin, name)
        else:
            floatwin.borrow(name, kind)
    except Exception:   # noqa: BLE001
        pass


_FRONT_T = [None]           # 最近一次放到旁边发的借前台提示(测试等它发完用)


def _float_soon(floatwin, name):
    """借前台那句提示放线程里发(见 _tell_float)。一次性的命令行调用可能来不及发出去,只少一句提示。"""
    import threading

    def tell():
        try:
            floatwin.borrow(str(name or ""), "front")
        except Exception:   # noqa: BLE001
            pass
    t = threading.Thread(target=tell, name="seeu-front-notice", daemon=True)
    _FRONT_T[0] = t
    t.start()


import contextlib


@contextlib.contextmanager
def slot():
    """借前台 / 借真鼠标那几百毫秒:SeeU 任务之间一次一个(sched.real_slot,最多等 15 秒,排不上抛 SeeUBusy)。
    调度模块出问题就不排(跟原来一样)。"""
    try:
        from seeu import sched
        cm = sched.real_slot()
        cm.__enter__()
    except Exception as ex:   # noqa: BLE001
        if type(ex).__name__ == "Busy":
            raise SeeUBusy(str(ex))
        yield
        return
    try:
        yield
    finally:
        cm.__exit__(None, None, None)


def borrow(top, act, kind="mouse"):
    """让路 → 拉前台 → act() → 还原前台和鼠标。返回 dict(held_ms, back)。kind = 借的是鼠标还是键盘(浮标上的提示用)。"""
    if W.other_desktop(top):        # 先查再让路、再亮浮标:不借就别打扰
        raise RuntimeError(W.OTHER_DESKTOP)
    # 几个 SeeU 任务同时要借真鼠标 → 排队,一次一个(同 Mac 的 sched.real_wait,最多等 15 秒)
    try:
        from seeu import sched
        slot = sched.real_slot()
    except Exception:   # noqa: BLE001 —— 调度模块出问题不挡借鼠标(跟原来一样)
        slot = None
    if slot is None:
        return _borrow(top, act, kind)
    try:
        waited = slot.__enter__()
    except sched.Busy as ex:
        raise SeeUBusy(str(ex))
    except Exception:   # noqa: BLE001
        return _borrow(top, act, kind)
    try:
        r = _borrow(top, act, kind)
        if waited and waited >= 0.5:
            r["waited"] = waited
        return r
    finally:
        slot.__exit__(None, None, None)


REBASE = threading.local()      # act._verify 放进来的「重拍动作前」函数


def rebase():
    """排完队、等完用户停手,真动手前调:让 act._verify 重拍「动作前」(那张原来是排队前拍的)。出错不管。"""
    f = getattr(REBASE, "f", None)
    if f:
        try:
            f()
        except Exception:   # noqa: BLE001
            pass


def _borrow(top, act, kind):
    wait_idle()
    rebase()
    _tell_float(top, kind)
    fg0, c0 = (W.foreground() or inputs._front_before(top)), W.cursor()    # 前台一时读成 0 也找个能还的
    t0 = time.time()
    try:
        _bring(top)
        # 之前后台动作补发的「失去激活」可能比真切前台的消息还晚处理,把 Chromium 窗口又弄成「未激活」(真键盘打字会落空)
        # → 真到前台后再补一次「激活」
        if W.cls(top) in inputs.CHROMIUM_TOPS:
            u.PostMessageW(top, inputs.WM_NCACTIVATE, 1, 0)
            u.PostMessageW(top, inputs.WM_ACTIVATE, 1, 0)
            time.sleep(0.15)
        act()
        time.sleep(0.05)
    finally:
        u.SetCursorPos(*c0)
        back = True
        if fg0 and fg0 != top:
            back = inputs.give_back(fg0)[0]
    return dict(held_ms=round((time.time() - t0) * 1000), back=back)


def click(top, sx, sy, right=False):
    def act():
        _check_point(top, sx, sy)
        u.SetCursorPos(int(sx), int(sy))
        time.sleep(0.03)
        _check_point(top, sx, sy)            # 移过去之后再查一次(悬停弹出的提示框之类)
        d, up = (RIGHTDOWN, RIGHTUP) if right else (LEFTDOWN, LEFTUP)
        _send(_mouse(d), _mouse(up))
    return borrow(top, act)


SECRET = "光标在密码框里,SeeU 不往里打字(这一步请你自己来)"
STOPPED = "借真键盘打到第 {n} 个字(共 {total} 个)时目标窗口不在最前面了(多半是你切走了),后面的没打、没按回车。先 see 看看打到了哪"
BATCH = 40          # 一批最多发这么多个按键事件


def _groups(text, plain):
    """每个字的按键事件分成一组(Shift+回车四个事件是一组,分批时不拆开)。"""
    out = []
    for ch in text:
        if ch == "\n" and plain:
            out.append([_key(0x0D), _key(0x0D, flags=KEYUP)])
            continue
        if ch == "\n":
            # 换行按 Shift+回车,不按单独的回车 —— 微信 / Slack / Teams 这类「回车就发送」的框里,多行字原来第一行打完就发出去了;编辑器里 Shift+回车同样换行。\r\n、单独的 \r 先并成一个换行(原来 \r\n 按两下、空一行)
            out.append([_key(0x10), _key(0x0D), _key(0x0D, flags=KEYUP), _key(0x10, flags=KEYUP)])
            continue
        g = []
        b = ch.encode("utf-16-le")
        for i in range(0, len(b), 2):
            unit = int.from_bytes(b[i:i + 2], "little")
            g += [_key(0, unit, UNICODE), _key(0, unit, UNICODE | KEYUP)]
        out.append(g)
    return out


def _batches(groups):
    """按组拼成一批批(每批不超过 BATCH 个事件,一组不拆;单组超过也整组发)。返回 [(事件, 这批打完累计几个字)]。"""
    out, cur, n = [], [], 0
    for g in groups:
        if cur and len(cur) + len(g) > BATCH:
            out.append((cur, n))
            cur = []
        cur += g
        n += 1
    if cur:
        out.append((cur, n))
    return out


def _secret_now(top):
    """借到前台后、打字前再查一次光标是不是在密码框里(复用 act._secret_focus;查不了按不是)。"""
    try:
        from seeu.win import act as A
        return A._secret_focus(top, inputs.type_target(top))
    except Exception:   # noqa: BLE001
        return None


def type_text(top, text):
    """真键盘打字(Unicode 输入,跟输入法无关)。换行按 Shift+回车。
    打到一半前台换了就停,返回里带 stopped=(打了几个字, 共几个字)。"""
    text = str(text).replace("\r\n", "\n").replace("\r", "\n")
    plain = not inputs._newline_mods(top)      # VS Code / Jupyter / 表格按单独回车(seeu/newline.py)
    groups = _groups(text, plain)
    state = {}

    def act():
        # 后台查焦点时可能还是旧的(比如回车跳页后到了密码框),真到前台后再查一次
        kind = _secret_now(top)
        if kind:        # 验证码 / 新密码 / 银行卡框也拦,说清是哪种框
            raise safety.Refused(safety.SECRET_TYPE.format(kind=kind if isinstance(kind, str) else "密码框"))
        done = 0
        for items, n in _batches(groups):
            # 每批前核对前台还是目标窗口(原来不看,用户中途切走时后面的字会打进用户正在用的程序)
            if W.foreground() != int(top):
                state["stopped"] = (done, len(groups))
                return
            try:
                _send(*items)
            except Exception:
                try:
                    _send(_key(0x10, flags=KEYUP))  # 出错时 Shift 可能停在按下:补发抬起再报错
                except Exception:   # noqa: BLE001
                    pass
                raise
            done = n
            time.sleep(0.01)
    r = borrow(top, act, "keyboard")
    if state.get("stopped"):
        r["stopped"] = state["stopped"]
    return r


def key_return(top):
    """借真键盘打完字后的回车也用真键盘按(原来回车还走后台键,有的程序后台键收不到 / 打到别处)。
    跟 type_text 一样:借到前台后先查光标是不是在不碰的框里、前台是不是还是目标窗口,不是就不按。返回 borrow 的结果,带 sent=True / False。"""
    state = {}

    def act():
        kind = _secret_now(top)
        if kind:
            raise safety.Refused(safety.SECRET_KEY.format(kind=kind if isinstance(kind, str) else "密码框"))
        if W.foreground() != int(top):
            state["sent"] = False
            return
        _send(_key(0x0D), _key(0x0D, flags=KEYUP))
        state["sent"] = True
    r = borrow(top, act, "keyboard")
    r["sent"] = bool(state.get("sent"))
    return r


def long_press(top, sx, sy, ms=1000):
    """真鼠标长按。"""
    ms = max(50, min(int(ms), inputs.LONG_MAX_MS))

    def act():
        _check_point(top, sx, sy)
        u.SetCursorPos(int(sx), int(sy))
        time.sleep(0.03)
        _check_point(top, sx, sy)
        _send(_mouse(LEFTDOWN))
        try:
            time.sleep(ms / 1000)
        finally:
            _send(_mouse(LEFTUP))
    return borrow(top, act)


def drag(top, pts, hold_ms=0):
    """真鼠标拖动:起点、终点都要在目标窗口上(最上面就是它)才拖。"""
    def act():
        _check_point(top, *pts[0])
        _check_point(top, *pts[-1])
        u.SetCursorPos(int(pts[0][0]), int(pts[0][1]))
        time.sleep(0.03)
        _check_point(top, *pts[0])
        _send(_mouse(LEFTDOWN))
        try:
            time.sleep(max(0, hold_ms) / 1000 + 0.05)
            # 画图:中间点用 SetCursorPos 挪,画图(WinUI 指针输入)不当成「按着移动」,L 形拖成了起点到终点的斜线
            # → 中间点改用 SendInput 发真的鼠标移动(绝对坐标,按整个虚拟桌面换算到 0~65535)
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                n = max(2, int(max(abs(bx - ax), abs(by - ay)) / 20))
                for i in range(1, n + 1):
                    _send(_move_abs(ax + (bx - ax) * i / n, ay + (by - ay) * i / n))
                    time.sleep(0.012)
            time.sleep(0.05)
        finally:
            _send(_mouse(LEFTUP))
    return borrow(top, act)
