# -*- coding: utf-8 -*-
"""借真键盘打字前「字多先问」(v2.0.0,Mac / Windows / Linux 共用)。

「借用鼠标」= 开时,后台打字打不进会自动借真键盘打;字多时要占用户键盘很久(713 个字占过 55 秒),
所以超过 LONG_TYPE_CHARS 个字先停下、结果报 ask_user(code long_text),让 AI 问用户。
用户答过「仅此一次 / 自动使用」(allow_real=once / auto)或这一轮已选过自动使用,就不再问。
「借用鼠标」= 问我 / 关 时照各入口原来的规矩走,这里不管。只用标准库。
"""

LONG_TYPE_CHARS = 100
LONG_TYPE_CODE = "long_text"
ALLOW_WORDS = ("once", "仅此一次", "auto", "自动使用")

LONG_TYPE_REASON = ("后台打不进,要借用户的真键盘打,字超过 100 个(打字这段时间用户用不了键盘,100 个字约 8 秒),所以先问用户。"
                    "请问用户三选一:仅此一次 / 自动使用(这一轮都不再问)/ 拒绝;选前两个就带上 allow_real=once 或 auto 再做一次这一步,"
                    "拒绝就停手告诉用户卡在哪")
LONG_TYPE_REASON_EN = ("Background typing didn't go in, so SeeU would have to borrow the user's real keyboard, and the text is over "
                       "100 characters (the user can't use the keyboard meanwhile; 100 characters take about 8 seconds), so ask first. "
                       "Ask the user to choose: just this once / allow for this session / refuse; for the first two, repeat this step "
                       "with allow_real=once or auto; if they refuse, stop and tell them where you're stuck")


def long_type_ask(text, allow=None, session_auto=False):
    """要借真键盘打这段字之前:该不该先问用户(字超过 LONG_TYPE_CHARS 个,且这次 / 这一轮没答应过)。"""
    if len(str(text or "")) <= LONG_TYPE_CHARS:
        return False
    if str(allow or "").strip().lower() in ALLOW_WORDS:
        return False
    return not session_auto
