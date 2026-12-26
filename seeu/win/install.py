# -*- coding: utf-8 -*-
"""SeeU Windows 版 · 一键接入 / 移除(第 2 段先做 Claude)。

    python -m seeu 接入            # 看接了没有
    python -m seeu 接入 claude     # Claude 桌面版(聊天页)+ Claude Code(装了 claude 命令才接)
    python -m seeu 移除 claude

做的事(跟 Mac 版同一个思路:只加 / 删 seeu 这一条,别的不动;改之前先备份):
  ① Claude 桌面版:%APPDATA%\\Claude\\claude_desktop_config.json 的 mcpServers 里加 seeu(Python + seeu\\win\\mcp_server.py)。
     Claude 开着的话要完全退出(托盘里也退)再开才读得到。
  ② Claude Code(有 claude 命令时):claude mcp add -s user seeu -- <Python> <mcp_server.py>;
     Skill 复制到 %USERPROFILE%\\.claude\\skills\\seeu(Windows 上建软链接要管理员权限,所以复制,里面放一个记号文件,移除时只删带记号的)。
  ③ 试连一次(起服务、问工具列表)。
记录放 <SEEU_HOME>\\seeu_接入_win.json,备份放 <SEEU_HOME>\\seeu_接入备份\\。

加 Codex(命令行和 Codex App 共用一份 %USERPROFILE%\\.codex\\config.toml,设了 CODEX_HOME 就用那个):
    python -m seeu 接入 codex      /  python -m seeu 移除 codex
  ① 直接往 config.toml 末尾追加一节 [mcp_servers.seeu](不用 `codex mcp add`:它会重写整份文件、打乱顺序,Mac 上试过就是这样);
     移除时只删这一节,别的一个字不动。写完自己核对一遍,读不懂就拿备份还原。
  ② Skill 复制到 .codex\\skills\\seeu(带记号文件,移除只删带记号的)。
  ③ 试连一次。Codex 开着的话要退出再开才读得到。
"""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

from seeu_lib import home

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "mcp_server.py")
SKILL = os.path.join(HERE, "skill")
STATE = os.path.normpath(home("seeu_接入_win.json"))
BAK = os.path.normpath(home("seeu_接入备份"))
NAME = "seeu"
MARK = ".seeu_installed"


# 英文界面时在出口换(提示本身照旧写中文,见 win/lang.py)。片段按长的先换,所以整句和它的半句可以同时列
POINTER = os.path.normpath(home("seeu_server.json"))
# 照 Mac 版 install.QIANWEN_HOW:千问只认 npx 启动的工具,设置在它界面上加
QIANWEN_HOW_ZH = ("千问的设置不在文件里,要在它界面上加一次:\n"
                  "  左上切到「工作」→ 左栏「连接」→ 右上「+ 添加」→「手动填写配置」\n"
                  "  服务器名称:seeu    命令:npx -y seeu-computeruse\n"
                  "  (要先装 Node.js:https://nodejs.org;千问只认 npx 启动的工具,这个小启动包会找到本机的 SeeU)")
QIANWEN_HOW_EN = ("Qwen (千问) keeps this setting in its own window, not in a file. Add it once:\n"
                  "  switch to \"Work\" (top left) → \"Connections\" in the left bar → \"+ Add\" (top right) → \"Fill in manually\"\n"
                  "  Server name: seeu    Command: npx -y seeu-computeruse\n"
                  "  (needs Node.js: https://nodejs.org. Qwen only accepts tools started with npx; this small launcher finds the SeeU on this PC)")

QIANWEN_REMOVE_ZH = "千问的连接在它自己的界面里删:左上「工作」→ 左栏「连接」→ seeu 那张卡片的「…」→「删除」。"
QIANWEN_REMOVE_EN = ("Remove it inside Qwen (千问): \"Work\" (top left) → \"Connections\" in the left bar → "
                     "the \"…\" on the seeu card → \"Delete\".")


def write_pointer():
    """照 Mac 版 install.write_pointer:留「SeeU 装在这儿」的纸条给 npm 启动包 seeu-computeruse 找。
    接入 / 每次 MCP 服务启动都写一次;写不了就算了。"""
    try:
        from seeu.where import as_plugin, in_temp
        if in_temp():
            return      # 临时文件夹里的副本(测试导出包等)不写,免得它被清掉后纸条指空
        if as_plugin():
            # 插件版不写。纸条是给千问的 npx 启动包找 git 版用的;插件版一写,千问就被改去跑插件缓存里那份
            # (换了设置文件),插件一更新旧缓存被删,千问直接启动失败
            return
    except Exception:   # noqa: BLE001
        pass
    try:
        d = {"python": _python(), "server": SERVER}
        try:
            with open(POINTER, encoding="utf-8") as f:
                old = json.load(f)
        except Exception:   # noqa: BLE001
            old = None
        if old == d:
            return
        os.makedirs(os.path.dirname(POINTER), exist_ok=True)
        tmp = POINTER + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, POINTER)
    except Exception:   # noqa: BLE001
        pass


EN = [
    ("SeeU 接入 Claude(Windows)", "SeeU · connect Claude (Windows)"), ("SeeU 接入 Codex(Windows)", "SeeU · connect Codex (Windows)"),
    ("SeeU 移除 Codex(Windows)", "SeeU · remove from Codex (Windows)"),
    ("Claude 桌面版:", "Claude desktop: "), ("Claude Code:", "Claude Code: "), ("Codex:", "Codex: "),
    ("没有 claude 命令", "no claude command"), ("已接 ✅", "connected ✅"), ("没装", "not installed"), ("没接", "not connected"),
    ("已有一条叫 seeu 的,不是这份 SeeU 接的", "there is an entry named seeu that this copy of SeeU didn't add"),
    ("接入:python -m seeu 接入 claude|codex|cursor|trae|vscode|kilo|antigravity    移除:python -m seeu 移除 claude|codex|cursor|trae|vscode|kilo|antigravity",
     "Connect: python -m seeu install claude|codex|cursor|trae|vscode|kilo|antigravity    Remove: python -m seeu uninstall claude|codex|cursor|trae|vscode|kilo|antigravity"),
    ("① Claude 桌面版:已经接过了(", "① Claude desktop: already connected ("),
    ("① Claude 桌面版:已接上 ✅(改了 ", "① Claude desktop: connected ✅ (edited "), (",备份 ", ", backup "),
    ("   Claude 开着的话:托盘图标右键退出(要完全退出),再打开。",
     "   If Claude is open: right-click its tray icon and quit (quit completely), then open it again."),
    ("① 没找到 Claude 桌面版(%APPDATA%\\Claude 不在)。要用的话先装:", "① Claude desktop not found (no %APPDATA%\\Claude). To use it, install it first: "),
    ("② Claude Code:MCP 已接上 ✅", "② Claude Code: MCP connected ✅"), ("② Claude Code:接 MCP 失败:", "② Claude Code: connecting MCP failed: "),
    ("② 没有 claude 命令,Claude Code 这边跳过", "② No claude command, skipping Claude Code"),
    ("③ Skill 那个位置已经有别的东西,没动:", "③ Something else is already at the skill location, left alone: "),
    ("③ Skill 已装 → ", "③ Skill installed → "),
    ("④ 试连一次 ", "④ Test connection "), ("✅ 能连上,", "✅ works, "), (" 个工具", " tools"),
    ("❌ 连不上(运行 python -m seeu mcp 看报错;没装 comtypes 先 python -m pip install comtypes)",
     "❌ can't connect (run python -m seeu mcp to see the error; if comtypes is missing: python -m pip install comtypes)"),
    ("好了。新开一个对话,说一句「用 SeeU 看一下记事本」试试。不想用了:python -m seeu 移除 claude",
     "Done. Start a new chat and say \"use SeeU to look at Notepad\". To remove later: python -m seeu uninstall claude"),
    ("· Claude 桌面版:已移除 seeu(只删这一条)→ ", "· Claude desktop: seeu removed (only that entry) → "),
    ("· Claude 桌面版:设置里有一条叫 seeu 的,但不是这份 SeeU 接的,没动。真要删:打开 ",
     "· Claude desktop: there is an entry named seeu, but this copy of SeeU didn't add it; left untouched. To remove it anyway: open "),
    (",手动删掉「mcpServers」里的 seeu", " and delete seeu from \"mcpServers\" by hand"),
    ("② Claude Code:已经有一条叫 seeu 的,看不出是不是指着这份 SeeU,没动、也没记成这份接的。",
     "② Claude Code: there is already an entry named seeu and SeeU can't tell whether it points at this copy; left untouched and not recorded as ours."),
    ("   想换成这份:先运行 claude mcp remove -s user ", "   To switch to this copy: run claude mcp remove -s user "),
    (",再运行一次接入", ", then run the install again"),
    ("· Claude Code:已移除 seeu", "· Claude Code: seeu removed"), ("· Skill 已拿掉 → ", "· Skill removed → "),
    ("移除好了。Claude 开着的话退出再开。", "Removed. If Claude is open, quit and reopen it."),
    ("移除好了。Codex 开着的话退出再开。", "Removed. If Codex is open, quit and reopen it."),
    ("① 没找到 Codex(没有 codex 命令、没有 %USERPROFILE%\\.codex,也没装 ChatGPT / Codex App)。",
     "① Codex not found (no codex command, no %USERPROFILE%\\.codex, and the ChatGPT / Codex app isn't installed). "),
    ("先装:", "Install it first: "), (" ,装好再运行这条。", " , then run this again."),
    ("① 找到 Codex ✅(", "① Codex found ✅ ("), ("有 codex 命令", "codex command"), ("Codex App 装了,还没打开过", "the Codex app is installed but has never been opened"),
    ("② 已经接过了(", "② Already connected ("), (")。要重接先运行:python -m seeu 移除 codex", "). To reconnect, first run: python -m seeu uninstall codex"),
    (" 里已经有一条叫 seeu 的,不是这份 SeeU 接的,没动。", " already has an entry named seeu that this copy of SeeU didn't add; left alone."),
    ("② 写进去以后核对不对,已还原成原样,没接上。请把 ", "② The file didn't check out after writing, so it was restored and nothing was connected. Please send us "),
    (" 发给我们看看。", " so we can take a look."),
    ("② 已写进 ", "② Written to "), ("(备份 ", " (backup "), ("(文件是新建的)", " (new file)"),
    ("好了。Codex 开着的话先退出再开,说一句「用 SeeU 看一下记事本」试试。",
     "Done. If Codex is open, quit and reopen it, then say \"use SeeU to look at Notepad\"."),
    ("Codex 第一次调 SeeU 可能会问要不要允许,点允许就行。不想用了:python -m seeu 移除 codex",
     "The first time Codex calls SeeU it may ask for permission; click Allow. To remove later: python -m seeu uninstall codex"),
    ("· 设置里本来就没有 SeeU", "· SeeU wasn't in the config to begin with"),
    (" 里那条 seeu 不是这份 SeeU 接的(或者不是一整节),没动。真要删:打开这个文件,手动删掉 seeu 那几行。",
     " has a seeu entry that this copy of SeeU didn't add (or it isn't a whole section); left alone. To delete it anyway, open the file and remove the seeu lines by hand."),
    ("· MCP 已拿掉,设置文件是接入时新建的,已删掉 ✅", "· MCP removed; the config file was created when connecting, so it was deleted ✅"),
    ("· MCP 已拿掉,设置文件恢复成接入前的原样 ✅(", "· MCP removed; the config file is back exactly as it was before connecting ✅ ("),
    ("· MCP 已拿掉(只删了 seeu 那一节,别的没动)→ ", "· MCP removed (only the seeu section was deleted, nothing else touched) → "),
    ("认不出是在哪家 AI 里运行的,请写明:python -m seeu 接入 claude|codex|cursor|trae|vscode|kilo|antigravity",
     "Can't tell which AI client is running this; name it: python -m seeu install claude|codex|cursor|trae|vscode|kilo|antigravity"),
    ("Windows 预览版现在支持接 Claude、Codex、Cursor、Trae、VS Code、Kilo Code、Antigravity:python -m seeu 接入 claude|codex|cursor|trae|vscode|kilo|antigravity    移除:python -m seeu 移除 claude|codex|cursor|trae|vscode|kilo|antigravity",
     "The Windows preview can connect Claude, Codex, Cursor, Trae, VS Code, Kilo Code and Antigravity: python -m seeu install claude|codex|cursor|trae|vscode|kilo|antigravity    Remove: python -m seeu uninstall claude|codex|cursor|trae|vscode|kilo|antigravity"),
    (QIANWEN_HOW_ZH, QIANWEN_HOW_EN), (QIANWEN_REMOVE_ZH, QIANWEN_REMOVE_EN),
]


def _p(s):
    try:
        from seeu.win import lang
        s = lang.tx(s, EN)
    except Exception:   # noqa: BLE001
        pass
    print(s, flush=True)


def _python():
    """写进设置的 Python:用 python.exe(pythonw 没有标准输入输出,MCP 用不了)。"""
    exe = sys.executable
    d, b = os.path.split(exe)
    if b.lower() == "pythonw.exe" and os.path.exists(os.path.join(d, "python.exe")):
        exe = os.path.join(d, "python.exe")
    return exe


def _desktop_cfg():
    appdata = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    d = os.path.join(appdata, "Claude")
    return os.path.join(d, "claude_desktop_config.json") if os.path.isdir(d) else None


def _skills_dir():
    return os.path.join(os.path.expanduser("~"), ".claude", "skills", NAME)


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


# 接入状态读改写不加锁,两个窗口同时接入 / 移除会互相盖掉记录 → 整个接入 / 移除过程拿一把锁(锁文件,最多等 15 秒;
# 超过 2 分钟没动的锁当成上次崩掉留下的,清掉)
LOCK = STATE + ".lock"
LOCK_WAIT_S = 15
LOCK_STALE_S = 120


class LockBusy(RuntimeError):
    pass


LOCK_HARD_S = 600       # 锁里的进程号还活着(也可能是号被别的程序重用了)也最多认 10 分钟


def _pid_alive(pid):
    """这个进程号还活不活:True / False,问不出 None。只读(Windows 上不用 os.kill,那会真把进程杀掉)。"""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if sys.platform == "win32":
        try:
            import ctypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = ctypes.c_void_p
            h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                err = ctypes.get_last_error()
                return False if err == 87 else (True if err == 5 else None)     # 87 = 没这个进程;5 = 拒绝访问(活着)
            try:
                code = ctypes.c_ulong(0)
                if not k32.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code)):
                    return None
                return code.value == 259                    # STILL_ACTIVE
            finally:
                k32.CloseHandle(ctypes.c_void_p(h))
        except Exception:   # noqa: BLE001
            return None
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None


LOCK_YOUNG_S = 12      # 进程号查无此人、但锁才建了不到这么久 → 先不清(见 _lock_stale)


def _lock_snap(lock):
    """锁文件此刻的样子(内容, 改动时间),读不出 None。删之前拿它比,免得删掉别人刚建的新锁。"""
    try:
        st = os.stat(lock)
        with open(lock, encoding="utf-8") as f:
            return f.read(), st.st_mtime_ns
    except (OSError, ValueError):
        return None


def _lock_stale(lock, snap=None):
    """锁文件该不该清:里面的进程号已经没了 → 清;过了 LOCK_STALE_S 而进程号问不出 / 读不出 → 清;
    进程号还活着 → 到 LOCK_HARD_S 才清。
    Linux 上 Flatpak 这类在别的进程号空间里跑的安装,这边查它的进程号会是「没这个进程」,
    锁其实还活着 → 非 Windows 上进程号查无此人、锁又不到 LOCK_YOUNG_S 秒,先不清(真崩掉的过一会儿照样清)。
    snap = _lock_snap 读到的(内容, 改动时间),不给就现读。"""
    snap = snap or _lock_snap(lock)
    if snap is None:
        raise FileNotFoundError(lock)
    text, mtime_ns = snap
    age = time.time() - mtime_ns / 1e9
    parts = text.split()
    alive = _pid_alive(parts[0]) if parts else None
    if alive is False:
        return sys.platform == "win32" or age > LOCK_YOUNG_S
    if alive is True:
        # 拿着锁时心跳一直刷改动时间 → 用锁里记的开始时间算(老格式没有就照旧用改动时间)
        try:
            started = float(parts[2]) if len(parts) > 2 else None
        except ValueError:
            started = None
        return (time.time() - started if started else age) > LOCK_HARD_S
    return age > LOCK_STALE_S


def _drop_stale(lock, snap):
    """清掉判定过期的锁,只清判定时看到的那一把。原来直接删:两个等锁的同时判定过期,前一个删了旧锁、
    建好自己的新锁,后一个跟着把这把新锁也删了,两边就都进去了。现在:删前再读一次,跟判定时一样才动手;
    先改名成自己独有的临时名(改名是原子的,只有一个人能挪走),挪走后再核对一次,挪错了(挪成了别人的新锁)就放回去。
    返回 True = 清掉了。"""
    if _lock_snap(lock) != snap:
        return False
    tmp = f"{lock}.stale.{os.getpid()}.{os.urandom(4).hex()}"
    try:
        os.rename(lock, tmp)
    except OSError:
        return False
    if _lock_snap(tmp) == snap:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return True
    try:                                # 挪成了别人刚建的锁 → 放回原名(那边已经有新锁了就不放,不覆盖)
        os.link(tmp, lock)
    except FileExistsError:
        pass
    except OSError:
        try:
            if sys.platform == "win32":     # Windows 上改名遇到同名文件会报错,不会覆盖
                os.rename(tmp, lock)
                tmp = None
        except OSError:
            pass
    if tmp:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return False


GUARD_WAIT_S = 3.0      # 守门锁最多等这么久,等不到就照没有守门锁的老办法走(不卡住)
LOCK_BEAT_S = 4.0       # 拿着锁时每隔这么久刷新一次锁文件的时间(< LOCK_YOUNG_S)


@contextlib.contextmanager
def _guard(lock):
    """系统级的守门锁(Mac / Linux flock,Windows msvcrt),「查锁过期 → 清旧锁 → 建新锁」这几步同一时间只让一个人做
    (原来两三个等锁的同时清旧锁,可能把别人刚建的新锁也清掉、两边都进去)。进程退出系统自动放;拿不到 / 不支持就不守(老办法)。"""
    fd, held = None, False
    try:
        fd = os.open(lock + ".guard", os.O_CREAT | os.O_RDWR)
        t0 = time.time()
        while time.time() - t0 < GUARD_WAIT_S:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    os.lseek(fd, 0, 0)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
                break
            except (OSError, ImportError):
                time.sleep(0.05)
    except OSError:
        fd = None
    try:
        yield held
    finally:
        if fd is not None:
            try:
                if held:
                    if sys.platform == "win32":
                        import msvcrt
                        os.lseek(fd, 0, 0)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fd, fcntl.LOCK_UN)
            except (OSError, ImportError):
                pass
            os.close(fd)


@contextlib.contextmanager
def _state_lock(wait=LOCK_WAIT_S):
    t0 = time.time()
    lock = STATE + ".lock"      # 现算(Linux 版把 STATE 换成了自己的名字,原来锁文件还用 Windows 的名字)
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    # 锁里写「进程号 独有记号」;放锁时只删内容还是自己写的那把(万一自己的锁被当过期清了、别人建了新的,不误删)
    mine = f"{os.getpid()} {os.urandom(6).hex()} {time.time():.0f}"      # 第 3 项 = 开始时间(LOCK_HARD_S 用)
    while True:
        with _guard(lock):
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, mine.encode())
                finally:
                    os.close(fd)
                break
            except FileExistsError:
                try:
                    snap = _lock_snap(lock)
                    if snap is not None and _lock_stale(lock, snap) and _drop_stale(lock, snap):
                        continue
                except OSError:
                    pass
        if time.time() - t0 > wait:
            raise LockBusy(lock)
        time.sleep(0.2)
    # 拿着锁时定时刷新锁文件时间。Linux 上 Flatpak 这类看不到对方进程号的,靠「锁文件一直是新的」认出它还活着
    stop = threading.Event()

    def beat():
        while not stop.wait(LOCK_BEAT_S):
            try:
                if (_lock_snap(lock) or (None,))[0] != mine:
                    return
                os.utime(lock, None)
            except OSError:
                return
    th = threading.Thread(target=beat, daemon=True)
    th.start()
    try:
        yield
    finally:
        stop.set()
        th.join(1)                  # 等心跳停下再删(Windows 上它正开着文件时删会报被占用)
        with _guard(lock):
            snap = _lock_snap(lock)
            if snap is not None and snap[0] == mine:
                try:
                    os.remove(lock)
                except OSError:
                    pass


def _oserr(ex, what_zh, what_en):
    """文件操作出错(被占用、没权限、被安全软件拦)只说一句人话,不出英文 traceback。"""
    where = getattr(ex, "filename", None) or ""
    why = getattr(ex, "strerror", None) or type(ex).__name__
    _pl(f"· {what_zh}没成功({why}){':' + str(where) if where else ''}。文件可能正被别的程序占着、没有权限或被安全软件拦了;关掉相关程序后再运行一次",
        f"· {what_en} failed ({why}){': ' + str(where) if where else ''}. The file may be in use, read-only, or blocked by security "
        "software; close the related program and run this again")


def _backup(path, tag):
    """备份设置。备份不了就抛 OSError(调用方在改设置之前调,抛出来 = 什么都没改;main 里统一说人话)。"""
    if not os.path.exists(path):
        return None
    os.makedirs(BAK, exist_ok=True)
    b = os.path.join(BAK, f"{tag}-{time.strftime('%m%d-%H%M%S')}.json")
    shutil.copy2(path, b)
    return b


def _trim_backups(tag):
    """移除成功后:这一家的设置备份只留最近一份。"""
    from seeu.common import cfg_backup
    msg = cfg_backup.said(*cfg_backup.keep_latest(BAK, tag))
    if msg:
        _pl(*msg)


def _rmtree(path):
    """删 Skill 文件夹;删不掉说一句人话、返回 False(原来出英文 traceback、整个接入 / 移除停在半路)。"""
    try:
        shutil.rmtree(path)
        return True
    except OSError as ex:
        _oserr(ex, "删除文件夹 " + str(path), "Removing the folder " + str(path))
        return False


def _put_skill(sk):
    """装 Skill(先删旧的再拷);出错说人话、返回 False。"""
    try:
        if os.path.exists(sk) and not _rmtree(sk):
            return False
        shutil.copytree(SKILL, sk)
        open(os.path.join(sk, MARK), "w").close()
        return True
    except OSError as ex:
        _oserr(ex, "装 Skill", "Installing the skill")
        return False


def _json_read(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8-sig") as f:
        txt = f.read().strip()
    return json.loads(txt) if txt else {}


def _real(path):
    """设置文件是软链接(用户把设置放在同步盘里再链过来)时,写到它指着的那个文件 ——
    os.replace 直接换链接本身,会把链接变成一个普通文件、跟同步盘断开。"""
    try:
        return os.path.realpath(path) if os.path.islink(path) else path
    except OSError:
        return path


def _keep_mode(src, tmp):
    """先写临时文件再替换时保留原文件权限(同 Mac 版):Linux 上 0600 的设置文件
    (反重力的 mcp_config.json、Codex 的 config.toml,里面常有别的服务的密钥)原来被放宽成 0644。
    Windows 不做:那边 copymode 只抄「只读」标记,原文件只读时临时文件也变只读,替换失败后删不掉、留下残留。"""
    if sys.platform == "win32":
        return
    try:
        shutil.copymode(src, tmp)
    except OSError:
        pass


def _json_write(path, d):
    """先写临时文件再替换。写不进(只读、被占用、被安全软件拦)→ 删掉临时文件、打印一句人话、返回 False;原文件不动。
    软链接写到它指着的文件(见 _real)。"""
    path = _real(path)
    tmp = path + ".seeu_tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        _keep_mode(path, tmp)
        os.replace(tmp, path)
        return True
    except OSError as ex:
        try:
            os.remove(tmp)
        except OSError:
            pass
        _pl(f"· 设置文件写不进去(只读、或正被别的程序占着),没动:{path}\n  {ex}",
            f"· Can't write the config (read-only, or in use by another program), left untouched: {path}\n  {ex}")
        return False


def _entry():
    return {"command": _python(), "args": [SERVER]}


def probe():
    """起一次服务,问工具列表。返回工具个数,连不上 0。"""
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    try:
        r = subprocess.run([_python(), SERVER], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                           capture_output=True, timeout=60, encoding="utf-8")
        for line in r.stdout.splitlines():
            d = json.loads(line)
            if d.get("id") == 2:
                return len(d["result"]["tools"])
    except Exception:
        pass
    return 0


def status():
    st = _load()
    cfg = _desktop_cfg()
    has_desk = bool(cfg and NAME in (_json_read(cfg).get("mcpServers") or {}))
    _p(f"Claude 桌面版:{'没装' if not cfg else ('已接 ✅' if has_desk else '没接')}" + (f"  ({cfg})" if cfg else ""))
    _p(f"Claude Code:{'没有 claude 命令' if not shutil.which('claude') else ('已接 ✅' if st.get('claude_code') else '没接')}")
    if not _codex_found():
        _p("Codex:没装")
    else:
        sec = _codex_section(_read_text(_codex_cfg()))
        _p(f"Codex:{'没接' if not sec else ('已接 ✅' if sec[0] >= 0 and _mine_codex(sec[2]) else '已有一条叫 seeu 的,不是这份 SeeU 接的')}  ({_codex_cfg()})")
    for key in JSON_KEYS:
        c = _json_clients()[key]
        apps = _json_apps(key)             # Trae 两种都装着时两种都列
        if not apps:
            _pl(f"{c['label']}:没装", f"{c['label']}: not installed")
            continue
        for app, cfg in apps:
            _status_json(key, c, cfg, _rec_for(_recs(st, key), cfg))
    # 反重力:AI 跑了不带 auto 的「接入」只看到这张表,就去问用户接哪家 → 认得出在哪家里跑就直说(同 Mac)
    cur = _auto()
    if cur:
        lb = {"claude": "Claude", "codex": "Codex"}.get(cur) or _json_clients().get(cur, {}).get("label", cur)
        _pl(f"\n现在是在 {lb} 里运行。接这家:python -m seeu 接入 {cur}",
            f"\nYou're running inside {lb}. To connect it: python -m seeu install {cur}")
        return 0
    _p("接入:python -m seeu 接入 claude|codex|cursor|trae|vscode|kilo|antigravity    移除:python -m seeu 移除 claude|codex|cursor|trae|vscode|kilo|antigravity")
    return 0


def _status_json(key, c, cfg, rec):
    d = _json_read_safe(cfg)
    ent = ((d or {}).get(c["root"]) or {}).get(NAME) if isinstance((d or {}).get(c["root"]), dict) else None
    if d is None and _json_denied(cfg):     # 反重力终端里读不了它的设置(原来报成「读不懂」)
        _pl(f"{c['label']}:没有权限读设置文件(这家不让终端里的命令碰它)  ({cfg})",
            f"{c['label']}: no permission to read the config (this client blocks its terminal from it)  ({cfg})")
    elif d is None:
        _pl(f"{c['label']}:设置文件读不懂  ({cfg})", f"{c['label']}: can't parse the config  ({cfg})")
    elif not ent:
        _pl(f"{c['label']}:没接  ({cfg})", f"{c['label']}: not connected  ({cfg})")
    elif _json_mine(rec, ent):
        _pl(f"{c['label']}:已接 ✅  ({cfg})", f"{c['label']}: connected ✅  ({cfg})")
    else:
        _pl(f"{c['label']}:已有一条叫 seeu 的,不是这份 SeeU 接的  ({cfg})", f"{c['label']}: has an entry named seeu that this copy didn't add  ({cfg})")


def install_claude():
    st = _load()
    done = False
    _p("SeeU 接入 Claude(Windows)\n")
    cfg = _desktop_cfg()
    if cfg:
        d = _json_read_safe(cfg)
        servers = d.get("mcpServers") if d is not None else None
        if d is None:
            _p(f"① Claude 桌面版:设置文件读不懂,没动:{cfg}\n   请手动在「mcpServers」里加一条 seeu")
        elif servers is not None and not isinstance(servers, dict):
            _p(f"① Claude 桌面版:设置里「mcpServers」不是一组键值,没动:{cfg}")
        elif NAME in (servers or {}) and not _json_mine(st.get("claude_desktop"), servers[NAME]):
            # 叫 seeu 但不指着这份(跟 install_json 一样,别说「接过了」)
            _p(f"① Claude 桌面版:{cfg} 里已经有一条叫 seeu 的,但不指着这份 SeeU,没动。\n"
               f"   打开这个文件,手动删掉「mcpServers」里的 seeu,再运行一次接入")
        elif NAME in (servers or {}):
            _p(f"① Claude 桌面版:已经接过了({cfg})")
            done = True
        else:
            b = _backup(cfg, "claude_desktop")
            if not isinstance(servers, dict):          # 没有这一项,或写着 null
                d["mcpServers"] = {}
            d["mcpServers"][NAME] = _entry()
            if _json_write(cfg, d):
                st["claude_desktop"] = dict(time=time.strftime("%m-%d %H:%M"), backup=b, config=cfg, entry=_entry())
                _p(f"① Claude 桌面版:已接上 ✅(改了 {cfg}" + (f",备份 {b})" if b else ")"))
                _p("   Claude 开着的话:托盘图标右键退出(要完全退出),再打开。")
                done = True
    else:
        _p("① 没找到 Claude 桌面版(%APPDATA%\\Claude 不在)。要用的话先装:https://claude.ai/download")
    claude = shutil.which("claude")
    if claude:
        # ① 用 which 找到的完整路径当命令(npm 装的是 claude.cmd,直接写 "claude" 系统找不到、整个接入崩掉);
        # ② 这一步出错 / 卡住也接着往下走(原来崩在这,第 ① 步已经改了桌面版设置却没存记录);
        # ③「already exists」= 已经有一条叫 seeu 的:查得出指着这份才记成自己接的(以前接过的照旧算),不然不记、移除时不会去删它
        try:
            r = subprocess.run([claude, "mcp", "add", "-s", "user", NAME, "--", _python(), SERVER],
                               capture_output=True, text=True, timeout=60)
            out, rc = (r.stdout or "") + (r.stderr or ""), r.returncode
        except (subprocess.TimeoutExpired, OSError) as ex:
            out, rc = f"{type(ex).__name__}: {ex}", -1
        if rc == 0 or ("already exists" in out and (st.get("claude_code") or _claude_code_mine(claude))):
            st["claude_code"] = dict(time=time.strftime("%m-%d %H:%M"))
            _p("② Claude Code:MCP 已接上 ✅")
            done = True
        elif "already exists" in out:
            _p("② Claude Code:已经有一条叫 seeu 的,看不出是不是指着这份 SeeU,没动、也没记成这份接的。\n"
               f"   想换成这份:先运行 claude mcp remove -s user {NAME},再运行一次接入")
        else:
            _p(f"② Claude Code:接 MCP 失败:{out[-300:]}")
    else:
        _p("② 没有 claude 命令,Claude Code 这边跳过")
    sk = _skills_dir()
    if os.path.exists(sk) and not os.path.exists(os.path.join(sk, MARK)):
        _p(f"③ Skill 那个位置已经有别的东西,没动:{sk}")
    elif _put_skill(sk):                 # 删 / 拷出错说人话,接着往下走
        st["skill"] = sk
        _p(f"③ Skill 已装 → {sk}")
    _save(st)
    n = probe()
    _p(f"④ 试连一次 {'✅ 能连上,' + str(n) + ' 个工具' if n else '❌ 连不上(运行 python -m seeu mcp 看报错;没装 comtypes 先 python -m pip install comtypes)'}")
    if done:
        _p("\n好了。新开一个对话,说一句「用 SeeU 看一下记事本」试试。不想用了:python -m seeu 移除 claude")
    return 0 if (done and n) else 1


def _claude_code_mine(claude):
    """Claude Code 里那条叫 seeu 的是不是指着这份 SeeU(问 claude mcp get,看输出里有没有这份的 mcp_server.py)。问不出来 = 不是。"""
    try:
        r = subprocess.run([claude, "mcp", "get", NAME], capture_output=True, text=True, timeout=30)
        out = ((r.stdout or "") + (r.stderr or "")).replace("\\\\", "\\").replace("/", "\\").lower()
        return os.path.normpath(SERVER).replace("/", "\\").lower() in out
    except Exception:   # noqa: BLE001
        return False


def uninstall_claude():
    st = _load()
    bad = False                       # 桌面版这步失败也把 Claude Code、Skill 照常拆完,最后返回 1
    cfg = (st.get("claude_desktop") or {}).get("config") or _desktop_cfg()
    if cfg and os.path.exists(cfg):
        d = _json_read_safe(cfg)
        servers = (d or {}).get("mcpServers")
        if d is None:
            _p(f"· Claude 桌面版:设置文件读不懂,没动:{cfg}。请手动删掉「mcpServers」里的 seeu")
            bad = True
        elif isinstance(servers, dict) and NAME in servers and not _json_mine(st.get("claude_desktop"), servers[NAME]):
            # 照 uninstall_json:叫 seeu 但不是这份接的(没有接入记录、也没指着这份),不删
            _p(f"· Claude 桌面版:设置里有一条叫 seeu 的,但不是这份 SeeU 接的,没动。真要删:打开 {cfg},手动删掉「mcpServers」里的 seeu")
        elif isinstance(servers, dict) and NAME in servers:
            _backup(cfg, "claude_desktop_before_remove")
            del servers[NAME]
            if _json_write(cfg, d):
                _p(f"· Claude 桌面版:已移除 seeu(只删这一条)→ {cfg}")
                _trim_backups("claude_desktop")
            else:
                bad = True            # 写不进:接入记录留着
    if not bad:
        st.pop("claude_desktop", None)
    claude = shutil.which("claude")   # 用找到的完整路径当命令(npm 装的是 claude.cmd)
    if st.get("claude_code") and claude:
        try:                          # 看结果、接住超时;失败照实说、记录留着
            r = subprocess.run([claude, "mcp", "remove", "-s", "user", NAME], capture_output=True, text=True, timeout=60)
            gone = r.returncode == 0 or "not found" in (r.stdout + r.stderr).lower()
        except (subprocess.TimeoutExpired, OSError):
            gone = False
        if gone:
            st.pop("claude_code", None)
            _p("· Claude Code:已移除 seeu")
        else:
            bad = True
            _p(f"· Claude Code:移除没成功,请手动运行:claude mcp remove -s user {NAME}")
    else:
        st.pop("claude_code", None)
    sk = st.pop("skill", None) or _skills_dir()
    if os.path.exists(os.path.join(sk, MARK)):
        if _rmtree(sk):
            _p(f"· Skill 已拿掉 → {sk}")
        else:
            st["skill"], bad = sk, True
    _save(st)
    if bad:
        _p("其余都拆了,上面说没成功的那一条请照提示手动处理。")
        return 1
    _p("移除好了。Claude 开着的话退出再开。")
    return 0


# ---------------------------------------------------------------- Codex

def _codex_home():
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def _codex_cfg():
    return os.path.join(_codex_home(), "config.toml")


def _codex_skill_dir():
    return os.path.join(_codex_home(), "skills", NAME)


def _sys32(*parts):
    """System32 里系统程序的全路径(裸写程序名会先找当前目录,同名程序能顶替;照 ocr.py / openapp.py 的写法)。找不到退回程序名。"""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    p = os.path.join(root, "System32", *parts)
    return p if os.path.exists(p) else parts[-1]


def _codex_app():
    """装了 Codex App(微软商店里叫 ChatGPT,包名 OpenAI.Codex)就返回版本号。刚装完、没打开过时
    还没有 .codex 文件夹,也没有 codex 命令,只能这样认。"""
    if sys.platform != "win32":
        return None
    try:
        r = subprocess.run([_sys32("WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile", "-NonInteractive", "-Command", "(Get-AppxPackage OpenAI.Codex).Version"],
                           capture_output=True, text=True, timeout=30, creationflags=0x08000000)   # 不弹黑窗
        return r.stdout.strip() or None
    except Exception:
        return None


def _codex_found():
    """有 codex 命令,或者有 .codex 文件夹,或者装了 Codex App(没打开过也算:先把设置写好,App 第一次打开就读到)。"""
    return bool(shutil.which("codex") or os.path.isdir(_codex_home()) or _codex_app())


def _read_text(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:     # newline="":原样读,Windows 换行不被改掉
            return f.read()
    except OSError:
        return ""


def _toml_str(s):
    """TOML 基本字符串:JSON 的转义写法 TOML 也认(\\\\、\\"、\\uXXXX)。"""
    return json.dumps(s, ensure_ascii=False)


_HDR = re.compile(r'^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(#.*)?$')
_SEEU_SEC = re.compile(r'^mcp_servers\s*\.\s*(seeu|"seeu"|\'seeu\')(\s*\..*)?$')


def _codex_section(text):
    """找 [mcp_servers.seeu](连同它的子表,如 [mcp_servers.seeu.env])。
    返回 (起始行, 结束行(不含), 这几行的原文);没有返回 None。
    另外几种写法(inline 表、[mcp_servers] 下面 seeu = {...}、顶层 mcp_servers.seeu.command = …)返回 (-1, -1, "")
    = 有,但不是一节,不敢动。"""
    lines = text.splitlines(keepends=True)
    start = end = None
    cur = ""
    for i, ln in enumerate(lines):
        m = _HDR.match(ln)
        if m:
            cur = m.group(1).replace(" ", "")
            hit = bool(_SEEU_SEC.match(cur))
            if hit and start is None:
                start = i
            elif not hit and start is not None and end is None:
                end = i
            continue
        t = ln.strip()
        if start is None and not t.startswith("#"):
            if cur == "mcp_servers" and re.match(r'^("seeu"|\'seeu\'|seeu)\s*[=.]', t):
                return (-1, -1, "")
            if cur == "" and re.match(r'^mcp_servers\s*\.\s*("seeu"|\'seeu\'|seeu)\s*[=.]', t):
                return (-1, -1, "")
            if cur == "" and re.match(r'^mcp_servers\s*=.*\bseeu\b', t):
                return (-1, -1, "")
    if start is None:
        return None
    end = len(lines) if end is None else end
    # 往回带上紧挨着的、我们自己写的那行说明
    if start > 0 and lines[start - 1].startswith(_MARK_LINE):
        start -= 1
    # 尾巴上的空行不算这一节的(留给后面那节)
    while end > start and not lines[end - 1].strip():
        end -= 1
    return (start, end, "".join(lines[start:end]))


_MARK_LINE = "# SeeU:"


def _mine_codex(sec_text):
    """这一节是不是指着这份 SeeU(设置里路径是转义过的写法)。"""
    return _toml_str(SERVER)[1:-1] in sec_text


def _codex_block():
    return (f"{_MARK_LINE}python -m seeu 移除 codex 会删掉这一节\n"
            f"[mcp_servers.{NAME}]\n"
            f"command = {_toml_str(_python())}\n"
            f"args = [{_toml_str(SERVER)}]\n"
            f"startup_timeout_sec = 60\n")


def _toml_ok(text):
    """写完核对:能用 tomllib 就真解析一遍,看 seeu 那条指着这份;没有 tomllib(3.10)就退回只看那一节在不在。"""
    try:
        import tomllib
    except ImportError:
        sec = _codex_section(text)
        return bool(sec and sec[0] >= 0 and _mine_codex(sec[2]))
    try:
        d = tomllib.loads(text)
    except Exception:
        return False
    e = (d.get("mcp_servers") or {}).get(NAME) or {}
    return e.get("command") == _python() and e.get("args") == [SERVER]


def _write_text(path, text):
    path = _real(path)               # 软链接写到它指着的文件
    tmp = path + ".seeu_tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    _keep_mode(path, tmp)
    os.replace(tmp, path)


def install_codex():
    _p("SeeU 接入 Codex(Windows)\n")
    if not _codex_found():
        _p("① 没找到 Codex(没有 codex 命令、没有 %USERPROFILE%\\.codex,也没装 ChatGPT / Codex App)。"
           "先装:https://learn.chatgpt.com/docs/windows/windows-app ,装好再运行这条。")
        return 1
    _p(f"① 找到 Codex ✅({'有 codex 命令' if shutil.which('codex') else _codex_home() if os.path.isdir(_codex_home()) else 'Codex App 装了,还没打开过'})")
    cfg = _codex_cfg()
    st = _load()
    text = _read_text(cfg)
    sec = _codex_section(text)
    if sec:
        if sec[0] >= 0 and _mine_codex(sec[2]):
            _p(f"② 已经接过了({cfg})。要重接先运行:python -m seeu 移除 codex")
        else:
            _p(f"② {cfg} 里已经有一条叫 seeu 的,不是这份 SeeU 接的,没动。")
            return 1
    else:
        os.makedirs(os.path.dirname(cfg), exist_ok=True)
        existed = os.path.exists(cfg)
        b = _backup(cfg, "codex") if existed else None
        nl = "\r\n" if "\r\n" in text else "\n"                  # 跟着文件原来的换行写法
        sep = "" if (not text or text.endswith(nl * 2)) else (nl if text.endswith(nl) else nl * 2)
        new = text + sep + _codex_block().replace("\n", nl)
        _write_text(cfg, new)
        if not _toml_ok(_read_text(cfg)):
            if b:
                shutil.copy2(b, cfg)
            else:
                os.remove(cfg)
            _p(f"② 写进去以后核对不对,已还原成原样,没接上。请把 {cfg} 发给我们看看。")
            return 1
        st["codex"] = dict(time=time.strftime("%m-%d %H:%M"), backup=b, config=cfg, created=not existed)
        _p(f"② 已写进 {cfg} ✅" + (f"(备份 {b})" if b else "(文件是新建的)"))
    sk = _codex_skill_dir()
    if os.path.exists(sk) and not os.path.exists(os.path.join(sk, MARK)):
        _p(f"③ Skill 那个位置已经有别的东西,没动:{sk}")
    elif _put_skill(sk):                 # 删 / 拷出错说人话,接着往下走
        st.setdefault("codex", {})["skill"] = sk
        _p(f"③ Skill 已装 → {sk}")
    _save(st)
    n = probe()
    _p(f"④ 试连一次 {'✅ 能连上,' + str(n) + ' 个工具' if n else '❌ 连不上(运行 python -m seeu mcp 看报错;没装 comtypes 先 python -m pip install comtypes)'}")
    _p("\n好了。Codex 开着的话先退出再开,说一句「用 SeeU 看一下记事本」试试。"
       "\nCodex 第一次调 SeeU 可能会问要不要允许,点允许就行。不想用了:python -m seeu 移除 codex")
    return 0 if n else 1


def uninstall_codex():
    st = _load()
    rec = st.get("codex") or {}
    cfg = rec.get("config") or _codex_cfg()
    _p("SeeU 移除 Codex(Windows)\n")
    text = _read_text(cfg)
    sec = _codex_section(text) if text else None
    other = bool(sec) and (sec[0] < 0 or not _mine_codex(sec[2]))      # 那条不是这份接的:没动设置,备份也不清
    if not sec:
        _p("· 设置里本来就没有 SeeU")
    elif other:
        _p(f"· {cfg} 里那条 seeu 不是这份 SeeU 接的(或者不是一整节),没动。真要删:打开这个文件,手动删掉 seeu 那几行。")
    else:
        lines = text.splitlines(keepends=True)
        rest = lines[:sec[0]] + lines[sec[1]:]
        while rest and not rest[-1].strip():         # 删掉我们追加时多出来的空行
            rest.pop()
        new = "".join(rest)
        if new and not new.endswith("\n"):
            new += "\r\n" if "\r\n" in text else "\n"
        b = rec.get("backup")
        if rec.get("created") and not new.strip():
            _backup(cfg, "codex_before_remove")
            os.remove(cfg)
            _p("· MCP 已拿掉,设置文件是接入时新建的,已删掉 ✅")
        else:
            _backup(cfg, "codex_before_remove")
            if b and os.path.exists(b) and _read_text(b).rstrip() == new.rstrip():
                shutil.copy2(b, cfg)                     # 跟接入前一样 → 拿备份逐字还原(连结尾换行都一样)
                _p(f"· MCP 已拿掉,设置文件恢复成接入前的原样 ✅({cfg})")
            else:
                _write_text(cfg, new)
                _p(f"· MCP 已拿掉(只删了 seeu 那一节,别的没动)→ {cfg}")
    sk = rec.get("skill") or _codex_skill_dir()
    if os.path.exists(os.path.join(sk, MARK)):
        if not _rmtree(sk):              # Skill 删不掉 → 说人话(_rmtree 里说了)、记录留着下次再拆
            st["codex"] = dict(skill=sk, config=cfg)
            _save(st)
            return 1
        _p(f"· Skill 已拿掉 → {sk}")
    st.pop("codex", None)
    _save(st)
    if not other:
        _trim_backups("codex")
    _p("移除好了。Codex 开着的话退出再开。")
    return 0


# ---------------------------------------------------------------- 改 mcp.json 的三家(Cursor / Trae / VS Code;照 Mac 版 install_json)
# 这三家没有命令行,接入 = 往它的 mcp.json 里加一条 seeu(别的不动)。root = 放服务的键(VS Code 叫 servers,别家 mcpServers)。
# 🔴 路径是照各家公开说明 + Mac 版对应位置写的,Windows 上还没拿真客户端测过(见 win/README.md)。

def _env(name, default):
    return os.environ.get(name) or os.path.expanduser(default)


def _json_clients():
    home_, roaming, local = os.path.expanduser("~"), _env("APPDATA", r"~\AppData\Roaming"), _env("LOCALAPPDATA", r"~\AppData\Local")
    pf = [os.environ.get("ProgramFiles") or r"C:\Program Files", os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"]
    return {
        # variants:[(显示名, 设置文件, [认「装了」的文件夹 / 程序])];按顺序找第一个装了的
        "cursor": dict(label="Cursor", root="mcpServers", procs=("cursor.exe",), cmd="cursor", get="https://cursor.com/download",
                       variants=[("Cursor", os.path.join(home_, ".cursor", "mcp.json"),
                                  [os.path.join(home_, ".cursor"), os.path.join(roaming, "Cursor"),
                                   os.path.join(local, "Programs", "cursor", "Cursor.exe")])],
                       hint=("打开 Cursor(开着的话完全退出再开,开着时它不重读设置)。",
                             "Open Cursor (if it is open, quit it fully and reopen; it doesn't re-read the config while running).")),
        "trae": dict(label="Trae", root="mcpServers", procs=("trae cn.exe", "trae.exe"), cmd="trae",
                     get="https://www.trae.cn / https://www.trae.ai",
                     variants=[("Trae CN", os.path.join(roaming, "Trae CN", "User", "mcp.json"),
                                [os.path.join(roaming, "Trae CN"), os.path.join(local, "Programs", "Trae CN", "Trae CN.exe")]),
                               ("Trae", os.path.join(roaming, "Trae", "User", "mcp.json"),
                                [os.path.join(roaming, "Trae"), os.path.join(local, "Programs", "Trae", "Trae.exe")])],
                     hint=("Trae 开着的话退出再开。", "If Trae is open, quit and reopen it.")),
        "vscode": dict(label="VS Code", root="servers", procs=("code.exe",), cmd="code", get="https://code.visualstudio.com",
                       variants=[("Visual Studio Code", os.path.join(roaming, "Code", "User", "mcp.json"),
                                  [os.path.join(roaming, "Code"), os.path.join(local, "Programs", "Microsoft VS Code", "Code.exe")]
                                  + [os.path.join(d, "Microsoft VS Code", "Code.exe") for d in pf])],
                       hint=("VS Code 里打开 Copilot 对话(Agent 模式)。第一次用会问「信任工作区」,每个 SeeU 工具第一次用会问要不要允许,都点允许。",
                             "In VS Code open Copilot Chat (Agent mode). The first time it asks to trust the workspace, and each SeeU tool asks "
                             "for permission on first use: allow both.")),
        # Kilo Code 是 VS Code 插件(也有命令行),设置是用户级 %USERPROFILE%\.config\kilo\kilo.jsonc 的「mcp」
        # (同 Mac;装没装、设置在哪见 _json_app 的 kilo 分支)。插件自带的 kilo.exe 在 VS Code 底下跑 → 父进程链先碰到 kilo.exe
        "kilo": dict(label="Kilo Code", root="mcp", procs=("kilo.exe",), cmd="kilo", get="VS Code 插件市场搜 Kilo Code(或 https://kilo.ai)",
                     variants=[("Kilo Code", os.path.join(home_, ".config", "kilo", "kilo.jsonc"), [])],
                     hint=("在 VS Code 里按 Ctrl+Shift+P,运行「Kilo Code: Reload Config and Skills」(或重开 VS Code),Kilo 才会读到 SeeU。",
                           "In VS Code press Ctrl+Shift+P and run \"Kilo Code: Reload Config and Skills\" (or reopen VS Code) so Kilo picks up SeeU.")),
        # Google 反重力(独立 App 2.x),全局配置 %USERPROFILE%\.gemini\config\mcp_config.json(同 Mac;Win11
        #   反重力首启自己建成空文件)。让 AI 自己装时它只装不接(问接哪家),接时偶尔写进 2.0 前的老位置 —— 一键接入直接写对。
        "antigravity": dict(label="Antigravity", root="mcpServers", procs=("antigravity.exe",), cmd="antigravity",
                            get="https://antigravity.google/download",
                            variants=[("Antigravity", os.path.join(home_, ".gemini", "config", "mcp_config.json"),
                                       [os.path.join(local, "Programs", "antigravity", "Antigravity.exe"),
                                        os.path.join(home_, ".gemini", "antigravity")])],
                            hint=("完全退出反重力再打开,然后新开一个对话(开着的老对话里没有 SeeU 的工具)。"
                                  "在「Plugins → Installed → MCP Servers」里能看到 seeu 就是接上了。",
                                  "Quit Antigravity fully and reopen it, then start a new conversation (an open old conversation "
                                  "has no SeeU tools). seeu showing under \"Plugins → Installed → MCP Servers\" means it's connected.")),
    }


JSON_KEYS = ("cursor", "trae", "vscode", "kilo", "antigravity")


def _kilo_json():
    """Kilo 装了没 + 设置文件:已有 kilo.jsonc / kilo.json 用哪个,都没有就新建 kilo.jsonc(Kilo 自己默认写这个)。没装 (None, None)。"""
    import glob
    home_ = os.path.expanduser("~")
    d = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home_, ".config"), "kilo")   # Linux 借用这份,认 XDG
    ext = glob.glob(os.path.join(home_, ".vscode", "extensions", "kilocode.kilo-code-*"))
    if not (ext or shutil.which("kilo") or os.path.isdir(d)):
        return None, None
    for n in ("kilo.jsonc", "kilo.json"):
        if os.path.exists(os.path.join(d, n)):
            return "Kilo Code", os.path.join(d, n)
    return "Kilo Code", os.path.join(d, "kilo.jsonc")


def _json_app(key):
    """(装了的那个的显示名, 设置文件);没装 (None, None)。"""
    if key == "kilo":
        return _kilo_json()
    c = _json_clients()[key]
    for name, cfg, marks in c["variants"]:
        if any(os.path.exists(m) for m in marks):
            return name, cfg
    if shutil.which(c["cmd"]):                       # 装在别处但命令在:用第一种的位置
        return c["variants"][0][0], c["variants"][0][1]
    return None, None


def _json_denied(path):
    """这个设置文件是不是「没有权限读」(反重力的终端隔离环境不让碰 .gemini\\config)。"""
    try:
        with open(path, "rb"):
            return False
    except PermissionError as ex:
        # 文件被别的程序占着(WinError 32)也是 PermissionError,那不算「不让碰」;只认「拒绝访问」(5)
        return getattr(ex, "winerror", None) in (None, 5)
    except OSError:
        return False


DENIED_ZH = ("{tag}没有权限碰这个设置文件:{cfg}。有的 AI 客户端(比如 Google 反重力)不让它终端里的命令碰它自己的设置文件。"
             "请用你自己的改文件工具把下面这一条加进「{root}」(会弹批准框,请用户同意),别的不动:\n   {snip}\n"
             "   加好后完全退出客户端再打开,新开一个对话,用 SeeU 的 seeu_check 工具核对。")
DENIED_EN = ("{tag}No permission to touch this config file: {cfg}. Some AI clients (e.g. Google Antigravity) don't let commands in their "
             "terminal touch their own config. Use your own file-editing tool to add the entry below under \"{root}\" (it will ask the "
             "user to approve), leaving everything else alone:\n   {snip}\n"
             "   Then quit the client completely, reopen it, start a new conversation and check with SeeU's seeu_check tool.")


def _json_read_safe(path):
    """读 mcp.json。没有 / 空文件返回 {};读不懂(带注释、不是一组键值)返回 None。"""
    try:
        d = _json_read(path)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _json_entry(key):
    if key == "kilo":   # Kilo 的写法:command 是一整个数组,没有 args;type 叫 local(同 Mac)
        return {"type": "local", "command": [_python(), SERVER], "enabled": True}
    return {"type": "stdio", **_entry()} if key == "vscode" else _entry()


def _json_mine(rec, entry):
    """设置里这条叫 seeu 的是不是这份 SeeU 接的:内容里指着这份的 mcp_server.py,或跟接入记录里存的那条(entry)一模一样。
    原来只要有接入记录就算(记录可能是老文件夹接的,用户后来手写了一条别的 seeu,移除时会被删掉);
    老记录里没存 entry 的,只按「指着这份」认。"""
    if isinstance(rec, dict) and rec.get("entry") is not None and rec.get("entry") == entry:
        return True
    try:
        cmd = entry.get("command")
        return any(os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(SERVER))
                   for a in list(entry.get("args") or []) + (list(cmd) if isinstance(cmd, list) else []))
    except Exception:   # noqa: BLE001
        return False


def _pl(zh, en):
    """直接按语言打印(不过对照表:里面带路径,路径是数据)。"""
    from seeu.win import lang
    print(lang.L(zh, en), flush=True)


def _other_client_hint():
    """认不出客户端时只列一键接入的几家,模型照字面列成选项问用户 →
    补一段:别的 MCP 客户端直接把 SeeU 加进自己的 MCP 设置(给出 command / args)。带路径,不过对照表。"""
    snip = json.dumps({"mcpServers": {"seeu": {"command": _python(), "args": [SERVER]}}}, ensure_ascii=False)
    _pl("不在这几家(别的支持 MCP 的 AI 客户端,如 ZCode、DeepSeek、Kimi):不用问用户接哪家,直接把 SeeU 加进"
        "你自己这家的 MCP 设置(本机 stdio 服务,用户级),再按你那家的规矩重新加载或新开对话:\n"
        f"  {snip}\n  设置文件在哪、外层键名叫什么以你那家的说明为准;只加 seeu 这一条,别动别的。\n"
        # 反重力(同 Mac):写进这一版实际读的文件;重开后用工具核对,别在终端跑 check 代替
        "  要写进你这一版实际在读的那个设置文件:拿不准就先查你自己的说明,别凭印象(同一家换过版本,位置可能变了)。\n"
        "  加好后完全退出你这个客户端再打开,新开一个对话,用 SeeU 的 seeu_check 工具核对;你没有 seeu_ 开头的工具,"
        "就是设置没生效(多半写错了文件),回去查设置文件的位置,别改在终端里跑 check 代替。",
        "Not one of these (another MCP client, e.g. ZCode, DeepSeek, Kimi)? Don't ask the user which one: add SeeU to "
        "your own client's MCP settings (a local stdio server, user level), then reload or start a new conversation:\n"
        f"  {snip}\n  Where the settings file is and what the outer key is called follow your client's docs; "
        "add only the seeu entry and leave everything else alone.\n"
        "  Write it to the settings file your version actually reads: if unsure, check your own docs first instead of going "
        "from memory (the location may have changed between versions).\n"
        "  Then quit your client completely, reopen it, start a new conversation and check with SeeU's seeu_check tool; if you "
        "have no seeu_ tools, the settings didn't take effect (most likely the wrong file): go back and check the file location "
        "instead of running check in a terminal.")


def _stop_running(procs):
    """停掉这家拉起的 SeeU 服务(设置删了它察觉不到,会一直挂着;同 Mac 版)。
    只停:命令行里指着这份 mcp_server.py 的 Python 进程,而且上级进程链上有这家的程序。问不到命令行就不停(返回 0)。"""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
          "ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }")
    try:
        from seeu.win import safety as S
        r = subprocess.run([_sys32("WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile", "-NonInteractive", "-Command",
                            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + ps],
                           capture_output=True, timeout=15, creationflags=0x08000000)
        table = S._process_table()
    except Exception:   # noqa: BLE001
        return 0
    want = os.path.normcase(SERVER)
    n = 0
    for ln in r.stdout.decode("utf-8", "replace").splitlines():
        pid, _, cmd = ln.partition("\t")
        if not pid.strip().isdigit() or int(pid) == os.getpid() or want not in os.path.normcase(cmd):
            continue
        cur, seen, hit = int(pid), set(), False
        while cur and cur not in seen and cur in table:
            seen.add(cur)
            cur, name = table[cur][0], table[cur][1].lower()
            if name in procs:
                hit = True
                break
            if name in ("kilo.exe", "kilo"):     # Kilo 拉起的(上面才是 VS Code),移除 VS Code 时别把它也停了
                break
        if hit:
            try:
                subprocess.run([_sys32("taskkill.exe"), "/PID", pid.strip(), "/F"], capture_output=True, timeout=10, creationflags=0x08000000)
                n += 1
            except Exception:   # noqa: BLE001
                pass
    return n


def _json_apps(key):
    """装了的每一种(Trae 国内版、国际版可能都装着,原来只接第一个):[(显示名, 设置文件)]。
    一个都没装,照 _json_app 的老规矩(命令在就用第一种的位置);还是没有返回 []。"""
    if key != "kilo":
        c = _json_clients()[key]
        found = [(name, cfg) for name, cfg, marks in c["variants"] if any(os.path.exists(m) for m in marks)]
        if found:
            return found
    app, cfg = _json_app(key)
    return [(app, cfg)] if app else []


def _recs(st, key):
    """接入记录:一种一条。老格式是一条 dict;装了好几种时第一条下面挂 more。"""
    rec = st.get(key) or {}
    if not isinstance(rec, dict) or not rec:
        return []
    more = rec.get("more") if isinstance(rec.get("more"), list) else []
    return [{k: v for k, v in rec.items() if k != "more"}] + [r for r in more if isinstance(r, dict)]


def _set_recs(st, key, recs):
    recs = [r for r in recs if r]
    if not recs:
        st.pop(key, None)
    elif len(recs) == 1:
        st[key] = recs[0]
    else:
        st[key] = dict(recs[0], more=recs[1:])


def _rec_for(recs, cfg):
    k = os.path.normcase(os.path.normpath(str(cfg or "")))
    return next((r for r in recs if os.path.normcase(os.path.normpath(str(r.get("config") or ""))) == k), None)


def _install_json_one(key, c, app, cfg, tag=""):
    """接一种。返回 ("new", 记录) / ("already", None) / ("fail", None)。tag = 好几种时每行前面写是哪一种。"""
    d = _json_read_safe(cfg)
    snip = json.dumps({c["root"]: {NAME: _json_entry(key)}}, ensure_ascii=False)     # 给能直接抄的那段(Kilo 写法跟别家不同)
    if d is None and _json_denied(cfg):
        _pl("② " + DENIED_ZH.format(tag=tag, cfg=cfg, root=c["root"], snip=snip),
            "② " + DENIED_EN.format(tag=tag, cfg=cfg, root=c["root"], snip=snip))
        return "fail", None
    if d is None:
        _pl(f"② {tag}设置文件读不懂(可能带注释),没动:{cfg}\n   请手动在「{c['root']}」里加上 seeu 这一条(别的不动):\n   {snip}",
            f"② {tag}Can't parse the config (it may have comments), left it alone: {cfg}\n"
            f"   Add the seeu entry under \"{c['root']}\" by hand (leave the rest alone):\n   {snip}")
        return "fail", None
    servers = d.get(c["root"])
    if servers is not None and not isinstance(servers, dict):
        _pl(f"② {tag}设置文件里「{c['root']}」不是一组键值,没动:{cfg}", f"② {tag}\"{c['root']}\" in the config is not an object, left untouched: {cfg}")
        return "fail", None
    if NAME in (servers or {}):
        if not _json_mine(None, servers[NAME]):     # 叫 seeu 但不指着这份(文件夹挪过、别人手写的)→ 别说「接过了」
            _pl(f"② {tag}{cfg} 里已经有一条叫 seeu 的,但不指着这份 SeeU,没动。\n   打开这个文件,手动删掉「{c['root']}」里的 seeu,再运行一次接入",
                f"② {tag}{cfg} already has an entry named seeu, but it doesn't point at this copy of SeeU; left untouched.\n"
                f"   Open that file, delete seeu from \"{c['root']}\" by hand, then run the install again")
            return "fail", None
        _pl(f"{tag}已经接过了。要重接先运行:python -m seeu 移除 {key}", f"{tag}Already connected. To reconnect, first run: python -m seeu uninstall {key}")
        return "already", None
    # 记下写进去的那条(entry),以后只有内容跟它一样(或指着这份)才算这份接的
    rec = dict(time=time.strftime("%m-%d %H:%M"), config=cfg, created=not os.path.exists(cfg), backup=None, entry=_json_entry(key))
    if rec["created"]:
        _pl(f"② {tag}还没有设置文件,新建一个", f"② {tag}No config file yet, creating one")
        os.makedirs(os.path.dirname(cfg), exist_ok=True)
    else:
        rec["backup"] = _backup(cfg, key)
        _pl(f"② {tag}已备份设置 → {rec['backup']}", f"② {tag}Config backed up → {rec['backup']}")
    if not isinstance(d.get(c["root"]), dict):      # 没有这一项,或写着 null
        d[c["root"]] = {}
    d[c["root"]][NAME] = _json_entry(key)
    if not _json_write(cfg, d):
        if _json_denied(cfg) or not os.access(os.path.dirname(cfg) or ".", os.W_OK):
            _pl("   " + DENIED_ZH.format(tag=tag, cfg=cfg, root=c["root"], snip=snip),
                "   " + DENIED_EN.format(tag=tag, cfg=cfg, root=c["root"], snip=snip))
        return "fail", None
    _pl(f"③ {tag}MCP 已接上 ✅ → {cfg}", f"③ {tag}MCP connected ✅ → {cfg}")
    return "new", rec


def install_json(key):
    c = _json_clients()[key]
    lb = c["label"]
    _pl(f"SeeU 接入 {lb}(Windows)\n", f"Connecting SeeU to {lb} (Windows)\n")
    apps = _json_apps(key)
    if not apps:
        _pl(f"① 没找到 {lb}。先装:{c['get']},装好打开一次,再运行这条。",
            f"① {lb} not found. Install it first: {c['get']}, open it once, then run this again.")
        return 1
    _pl(f"① 找到 {'、'.join(a for a, _ in apps)} ✅", f"① Found {', '.join(a for a, _ in apps)} ✅")
    new, bad = 0, False
    for app, cfg in apps:
        tag = f"[{app}] " if len(apps) > 1 else ""
        res, rec = _install_json_one(key, c, app, cfg, tag)
        if res == "fail":
            bad = True
        elif res == "new":
            st = _load()                             # 每一种写完马上记(后面那种出错,前面接上的也有记录可移除)
            recs = [r for r in _recs(st, key) if _rec_for([r], cfg) is None] + [rec]
            _set_recs(st, key, recs)
            _save(st)
            new += 1
    if not new:
        return 1 if bad else 0
    n = probe()
    _pl(f"④ 试连一次 {'✅ 能连上,' + str(n) + ' 个工具' if n else '❌ 连不上(运行 python -m seeu mcp 看报错)'}",
        f"④ Test connection {'✅ OK, ' + str(n) + ' tools' if n else '❌ failed (run python -m seeu mcp to see the error)'}")
    _pl(f"\n好了。{c['hint'][0]}\n然后说一句「用 SeeU 看一下记事本」试试。\n不想用了:python -m seeu 移除 {key}",
        f"\nDone. {c['hint'][1]}\nThen try saying \"use SeeU to look at Notepad\".\nTo remove: python -m seeu uninstall {key}")
    return 0 if (n and not bad) else 1


def _uninstall_json_one(key, c, cfg, rec, tag=""):
    """移除一种。返回 "removed"(删了)/ "absent"(本来就没有)/ "notmine"(不是这份接的,不动)/ "fail"(设置读不懂、写不进)。"""
    d = _json_read_safe(cfg)
    if d is None:
        _pl(f"· {tag}设置文件读不懂,没动:{cfg}。请手动删掉「{c['root']}」里的 seeu",
            f"· {tag}Can't parse the config, left untouched: {cfg}. Remove seeu from \"{c['root']}\" by hand")
        return "fail"
    servers = d.get(c["root"])
    servers = servers if isinstance(servers, dict) else {}
    if NAME not in servers:
        _pl(f"· {tag}设置里本来就没有 SeeU", f"· {tag}SeeU wasn't in the config to begin with")
        return "absent"
    if not _json_mine(rec, servers[NAME]):
        _pl(f"· {tag}设置里有一条叫 seeu 的,但不是这份 SeeU 接的(没有接入记录,也没指着 {SERVER}),没动。\n  真要删:打开 {cfg},手动删掉「{c['root']}」里的 seeu\n\n没有要移除的。",
            f"· {tag}There is an entry named seeu, but this copy of SeeU didn't add it (no install record, and it doesn't point at {SERVER}); left untouched.\n"
            f"  To remove it anyway: open {cfg} and delete seeu from \"{c['root']}\"\n\nNothing to remove.")
        return "notmine"
    bak = _backup(cfg, key + "-before-remove")      # 移除也先备份(会整份重写)
    if bak:
        _pl(f"· {tag}已备份设置 → {bak}", f"· {tag}Config backed up → {bak}")
    servers.pop(NAME)
    if not servers:
        d.pop(c["root"], None)
    if (rec or {}).get("created") and not d:
        os.remove(cfg)
        _pl(f"· {tag}MCP 已拿掉,设置文件是接入时新建的,已删掉 ✅", f"· {tag}MCP removed; the config file was created by the install, so it was deleted ✅")
    else:
        if not _json_write(cfg, d):
            return "fail"
        _pl(f"· {tag}MCP 已拿掉(只删了 seeu 这一条,别的没动)✅", f"· {tag}MCP removed (only the seeu entry, nothing else was touched) ✅")
    return "removed"


def uninstall_json(key):
    c = _json_clients()[key]
    lb = c["label"]
    st = _load()
    recs = _recs(st, key)
    _pl(f"SeeU 移除 {lb}\n", f"Removing SeeU from {lb}\n")
    # 装了的每一种都看(Trae 两种都装着时原来只拆第一种),记录里接过的也算上(装法换了位置也能拆)
    cfgs = [cfg for _, cfg in _json_apps(key)]
    for r in recs:
        if r.get("config") and _rec_for([{"config": x} for x in cfgs], r["config"]) is None:
            cfgs.append(r["config"])
    if not cfgs:
        _pl(f"没装 {lb},不用移除", f"{lb} isn't installed, nothing to remove")
        return 0
    left, bad, outs = [], False, []
    for cfg in cfgs:
        tag = f"[{cfg}] " if len(cfgs) > 1 else ""
        rec = _rec_for(recs, cfg)
        res = _uninstall_json_one(key, c, cfg, rec, tag)
        outs.append(res)
        if res == "fail":
            bad = True
            if rec:
                left.append(rec)                    # 没拆成的记录留着
    if not bad and outs and all(o == "notmine" for o in outs):
        return 0                                    # 只有别人接的 seeu:什么都没动(同原来)
    k = _stop_running(c["procs"])
    if k:
        _pl(f"· 停掉了 {lb} 拉起的 SeeU({k} 个)", f"· Stopped the SeeU server(s) started by {lb} ({k})")
    st = _load()
    _set_recs(st, key, left)
    _save(st)
    if bad:
        return 1
    if "notmine" not in outs:
        _trim_backups(key)
    _pl(f"\n移除好了。{lb} 开着的话退出再开。", f"\nRemoved. If {lb} is open, quit and reopen it.")
    return 0


def _auto():
    """父进程链上认出是哪家在跑这条命令。"""
    # 反重力把跑命令的终端放进隔离环境,往上只看得到 powershell,语言服务 / Antigravity.exe
    #   在进程快照里看不到(链断了)→ 先认它给终端设的环境变量
    if os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("ANTIGRAVITY_LS_ADDRESS"):
        return "antigravity"
    try:
        from seeu.win import safety as S
        table = S._process_table()
    except Exception:
        return None
    cur, seen = os.getpid(), set()
    while cur and cur not in seen and cur in table:
        seen.add(cur)
        parent, name = table[cur]
        n = name.lower()
        if n in ("kilo.exe", "kilo"):              # Kilo 插件在 VS Code 里跑,不认它会被当成 VS Code(Copilot)接错地方
            return "kilo"
        if "codex" in n:
            return "codex"
        if n.startswith("claude"):
            return "claude"
        if n == "cursor.exe":
            return "cursor"
        if n in ("trae.exe", "trae cn.exe"):
            return "trae"
        if n == "code.exe":
            return "vscode"
        if n == "antigravity.exe":                 # 反重力的命令挂在 language_server.exe 下,再往上是 Antigravity.exe
            return "antigravity"
        cur = parent
    return None


def main(cmd, args):
    which = (args[0] if args else "").lower()
    if which == "raycast":      # Raycast 接法只在 Mac 上测过;Windows 版 Raycast 照标准配置在它自己的 MCP 设置里加
        if cmd in ("接入", "install"):
            write_pointer()
        # Raycast 官方说明「Install MCP Servers」标着 Mac 和 Windows 都能用;Windows 上还没
        _p("Windows 版 Raycast 也能接(要 Raycast Pro):唤出 Raycast → 搜「Install MCP Server」→ 名称 SeeU、Transport 选 Standard Input/Output、"
           "Command 填 npx、Arguments 填 -y seeu-computeruse → 安装(要先装 Node.js)。删的话在「Manage MCP Servers」里删掉 SeeU。"
           "这套接法目前只在 Mac 上测试过。\n"
           "Raycast for Windows can connect too (needs Raycast Pro): open Raycast → Install MCP Server → Name SeeU, Transport Standard "
           "Input/Output, Command npx, Arguments -y seeu-computeruse → install (Node.js required). To remove it, delete SeeU in "
           "Manage MCP Servers. This setup has only been tested on the Mac so far.")
        return 0
    if which in ("千问", "qianwen", "qwen"):
        if cmd in ("接入", "install"):
            write_pointer()
            _p(QIANWEN_HOW_ZH)
        else:
            _p(QIANWEN_REMOVE_ZH)
        return 0
    if cmd in ("接入", "install"):
        write_pointer()
    if which in ("自动", "auto"):
        which = _auto() or ""
        if not which:
            _p("认不出是在哪家 AI 里运行的,请写明:python -m seeu 接入 claude|codex|cursor|trae|vscode|kilo|antigravity")
            _other_client_hint()
            return 2
    if cmd in ("接入", "install") and not args:
        return status()
    inst = cmd in ("接入", "install")
    fn = {"claude": (install_claude, uninstall_claude), "codex": (install_codex, uninstall_codex)}.get(which)
    fn = fn[0 if inst else 1] if fn else ((lambda: (install_json if inst else uninstall_json)(which)) if which in JSON_KEYS else None)
    if fn is not None:
        # 整个接入 / 移除拿一把锁(两个窗口同时跑会互相盖掉接入记录);
        # 文件操作出错(备份不了、被占用、没权限)说一句人话,不出英文 traceback
        try:
            with _state_lock():
                return fn()
        except LockBusy:
            _pl("· 另一个窗口正在接入 / 移除 SeeU,等它跑完再运行这条(等了 15 秒还没完)",
                "· Another window is connecting / removing SeeU right now; run this again when it finishes (waited 15 s)")
            return 1
        except OSError as ex:
            # 反重力终端的隔离环境连 SeeU 自己的状态文件夹(锁、接入记录)都不让写 → 接入没走到改设置那步。
            #   接 JSON 这几家时直接给「用你自己的改文件工具加这一段」,别只报权限错
            #   只在认出是反重力(环境变量 / 接的就是它)或确实是「拒绝访问」(WinError 5)时给;文件被占用照旧说「可能被占用」
            if isinstance(ex, PermissionError) and inst and which in JSON_KEYS and (
                    which == "antigravity" or os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("ANTIGRAVITY_LS_ADDRESS")
                    or getattr(ex, "winerror", None) == 5):
                c = _json_clients()[which]
                apps = _json_apps(which)
                cfg = apps[0][1] if apps else c["variants"][0][1]
                snip = json.dumps({c["root"]: {NAME: _json_entry(which)}}, ensure_ascii=False)
                _pl("· " + DENIED_ZH.format(tag="", cfg=cfg, root=c["root"], snip=snip),
                    "· " + DENIED_EN.format(tag="", cfg=cfg, root=c["root"], snip=snip))
                return 1
            _oserr(ex, "接入 / 移除", "Connecting / removing")
            return 1
    _p("Windows 预览版现在支持接 Claude、Codex、Cursor、Trae、VS Code、Kilo Code、Antigravity:python -m seeu 接入 claude|codex|cursor|trae|vscode|kilo|antigravity    移除:python -m seeu 移除 claude|codex|cursor|trae|vscode|kilo|antigravity")
    return 2
