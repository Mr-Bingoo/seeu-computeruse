# -*- coding: utf-8 -*-
"""SeeU(实验中):后台把键盘事件直接投给目标进程 —— 不抢前台、不影响用户正在打的字。

做法照开源 Cua(libs/cua-driver/rust/crates/platform-macos/src/input/keyboard.rs):
  - 键盘事件经 SLEventPostToPid 投递,默认附"事件认证"(auth);
  - 文字两种发法:unicode = 键码 0 + 直接带文字(普通 App);physical = 按美式键盘的物理键码 + Shift
    (Cua 对"屏幕共享"这种转发输入的程序就这么做;iPhone 镜像也是转发输入,预计要走这条)。
🔴 私有接口只当加速层,失效退回真键盘(激活窗口 + 让路)。中文走不了物理键,用剪贴板粘贴。
"""
import time

import Quartz

from seeu import bgclick as bg
from seeu import apps as _apps     # App 名单集中在一处

# 美式键盘虚拟键码
KEYCODE = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12,
    "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23,
    "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34,
    "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46,
    ".": 47, "`": 50, "return": 36, "tab": 48, "space": 49, "delete": 51, "escape": 53,
    "left": 123, "right": 124, "down": 125, "up": 126,
    # Codex 按 end 报「不认识的键」→ 只好全选重打;补上常用导航/编辑键和 F 键,外加几个常见别名
    "home": 115, "end": 119, "pageup": 116, "pagedown": 121, "forwarddelete": 117,
    "enter": 36, "esc": 53, "backspace": 51,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101,
    "f10": 109, "f11": 103, "f12": 111,
}
SHIFTED = {'!': '1', '@': '2', '#': '3', '$': '4', '%': '5', '^': '6', '&': '7', '*': '8', '(': '9', ')': '0',
           '_': '-', '+': '=', '{': '[', '}': ']', '|': '\\', ':': ';', '"': "'", '<': ',', '>': '.', '?': '/',
           '~': '`'}
SHIFT_CODE = 56
FLAG = {"cmd": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift,
        "alt": Quartz.kCGEventFlagMaskAlternate, "ctrl": Quartz.kCGEventFlagMaskControl}
GAP = 0.012


def available():
    """私有投递接口(SLEventPostToPid)能不能用。act._front_type 拿它决定走私有接口还是系统键盘事件。"""
    try:
        return bool(getattr(bg, "SLEventPostToPid", None))
    except Exception:
        return False


def _send(pid, ev, auth):
    if bg._dry("后台按键", pid):       # 试运行开关,见 bgclick.dry_run
        return
    p = ev.__c_void_p__().value
    if auth:
        bg._attach_auth(p, pid)
    bg.SLEventPostToPid(pid, p)


def _key(pid, code, down, flags=0, auth=True, text=None, flags_changed=False):
    src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    ev = Quartz.CGEventCreateKeyboardEvent(src, code, down)
    if flags_changed:
        Quartz.CGEventSetType(ev, Quartz.kCGEventFlagsChanged)
    if text is not None:
        # 长度按 UTF-16 单位数(emoji、生僻字一个字占 2 个单位,原来按 len 只发了前一半)
        Quartz.CGEventKeyboardSetUnicodeString(ev, len(text.encode("utf-16-le")) // 2, text)
    Quartz.CGEventSetFlags(ev, flags)  # 一律覆盖,别继承用户真按着的修饰键
    _send(pid, ev, auth)


MOD_CODE = {"cmd": 55, "shift": 56, "alt": 58, "ctrl": 59}
MOD_ALIAS = {"command": "cmd", "meta": "cmd", "super": "cmd", "win": "cmd", "option": "alt", "opt": "alt",
             "control": "ctrl", "ctl": "ctrl"}       # 常见别名(跟 safety.MOD_ALIAS 同一套)


def _safety(pid, key=None, mods=(), text=None):
    """安全底线硬拦(seeu/safety.py):目标程序、危险快捷键、危险打字内容。
    安全模块载不进来 → 拒绝(原来是跳过检查直接放行)。"""
    try:
        from seeu import safety
    except ImportError as ex:
        raise bg._no_safety(ex)
    safety.check_pid(pid)
    if key is not None:
        safety.check_keys(key, mods)
    if text is not None:
        safety.check_text(text, pid=pid)     # sudo 那条按目标 App 能不能执行命令判断


def _called_out(pid):
    """隐身浏览器被叫出来过 → 抛 bgclick.CalledOut,不发(见 bgclick.CALLED_OUT)。"""
    bg.check_called_out(pid)


_waked = {}          # {火狐 pid: 上次垫成的时刻}
WAKE_OFF = (80, 60)    # 垫在窗口左上角外面这么远:紧贴角落会碰到「拖角改大小」那一小块(见 apps.PRIME_APPS 的注)
WAKE_KEEP_S = 1.0      # 连着按键、打字时不重复垫


def _wake(pid):
    """真火狐:用户切走过别的窗口以后,火狐在后台不收键(辅助功能说焦点在网页里,键还是全丢;Chrome 没这毛病,Safari 见 revive_safari)。
    先发「窗口得到焦点」、再在窗口外面远处垫一下,键就收了:不切前台、不动真鼠标、网页里的光标不动。
    只发焦点记录、只挪不按都没用(已排除)。用户正用着火狐(在最前面)不垫。垫不成照旧按。"""
    try:
        if not _bundle_of(pid).startswith("org.mozilla."):
            return False
        if time.time() - _waked.get(pid, 0) < WAKE_KEEP_S or _front_pid() == pid:
            return False
        w = _key_window(pid)
        if not w or not bg._wait_mouse_up():
            return False
        _pad(pid, *w)
        _waked[pid] = time.time()        # 真垫成了才算:用户中途切走窗口,最多 1 秒后再按键又会重新垫
        return True
    except Exception:   # noqa: BLE001 —— 垫一下只是帮忙,垫不成照旧按键
        return False


def _pad(pid, wid, x, y):
    """给这个窗口发「得到焦点」,再在它左上角外面远处垫一下。"""
    bg.focus_without_raise(pid, wid)
    time.sleep(0.03)
    dx, dy = WAKE_OFF
    group = int(time.time() * 1000) & 0x7FFFFFFF
    at = (pid, wid, x - dx, y - dy, -dx, -dy)
    bg._post(bg.MOVED, *at, 0, group, False)
    time.sleep(0.02)
    try:
        bg._post(bg.LDOWN, *at, 1, group, False)
        time.sleep(0.05)
    finally:
        bg._post(bg.LUP, *at, 1, group, False)
    time.sleep(0.1)


AX_NO_VALUE = -25212       # 辅助功能:问到了,就是没有值(超时、没权限是别的号)


def _safari_lost(pid):
    """Safari 开着窗口却说没有当前窗口 = 后台按键会全丢(后台点过、关掉那个窗口再新开就会这样)。超时、读不出算没有。"""
    try:
        from seeu import ax
        return ax._AX["AXUIElementCopyAttributeValue"](ax.app_element(int(pid))[0], "AXFocusedWindow", None)[0] == AX_NO_VALUE
    except Exception:   # noqa: BLE001
        return False


REVIVE_WAIT_S = 0.6        # 垫完等 Safari 报出当前窗口的上限


def revive_safari(pid, wid, key=None, mods=()):
    """Safari 不收键了(见 _safari_lost)→ 给要操作的那个窗口 wid 垫一下,让它重新收键;垫了回 True。key = 接着要按的键,None = 要打字。
    🔴 要在查密码框、查焦点之前调:没收键时焦点读不出,垫完才读得到;已经查过的网站名单、浏览器自己的按钮在这里重查一遍。
    垫完当前窗口不是 wid、光标不在网页里(打字时)→ 抛 AXRetry;名单不让、会按到浏览器自己的按钮 → 抛 AXRefused。
    用户正用着 Safari(在最前面)、按着鼠标不放 → 不垫。"""
    try:
        if _bundle_of(pid) != "com.apple.Safari" or _front_pid() == pid or not _safari_lost(pid):
            return False
        w = next((c for c in bg.window_candidates("Safari") if c["id"] == wid and c["pid"] == pid), None)
        if not w or not bg._wait_mouse_up() or _front_pid() == pid:      # 等松手的时候用户可能点回了 Safari
            return False
        _pad(pid, wid, w["x"], w["y"])
    except Exception:   # noqa: BLE001 —— 垫之前出错:照旧按
        return False
    from seeu import act, ax, web
    end = time.monotonic() + REVIVE_WAIT_S
    while _safari_lost(pid) and time.monotonic() < end:
        time.sleep(0.05)
    if _safari_lost(pid):
        raise ax.AXRetry(web.SAFARI_DEAF, "failed", "no_reply")
    if not bg._safari_has_focus(pid, wid):
        raise ax.AXRetry(web.WEB_KEYS_MANY_WINDOWS, "failed", "many_windows")
    if key is None and act._focus_in_webarea("Safari") is False:
        raise ax.AXRetry(web.WEB_KEYS_NOT_IN_PAGE, "failed", "focus_not_in_page")
    blk = act._browser_allow_block("Safari", key, mods)
    why = blk["reason"] if blk else None
    if not why and key is not None:
        from seeu import safety
        nk = safety.norm_key(key)
        why = act._browser_ui_why("Safari", nk) if nk in act.ACTIVATE_KEYS else None
    if why:
        raise ax.AXRefused(why)
    return True


def _front_pid():
    from seeu_lib import input_guard as ig       # 它会先收一下系统通知:直接问 NSWorkspace 会拿到旧的
    return (ig.frontmost_app() or {}).get("pid")


def _key_window(pid):
    """这个程序收键的那个窗口:(窗口号, x, y)。开着几个时按辅助功能说的「当前窗口」认,认不出就不垫。"""
    ws = [w for w in bg.window_candidates(_app_of(pid)) if w["pid"] == pid and w["name"]]
    if len(ws) > 1:
        from seeu import ax
        el = ax.app_element(_app_of(pid))[0]
        fw = ax.attr(el, "AXFocusedWindow") or ax.attr(el, "AXMainWindow")
        f = ax.frame(fw) if fw is not None else None
        ws = [w for w in ws if f and (w["x"], w["y"], w["w"], w["h"]) == tuple(int(v) for v in f)]
        if len(ws) > 1:                  # 位置大小全一样(都最大化):再比标题;还分不出就不垫,免得键进了另一个窗口
            t = str(ax.attr(fw, "AXTitle") or "")
            ws = [w for w in ws if w["name"] == t]
    return (ws[0]["id"], ws[0]["x"], ws[0]["y"]) if len(ws) == 1 else None


def _set_step(step):
    """step= 参数:同 bgclick.set_step。"""
    if step:
        bg.set_step(step)


def one_newline(text):
    """\r\n、单独的 \r 都并成 \n。"""
    return str(text).replace("\r\n", "\n").replace("\r", "\n")


def press(pid, key, mods=(), auth=True, step=None):
    """按一个键(可带 cmd/shift/alt/ctrl)。step = 这一步在做什么(浏览器卡片上写,同 bgclick.set_step)。
    🔴 修饰键要先单独发"按下"(flagsChanged)、最后发"松开",只把标记挂在字母上的话,
    iPhone 镜像这类转发输入的程序不认 —— 后台 ⌘A 清框变成打了个 "a"(拼音输入法里挂着候选「啊 阿」)。"""
    # 发任何事件之前先把键名、修饰键全部认一遍。原来 mods 里写错一个(AI 常写 option / command),
    # 前面的修饰键已经「按下」、KeyError 又在 try 外面 → 永远不松开,目标程序以为 ⌘ 一直按着。别名一并收下。
    key = str(key)
    code = KEYCODE.get(key.lower())
    if code is None:
        raise ValueError(f"不认识的键:{key}")
    if isinstance(mods, str):
        mods = [mods]
    mods = [MOD_ALIAS.get(str(m).strip().lower(), str(m).strip().lower()) for m in (mods or ())]
    bad = [m for m in mods if m not in FLAG]
    if bad:
        raise ValueError(f"不认识的修饰键:{'、'.join(bad)}(只认 cmd / shift / alt / ctrl)")
    _called_out(pid)
    _safety(pid, key=key, mods=mods)
    _set_step(step)
    _watch(pid, "按键")
    _wake(pid)
    getattr(bg, "PENDING_TAP", {}).pop(pid, None)     # 按过键(Tab/方向键…)就不再自动重点,免得点回旧格子
    flags = 0
    held = []
    for m in mods:
        flags |= FLAG[m]
        _key(pid, MOD_CODE[m], True, flags, auth, flags_changed=True)
        held.append(m)
        time.sleep(GAP)
    try:
        _key(pid, code, True, flags, auth)
        time.sleep(GAP)
        _key(pid, code, False, flags, auth)
        time.sleep(GAP)
    finally:
        for m in reversed(held):           # 倒序松开,一定松,别让目标程序以为 ⌘ 还按着
            flags &= ~FLAG[m]
            _key(pid, MOD_CODE[m], False, flags, auth, flags_changed=True)
            time.sleep(GAP)


def _watch(pid, step):
    """浏览器上打字/按键时悬浮标卡片写这一步(镜像等不是浏览器的照旧不画)。"""
    bg.watch_pid(pid, step)


class FocusError(RuntimeError):
    """点了输入框但焦点没进去(浏览器),不往下打字。"""


FOCUS_JS = ("(function(){var a=document.activeElement;while(a&&a.shadowRoot&&a.shadowRoot.activeElement)a=a.shadowRoot.activeElement;"
            "return a&&(a.isContentEditable||/^(INPUT|TEXTAREA)$/.test(a.tagName))?'1':'0'})()")


def _focus_ok(app):
    """浏览器当前标签页的焦点在不在可输入的框里:True / False / None(问不到:开关没开、没授权等)。"""
    try:
        from seeu.web import aejs
        if not aejs.supported(app):
            return None
        return aejs.js(app, FOCUS_JS).strip() == "1"
    except Exception:
        return None


last_focus = None      # 最近一次核实结果:dict(ok, retried, note);没核实过是 None


def verify_focus(pid):
    """浏览器上刚 tap 过、这是第一次打字 → 核实焦点进了输入框;没进原地再点一次;还不行抛 FocusError。
    问不到(开关没开等)就照常打,last_focus 里记「没核实」。只核实一次(用掉就作废)。"""
    global last_focus
    pend = getattr(bg, "PENDING_TAP", {}).pop(pid, None)
    if not pend or time.time() - pend[3] > getattr(bg, "PENDING_TAP_S", 15.0):
        return
    app_name, sx, sy, _t = pend
    app = bg.split_target(app_name)[0]
    ok = _focus_ok(app)
    if ok is None:
        last_focus = dict(ok=None, retried=False, note="没核实(浏览器开关没开或没授权)")
        return
    if ok:
        last_focus = dict(ok=True, retried=False, note="")
        return
    bg.tap(app_name, sx, sy)                          # 原地再点一次
    bg.PENDING_TAP.pop(pid, None)
    time.sleep(0.4)
    if _focus_ok(app):
        last_focus = dict(ok=True, retried=True, note="第一下没点上,再点一次进了")
        return
    last_focus = dict(ok=False, retried=True, note="点了两次焦点都没进输入框")
    raise FocusError(f"卡在:往 {app} 打字前 原因:点了 ({sx:.0f},{sy:.0f}) 两次,光标都没进输入框,打下去会落空。"
                     f"怎么办:确认点的位置是输入框/表格格子;网页可能还没加载完,稍等再试")


# 有真键位、不用 Shift 的字符(数字、小写字母、部分符号):按真键位发,网页看到的 keyCode/code 才对(原来一律是 A 键)。
# 大写字母、要 Shift 的符号也走真键位 + Shift(隐身文字不变、网页看到的键和 Shift 都对;
# 百度输入法中/英两种状态下发都不会被切换)。🔴 iPhone 镜像没测过,照旧走键位 0 + 附带文字;中文照旧。
# 出问题把 SHIFT_REAL 改 False 就回到老做法。
_PLAIN = {ch: c for ch, c in KEYCODE.items() if len(ch) == 1 and not ch.isupper()}
SHIFT_REAL = True
SHIFT_SKIP_APPS = _apps.SHIFT_SKIP_APPS      # 名单在 seeu/apps.py


def _shifted_code(ch):
    """要 Shift 的 ASCII 字符 → 真键位;别的返回 None。"""
    if ch in SHIFTED:
        return KEYCODE[SHIFTED[ch]]
    if ch.isascii() and ch.isupper() and ch.lower() in KEYCODE:
        return KEYCODE[ch.lower()]
    return None


def _app_of(pid):
    try:
        from AppKit import NSRunningApplication
        a = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        return str(a.localizedName()) if a else ""
    except Exception:
        return ""


def _bundle_of(pid):
    try:
        from AppKit import NSRunningApplication
        a = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        return str(a.bundleIdentifier() or "") if a else ""
    except Exception:
        return ""


def _skip_shift(pid):
    """中文系统里镜像叫「iPhone镜像」,原来只比英文名,镜像里就走了没测过的「真键位 + Shift」。
    名字先归一(ax.canon_name),再比包名。"""
    name = _app_of(pid)
    try:
        from seeu import ax
        name = ax.canon_name(name) or name
    except Exception:
        pass
    return name in SHIFT_SKIP_APPS or _bundle_of(pid) == "com.apple.ScreenContinuity"


def _newline_mods(pid):
    """换行带的修饰键(见 seeu/newline.py):VS Code、Jupyter、表格类按单独的回车,别的按 Shift+回车。"""
    from seeu import newline
    return newline.mods(_bundle_of(pid), _app_of(pid))


TYPE_WAIT_USER_S = 3.0      # 后台打字前等用户停手的上限;到点照打,不卡流程
_MOD_MASK = 0x20000 | 0x40000 | 0x80000 | 0x100000   # Shift / Control / Option / Command 按着


def _wait_user_keys(limit=TYPE_WAIT_USER_S):
    """用户同时在 Mac 上打字,后台打的字没打进(撞车)。用户 0.5 秒内按过键、或正按着修饰键,
    就等一下;最多 limit 秒,到点照打。返回等了几秒。拿不到状态就不等。"""
    try:
        import Quartz
        from seeu_lib import input_guard as ig
    except Exception:
        return 0.0
    t0 = time.time()
    while time.time() - t0 < limit:
        busy = ig.user_typing()[0]
        mods = int(Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateHIDSystemState)) & _MOD_MASK
        if not busy and not mods:
            break
        time.sleep(0.1)
    return time.time() - t0


def type_unicode(pid, text, auth=True, step=None):
    """打字。step = 这一步在做什么(如「录入第 5 行」,浏览器卡片上写「正在录入第 5 行」;同 bgclick.set_step)。"""
    _safety(pid, text=text)
    _set_step(step)
    _watch(pid, "打字")
    verify_focus(pid)
    _wait_user_keys()
    _wake(pid)
    shift_ok = SHIFT_REAL and not _skip_shift(pid)
    nl = _newline_mods(pid)
    for ch in one_newline(text):
        _called_out(pid)       # 每个字前查一次:打到一半被叫出来也马上停(整组按下/松开不拆开)
        if ch == "\n":
            press(pid, "return", nl, auth=auth)     # VS Code / Jupyter / 表格按单独回车(见 seeu/newline.py)。换行按 Shift+回车,不按单独的回车 —— 微信 / Slack / Teams 这类「回车就发送」的框里,多行字原来第一行打完就发出去了;编辑器里 Shift+回车同样换行。\r\n、单独的 \r 先并成一个换行(原来 \r\n 按两下、空一行)
            continue
        sc = _shifted_code(ch) if shift_ok else None
        if sc is not None:
            fl = FLAG["shift"]
            _key(pid, SHIFT_CODE, True, fl, auth, flags_changed=True)
            time.sleep(GAP)
            _key(pid, sc, True, fl, auth, text=ch)
            time.sleep(GAP)
            _key(pid, sc, False, fl, auth, text=ch)
            time.sleep(GAP)
            _key(pid, SHIFT_CODE, False, 0, auth, flags_changed=True)
            time.sleep(GAP)
            continue
        # 🔴 Codex(网页做的输入框)空格走"键位 0 + 附带文字"会从空格起后面全丢,空格改用真空格键位 49
        code = 49 if ch == " " else _PLAIN.get(ch, 0)
        _key(pid, code, True, 0, auth, text=ch)
        time.sleep(GAP)
        _key(pid, code, False, 0, auth, text=ch)
        time.sleep(GAP)


def type_physical(pid, text, auth=True, step=None):
    """按物理键打 ASCII(美式键盘)。中文等打不了 → 抛错,让调用方改走粘贴。"""
    _safety(pid, text=text)
    _set_step(step)
    _watch(pid, "打字")
    verify_focus(pid)
    _wake(pid)
    nl = _newline_mods(pid)
    for ch in one_newline(text):
        _called_out(pid)       # 每个字前查一次:打到一半被叫出来也马上停(整组按下/松开不拆开)
        if ch == "\n":
            press(pid, "return", nl, auth=auth)     # 同 type_unicode,换行按 Shift+回车(VS Code / 表格按单独回车)
            continue
        if ch == " ":
            press(pid, "space", auth=auth)
            continue
        shift = ch.isupper() or ch in SHIFTED
        base = SHIFTED.get(ch, ch.lower())
        if base not in KEYCODE:
            raise ValueError(f"物理键打不了「{ch}」,改走粘贴")
        code = KEYCODE[base]
        fl = FLAG["shift"] if shift else 0
        if shift:
            _key(pid, SHIFT_CODE, True, fl, auth, flags_changed=True)
            time.sleep(GAP)
        _key(pid, code, True, fl, auth, text=ch)
        time.sleep(GAP)
        _key(pid, code, False, fl, auth, text=ch)
        time.sleep(GAP)
        if shift:
            _key(pid, SHIFT_CODE, False, 0, auth, flags_changed=True)
            time.sleep(GAP)


def type_to(app_name, text, enter=False, prime=None, check=None):
    """推荐入口:后台往 App 当前焦点输入框打字(中英文都行,走 unicode),可选最后回车。
    先聚焦 + 垫一下(同 bgclick.tap)。镜像:中英文、回车开 App 都通,前台不变。
    check(pid):聚焦之后、打字之前调一下,抛异常就不打(SeeU 用来核对焦点在不在指定窗口)。老调用不传,行为不变。"""
    g = bg.main_window(app_name)
    if not g:
        raise RuntimeError(f"找不到 {app_name} 的窗口")
    pid, wid, _xy = bg._prepare(app_name, g["x"] + g["w"] / 2, g["y"] + g["h"] / 2, prime, keys=True)
    revive_safari(pid, wid)      # 在下面的核对之前
    if check:
        _wait_user_keys()      # 等用户停手放在核对前面,免得核对完又等几秒、焦点已经换了(type_unicode 里那次通常马上过)
        check(pid)
    type_unicode(pid, text)
    if enter:
        time.sleep(0.3)
        press(pid, "return")
    return pid
