# -*- coding: utf-8 -*-
"""SeeU Windows 版 · 找窗口、窗口信息、截窗口。

App 的写法(跟 Mac 版对齐):
  "Notepad" / "notepad.exe"        按程序名(不分大小写,.exe 可写可不写)
  "Notepad「long.txt」"            程序名 + 窗口标题里有这几个字(App 开着好几个窗口时用)
  "long.txt - Notepad"             程序名对不上就按标题片段找
  "#66624"                         直接给窗口号
同一个程序好几个窗口:取叠放次序最上面那个(= 最近用过的),跟 Mac 版取前面那个窗口一致。
"""
import ctypes
import ctypes.wintypes as wt
import os
import re
import struct
import zlib

from seeu.win import api

u, k, g = api.user32, api.kernel32, api.gdi32


def text(h):
    buf = ctypes.create_unicode_buffer(512)
    u.GetWindowTextW(h, buf, 512)
    return buf.value


def cls(h):
    buf = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(h, buf, 256)
    return buf.value


def rect(h):
    r = wt.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def client_origin(h):
    p = wt.POINT(0, 0)
    u.ClientToScreen(h, ctypes.byref(p))
    return p.x, p.y


def pid_tid(h):
    pid = wt.DWORD()
    tid = u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value, tid


def exe(pid):
    h = k.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return "?"
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return buf.value.rsplit("\\", 1)[-1]
        return "?"
    finally:
        k.CloseHandle(h)


def info(h):
    pid, _ = pid_tid(h)
    x, y, w, hh = rect(h)
    return {"hwnd": int(h), "title": text(h), "class": cls(h), "exe": exe(pid), "pid": pid, "rect": [x, y, w, hh],
            "minimized": bool(u.IsIconic(h)), "elevated": elevated(pid), "other_desktop": other_desktop(h)}


OTHER_DESKTOP = ("窗口在另一个虚拟桌面上:后台点不动时不借鼠标、不借前台"
                 "(一拉前台系统就会把你切到那个桌面);这一步请你切过去,或把窗口挪到现在的桌面")


def other_desktop(h):
    """这个窗口在不在「别的虚拟桌面」上:系统把别的桌面的窗口藏起来(DWM 隐身标记 = 2,shell 藏的)。
    这种窗口:后台截图、打字照常;控件清单从顶层读只剩边框 / 菜单那几项(uia._child_items 从子窗口补得回来,Win10 / Win11 记事本);一拉前台(借鼠标 / 借前台按下)系统就把用户切到那个桌面。
    最小化的不算(那是另一回事)。查不到当「不是」。"""
    try:
        if u.IsIconic(h):
            return False
        v = wt.DWORD()
        if ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(wt.HWND(int(h)), 14, ctypes.byref(v), ctypes.sizeof(v)) != 0:
            return False
        if not cloak_other_desktop(v.value):
            return False
        # 再问系统的虚拟桌面接口;它说在当前桌面就不算。
        # 它说不在 → 算;不归任何桌面 / 接口用不了(None)→ 照 DWM 隐身标记算(算在别的桌面)
        on = _vdm_on_current(h)
        return True if on is None else (not on)
    except Exception:   # noqa: BLE001
        return False


def cloak_other_desktop(v):
    """DWM 隐身标记(组合标记:1 = 程序自己藏、2 = 系统(外壳)藏、4 = 跟着上级藏)→ 像不像「在别的虚拟桌面上」。
    商店 App(计算器、设置这类,挂在 ApplicationFrameHost 外壳里)挂起 / 没在用时被程序自己藏(1),
    原来只要带 2 就算别的桌面;改成只认纯系统藏(带 2、不带 1)。纯计算,离线可测。"""
    try:
        v = int(v)
    except (TypeError, ValueError):
        return False
    return bool(v & 2) and not (v & 1)


_VDM = __import__("threading").local()       # 每个线程各建一个(COM 对象不跨线程用)


def _vdm_on_current(h):
    """问系统虚拟桌面接口(IVirtualDesktopManager,公开接口)这个窗口在不在当前桌面:True / False;
    窗口不归任何桌面(GetWindowDesktopId 给空)、接口用不了 → None。只读,不切桌面。"""
    try:
        ole = ctypes.WinDLL("ole32")
        p = getattr(_VDM, "p", None)
        if p is None:
            ole.CoInitializeEx(None, 2)       # 已经初始化过(别的模式)返回错误码,不影响
            clsid = (ctypes.c_byte * 16).from_buffer_copy(_guid("aa509086-5ca9-4c25-8f95-589d3c07b48a"))
            iid = (ctypes.c_byte * 16).from_buffer_copy(_guid("a5cd92ff-29be-454c-8d04-d82879fb3f1b"))
            p = ctypes.c_void_p()
            if ole.CoCreateInstance(ctypes.byref(clsid), None, 1 | 4, ctypes.byref(iid), ctypes.byref(p)) != 0 or not p.value:
                return None
            _VDM.p = p
        vt = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        # 方法顺序:QueryInterface、AddRef、Release、IsWindowOnCurrentVirtualDesktop、GetWindowDesktopId、MoveWindowToDesktop
        get_id = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.HWND, ctypes.c_void_p)(vt[4])
        gid = (ctypes.c_byte * 16)()
        if get_id(p, wt.HWND(int(h)), ctypes.byref(gid)) != 0 or not any(gid):
            return None
        is_on = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.HWND, ctypes.POINTER(wt.BOOL))(vt[3])
        b = wt.BOOL(0)
        if is_on(p, wt.HWND(int(h)), ctypes.byref(b)) != 0:
            return None
        return bool(b.value)
    except Exception:   # noqa: BLE001
        return None


def _guid(s):
    """「xxxxxxxx-xxxx-…」→ GUID 的 16 个字节(前三段小端)。"""
    import uuid
    return uuid.UUID(s).bytes_le



_dwm = []


def _dwmapi():
    if not _dwm:
        _dwm.append(ctypes.WinDLL("dwmapi"))
    return _dwm[0]


SEEU_OVERLAYS = ("SeeUFloat", "SeeUToast", "SeeUCursor")


def _clear_layer(h):
    """分层窗口里哪些不算实心盖住:整体透明度 < 200 的半透明遮罩;SeeU 自己的浮标 / 提示条;
    逐像素透明、又是「不抢焦点的工具浮层」的(录屏框、桌面挂件这类)。
    🔴 逐像素透明的普通窗口照算盖住:微信、QQ、钉钉用它画阴影圆角,窗口本身是实心的。"""
    try:
        ex = u.GetWindowLongW(h, -20)
        if not (ex & 0x80000):                                 # WS_EX_LAYERED
            return False
        if cls(h) in SEEU_OVERLAYS:
            return True
        a, fl = ctypes.c_ubyte(255), wt.DWORD(0)
        if not u.GetLayeredWindowAttributes(h, None, ctypes.byref(a), ctypes.byref(fl)):
            # 逐像素透明(UpdateLayeredWindow):只放过工具浮层(WS_EX_TOOLWINDOW + WS_EX_NOACTIVATE)
            return bool(ex & 0x80) and bool(ex & 0x08000000)
        if fl.value & 2:                                       # LWA_ALPHA
            return a.value < 200
        return False
    except Exception:   # noqa: BLE001
        return False


def _cloaked(h):
    try:
        v = wt.DWORD()
        if _dwmapi().DwmGetWindowAttribute(wt.HWND(int(h)), 14, ctypes.byref(v), ctypes.sizeof(v)) != 0:
            return False
        return v.value != 0
    except Exception:   # noqa: BLE001
        return False


def visible_part(h, n=24):
    """窗口有多少露在屏幕上(0~1):在窗口里取 n×n 个点,看有几个点没被它上面的窗口盖住、也没跑出屏幕。
    上面的窗口只算看得见、没最小化、没隐身(别的虚拟桌面的窗口是隐身的)、不是「点得穿」的(SeeU 的光标、提示条这类)。"""
    x, y, w, hh = rect(h)
    if w <= 0 or hh <= 0 or u.IsIconic(h):
        return 0.0
    vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
    vw, vh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    gw = u.GetWindow
    above, cur, n_up = [], gw(h, 3), 0       # GW_HWNDPREV:叠放次序里往上走
    while cur and n_up < 500:               # 加上限
        n_up += 1
        if u.IsWindowVisible(cur) and not u.IsIconic(cur) and not _cloaked(cur) \
                and not (u.GetWindowLongW(cur, -20) & 0x20) and not _clear_layer(cur):      # WS_EX_TRANSPARENT、全透明
            ax, ay, aw, ah = rect(cur)
            if aw > 0 and ah > 0:
                above.append((ax, ay, ax + aw, ay + ah))
        cur = gw(cur, 3)
    seen = 0
    for i in range(n):
        px = x + (i + 0.5) * w / n
        for j in range(n):
            py = y + (j + 0.5) * hh / n
            if not (vx <= px < vx + vw and vy <= py < vy + vh):
                continue
            if not any(a[0] <= px < a[2] and a[1] <= py < a[3] for a in above):
                seen += 1
    return seen / float(n * n)


STALE_CLASSES = ("Chrome_WidgetWin_",)      # Chrome、Edge、Electron 程序(VS Code、Cursor、Trae、WorkBuddy、豆包…)


def stale_shot(h):
    """后台截到的会不会是旧画面:Chrome / Electron 窗口整个被盖住(或全在屏幕外)时不重画,
    PrintWindow 拿到的是最后一次画的那一帧 —— 照它按位置点会点错(Win10 上照旧图点 WorkBuddy,点中了别的卡片)。"""
    try:
        return cls(h).startswith(STALE_CLASSES) and visible_part(h) == 0.0
    except Exception:   # noqa: BLE001
        return False

_adv = None


def _token_elevated(hproc):
    global _adv
    if _adv is None:
        _adv = ctypes.WinDLL("advapi32", use_last_error=True)
        _adv.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)]
        _adv.GetTokenInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    tok = wt.HANDLE()
    if not _adv.OpenProcessToken(hproc, 0x0008, ctypes.byref(tok)):     # TOKEN_QUERY
        return None
    try:
        val, n = wt.DWORD(), wt.DWORD()
        if _adv.GetTokenInformation(tok, 20, ctypes.byref(val), 4, ctypes.byref(n)):   # TokenElevation
            return bool(val.value)
        return None
    finally:
        k.CloseHandle(tok)


def elevated(pid):
    """这个进程是不是以管理员身份运行。读不到(系统进程)返回 None。"""
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    try:
        return _token_elevated(h)
    finally:
        k.CloseHandle(h)


def self_elevated():
    k.GetCurrentProcess.restype = wt.HANDLE
    return bool(_token_elevated(k.GetCurrentProcess()))


def list_windows():
    """看得见的顶层窗口,按叠放次序(最上面的在前)。"""
    out = []

    @api.WNDENUMPROC
    def cb(h, _):
        if u.IsWindowVisible(h):
            t = text(h)
            _, _, w, hh = rect(h)
            if t and w > 50 and hh > 30:
                out.append(info(h))
        return True
    u.EnumWindows(cb, 0)
    return out


# 核实「点完有没有效果」时,同一个程序新弹出的窗口也算;这些类的窗口不算(提示气泡、阴影、输入法、SeeU 自己的)
# Xaml_WindowedPopupClass 拿掉了(WinUI 的下拉 / 右键菜单 MenuFlyout 也是它,点开菜单要算生效)
EFFECT_SKIP_CLASSES = {"tooltips_class32", "SysShadow", "IME", "MSCTFIME UI", "SeeUFloat", "SeeUGlow", "SeeUToast", "SeeUCursor"}
# WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE 的窗口(悬停卡片、浮层)只在「不归目标窗口所有」时不算
#   (Chromium / Electron 的菜单、下拉也带这两个,但 owner 是目标窗口,要算);WS_EX_TRANSPARENT(点不着的浮层)一律不算
EFFECT_SKIP_EX = 0x80 | 0x8000000 | 0x20
EX_TRANSPARENT = 0x20
MENU_CLASS = "#32768"


def owned_by(h, target, limit=16):
    """h 自己就是 target,或顺着 owner 链(GW_OWNER)能走到 target。只读。"""
    cur, t = h, int(target)
    for _ in range(limit):
        if not cur:
            return False
        if int(cur) == t:
            return True
        cur = u.GetWindow(cur, 4)       # GW_OWNER
    return False


def process_windows(pid, target=None, owned=None):
    """这个程序看得见的顶层窗口(含没标题的对话框、右键菜单):{窗口号: 标题}。太小的(提示气泡这种)和 EFFECT_SKIP_CLASSES 不算。只读。
    不给 target:带 EFFECT_SKIP_EX 扩展样式的不算(右键菜单 #32768 除外)。
    给了 target:只留跟目标窗口有关的 —— owner 链能走到 target 的,或跟 target 同一个界面线程的
    (没带 owner 的 MessageBox / ShowDialog、「新窗口」、老 Delphi 程序挂在隐藏窗口下的对话框);别的线程的窗口不算。
    带 TOOLWINDOW / NOACTIVATE 的只在 owner 链到 target 时算;owned = 一个 set 时,把 owner 链到 target 的窗口号放进去
    (「标题变了」只认这些:同线程的别的窗口换标题多半是用户在那边打字、VS Code 标题加 ●)。"""
    out = {}
    if not pid:
        return out
    ttid = pid_tid(target)[1] if target else None

    @api.WNDENUMPROC
    def cb(h, _):
        try:
            c = cls(h)
            if not (u.IsWindowVisible(h) and pid_tid(h)[0] == pid and c not in EFFECT_SKIP_CLASSES):
                return True
            _, _, w, hh = rect(h)
            if w < 40 or hh < 20:
                return True
            ex = u.GetWindowLongW(h, -20)
            if target is None:
                if c == MENU_CLASS or not (ex & EFFECT_SKIP_EX):
                    out[int(h)] = text(h)
                return True
            own = owned_by(h, target)
            if not own and pid_tid(h)[1] != ttid:
                return True
            if c != MENU_CLASS and (ex & EX_TRANSPARENT or (not own and ex & EFFECT_SKIP_EX)):
                return True
            out[int(h)] = text(h)
            if own and owned is not None:
                owned.add(int(h))
        except Exception:   # noqa: BLE001
            pass
        return True
    u.EnumWindows(cb, 0)
    return out


def _exe_key(name):
    n = name.strip().lower()
    return n[:-4] if n.endswith(".exe") else n


_SPLIT = re.compile(r"^(.*?)「(.*)」$")


def split_target(app):
    """"Notepad「标题」" → ("Notepad", "标题");没写标题 → (app, None)。"""
    m = _SPLIT.match(str(app).strip())
    return (m.group(1).strip(), m.group(2)) if m else (str(app).strip(), None)


def find(app):
    """App 写法 → 窗口信息 dict;找不到抛 RuntimeError。"""
    a = str(app).strip()
    if a.startswith("#") and a[1:].isdigit():
        h = int(a[1:])
        if not u.IsWindow(h):
            raise RuntimeError(f"没有窗口号 {h} 这个窗口了")
        return info(h)
    name, title = split_target(a)
    wins = list_windows()
    if title is not None and name.lower() in ("", "app"):     # AI 照抄占位「App「标题」」→ 只按标题找
        hits = [w for w in wins if title.lower() in w["title"].lower()]
        progs = {_exe_key(w["exe"]) for w in hits}
        if len(progs) > 1:                                     # 几个程序的窗口都对得上,别挑最上面那个(可能是别的程序),请 AI 写清楚
            cands = "、".join(f"{os.path.basename(w['exe']).removesuffix('.exe').removesuffix('.EXE')}「{w['title'][:40]}」" for w in hits[:6])
            raise RuntimeError(f"「{a}」对得上好几个程序的窗口:{cands};请写成「程序名「标题里的几个字」」或「#窗口号」")
        if hits:
            return hits[0]                                     # 只有一个程序:list_windows 按上下顺序,最上面的先
    key = _exe_key(name)
    hits = [w for w in wins if _exe_key(w["exe"]) == key]
    if title is not None:
        hits = [w for w in hits if title.lower() in w["title"].lower()]
    if not hits and title is None:
        hits = [w for w in wins if name.lower() in w["title"].lower()]
    if not hits:                      # 照 Mac 版 ax.canon_name:AI 写中文名「记事本」,英文 Windows 上叫 Notepad(反过来也认)
        try:
            from seeu.win import openapp
            alt = openapp.canon(name)
        except Exception:   # noqa: BLE001
            alt = None
        if alt:
            k2, al = _exe_key(alt.replace(" ", "")), alt.lower()
            # 原来按标题子串,「设置」→ Settings 会对上「settings.json - Visual Studio Code」
            hits = [w for w in wins if _exe_key(w["exe"]) == k2 or w["title"].strip().lower() == al
                    or w["title"].strip().lower().endswith(" - " + al)]
            if title is not None:
                hits = [w for w in hits if title.lower() in w["title"].lower()]
    if not hits:
        raise RuntimeError(f"没有窗口:{app}(程序没开,或名字不对;python -m seeu windows 看看有哪些)")
    return hits[0]


def children(h):
    out = []

    @api.WNDENUMPROC
    def cb(c, _):
        out.append({"hwnd": int(c), "class": cls(c), "visible": bool(u.IsWindowVisible(c))})
        return True
    u.EnumChildWindows(h, cb, 0)
    return out


def child_at(top, sx, sy):
    """屏幕点 (sx, sy) 下最深的子窗口 → (子窗口, 子窗口客户区坐标 x, y)。"""
    ox, oy = client_origin(top)
    cur, x, y = int(top), sx - ox, sy - oy
    while True:
        c = u.RealChildWindowFromPoint(cur, wt.POINT(x, y))
        if not c or int(c) == cur:
            return cur, x, y
        cx, cy = client_origin(c)
        px, py = client_origin(cur)
        x, y = x + px - cx, y + py - cy
        cur = int(c)


def focus_of(top):
    """目标窗口所在线程的焦点控件(窗口在后台也查得到);查不到给窗口本身。"""
    _, tid = pid_tid(top)
    gti = api.GUITHREADINFO()
    gti.cbSize = ctypes.sizeof(api.GUITHREADINFO)
    if u.GetGUIThreadInfo(tid, ctypes.byref(gti)) and gti.hwndFocus:
        return int(gti.hwndFocus)
    return int(top)


def top_of(h):
    r = api.user32.GetAncestor(h, api.GA_ROOT)
    return int(r or h)


def foreground():
    return int(u.GetForegroundWindow() or 0)


def cursor():
    """真鼠标位置(物理像素;用 GetPhysicalCursorPos,踩过 GetCursorPos 单位会变)。"""
    p = wt.POINT()
    u.GetPhysicalCursorPos(ctypes.byref(p))
    return p.x, p.y


# ─────────────────────────────── 截窗口 ───────────────────────────────

NO_CAPTURE = "这个窗口不让截图(程序自己打开了 Windows 的防截图保护),截出来只会是黑的"


def no_capture(h):
    """程序给这个窗口开了防截图(SetWindowDisplayAffinity)→ True。认出来、照实说,不绕过。读不到当没有。"""
    try:
        v = wt.DWORD(0)
        return bool(u.GetWindowDisplayAffinity(h, ctypes.byref(v))) and v.value != 0
    except Exception:   # noqa: BLE001
        return False


def capture(h):
    """PrintWindow 后台截窗口 → (w, h, BGRA 字节)。被挡着也截得到;最小化的截不到 → 抛 RuntimeError。"""
    if u.IsIconic(h):
        raise RuntimeError("窗口最小化了,截不到画面")
    if no_capture(h):                        # 不交出黑图:AI 会照着黑图乱点,动作前后比画面也会误判「没反应」
        raise RuntimeError(NO_CAPTURE)
    _, _, w, hh = rect(h)
    if w <= 0 or hh <= 0:
        raise RuntimeError("窗口没有大小,截不到画面")
    hdc = u.GetDC(None)
    mem = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, hh)
    old = g.SelectObject(mem, bmp)
    try:
        if not u.PrintWindow(h, mem, api.PW_RENDERFULLCONTENT):
            u.PrintWindow(h, mem, 0)
        bi = api.BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(api.BITMAPINFOHEADER)
        bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount, bi.biCompression = w, -hh, 1, 32, 0
        buf = ctypes.create_string_buffer(w * hh * 4)
        g.GetDIBits(mem, bmp, 0, hh, buf, ctypes.byref(bi), 0)
        return w, hh, buf.raw
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(None, hdc)


def shrink(w, h, bgra, max_side=1280):
    """长边缩到 max_side 以内(隔点取样,纯标准库,切片在 C 里做,2500×1900 约几十毫秒)。返回 (w2, h2, BGRA)。
    给 AI 的截图用(省 token);缩放系数是整数,实际尺寸以返回值为准。"""
    f = max(1, -(-max(w, h) // max_side))       # 向上取整
    if f == 1:
        return w, h, bgra
    w2, h2 = w // f, h // f
    row, out = w * 4, bytearray(w2 * h2 * 4)
    for y in range(h2):
        line = bgra[y * f * row:y * f * row + row]
        dst = y * w2 * 4
        for c in range(4):
            out[dst + c:dst + w2 * 4:4] = line[c::4 * f][:w2]
    return w2, h2, bytes(out)


def png_bytes(w, h, bgra):
    """BGRA → PNG(纯标准库)。"""
    raw = bytearray()
    row = w * 4
    for y in range(h):
        raw.append(0)
        line = bgra[y * row:(y + 1) * row]
        rgb = bytearray(w * 3)
        rgb[0::3] = line[2::4]
        rgb[1::3] = line[1::4]
        rgb[2::3] = line[0::4]
        raw += rgb

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def diff_percent(a, b, box=None, w=0, step=3, thresh=16):
    """两张同尺寸 BGRA 画面百分之几的像素不一样(抽样)。box=(x0,y0,x1,y1) 只比这块(要给 w)。尺寸不同返回 100。"""
    if len(a) != len(b) or not a:
        return 100.0
    total = changed = 0
    if box and w:
        x0, y0, x1, y1 = box
        rows = range(max(0, y0), y1, step)
        idx = (((y * w) + x) * 4 for y in rows for x in range(max(0, x0), min(w, x1), step))
    else:
        idx = (p * 4 for p in range(0, len(a) // 4, step))
    for i in idx:
        if i + 2 >= len(a):
            continue
        total += 1
        if abs(a[i] - b[i]) > thresh or abs(a[i + 1] - b[i + 1]) > thresh or abs(a[i + 2] - b[i + 2]) > thresh:
            changed += 1
    return round(changed * 100.0 / max(total, 1), 3)
