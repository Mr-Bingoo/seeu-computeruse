# -*- coding: utf-8 -*-
"""Mac 上几个「跑个系统命令问一下」的小工具(cdp / stealth / evidence / web.aejs 共用)。

超时秒数、认哪些出错,都由各处作为参数传进来,这里不替它们统一。只用标准库(别的系统上能 import,但只有 Mac 会调)。
"""
import subprocess


def osa(s, timeout):
    """跑一句 AppleScript,返回输出(去掉首尾空白);超时返回空串(不往外抛)。"""
    try:
        return subprocess.run(["osascript", "-e", s], capture_output=True, text=True, timeout=timeout).stdout.strip()
    except subprocess.TimeoutExpired:
        return ""


def pgrep(app, timeout, quiet=False, os_error=False):
    """有没有名字正好是 app 的进程(pgrep -x)。超时当没有。
    quiet:用 -xq 且不收输出(原来有一处这么写)。os_error:pgrep 自己跑不起来(OSError)时当没有;不给就照旧往外抛。"""
    try:
        if quiet:
            return subprocess.run(["pgrep", "-xq", app], timeout=timeout).returncode == 0
        return subprocess.run(["pgrep", "-x", app], capture_output=True, timeout=timeout).returncode == 0
    except subprocess.TimeoutExpired:
        return False
    except OSError:
        if os_error:
            return False
        raise
