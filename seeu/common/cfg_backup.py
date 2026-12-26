# -*- coding: utf-8 -*-
"""接入 / 移除别家 AI 客户端时留的设置备份:移除成功后只留最近一份(三个系统共用,纯标准库)。

备份是整份设置,里面可能有别的工具的密钥;原来一直攒着不删。只认 SeeU 自己起的文件名
(<哪家>[-移除前 / -before-remove / _before_remove]-月日-时分秒.后缀),别的文件一律不碰。"""
import os
import re

SAME_RUN_S = 120       # 同一次移除里备份了好几份设置(一家装了两种):都算最近的


def _mine(folder, key):
    pat = re.compile(re.escape(key) + r"(?:-移除前|-before-remove|_before_remove)?-\d{4}-\d{6}(?:\.\w+)?")
    out = []
    for n in os.listdir(folder):
        p = os.path.join(folder, n)
        if pat.fullmatch(n) and os.path.isfile(p) and not os.path.islink(p):
            out.append((os.stat(p).st_ctime, n, p))      # 复制时修改时间照抄原文件,要看 ctime
    return sorted(out)


def keep_latest(folder, key):
    """删掉 key 这一家较早的备份。返回 (删了几份, 留下的最近一份的路径或 None)。出错不抛:清理不能拖累移除。"""
    try:
        fs = _mine(folder, key)
    except OSError:
        return 0, None
    if not fs:
        return 0, None
    newest, n = fs[-1], 0
    for ct, _, p in fs[:-1]:
        if newest[0] - ct <= SAME_RUN_S:
            continue
        try:
            os.remove(p)
            n += 1
        except OSError:
            pass
    return n, newest[2]


def said(n, kept):
    """给用户看的一句(中文, 英文);没有备份 → None。"""
    if not kept:
        return None
    zh = f"· 设置备份只留最近一份 → {kept}" + (f"(更早的 {n} 份已删)" if n else "") + "。里面可能有别的工具的密钥,用不着就删掉"
    en = (f"· Only the latest config backup is kept → {kept}" + (f" ({n} older deleted)" if n else "")
          + ". It may contain other tools' keys; delete it if you don't need it")
    return zh, en
