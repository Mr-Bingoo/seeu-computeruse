"""Mac 本地 App 里按位置右键、点右键菜单(微信这类自己画界面、不交出控件的 App)。

菜单一弹出来,App 常会自己跑到最前面、抢走键盘→ 一次调用里全做完:右键 → 截菜单认字 → 点那一项 → 切回原来的 App。
没给菜单项、或菜单里没有:把菜单上的字读出来、马上关掉,不让菜单开着等 AI 想。
用户正在打字时先等他停手,等不到就不做。"""
import os
import re
import tempfile
import time

IDLE_S = 2.0             # 用户停手这么久才右键
IDLE_WAIT_S = 12.0       # 最多等这么久
MENU_WAIT_S = 3.0        # 右键后最多等这么久看菜单出来没有(原来 1.5 秒,晚弹的就留在屏幕上了)
CLOSE_WAIT_S = 1.0
WATCH_S = 1.2            # 做完再盯多久:App 常晚几百毫秒才跑到最前面、菜单也可能这时才弹
ACT_SLACK_S = 0.3        # 自己发的右键也可能算成「刚有动静」,这么久以内的不当成用户的
RDOWN, RUP = 3, 4

NO_MENU = "发了右键,没看到菜单;先 see 看一眼,别再重复右键"
BUSY = "没右键:菜单一弹出来会抢走键盘,用户正在打字。等用户停手再来"
NOT_HERE = "按位置右键只用在电脑上的普通 App 里(镜像、模拟器不行;网页和有编号的控件请给 target)"
LISTED = "右键菜单里有:{names}。菜单已经关掉了;要点哪一项,用同一个位置再来一次,menu_item 写那一项的名字"
MISSING = "没点:右键菜单里没有「{want}」。菜单里有:{names}。菜单已经关掉了"
MANY = "没点:右键菜单里叫「{want}」的不止一项。菜单里有:{names}。菜单已经关掉了"
UNREAD = "右键菜单出来了,但认不出上面的字,已经关掉了"
PICKED = "点了右键菜单里的「{name}」,菜单收起来了,做没做成要先 see 看结果"
STUCK = "。🔴 菜单没关掉,请用户按一下 Esc"
NOT_CLOSED = "点了右键菜单里的「{name}」,但菜单没收起来,可能没点上;菜单已经关掉了,先 see 再决定"
NOT_CLOSED_STUCK = "点了右键菜单里的「{name}」,但菜单没收起来,可能没点上"
USER_MOVED = "没点:菜单出来以后用户在用键盘或鼠标,点下去会搅在一起。菜单已经关掉了,等用户停手再来"
USER_MOVED_STUCK = "没点:菜单出来以后用户在用键盘或鼠标,点下去会搅在一起"

_SAME = str.maketrans({"撒": "撤"})      # 认字常把「撤回」认成「撒回」


def norm(s):
    return "".join(c for c in str(s) if c.isalnum()).lower().translate(_SAME)


def clean(s):
    """菜单项前面的小图标常被认成一个字(「L Recall」「→ Forward…」)→ 去掉。汉字只去像图标的那几个:「不 再提醒」去掉「不」意思就反了。"""
    return re.sub(r"^\s*(?:[^\w\s]+|[A-Za-z_口回日曰田凸凹品]|\d(?!\s+(?:小时|分钟|秒|天|周|个|月|年)))\s+(?=\S{2})", "", str(s)).strip()


def match(items, want):
    """菜单里哪几项叫 want。先认整个名字一样的;没有再认去掉图标字以后一样的。"""
    w = norm(want)
    if not w:
        return []
    return [i for i in items if norm(i["text"]) == w] or [i for i in items if norm(clean(i["text"])) == w]


def _front():
    from seeu_lib import mac_input as mi
    return mi.frontmost_name() or ""


def _app_name(pid):
    from AppKit import NSRunningApplication
    a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return str(a.localizedName() or "") if a else ""


def _busy():
    """用户最近 IDLE_S 秒动过键鼠没有(自己和别的 SeeU 任务发的不算)。"""
    from seeu_lib import input_guard as ig
    return ig.user_active(IDLE_S)[0]


def _mine():
    """刚发完自己的点击 / 按键:记一笔,别的任务不会当成用户在动。"""
    try:
        from seeu_lib import input_guard as ig
        ig.note_injected()
    except Exception:   # noqa: BLE001
        pass


def _user_since(t, keys=True):
    """从 t 到现在,用户按过键盘或点过鼠标没有(只是挪一下鼠标不算)。keys=False:只看点鼠标。"""
    import Quartz as Q
    s = min(Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, k)
            for k in (Q.kCGEventLeftMouseDown, Q.kCGEventRightMouseDown) + ((Q.kCGEventKeyDown,) if keys else ()))
    return time.time() - s > t + ACT_SLACK_S


def _wins(pid):
    import Quartz as Q
    out = {}
    for w in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, 0) or []:
        if int(w.get("kCGWindowOwnerPID", -1)) == pid:
            b = w["kCGWindowBounds"]
            out[int(w["kCGWindowNumber"])] = dict(layer=int(w.get("kCGWindowLayer", 0)), x=b["X"], y=b["Y"], w=b["Width"], h=b["Height"])
    return out


def _menu_win(pid, before):
    """右键以后多出来的、浮在上面的窗口(菜单)→ (窗口号, 位置);没有回 None。"""
    for n, w in _wins(pid).items():
        if n not in before and w["layer"] > 0 and w["w"] >= 40 and w["h"] >= 20:
            return n, w
    return None


def _post(kind, pid, wid, win_xy, x, y):
    from seeu import bgclick as bg
    grp = int(time.time() * 1000) & 0x7FFFFFFF
    wx, wy = x - win_xy[0], y - win_xy[1]
    bg._post(bg.MOVED, pid, wid, x, y, wx, wy, 0, grp, False)
    time.sleep(0.02)
    bg._post(kind[0], pid, wid, x, y, wx, wy, 1, grp, False)
    try:
        time.sleep(0.05)
    finally:
        bg._post(kind[1], pid, wid, x, y, wx, wy, 1, grp, False)


def _read(wid, w):
    """截菜单窗口认字 → [{text, x, y}](屏幕坐标)。"""
    import subprocess
    from PIL import Image
    from seeu_lib import ocr
    fd, p = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        subprocess.run(["screencapture", "-x", "-o", "-l", str(wid), p], timeout=5, check=False)
        with Image.open(p) as im:
            W, H = im.size
        return [dict(text=str(e["text"]).strip(), x=w["x"] + w["w"] * e["x"] / W, y=w["y"] + w["h"] * e["y"] / H) for e in ocr.ocr(p)]
    except (Exception, SystemExit):   # noqa: BLE001 —— seeu_lib.ocr 认不出会 SystemExit
        return []
    finally:
        os.remove(p)


def _gone(pid, wid):
    t0 = time.time()
    while time.time() - t0 < CLOSE_WAIT_S:
        if wid not in _wins(pid):
            return True
        time.sleep(0.1)
    return wid not in _wins(pid)


def _close(pid, wid):
    from seeu import bgkey
    for _ in range(2):
        if wid not in _wins(pid):            # 已经没了(用户自己点掉了):别再按,Esc 会落进 App 的主窗口
            return True
        try:
            bgkey.press(pid, "escape")
        except Exception:   # noqa: BLE001
            pass
        if _gone(pid, wid):
            return True
    return False


def _give_back(was, app_now):
    """菜单把 App 带到了最前面 → 切回原来的。用户自己换到了别的 App 就不动。"""
    import subprocess
    if was and was != app_now and _front() == app_now:
        try:                                   # 菜单把它带到了前面 → 悬浮标说一声(切回之前)
            from seeu import act
            act.jump_notice(app_now)
        except Exception:   # noqa: BLE001
            pass
        try:
            subprocess.run(["osascript", "-e", "on run a", "-e", "tell application (item 1 of a) to activate", "-e", "end run", was],
                           timeout=5, capture_output=True, check=False)
        except Exception:   # noqa: BLE001
            pass


def run(app, x, y, item=None):
    """在 App 的屏幕点 (x, y) 后台右键;item = 要点的菜单项名字。→ SeeU 的结果(menu = 菜单上的字)。"""
    from seeu import act, bgclick as bg, safety

    def res(outcome, reason=None, **kw):
        r = dict(outcome=outcome, route="后台右键", tried=[("后台右键", outcome)], png=None, xy=(round(x), round(y)), **kw)
        if reason:
            r["reason"] = reason
        return r
    if item:
        try:
            safety.check_menu([item])
        except safety.Refused as ex:
            return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex))
        if act.PASTE_MENU.search(str(item)):           # 密码框、验证码框、内置终端里不粘贴(跟 ⌘V、点「粘贴」按钮一样)
            ref = act.paste_block(app, (x, y))
            if ref:
                return ref
    t0 = time.time()
    while _busy():
        if time.time() - t0 > IDLE_WAIT_S:
            return dict(outcome="refused", route=None, tried=[], png=None, code="user_busy", reason=BUSY)
        time.sleep(0.3)
    pid, wid, xy = bg._prepare(app, x, y, False)      # 里面已过安全底线
    before, was = set(_wins(pid)), _front()
    m, t1, seen = None, time.time(), False        # seen:菜单已经处理过(关过、或点完自己收了),收尾不用再关

    def shut():
        nonlocal seen
        seen = True
        return _close(pid, m[0])
    try:
        _post((RDOWN, RUP), pid, wid, xy, x, y)
        _mine()
        t1 = time.time()
        t0 = time.time()
        while m is None and time.time() - t0 < MENU_WAIT_S:
            time.sleep(0.1)
            m = _menu_win(pid, before)
        if m is None:
            return res("ineffective", NO_MENU)
        time.sleep(0.15)                                # 等菜单画完
        its = _read(*m)
        names = [clean(i["text"]) for i in its]
        shown = " / ".join(names[:30])
        hit = match(its, item) if item else []
        if len(hit) != 1:
            done = shut()

            def say(t):                                 # 没关掉就别又说「已经关掉了」
                return t if done else t.replace("。菜单已经关掉了;", "。").replace("。菜单已经关掉了", "").replace(",已经关掉了", "") + STUCK
            if not names:
                return res("ineffective", say(UNREAD), menu=[])
            if not item:
                return res("delivered", note=say(LISTED.format(names=shown)), menu=names)
            return res("ineffective", say((MANY if hit else MISSING).format(want=item, names=shown)), code="not_found", menu=names)
        try:
            safety.check_menu([hit[0]["text"], clean(hit[0]["text"])])
        except safety.Refused as ex:
            return dict(outcome="refused", route=None, tried=[], png=None, reason=str(ex) + ("" if shut() else STUCK))
        if act.PASTE_MENU.search(hit[0]["text"]) or act.PASTE_MENU.search(str(item)):      # 右键把光标带过去了,再看一次
            ref = act.paste_block(app)
            if ref:
                return dict(ref, reason=ref["reason"] + ("" if shut() else STUCK))
        if _user_since(t1):
            done = shut()
            return dict(outcome="refused", route=None, tried=[], png=None, code="user_busy", reason=USER_MOVED if done else USER_MOVED_STUCK + STUCK)
        _post((bg.LDOWN, bg.LUP), pid, m[0], (m[1]["x"], m[1]["y"]), hit[0]["x"], hit[0]["y"])
        _mine()
        t1 = time.time()
        name = clean(hit[0]["text"])
        if not _gone(pid, m[0]):
            return res("unverified", NOT_CLOSED.format(name=name) if shut() else NOT_CLOSED_STUCK.format(name=name) + STUCK, menu=names)
        seen = True
        return res("unverified", PICKED.format(name=name), menu=names)
    finally:
        _tidy(pid, before, was, None if seen or m is None else m[0], t1, m is None)


def _tidy(pid, before, was, left, t, look):
    """收尾(中途出错也走):没关的菜单关掉;再盯 WATCH_S 秒 —— App 晚一步跑到最前面就切回原来的(用户自己点过去的不动)。
    look = 一直没等到菜单:菜单这时才弹就关掉。点过菜单项以后不找:新冒出来的多半是 App 的确认框,不能替用户关。"""
    try:
        if left is not None and left in _wins(pid):
            _close(pid, left)
        me, backs, t0 = _app_name(pid), 0, time.time()
        while time.time() - t0 < WATCH_S:
            if me and me != was and backs < 2 and _front() == me and not _user_since(t, keys=False):
                _give_back(was, me)
                backs += 1
            late = _menu_win(pid, before) if look else None
            if late:
                before = before | {late[0]}
                _close(pid, late[0])
            time.sleep(0.1)
    except Exception:   # noqa: BLE001 —— 收尾出错别盖掉前面的结果
        pass
