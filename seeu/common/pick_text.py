"""在输入框里选中其中一段字:三个系统共用的「找是哪一段」和给 AI 的话(纯标准库)。
各系统自己的 act.select_text 负责读字、设选区、读回核对;都在后台做,不借鼠标。"""

ROUTE = "控件选字"

NO_TEXT = "没写要选哪段字(select_text 是空的)"
NOT_FOUND = "框里没有这段字(要一字不差,包括空格和标点);先看一眼(see)再试"
MANY = "框里这段字有 {n} 处,没说选哪一处:带上 nth(从 1 数起),或多写几个字让它只有一处"
NO_NTH = "框里这段字只有 {n} 处,nth 写大了"
BAD_NTH = "nth 要写 1、2、3 这样的数字"
NOT_FIELD = "这一项不是能选字的输入框;target 要写输入框的编号"
NO_READ = "读不到这个框里的字,后台选不了其中一段。这一步请用户自己选,或按快捷键全选"
NO_TAKE = "这个程序没接受后台选中(读回来没选上),没有借鼠标。这一步请用户自己选,或按快捷键全选"
NO_WEB = "选一段字只能用在程序里的输入框,网页里不行"
DONE = "选中了。接着打字会替换这段,快捷键会作用在这段上;下一步打字 / 按键都别带 target(再点一下框,选中就没了);要是那一步没做成、叫你带 target 重来,先重新选一次这段"
NO_FOCUS = "选中了,但没核实到键盘焦点在这个框里,接着打字或按键可能落到别处;先看一眼(see)再继续"

NO_CONTENT = "设了选区,但读不回选中的是哪几个字,可能没选准;先看一眼(see)再继续"
NO_WRITE = "这个程序的输入框不收后台改字,选中了接着打字也替换不了,没做。这一步请用户自己来"
CHANGED = "选到一半框里的字变了(可能用户在改),这段没选准;先看一眼(see)再重新选"
OTHER_FIELD = "刚选中的那段字在另一个框里,键盘焦点不在那儿,按下去会落到别处,没按。要删掉这段用退格或删除键,要替换就直接打字"
BAD_ARGS = "参数不全:select 要写输入框的编号(或名字)和要选的字,有好几处再加第几处"
DELETED_UNSURE = "让程序删掉了刚选中的那段字(没借键盘),但没核对上字数;先看一眼(see),别再按一次"
PICK_LOST = "之前选中的那段字已经不在了(可能点过别处),键盘焦点也不在那个框里,没按;先重新选中或点一下要操作的框"
DELETED = "删掉了刚选中的那段字(没借键盘)"

# 三个系统的英文对照(加进 reason_en.PHRASES)
PHRASES = [
    (NO_TEXT, "select_text is empty: write the exact text to select"),
    (NOT_FOUND, "that text isn't in the field (it must match exactly, including spaces and punctuation); look (see) and try again"),
    ("框里这段字有 ", "that text appears "),
    (" 处,没说选哪一处:带上 nth(从 1 数起),或多写几个字让它只有一处",
     " times in the field: pass nth (counting from 1), or include more of the surrounding text so it matches only once"),
    ("框里这段字只有 ", "number of times that text appears in the field: "),
    (" 处,nth 写大了", "; nth is larger than that"),
    (BAD_NTH, "nth must be a number such as 1, 2 or 3"),
    (NOT_FIELD, "this item isn't a text field; target must be the number of a text field"),
    (NO_READ, "the text in this field can't be read, so part of it can't be selected in the background. Ask the user to select it, or select everything with the keyboard shortcut"),
    (NO_TAKE, "the app didn't accept the background selection (reading it back shows it isn't selected); the mouse was not borrowed. Ask the user to select it, or select everything with the keyboard shortcut"),
    (NO_WEB, "selecting part of the text only works in an app's text fields, not on web pages"),
    (DONE, "selected. Typing now replaces it and shortcuts apply to it; leave out target in the next type / press step (clicking the field again drops the selection); if that step isn't done and you are told to retry with target, select this text again first"),
    (NO_FOCUS, "selected, but the keyboard focus couldn't be confirmed in this field, so typing or pressing keys may land elsewhere; look (see) before going on"),
    (NO_CONTENT, "the selection was set, but which characters are selected couldn't be read back, so it may be off; look (see) before going on"),
    (NO_WRITE, "this app's text fields don't accept background edits, so selecting wouldn't let you replace the text; nothing was done. Ask the user to do this step"),
    (CHANGED, "the text in the field changed while selecting (the user may be editing), so the selection isn't right; look (see) and select again"),
    (OTHER_FIELD, "the text you just selected is in another field and the keyboard focus isn't there, so the key would land elsewhere; not pressed. To remove that text press backspace or delete; to replace it just type"),
    (BAD_ARGS, "missing argument: select needs the field (number or name) and the text to select, plus which match if there are several"),
    (DELETED_UNSURE, "asked the app to remove the text that was just selected (the keyboard was not borrowed), but the length couldn't be confirmed; look (see) first, don't press it again"),
    (PICK_LOST, "the text selected earlier is no longer selected (something else may have been clicked) and the keyboard focus isn't in that field; not pressed. Select it again or tap the field you want first"),
    (DELETED, "removed the text that was just selected (the keyboard was not borrowed)"),
    ("error:没选上", "error: not selected"),
    (ROUTE, "select text"),
]


class Pick(Exception):
    """没法选:说明原因(给 AI 看的话)。"""

    def __init__(self, why, code):
        super().__init__(why)
        self.code = code


def readable(value):
    """读到的真是框里的字吗。VS Code 的编辑区没开读屏模式时只给一句提示,不是正文。"""
    return isinstance(value, str) and bool(value) and "editor is not accessible" not in value


def _flat(value):
    """把 \\r\\n、\\r 都当成一个 \\n;返回 (拉平后的字, 每个字在原文里的起点, 末尾再加一个总长)。"""
    out, at, i = [], [], 0
    while i < len(value):
        at.append(i)
        if value[i] == "\r":
            out.append("\n")
            i += 2 if value[i + 1:i + 2] == "\n" else 1
        else:
            out.append(value[i])
            i += 1
    at.append(len(value))
    return "".join(out), at


def locate(value, text, nth=None):
    """text 在 value 里的位置 → (起点, 终点)(value 原文里的下标,含头不含尾)。
    不止一处又没说第几处、找不到、数字不对 → 抛 Pick。换行不分写法。"""
    want = _flat(str(text or ""))[0]
    if not want:
        raise Pick(NO_TEXT, "bad_args")
    k = None
    if nth not in (None, ""):
        try:
            k = int(nth)
        except (TypeError, ValueError, OverflowError):
            raise Pick(BAD_NTH, "bad_args")
        if k < 1 or isinstance(nth, bool) or (isinstance(nth, float) and nth != k):
            raise Pick(BAD_NTH, "bad_args")
    flat, at = _flat(value)
    hits, p = [], flat.find(want)
    while p >= 0:
        hits.append(p)
        p = flat.find(want, p + len(want))
    if not hits:
        raise Pick(NOT_FOUND, "not_found")
    if k is None and len(hits) > 1:
        raise Pick(MANY.format(n=len(hits)), "ambiguous")
    if k is not None and k > len(hits):
        raise Pick(NO_NTH.format(n=len(hits)), "not_found")
    s = hits[(k or 1) - 1]
    return at[s], at[s + len(want)]


def failed(why, code=None, touched=False):
    """touched:已经动过那个框的焦点 / 选区才失败的 → 记成「出错」,调度就知道焦点被动过(别的任务接着打字会先核对)。"""
    r = dict(outcome="failed", route=ROUTE, tried=[(ROUTE, "error:没选上" if touched else "failed")], png=None, reason=why)
    if code:
        r["code"] = code
    return r


def same(a, b):
    """两段字一样吗(换行写法不算差别)。"""
    return isinstance(a, str) and _flat(a)[0] == _flat(b)[0]


def done(focused, xy=None, note=None):
    """选区已经读回核对过。focused:核实到键盘焦点就在这个框里。"""
    oc = "delivered" if focused and not note else "unverified"
    r = dict(outcome=oc, route=ROUTE, tried=[(ROUTE, oc)], png=None, note=note or (DONE if focused else NO_FOCUS))
    if xy:
        r["xy"] = (round(xy[0]), round(xy[1]))
    return r
