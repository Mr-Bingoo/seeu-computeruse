"""借鼠标排队(开源版):同一时间只让一个 SeeU 借用系统鼠标键盘。

规则只留三条:一次一个;拿不到立刻返回(要等由调用方自己控制次数,有上限);持有方意外退出 / 超过 12 小时自动作废。
锁文件 ~/.seeu/locks/mouse.lock(JSON:pid、project、label、ts、epoch;调用方传了 device 才多一个 device 字段,
写的是借鼠标去点哪台设备,如 "iPhone Mirroring");测试时设 SEEU_LOCK_DIR=<临时目录>。
内部那把 flock 最多等 MUTEX_WAIT_S 秒,等不到按"拿不到"返回(结果里 mutex_timeout=True),不会永远卡住。
本模块不打印,返回结构化结果。
"""
import contextlib
import json
import os
import subprocess
import time

MAX_HOLD_HOURS = 12
MUTEX_WAIT_S = 8.0      # 内部 flock 的等待上限


class MutexTimeout(TimeoutError):
    """内部 flock 等满上限还拿不到。公开函数自己接住、按"拿不到"返回。"""


def lock_dir():
    return os.environ.get("SEEU_LOCK_DIR") or os.path.expanduser("~/.seeu/locks")


def lock_file():
    return os.path.join(lock_dir(), "mouse.lock")


@contextlib.contextmanager
def _mutex(timeout=None):
    """读-判断-写包在一把 flock 里(锁旁边的空文件,锁文件本身会被替换)。
    原来是阻塞 flock,别的进程卡死拿着不放就永远等 → 非阻塞重试,最多等 timeout 秒(默认 MUTEX_WAIT_S),
    等不到抛 MutexTimeout。"""
    import errno
    import fcntl
    os.makedirs(lock_dir(), exist_ok=True)
    fd = os.open(os.path.join(lock_dir(), ".mouse.flock"), os.O_RDWR | os.O_CREAT, 0o644)
    got = False
    try:
        limit = MUTEX_WAIT_S if timeout is None else float(timeout)
        deadline = time.monotonic() + limit
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
                break
            except OSError as e:
                if e.errno not in (errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES):
                    raise
            if time.monotonic() >= deadline:
                raise MutexTimeout(f"借鼠标排队的内部互斥等了 {limit:g} 秒还拿不到(可能有进程卡在里面)")
            time.sleep(0.05)
        yield
    finally:
        if got:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _busy_holder(e):
    """内部互斥超时时当"持有者"返回的 dict(调用方会对 held 取 .get / describe,不能给 None)。"""
    try:
        cur = status()
    except Exception:
        cur = None
    cur = dict(cur) if cur else {"pid": None, "project": "?", "label": "排队的内部互斥被占着(可能有进程卡住)", "ts": "?"}
    cur["mutex_timeout"] = str(e)
    return cur


def _alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False


def _start_time(pid):
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(int(pid))], capture_output=True, text=True,
                             timeout=3, env={**os.environ, "LC_ALL": "C"}).stdout.strip()
        return time.mktime(time.strptime(" ".join(out.split()), "%a %b %d %H:%M:%S %Y")) if out else None
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return None


def _stale_reason(d):
    """作废原因;还有效返回 None。"""
    if d.get("_corrupt") or not isinstance(d.get("epoch"), (int, float)):
        return "锁文件读不出来"
    if not _alive(d.get("pid")):
        return "持有的进程已退出"
    st = _start_time(d.get("pid"))
    if st is not None and st > d["epoch"] + 1:
        return "进程号被系统复用"
    if (time.time() - d["epoch"]) / 3600 > MAX_HOLD_HOURS:
        return f"持有超过 {MAX_HOLD_HOURS} 小时"
    return None


def _read():
    try:
        with open(lock_file()) as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {"_corrupt": True}


def status():
    """当前锁(带 stale / stale_reason),没有返回 None。"""
    d = _read()
    if d is None:
        return None
    d = dict(d)
    why = _stale_reason(d)
    d.update(stale=why is not None, stale_reason=why)
    return d


def acquire(project, label, pid=None, attended=True, device=None):
    """拿锁:ok=True 拿到(本进程已持有也算,这时 reentrant=True);ok=False 别人占着,held=持有者。attended 只为跟调用方写法一致。
    补上 reentrant(跟完整版一样)—— 调用方自己先拿着锁时,SeeU 借完鼠标看到 reentrant 就不替它放掉。
    device(可选)写进锁里,不传就不写;内部互斥等超时 → ok=False、mutex_timeout=True。"""
    try:
        return _acquire(project, label, pid, device)
    except MutexTimeout as e:
        return {"ok": False, "held": _busy_holder(e), "reentrant": False, "mutex_timeout": True}


def _acquire(project, label, pid, device):
    pid = os.getpid() if pid is None else int(pid)
    with _mutex():
        cur = status()
        if cur and not cur["stale"] and cur.get("pid") != pid:
            return {"ok": False, "held": cur, "reentrant": False}
        reentrant = bool(cur and not cur["stale"] and cur.get("pid") == pid)
        if reentrant:                   # 重入不改原持有者的 project / label / ts(原来改成了这次的)
            d = _read() or {}           # 只续 epoch(不续的话一直重入持有的锁过了时限会被别人当过期拿走)
            if d.get("pid") == pid:
                d["epoch"] = time.time()
                tmp = f"{lock_file()}.tmp.{os.getpid()}"
                with open(tmp, "w") as f:
                    json.dump(d, f, ensure_ascii=False)
                os.replace(tmp, lock_file())
            return {"ok": True, "held": None, "reentrant": True}
        tmp = f"{lock_file()}.tmp.{os.getpid()}"
        with open(tmp, "w") as f:
            d = {"pid": pid, "project": project, "label": label,
                 "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "epoch": time.time()}
            if device:
                d["device"] = str(device)
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, lock_file())
        return {"ok": True, "held": None, "reentrant": reentrant}


def release(pid=None):
    """放锁:只放本进程的。内部互斥等超时 → released=False、mutex_timeout=True(没放掉就不说放掉了)。"""
    try:
        return _release(pid)
    except MutexTimeout as e:
        return {"released": False, "none": False, "held": _busy_holder(e), "mutex_timeout": True}


def _release(pid):
    pid = os.getpid() if pid is None else int(pid)
    with _mutex():
        cur = _read()
        if not cur:
            return {"released": False, "none": True}
        if cur.get("pid") != pid:
            return {"released": False, "none": False, "held": cur}
        try:
            os.remove(lock_file())
        except FileNotFoundError:
            pass
        return {"released": True, "none": False}


def describe(d):
    if not d:
        return "(没人在借)"
    if d.get("_corrupt"):
        return "(锁文件坏了)"
    dev = f"(设备 {d['device']})" if d.get("device") else ""
    return f"「{d.get('project', '?')}」pid={d.get('pid')}「{d.get('label', '')}」起于 {d.get('ts', '?')}{dev}"
