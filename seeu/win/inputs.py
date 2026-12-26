# -*- coding: utf-8 -*-
"""SeeU Windows 版 · 后台点击、打字、按键、滚动,和「借前台再还」。

全部是往目标窗口发消息(PostMessage),不动真鼠标、不换前台。依据:
  - 点击:发给那一点下最深的子窗口(Chrome 是 Chrome_RenderWidgetHostHWND)。老程序、Chrome、VS Code 都认;WinUI 3 新界面不认。
  - 打字:WM_CHAR 一个字一个字发,中文直接进。WinUI 窗口(新记事本)焦点读出来是外壳,要发给 RichEditD2DPT。
  - 回车这类键:Post「按下 + 抬起」、扫描码带对,对方自己的消息循环会翻出字符;🔴 别再补 WM_CHAR(会换两行)。
  - 滚动:老程序认 WM_MOUSEWHEEL(发给那一点下的子窗口);Chrome / Electron 不认滚轮消息,认 WM_VSCROLL(一格约 100 像素)。
  - 借前台:UIA 按按钮会把目标拉到前台;SeeU 是后台进程时直接 SetForegroundWindow 还不回去(系统拦),
    先发一个空键(VK 0xE8,不对应任何字)让系统认为我们刚收到输入,再还就成(3/3,占前台 0.12~0.18 秒)。
"""
import ctypes
import time

from seeu.win import api, window as W

u = api.user32

VK = {"return": 0x0D, "enter": 0x0D, "tab": 0x09, "escape": 0x1B, "esc": 0x1B, "backspace": 0x08, "delete": 0x2E,
      "forwarddelete": 0x2E, "space": 0x20, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "home": 0x24,
      "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "insert": 0x2D, "apps": 0x5D}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
MOD_VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12}
# 「是能打字的地方」的子窗口类名:焦点读不出来(WinUI 外壳、后台 Chrome)时按这个找
EDIT_CLASSES = ("RichEditD2DPT", "Chrome_RenderWidgetHostHWND", "Edit", "RICHEDIT50W", "RichEdit20W", "Scintilla")
CHROMIUM_CLASSES = ("Chrome_RenderWidgetHostHWND",)
EMPTY_VK = 0xE8   # 系统没分配的虚拟键,只拿来「让系统认为刚收到输入」


def _lp(x, y):
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


KEYS_LOCK_WAIT = 5.0      # 等别的任务按完组合键的上限(一次组合键最多占约 0.6 秒)


class KeysBusy(RuntimeError):
    """按键锁等满上限还没轮到:一个键都没发。调用方报 busy、不换下一档(换成借前台 / 借真鼠标就会插进别人做到一半的操作)。"""


KEYS_BUSY = "别的 SeeU 任务正在往这个程序按组合键或拖动,没轮到,这次没做"


class keys_lock:
    """同一个目标线程上,「按着 Ctrl / Shift / Alt 的那 0.5 秒」不许别的 SeeU 任务插进来。
    键盘状态是按线程共用的,Chrome、VS Code、资源管理器好几个窗口同一个线程;多任务的排队是按窗口分的,管不到
    (Win11 真机:任务 A 在一个窗口按 Ctrl+A,任务 B 往另一个窗口按的回车 4 次里 4 次变成 Ctrl+回车)。
    用系统的命名互斥量(跨进程;占着的进程死了系统自动放),同一线程里可以套着拿。
    拿不到锁这个东西本身(系统不给)= 照旧直接做;等满 KEYS_LOCK_WAIT 还没轮到 = 抛错、什么都不发;
    must=True(鼠标键已经按下、非松开不可的那一步)= 没轮到也照做,别让鼠标键一直按着。"""
    def __init__(self, t, must=False):
        self.t, self.h, self.must = t, None, must

    def __enter__(self):
        try:
            k = api.kernel32
            tid = W.pid_tid(W.top_of(self.t))[1]
            h = k.CreateMutexW(None, False, f"Local\\SeeU-keys-{tid}")
            if not h:
                return self
            r = k.WaitForSingleObject(h, int(KEYS_LOCK_WAIT * 1000))
        except Exception:   # noqa: BLE001
            return self
        if r in (0, 0x80):          # 拿到了 / 上一个占着的进程死了
            self.h = h
            return self
        k.CloseHandle(h)
        if r == 0x102 and not self.must:              # 等满了
            raise KeysBusy(KEYS_BUSY)
        return self

    def __exit__(self, *a):
        if self.h:
            api.kernel32.ReleaseMutex(self.h)
            api.kernel32.CloseHandle(self.h)
            self.h = None
        return False


SETTLE = 0.03       # 不带修饰键的消息发完留一小会儿再放锁,等对方取走(晚取的话读到的就是下一个任务的 Ctrl)


def click(top, sx, sy, right=False, double=False):
    """后台点屏幕点 (sx, sy)。返回 (收到消息的子窗口, 类名)。"""
    t, x, y = W.child_at(top, sx, sy)
    down, up, mk = (api.WM_RBUTTONDOWN, api.WM_RBUTTONUP, api.MK_RBUTTON) if right else \
        (api.WM_LBUTTONDOWN, api.WM_LBUTTONUP, api.MK_LBUTTON)
    lp = _lp(x, y)
    with keys_lock(t):          # 别的任务正按着 Ctrl 时点下去会变成 Ctrl+点击
        u.PostMessageW(t, api.WM_MOUSEMOVE, 0, lp)
        u.PostMessageW(t, down, mk, lp)
        u.PostMessageW(t, up, 0, lp)
        if double:
            time.sleep(0.05)
            u.PostMessageW(t, api.WM_LBUTTONDBLCLK, mk, lp)
            u.PostMessageW(t, up, 0, lp)
        time.sleep(SETTLE)
    return t, W.cls(t)


LONG_MAX_MS = 10000      # 长按上限(跟 Mac 版一样)


def long_press(top, sx, sy, ms=1000):
    """后台长按屏幕点:按下 → 停 ms 毫秒 → 松开。返回 (收到消息的子窗口, 类名)。"""
    ms = max(50, min(int(ms), LONG_MAX_MS))
    t, x, y = W.child_at(top, round(sx), round(sy))
    lp = _lp(x, y)
    with keys_lock(t):          # 只在按下、松开那一下排队:整段占着(最长 10 秒)会把别的任务堵住
        u.PostMessageW(t, api.WM_MOUSEMOVE, 0, lp)
        u.PostMessageW(t, api.WM_LBUTTONDOWN, api.MK_LBUTTON, lp)
        time.sleep(SETTLE)
    time.sleep(max(0, ms / 1000 - SETTLE))
    with keys_lock(t, must=True):
        u.PostMessageW(t, api.WM_LBUTTONUP, 0, lp)
        time.sleep(SETTLE)
    return t, W.cls(t)


def drag(top, pts, hold_ms=0, step_ms=15):
    """后台拖动:起点按下 → (停 hold_ms)→ 沿 pts 每段插几个点发「按着键移动」→ 终点松开。
    消息都发给起点处的那个子窗口,坐标按它算(拖出它的范围就是负数 / 超出,系统照样这么发)。
    只对认窗口消息的程序有效;自己读真鼠标位置的(很多画布、游戏)不认,交给真鼠标那一档。"""
    pts = [(round(px), round(py)) for px, py in pts]
    t, x0, y0 = W.child_at(top, pts[0][0], pts[0][1])
    ox, oy = pts[0][0] - x0, pts[0][1] - y0          # 屏幕点 → 这个子窗口里的坐标
    rel = [(round(px - ox), round(py - oy)) for px, py in pts]
    with keys_lock(t):
        u.PostMessageW(t, api.WM_MOUSEMOVE, 0, _lp(*rel[0]))
        u.PostMessageW(t, api.WM_LBUTTONDOWN, api.MK_LBUTTON, _lp(*rel[0]))
        time.sleep(SETTLE)
    time.sleep(max(0, hold_ms) / 1000 + 0.02)
    for (ax, ay), (bx, by) in zip(rel, rel[1:]):     # 中间移动不占锁:很长、多段的拖动会把别的任务堵到超时
        n = max(2, int(max(abs(bx - ax), abs(by - ay)) / 20))
        for i in range(1, n + 1):
            u.PostMessageW(t, api.WM_MOUSEMOVE, api.MK_LBUTTON, _lp(round(ax + (bx - ax) * i / n), round(ay + (by - ay) * i / n)))
            time.sleep(step_ms / 1000)
    time.sleep(0.05)
    with keys_lock(t, must=True):      # 松手时带着 Ctrl = 变成复制
        u.PostMessageW(t, api.WM_LBUTTONUP, 0, _lp(*rel[-1]))
        time.sleep(SETTLE)
    return t, W.cls(t)


def type_target(top):
    """往哪个子窗口发字:线程焦点是个真子窗口就用它;读出来是外壳本身(WinUI、后台 Chrome)就找能打字的子窗口。"""
    f = W.focus_of(top)
    # 🔴 焦点是按「线程」记的:Chrome 好几个窗口共用一个界面线程,读出来的可能是别的窗口里的控件(字会打进另一个 Chrome 窗口)
    if f != int(top) and W.cls(f) != W.cls(top) and W.top_of(f) == int(top):
        return f
    kids = [c for c in W.children(top) if c["visible"]]
    for want in EDIT_CLASSES:
        for c in kids:
            if c["class"] == want:
                return c["hwnd"]
    return int(top)


WM_ACTIVATE, WM_ACTIVATEAPP, WM_NCACTIVATE = 0x0006, 0x001C, 0x0086
CHROMIUM_TOPS = ("Chrome_WidgetWin_1",)


class fake_active:
    """Chrome / Electron(VS Code)只在「自认为被激活」时才处理后台发来的按键和字符(重启后回车、打字时灵时不灵,
    之前靠的是被点过、切过之后残留的激活状态)。动手前给目标窗口补发「你被激活了」(不真的切前台),做完补发「你失去激活了」还原。
    前台是别的程序时 Chrome / VS Code 回车、打字都稳,前台一直没动;做完不还原,下一次不补发就又不认 → 还原有效。
    🔴 只补发「拿到焦点」(WM_SETFOCUS)不够。只对 Chromium 系窗口做,别的程序不需要、也别乱发。"""
    def __init__(self, top):
        self.top = int(top)
        self.on = W.cls(self.top) in CHROMIUM_TOPS

    def __enter__(self):
        if self.on:
            u.PostMessageW(self.top, WM_NCACTIVATE, 1, 0)
            u.PostMessageW(self.top, WM_ACTIVATEAPP, 1, 0)
            u.PostMessageW(self.top, WM_ACTIVATE, 1, 0)     # WA_ACTIVE
            time.sleep(0.15)
        return self

    def __exit__(self, *a):
        if self.on:
            time.sleep(0.05)
            u.PostMessageW(self.top, WM_ACTIVATE, 0, 0)
            u.PostMessageW(self.top, WM_ACTIVATEAPP, 0, 0)
            u.PostMessageW(self.top, WM_NCACTIVATE, 0, 0)
        return False


def _newline_mods(top):
    from seeu import newline
    try:
        return newline.mods(W.exe(W.pid_tid(top)[0]))
    except Exception:   # noqa: BLE001
        return ("shift",)


class PartlyTyped(RuntimeError):
    """打到一半停了(换行要按修饰键时用户在目标程序里打字):前 n 个字已经打进去,后面的没打。"""
    def __init__(self, n, total, why):
        super().__init__(why)
        self.n, self.total, self.why = n, total, why


SYNC_CHAR_CLASSES = ("RichEditD2DPT",)     # Win11 新式记事本这类:逐字同步发(见 _send_char)


def _send_char(t, code, sync=False):
    """发一个字符。原来一口气把整段字 PostMessage 进队列,Win11 新式记事本(RichEditD2DPT)忙的时候
    (多见于刚开打、刚换行)偶尔把字插到旧光标处,字序乱(40 次乱 4 次,如「第二行」→「行第二」),SeeU 还报 delivered。
    - sync(新式记事本这类):SendMessageTimeout 直接同步发,每个字它处理完才发下一个 → 40 次 0 乱。
    - 其他程序:照旧排队发,再同步发一个空消息(WM_NULL)等它回到取消息的地方,不让队列里一下积一大堆字。
      🔴 别对所有程序都同步发字:同步发的消息会插到已经排着的消息前面,先点输入框(排队的)再打字时字比点击先到
      → VS Code 第一段字全丢。光排队 + 等空消息压不住记事本(40 次还乱 1 次),所以分开。
    对方挂住时最多等 1 秒就往下走(SMTO_ABORTIFHUNG),不重发(可能已经收到,重发会叠字)。"""
    out = ctypes.c_size_t(0)
    with keys_lock(t):
        if sync:
            u.SendMessageTimeoutW(t, api.WM_CHAR, code, 1, 0x0002, 1000, ctypes.byref(out))
            return
        u.PostMessageW(t, api.WM_CHAR, code, 1)
        u.SendMessageTimeoutW(t, 0x0000, 0, 0, 0x0002, 1000, ctypes.byref(out))      # WM_NULL


def _drain(t, secs=0.15):
    """同步发字前,先让对方把已经排着的消息(刚才的点击、激活)处理掉,免得字插到它们前面。"""
    out = ctypes.c_size_t(0)
    u.SendMessageTimeoutW(t, 0x0000, 0, 0, 0x0002, 1000, ctypes.byref(out))
    time.sleep(secs)


def type_text(top, text, target=None, gap=0.01):
    """WM_CHAR 逐字发(每个字等对方处理完,见 _send_char)。emoji 这类要两个 UTF-16 单元的,两半各发一次。换行按 Shift+回车发(见 key)。返回目标子窗口。
    带修饰键的换行跟用户正在用的窗口同线程时要等用户停手(见 _mods_wait):开打前先等一次,忙就一个字都不打、抛 UserBusy;
    打到一半才忙,抛 PartlyTyped(带已经打了几个字),免得调用方当成没打、重打一遍叠出重复的前几行。"""
    t = target or type_target(top)
    text = str(text).replace("\r\n", "\n").replace("\r", "\n")
    nl = _newline_mods(top)
    if "\n" in text and nl:
        _mods_wait(t, MODS_BUSY_TYPE)      # 第一行打进去之后才在换行处发现用户忙,就只剩半截了 → 开打前先判
    done = 0
    sync = W.cls(t) in SYNC_CHAR_CLASSES
    if sync:
        _drain(t)
    with fake_active(top):
        for ch in text:
            if ch == "\n":
                try:
                    _key(top, "return", nl, t)     # VS Code / Jupyter / 表格按单独回车(seeu/newline.py)      #换行按 Shift+回车,不按单独的回车 —— 微信 / Slack / Teams 这类「回车就发送」的框里,多行字原来第一行打完就发出去了;编辑器里 Shift+回车同样换行。\r\n、单独的 \r 先并成一个换行(原来 \r\n 按两下、空一行)
                except Exception as ex:     # noqa: BLE001 换行没按成:前面的字已经进去了
                    if done:
                        raise PartlyTyped(done, len(text), str(ex)) from ex
                    raise
                if sync:
                    _drain(t)               # 换行是排队发的,同步发的下一个字别插到它前面
                done += 1
                continue
            b = ch.encode("utf-16-le")
            try:
                for i in range(0, len(b), 2):
                    _send_char(t, int.from_bytes(b[i:i + 2], "little"), sync)
            except KeysBusy as ex:          # 打到一半没轮到:前面的字已经进去了
                if done:
                    raise PartlyTyped(done, len(text), str(ex)) from ex
                raise
            done += 1
            time.sleep(gap)
    return t


def _vk_shift(name):
    """键名 → (虚拟键码, 要不要同时按 Shift)。VkKeyScanW 的高位是「要按着哪些修饰键」,
    原来只取低位,「?」被按成了「/」(「!」按成「1」)。只认 Shift 那一位;字母先转成小写了,不受影响。"""
    n = str(name).strip().lower()
    if n in VK:
        return VK[n], False
    if len(n) == 1:
        r = u.VkKeyScanW(n)
        if r != -1:
            return r & 0xFF, bool((r >> 8) & 1)
    raise ValueError(f"不认识的键:{name}")


def _vk_of(name):
    return _vk_shift(name)[0]


def key(top, name, mods=(), target=None):
    """后台按一个键(可带 ctrl / shift / alt),见 _key。Chromium 系窗口前后补发激活消息(见 fake_active)。"""
    t = target or type_target(top)
    with fake_active(top):
        return _key(top, name, mods, t)


def _key(top, name, mods=(), target=None):
    """后台按一个键(可带 ctrl / shift / alt)。修饰键也按「按下…抬起」发给同一个子窗口。
    ⚠️ 带修饰键的组合:有的程序读的是系统键盘状态(发消息改不了),可能不认 —— 调用方要核实。"""
    t = target or type_target(top)
    vk, need_shift = _vk_shift(name)
    if need_shift and "shift" not in mods:       # 要 Shift 才打得出的符号键(? ! @ …)带上 Shift
        mods = list(mods) + ["shift"]
    mvk = [MOD_VK[m] for m in mods]
    alt = "alt" in mods
    down = api.WM_SYSKEYDOWN if alt else api.WM_KEYDOWN
    upm = api.WM_SYSKEYUP if alt else api.WM_KEYUP

    def lp(v, up):
        sc = u.MapVirtualKeyW(v, 0)
        x = 1 | (sc << 16) | ((1 << 29) if alt else 0)
        return x | (1 << 30) | (1 << 31) if up else x
    def send(post):
        for m in mvk:
            post(t, down, m, lp(m, False))
        post(t, down, vk, lp(vk, False))
        post(t, upm, vk, lp(vk, True))
        for m in reversed(mvk):
            post(t, upm, m, lp(m, True))
    if mvk:
        # 带修饰键:Post 完把「按着」的状态多留 0.5 秒,等对方处理完再改回去(留 0.15 秒时 Chrome 时好时坏,
        # Ctrl+A 变成打出 a)。🔴 同步发(SendMessage)试过,Chrome 完全不认修饰键,别再试。
        _with_mods(t, mvk, lambda: send(u.PostMessageW), hold=0.5)
    else:
        with keys_lock(t):
            send(u.PostMessageW)
            time.sleep(SETTLE)
    return t



_WARMED = set()
MODS_BUSY = "用户正在用电脑(就在目标程序里),SeeU 先不按带 Ctrl / Shift / Alt 的组合键(等用户停手再试)"
MODS_BUSY_TYPE = ("用户正在用电脑(就在目标程序里):多行字的换行要按 Shift+回车这类组合键,SeeU 先一个字都没打"
                  "(等用户停手再试)")


def _mods_wait(t, why=MODS_BUSY):
    """目标就在用户正在用的前台窗口的线程上 → 键盘状态是共用的,挂上去那 0.5 秒里用户敲的字会变成 Ctrl+字母。
    用户还在打字就等(最多 3 秒,同借前台的让路),一直在打抛 UserBusy(why 以「用户正在用电脑」开头,act._is_busy 认)。不同线程直接过。"""
    _, tt = W.pid_tid(W.top_of(t))
    fg = W.foreground()
    if fg and W.pid_tid(fg)[1] == tt:
        from seeu.win import real
        real.wait_idle(real.FRONT_IDLE_NEED, real.FRONT_WAIT_MAX, why)


class wt_MSG(ctypes.Structure):
    import ctypes.wintypes as _w
    _fields_ = [("hwnd", _w.HWND), ("message", _w.UINT), ("wParam", _w.WPARAM), ("lParam", _w.LPARAM),
                ("time", _w.DWORD), ("pt", _w.POINT), ("lPrivate", _w.DWORD)]


def _with_mods(t, mvk, fn, hold=0.15):
    """程序判断 Ctrl / Shift / Alt 按没按,看的是它线程的键盘状态,光发消息改不了(Ctrl+A 会变成打出 a)。
    挂到目标线程上(共用键盘状态),临时把修饰键设成「按着」,发完等它处理掉再改回去、解挂。不碰用户正在用的前台线程。"""
    import ctypes
    _, tt = W.pid_tid(W.top_of(t))
    _mods_wait(t)       # 跟用户正在用的前台窗口同线程、用户还在打字就不按,报 user_busy
    with keys_lock(t):  # 按着的这一段,别的 SeeU 任务不往同一个线程发键
        _hold_mods(tt, mvk, fn, hold)


def _hold_mods(tt, mvk, fn, hold):
    me = api.kernel32.GetCurrentThreadId()
    # 🔴 线程要先有自己的消息队列才挂得上别的线程(否则每个进程第一次 Ctrl+A 都失败,后面的都成 —— 第一次挂失败了没查)。
    # PeekMessage 一下就会建队列。
    msg = wt_MSG()
    u.PeekMessageW(ctypes.byref(msg), None, 0x0400, 0x0400, 0)     # WM_USER,PM_NOREMOVE
    if (me, tt) not in _WARMED:
        # 🔴 每个进程第一次挂到某个线程上,键盘状态设了也不生效(新进程第一次 Ctrl+A 在 Chrome、VS Code 里都打出了 a,
        # 之后的都对);先空挂一次再松开就好了(对照 2/2)。原因没查清,照做就行。
        if u.AttachThreadInput(me, tt, True):
            time.sleep(0.05)
            u.AttachThreadInput(me, tt, False)
            time.sleep(0.05)
        _WARMED.add((me, tt))
    attached = bool(u.AttachThreadInput(me, tt, True))
    if not attached:
        raise RuntimeError("挂不上目标程序的线程,带 Ctrl / Shift / Alt 的组合键发不了(目标可能是管理员窗口)")
    old = (ctypes.c_ubyte * 256)()
    u.GetKeyboardState(old)
    st = (ctypes.c_ubyte * 256)()
    ctypes.memmove(st, old, 256)
    mine = []                     # 这次自己设成「按着」的那几个键(原来没按着的)
    for m in mvk:
        for v in (m, {0x11: 0xA2, 0x10: 0xA0, 0x12: 0xA4}[m]):     # 再加左 Ctrl / 左 Shift / 左 Alt
            if not st[v] & 0x80:
                mine.append(v)
            st[v] |= 0x80
    try:
        u.SetKeyboardState(st)
        fn()
        time.sleep(hold)          # 等对方把消息处理掉(处理时读的是这时的状态)
    finally:
        # 原来整表还原,会盖掉这期间用户按下的 Shift / CapsLock 等;改成读现在的状态、只清自己设上的那几位
        cur = (ctypes.c_ubyte * 256)()
        if u.GetKeyboardState(cur):
            for v in mine:
                cur[v] &= 0x7F
            u.SetKeyboardState(cur)
        else:
            u.SetKeyboardState(old)
        u.AttachThreadInput(me, tt, False)


def scroll(top, sx, sy, dy=0, dx=0):
    """后台在屏幕点 (sx, sy) 滚动。dy 负 = 往下翻(跟 Mac 版一样);单位约等于像素。返回用的办法。"""
    t, _, _ = W.child_at(top, sx, sy)
    c = W.cls(t)
    if c in CHROMIUM_CLASSES:
        # Chrome / Electron:滚轮消息不认,滚动条消息认,一格约 100 像素
        for amount, msg in ((dy, api.WM_VSCROLL), (dx, api.WM_HSCROLL)):
            n = max(1, round(abs(amount) / 100)) if amount else 0
            code = api.SB_LINEDOWN if amount < 0 else api.SB_LINEUP
            for _ in range(min(n, 50)):
                u.PostMessageW(t, msg, code, 0)
        return "滚动条消息"
    lp = _lp(sx, sy)   # 滚轮消息的坐标是屏幕坐标
    with keys_lock(t):          # Ctrl+滚轮 = 缩放
        for amount, msg in ((dy, api.WM_MOUSEWHEEL), (dx, api.WM_MOUSEHWHEEL)):
            if not amount:
                continue
            notches = max(1, round(abs(amount) / 100))
            delta = 120 if amount > 0 else -120
            if msg == api.WM_MOUSEHWHEEL:
                delta = -delta          # 横向:正数 = 往右;dx 负 = 往左翻页 → 内容往右
            for _ in range(min(notches, 50)):
                u.PostMessageW(t, msg, (delta & 0xFFFF) << 16, lp)
        time.sleep(SETTLE)
    return "滚轮消息"


def borrow_front(target_top, act, timeout=5.0):
    """做一件会把 target_top 拉到前台的事(act),一被拉上去就把前台还给原来的窗口。
    返回 dict(stolen=被拉上去没有, back=还回去没有, held_ms=占了多久, how=用的办法)。等待有硬上限。"""
    if W.other_desktop(target_top):     # 按下会把窗口拉到前台 = 把用户切到那个虚拟桌面
        raise RuntimeError(W.OTHER_DESKTOP)
    fg0 = W.foreground() or _front_before(target_top)
    result = dict(stolen=False, back=True, held_ms=0, how="")
    import threading
    err = []

    def run():
        try:
            act()
        except Exception as e:      # noqa: BLE001
            err.append(e)
    th = threading.Thread(target=run, daemon=True)
    t0 = time.time()
    th.start()
    while time.time() - t0 < timeout:
        fg = W.foreground()
        if fg and fg != fg0 and fg0 and W.pid_tid(fg)[0] == W.pid_tid(target_top)[0]:
            s = time.time()
            result["stolen"] = True
            ok = give_back(fg0)
            result.update(back=ok[0], how=ok[1], held_ms=round((time.time() - s) * 1000))
            # 有的程序按完之后自己又把窗口拉上来一次(新建标签页之类),盯 0.8 秒,再被抢就再还(最多 3 次)
            t1, again = time.time(), 0
            while time.time() - t1 < 0.8 and again < 3:
                f2 = W.foreground()
                if f2 != fg0 and f2 and W.pid_tid(f2)[0] == W.pid_tid(target_top)[0]:
                    again += 1
                    ok = give_back(fg0)
                    result.update(back=ok[0], again=again)
                time.sleep(0.01)
            break
        if not th.is_alive() and time.time() - t0 > 1.0:
            break
        time.sleep(0.005)
    th.join(timeout=max(0.0, timeout - (time.time() - t0)))
    if err:
        raise err[0]
    return result


def _front_before(target_top):
    """前台一时读成 0(正在切换、桌面刚被点过):等一小会儿再读;还是 0 就取叠放次序最上面、不是目标程序的那个窗口
    (原来 0 就不还前台,目标窗口被拉上去就留在最前面)。拿不到返回 0,出错不管。"""
    try:
        t0 = time.time()
        while time.time() - t0 < 0.3:
            fg = W.foreground()
            if fg:
                return fg
            time.sleep(0.02)
        tp = W.pid_tid(target_top)[0]
        for w in W.list_windows():
            # 别的虚拟桌面上的不要(还前台会把用户切过去;查不到算在当前桌面)
            if (w["pid"] != tp and not w.get("minimized") and not w.get("other_desktop")
                    and not str(w.get("class", "")).startswith("SeeU")):
                return int(w["hwnd"])
    except Exception:   # noqa: BLE001
        pass
    return 0


def give_back(fg0):
    """把前台还给 fg0。先直接还;不行就发空键再还(见文件开头)。返回 (还成没, 办法)。"""
    u.SetForegroundWindow(fg0)
    time.sleep(0.03)
    if W.foreground() == fg0:
        return True, "直接还"
    u.keybd_event(EMPTY_VK, 0, 0, 0)
    u.keybd_event(EMPTY_VK, 0, 2, 0)
    u.SetForegroundWindow(fg0)
    time.sleep(0.03)
    return W.foreground() == fg0, "空键再还"


def idle_seconds():
    """用户(或任何输入)最近一次动鼠标键盘到现在几秒。"""
    import ctypes
    li = api.LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(api.LASTINPUTINFO)
    if not u.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return max(0.0, (api.kernel32.GetTickCount() - li.dwTime) / 1000.0)
