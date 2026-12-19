# -*- coding: utf-8 -*-
"""文件锁的两个基本动作:「试着拿一下」和「等到拿到或到点」。

用在四处:sched 的调度状态、isee 的 I See 设置、deps 的装库状态、act 的打字锁。
web/host.py 改允许名单的那把锁没用这里的:那个文件会被抄到别处单独运行,不能引 seeu 的模块。
这里只管拿和放;锁文件在哪、怎么打开、等多久、多久试一次、到点拿不到怎么办(报错 / 报忙 / 不加锁照做),各处照旧自己定。
锁的种类:有 fcntl 的系统(Mac / Linux)用 flock,Windows 用 msvcrt 锁文件第一个字节 —— 新旧版本的进程互相认得。
只用标准库。
"""
import os
import time


def lock_nb(fd, win=False):
    """试着拿锁,不等:拿到 True,被别人占着 False。win=True 走 msvcrt(Windows),否则 flock。"""
    try:
        if win:
            import msvcrt
            os.lseek(fd, 0, 0)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def unlock(fd, win=False):
    """放锁。出错(OSError)不吞,调用方自己决定要不要管。"""
    if win:
        import msvcrt
        os.lseek(fd, 0, 0)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


def wait(fd, wait_s, step, win=False, inclusive=False, t0=None, tm=time):
    """等锁:每隔 step 秒试一次,拿到返回 True;从 t0 算起超过 wait_s 秒还没拿到返回 False(硬上限,不无限等)。
    inclusive:到点那一下算不算超时(原来有一处写的是 >=,别处是 >,照原样留着)。
    t0:起算时间,不给就用现在。tm:取时间和睡觉用的模块(调用方传自己的 time,测试换掉它的时钟时这里跟着走)。"""
    if t0 is None:
        t0 = tm.time()
    while True:
        if lock_nb(fd, win):
            return True
        used = tm.time() - t0
        if (used >= wait_s) if inclusive else (used > wait_s):
            return False
        tm.sleep(step)
