"""SeeU 浏览器助手 · 本机中转程序

Chrome(及同内核浏览器)、火狐在插件连上来时自动启动本程序:标准输入/输出走 Chrome「本机消息」格式
(4 字节长度 + JSON),同时在 ~/.seeu/seeu_web/<浏览器>.sock 开一个本机 socket 给 SeeU(seeu/web.py)用。
SeeU 发一行 JSON 请求 → 转给插件 → 插件回包 → 按 id 回给 SeeU。不联网;只用标准库(Chrome 用 -I 启动)。
浏览器关了 / 插件断开 → 标准输入读到头 → 删 socket 退出。
网站允许名单合成一份 = ~/.seeu/seeu_web/allow.json(开关那条路 aejs.py 用的同一个文件)。
  转给插件的每个请求都带上当前名单(allow 字段),插件「Chrome 授权了 且 在名单里」才碰;
  插件发来 {list: get|add|remove, origin, qid} → 改/读名单,回 {qid, list}。
"""
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time

DIR = os.path.expanduser("~/.seeu/seeu_web")   # 不跟 SEEU_HOME:中转程序是浏览器拉起的,读不到用户的环境变量,三处要对得上就都写死
BROWSERS = {"Google Chrome": "chrome", "Microsoft Edge": "edge", "Brave Browser": "brave", "Arc": "arc",
            "Chromium": "chromium", "Vivaldi": "vivaldi", "Firefox": "firefox",
            "Firefox Developer Edition": "firefox", "Firefox Nightly": "firefox"}
TIMEOUT_MAX = 120

_out_lock = threading.Lock()
_waiting = {}            # id -> [Event, 回包]
_next = [0]
_info = {}
ALLOW_FILE = os.path.join(DIR, "allow.json")   # 🔴 跟 aejs.ALLOW_FILE 同一个文件、同一个格式(网站 = 协议://域名[:端口])
_list_lock = threading.Lock()
LOCK_FILE = os.path.join(DIR, "allow.lock")
LOCK_WAIT_S = 3
_own = {}                # 自己创建的 socket 的 inode(退出时只删自己那份)


class AllowLock:
    """改 allow.json 时拿的跨进程锁(照 isee._Locked):两个 Chrome 配置各起一个中转程序、SeeU(aejs.allow)也在改时,
    读改写不会互相冲掉。最多等 LOCK_WAIT_S 秒,拿不到抛 RuntimeError(不无限等)。Mac / Linux 用 fcntl;Windows 用 msvcrt 锁文件第一个字节(v2.0.0 4.5,原来只靠进程内的锁)。"""
    def __enter__(self):
        try:
            import fcntl
            self.win = False
        except ImportError:
            fcntl = None
            self.win = True       # v2.0.0 结果约定 4.5:Windows 原来不加锁,两个任务同时加网站会互相盖掉 → 用 msvcrt 锁文件第一个字节
        os.makedirs(DIR, exist_ok=True)
        self.f = open(LOCK_FILE, "a+b")
        t0 = time.time()
        while True:
            try:
                if self.win:
                    import msvcrt
                    os.lseek(self.f.fileno(), 0, 0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.time() - t0 > LOCK_WAIT_S:
                    self.f.close()
                    raise RuntimeError("允许名单正被别的程序改着,等了几秒还没好,没改;过一会儿再试")
                time.sleep(0.05)

    def __exit__(self, *exc):
        if self.f is not None:
            try:
                if self.win:
                    import msvcrt
                    os.lseek(self.f.fileno(), 0, 0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            self.f.close()
        return False


class BadAllowList(Exception):
    """允许名单文件在,但读不懂(手改坏了、不是一张名单)。"""


BAD_LIST = "允许名单文件读不懂(可能被手改坏了),为了不把原来的名单丢掉,这次没改;请用户检查 {path}"


def read_allow(path=None, strict=False):
    """读允许名单(v2.0.0 结果约定 4.2,SeeU 的 web.aejs 也用这一份):认记事本存的带 BOM 的文件。
    文件不在 → [];读不懂 / 不是一张名单:strict=True 抛 BadAllowList(要改名单的地方用:不能当成空名单写回去,
    那会把原名单整份丢掉),否则当空名单(查「允许不允许」的地方用:读不懂就一个都不放行)。名单里不是文字的项丢掉。
    🔴 这个文件会被抄去单独运行,只用标准库、不引 seeu 的模块。"""
    path = path or ALLOW_FILE
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = f.read()
        if not raw.strip():              # 只有空白(新建的空文件)当空名单,原来当成「读不懂」,加网站一直失败
            return []
        d = json.loads(raw)
    except FileNotFoundError:
        return []
    except Exception:
        if strict:
            raise BadAllowList(BAD_LIST.format(path=path))
        return []
    if not isinstance(d, list):          # 原来一串字也照收,「在不在名单里」按包含去比,会放行不该放的网站
        if strict:
            raise BadAllowList(BAD_LIST.format(path=path))
        return []
    return [x for x in d if isinstance(x, str)]


def load_allow():
    return read_allow()


def _allow_for_plugin():
    """转给插件的名单。读不懂:一个都不放行,另带 allow_error 说清原因(插件据此报 bad_list,不说成「网站没允许」)。"""
    try:
        return {"allow": read_allow(strict=True)}
    except BadAllowList as e:
        return {"allow": [], "allow_error": str(e)}


def _norm_origin(o):
    """插件给的是 https://a.com/* 或 https://a.com,统一成 https://a.com;不是 http/https 的不收。"""
    o = (o or "").strip()
    if o.endswith("/*"):
        o = o[:-2]
    o = o.rstrip("/")
    if not (o.startswith("http://") or o.startswith("https://")) or "/" in o.split("://", 1)[1]:
        return None
    return o


def edit_allow(op, origin):
    """op = get / add / remove。返回改完的名单。名单文件读不懂抛 BadAllowList(get 也抛):
    原来回一张空名单,插件拿它对账,会把 Chrome 里点过的「允许」全部收回;现在报错,插件不动授权。"""
    o = _norm_origin(origin)
    if not (op in ("add", "remove") and o):
        return read_allow(strict=True)
    with _list_lock, AllowLock():
        lst = [x for x in read_allow(strict=True) if x != o]     # 读不懂就不写(写回去会把原名单丢掉)
        if op == "add":
            lst.append(o)
        tmp = f"{ALLOW_FILE}.{os.getpid()}.tmp"     # 几个进程同时写时各用各的临时文件
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(lst, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ALLOW_FILE)
        return lst


def browser_key():
    """看是谁启动了我(父进程),分出是哪个浏览器;认不出就叫 chromium。"""
    try:
        comm = subprocess.run(["ps", "-o", "comm=", "-p", str(os.getppid())], capture_output=True, text=True,
                              timeout=3).stdout.strip()
    except Exception:
        comm = ""
    for name, key in BROWSERS.items():
        if f"/{name}.app/" in comm or comm.endswith("/" + name):
            return key
    return "firefox" if comm.rsplit("/", 1)[-1].lower().startswith("firefox") else "chromium"      # 火狐各种版本的主程序都叫 firefox


def send(msg):
    data = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    with _out_lock:
        sys.stdout.buffer.write(struct.pack("<I", len(data)) + data)
        sys.stdout.buffer.flush()


def read_loop(sock_path, status_path):
    """读插件发来的消息;读到头 = 浏览器那边断了,收拾退出。"""
    inp = sys.stdin.buffer
    while True:
        head = inp.read(4)
        if len(head) < 4:
            break
        n = struct.unpack("<I", head)[0]
        body = inp.read(n)
        try:
            msg = json.loads(body.decode("utf-8"))
        except Exception:
            continue
        if msg.get("list"):
            try:
                send({"qid": msg.get("qid"), "list": edit_allow(msg["list"], msg.get("origin"))})
            except Exception as e:
                code = "bad_list" if isinstance(e, BadAllowList) else "busy" if isinstance(e, RuntimeError) else "error"
                send({"qid": msg.get("qid"), "error": str(e), "code": code})
            continue
        if msg.get("hello"):
            _info.update(version=msg.get("version"), code=msg.get("code"), hello_at=time.time())
            _write_status(status_path)
            continue
        w = _waiting.get(msg.get("id"))
        if w:
            w[1] = msg
            w[0].set()
    # 两个 Chrome 配置都装了插件时会各起一个中转程序、用同一个 socket 路径(后起的那份会接管);
    # 先退出的原来会把后一份的 socket 删掉 → 只删自己创建的那个(比 inode),状态文件只删写着自己 pid 的
    try:
        if os.stat(sock_path).st_ino == _own.get("ino"):
            os.remove(sock_path)
    except OSError:
        pass
    try:
        with open(status_path, encoding="utf-8") as f:
            mine = json.load(f).get("pid") == os.getpid()
    except Exception:
        mine = False
    if mine:
        try:
            os.remove(status_path)
        except OSError:
            pass
    os._exit(0)


def _write_status(path):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(dict(_info, pid=os.getpid()), f, ensure_ascii=False)
    os.replace(tmp, path)


def serve_client(conn):
    """一个 SeeU 连接:一行一个请求 {cmd, args, timeout},回一行。"""
    f = conn.makefile("rwb")
    try:
        for line in f:
            try:
                req = json.loads(line.decode("utf-8"))
            except Exception:
                f.write(b'{"ok":false,"error":"\\u8bf7\\u6c42\\u4e0d\\u662f JSON","code":"bad_req"}\n')
                f.flush()
                continue
            _next[0] += 1
            rid = _next[0]
            ev = threading.Event()
            _waiting[rid] = [ev, None]
            send(dict({"id": rid, "cmd": req.get("cmd"), "args": req.get("args") or {}}, **_allow_for_plugin()))
            tmo = min(float(req.get("timeout") or 30), TIMEOUT_MAX)
            if ev.wait(tmo):
                rep = _waiting.pop(rid)[1]
            else:
                _waiting.pop(rid, None)
                rep = {"ok": False, "error": f"插件 {tmo:.0f} 秒没回话", "code": "timeout"}
            rep.pop("id", None)
            f.write((json.dumps(rep, ensure_ascii=False) + "\n").encode("utf-8"))
            f.flush()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def main():
    os.makedirs(DIR, exist_ok=True)
    key = browser_key()
    sock_path = os.path.join(DIR, key + ".sock")
    status_path = os.path.join(DIR, key + ".json")
    _info.update(browser=key, started_at=time.time())
    try:
        os.remove(sock_path)
    except OSError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    os.chmod(sock_path, 0o600)          # 只有本用户能连
    _own["ino"] = os.stat(sock_path).st_ino
    srv.listen(8)
    _write_status(status_path)
    threading.Thread(target=read_loop, args=(sock_path, status_path), daemon=True).start()
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=serve_client, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main()
