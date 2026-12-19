# -*- coding: utf-8 -*-
"""「现在是不是英文界面」的统一问法,Windows / Linux 各模块共用(win/lang、win/floatwin、win/doctor、win/cursor、linux/lang、两份 MCP 服务)。
问 seeu.i18n.lang()(它认环境变量 SEEU_LANG、设置里的「语言」、系统语言,2 秒才读一次设置),问不到就按中文。
Mac 那边直接用 seeu.i18n,不经过这里。只用标准库;seeu.i18n 在函数里才 import。
"""


def lang():
    """'zh' | 'en';问不到按 'zh'。"""
    try:
        from seeu.i18n import lang as _lang
        return _lang()
    except Exception:   # noqa: BLE001
        return "zh"


def is_en():
    """现在是不是英文界面;问不到按中文。测试可设 SEEU_LANG=zh|en。"""
    try:
        from seeu.i18n import lang as _lang
        return _lang() == "en"
    except Exception:   # noqa: BLE001
        return False
