# -*- coding: utf-8 -*-
"""MCP 服务一启动就把会用到的 SeeU / seeu_lib 模块全部载入(后台线程,不拖慢握手)。

为什么:服务里很多模块是第一次用到才载入。服务开着时 SeeU 被更新(`seeu update`、开发时改代码),
早载入的是旧版、后载入的是新版,新旧对不上就报错(打字时报
「check_text() got an unexpected keyword argument 'app'」)。全部先载入后,不管代码怎么变,
正在跑的服务都用同一版,重开客户端才换新。

要载哪些:从服务入口顺着代码里的 `from seeu… import` / `import seeu_lib…` 自动找(不手写名单,免得漏、过时);
只载本平台的(Mac 不载 seeu.win / seeu.linux,反过来同理),跳过各平台的服务入口和命令行入口(免得重跑一遍顶层代码)。
单个模块载不了(别的平台才有的依赖)就跳过,记一行日志,不影响服务。
"""
import ast
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # seeu 的上一层
PKGS = ("seeu", "seeu_lib")
SKIP = {"seeu.__main__", "seeu.mcp_server", "seeu.win.mcp_server", "seeu.linux.mcp_server"}
MAX_MODS = 400          # 防意外:顺藤摸瓜最多这么多个
STATS = {}              # 给日志 / 测试看:found、loaded、failed、secs


def _path_of(mod):
    p = os.path.join(ROOT, *mod.split("."))
    if os.path.isfile(p + ".py"):
        return p + ".py"
    if os.path.isfile(os.path.join(p, "__init__.py")):
        return os.path.join(p, "__init__.py")
    return None


def _deps(mod):
    p = _path_of(mod)
    if not p:
        return set()
    try:
        with open(p, encoding="utf-8") as f:
            tree = ast.parse(f.read(), p)
    except Exception:   # noqa: BLE001
        return set()
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module and n.level == 0 and n.module.split(".")[0] in PKGS:
            out.add(n.module)
            for a in n.names:
                sub = n.module + "." + a.name
                if _path_of(sub):
                    out.add(sub)
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] in PKGS:
                    out.add(a.name)
    return {m for m in out if _path_of(m)}


MAC_LIBS = {"objc", "Quartz", "AppKit", "Foundation", "ApplicationServices", "CoreFoundation", "ScreenCaptureKit",
            "Vision", "CoreText", "PyObjCTools"}
_MAC_ONLY = {}


def _mac_only(mod):
    """模块顶层(不算函数里)就 import 了 Mac 系统框架 → 只在 Mac 上有用。Windows / Linux 不载、也不顺着它往下找
    (不剪的话会顺着 seeu.act 把 mac_input、watch_island 这些 Mac 专用的也载进来)。"""
    if mod in _MAC_ONLY:
        return _MAC_ONLY[mod]
    _MAC_ONLY[mod] = False              # 互相 import 时先当「不是」,防死循环
    hit = False
    p = _path_of(mod)
    try:
        with open(p, encoding="utf-8") as f:
            src = f.read()
        for n in ast.parse(src, p).body:
            if isinstance(n, ast.Import):
                names = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                names = [n.module] + [n.module + "." + a.name for a in n.names]
            else:
                # 顶层就去加载 Mac 系统目录里的库(bgclick / stealth 用 ctypes 开 SkyLight)
                seg = ast.get_source_segment(src, n) or ""
                if "/System/Library/" in seg and "cdll" in seg.lower() or "CDLL(" in seg and "/System/Library/" in seg:
                    hit = True
                    break
                continue
            if any(x.split(".")[0] in MAC_LIBS for x in names) or \
                    any(x.split(".")[0] in PKGS and _path_of(x) and _mac_only(x) for x in names):
                hit = True       # 直接 import Mac 框架,或顶层 import 了只在 Mac 上有用的 SeeU / seeu_lib 模块
                break
    except Exception:   # noqa: BLE001
        pass
    _MAC_ONLY[mod] = hit
    return hit


def _other_platform(mod):
    parts = mod.split(".")
    if sys.platform != "darwin" and parts[0] in PKGS and _path_of(mod) and _mac_only(mod):
        return True
    if len(parts) < 2 or parts[0] != "seeu":
        return False
    if parts[1] == "win":
        return sys.platform != "win32"
    if parts[1] == "linux":
        return not sys.platform.startswith("linux")
    return False


def modules(start):
    """从 start(如 'seeu.mcp_server')顺着 import 找出本平台要载的模块(纯计算,不载入)。"""
    seen, todo = set(), [start]
    while todo and len(seen) < MAX_MODS:
        m = todo.pop()
        if m in seen or _other_platform(m):
            continue
        seen.add(m)
        todo.extend(_deps(m) - seen)
    return sorted(m for m in seen if m not in SKIP and not _other_platform(m))


def run(start, log=None):
    """同步载入,返回 STATS。log = 收一行字的函数(可不给)。"""
    import importlib
    t0 = time.time()
    mods = modules(start)
    failed = []
    for m in mods:
        if m in sys.modules:
            continue
        try:
            importlib.import_module(m)
        except BaseException as ex:   # noqa: BLE001  别的平台才有的依赖、SystemExit 都不能带倒服务
            failed.append(f"{m}: {type(ex).__name__}: {str(ex)[:80]}")
    STATS.update(found=len(mods), loaded=sum(1 for m in mods if m in sys.modules), failed=failed,
                 secs=round(time.time() - t0, 2))
    if log:
        try:
            log(f"preload {STATS['loaded']}/{STATS['found']} 个模块,{STATS['secs']} 秒"
                + (f";载不了 {len(failed)} 个:" + " | ".join(failed[:5]) if failed else ""))
        except Exception:   # noqa: BLE001
            pass
    return STATS


def start(start_mod, log=None):
    """后台线程载入(不拖慢服务握手)。SEEU_NO_PRELOAD=1 关掉。"""
    if os.environ.get("SEEU_NO_PRELOAD") == "1":
        return None
    t = threading.Thread(target=run, args=(start_mod, log), name="seeu-preload", daemon=True)
    t.start()
    return t
