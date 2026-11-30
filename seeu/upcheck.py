"""自动检查更新:低频率去 GitHub 看一眼有没有新版,有就在悬浮标和「检查」结果里提示。

- 只问一句「最新发布的版本号是多少」(GitHub 公开接口,不带用户的任何信息,不上传截图 / 日志)。
- 频率:上次查成功后满 CHECK_EVERY_S(1 天)才再查;查失败(断网、GitHub 打不开、限流)隔 RETRY_S 再试。
  MCP 服务启动时、每次调工具时都会顺手看一眼「到点了没」,到点才在后台线程里查,不耽误正在干的活。
- 设置.json「自动检查更新」= 开(默认)/ 关;环境变量 SEEU_UPDATE_CHECK=0|1 优先。
  改:python3 -m seeu 设置 自动检查更新 开|关(AI 调要带本人原话,跟别的设置一样)。
- 记录放 home("seeu_upcheck.json"):{"checked": 上次成功时间, "tried": 上次尝试时间, "latest": "1.8.0", "url": 发布页}。
只用标准库:Mac / Windows / Linux 共用。
"""
import json
import os
import threading
import time
import urllib.request

from seeu import version

try:
    from seeu_lib import home as _home     # 开源包导出时改名成 seeu_lib
except Exception:   # noqa: BLE001
    _home = lambda *p: os.path.join(os.environ.get("SEEU_HOME") or os.path.expanduser("~/.seeu"), *p)

API = "https://api.github.com/repos/Mr-Bingoo/seeu-computeruse/releases/latest"
RELEASES = "https://github.com/Mr-Bingoo/seeu-computeruse/releases"
STATE = _home("seeu_upcheck.json")
CHECK_EVERY_S = 24 * 3600     # 查成功后隔一天再查
RETRY_S = 6 * 3600            # 查失败隔 6 小时再试(不连着打 GitHub)
HTTP_TIMEOUT_S = 6            # 硬上限:一次请求最多等这么久
_OFF = ("关", "off", "0", "false", "no", "否")
_lock = threading.Lock()
_running = [False]
_last_try = [0.0]             # 本进程上次去查的时间:记录文件存不下时也照样隔 RETRY_S 才再查


def enabled():
    v = os.environ.get("SEEU_UPDATE_CHECK")
    if v is None:
        try:
            from seeu.where import settings_file
            with open(settings_file(), encoding="utf-8-sig") as f:      # 记事本存的设置文件开头可能带 BOM
                v = json.load(f).get("自动检查更新")
        except Exception:   # noqa: BLE001
            v = None
    return str(v if v is not None else "开").strip().lower() not in _OFF


_ON = ("开", "on")
_SET_KEYS = ("自动检查更新", "update-check")


def settings_line(en=False):
    """「设置」命令不带参数时列的那一行(三个系统共用)。"""
    v = "开" if enabled() else "关"
    env = os.environ.get("SEEU_UPDATE_CHECK") is not None
    if en:
        return f"update-check: {'on' if v == '开' else 'off'}  (on / off)" + ("   (SEEU_UPDATE_CHECK overrides it)" if env else "")
    return f"自动检查更新: {v}  (开 = on / 关 = off)" + ("   (以环境变量 SEEU_UPDATE_CHECK 为准)" if env else "")


def settings_set(args, path, en=False):
    """Windows / Linux 的「设置」命令碰到 自动检查更新 / update-check 时调(Mac 走 act.SETTABLE)。
    不是这一项返回 None(调用方照旧处理);是 → 改 path 那份设置.json,返回退出码。"""
    if not args or args[0].lower() not in _SET_KEYS:
        return None
    if len(args) != 2 or args[1].lower() not in _ON + _OFF[:2]:
        print(f"Usage: {_py()} -m seeu set update-check on|off" if en else f"用法:{_py()} -m seeu 设置 自动检查更新 开|关")
        return 2
    from collections import OrderedDict
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f, object_pairs_hook=OrderedDict)
        if not isinstance(d, dict):
            raise ValueError("not a dict")
    except FileNotFoundError:
        d = OrderedDict()
    except Exception as ex:   # noqa: BLE001
        print(f"Can't read the settings file, not changed: {path} · {ex}" if en else f"设置文件读不出来,没改:{path} · {ex}")
        return 1
    v = "开" if args[1].lower() in _ON else "关"
    d["自动检查更新"] = v
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except OSError as ex:
        print(f"Couldn't save: {ex}" if en else f"保存不了:{ex}")
        return 1
    print(f"Changed: update-check → {'on' if v == '开' else 'off'}" if en else f"已改:自动检查更新 → {v}")
    return 0


def _load():
    try:
        with open(STATE, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:   # noqa: BLE001
        return {}


def _save(d):
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = f"{STATE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE)
    except Exception:   # noqa: BLE001
        pass


def _fetch():
    """问 GitHub 最新发布的版本号 → ("1.8.0", 发布页网址);失败抛异常。"""
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "SeeU-update-check"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as r:
        d = json.loads(r.read().decode("utf-8"))
    tag = str(d.get("tag_name") or "").strip().lstrip("vV")
    if not version._key(tag):
        return None, RELEASES                       # 标签认不出(带 -beta 之类):算查过了、不报新版,别每 6 小时重查
    return tag, str(d.get("html_url") or RELEASES)


def _vk(v):
    """比较用的版本号:补齐三位,「1.8」=「1.8.0」;认不出返回 ()。"""
    k = version._key(v)
    return tuple(list(k) + [0] * (3 - len(k))) if k else ()


def due(now=None, st=None):
    """到点该查了没(只看时间,不联网)。"""
    now = time.time() if now is None else now
    st = _load() if st is None else st
    if now - _last_try[0] < RETRY_S:              # 记录文件写不进去时靠这个,别每次调工具都去问一次
        return False
    if now - _ts(st.get("checked"), now) < CHECK_EVERY_S:
        return False
    return now - _ts(st.get("tried"), now) >= RETRY_S


def _ts(v, now):
    """记录里的时间 → 秒;坏值、比现在还晚(时钟往回调过)都当没查过,不然会一直不查。"""
    try:
        t = float(v or 0)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if t != t or t > now + 60 else t


def check_now(fetch=None):
    """真去查一次(同步)。返回最新版本号,失败返回 None。fetch 可换成假的(测试用)。"""
    st = _load()
    st["tried"] = _last_try[0] = time.time()
    try:
        latest, url = (fetch or _fetch)()
    except Exception:   # noqa: BLE001   断网 / 被墙 / 限流:安静放弃,过 RETRY_S 再试
        _save(st)
        return None
    st["checked"] = time.time()
    if latest:                                  # 标签认不出时不动之前查到的新版,别把提醒抹掉
        st.update(latest=latest, url=url)
    _save(st)
    return latest


def maybe_check():
    """到点了就在后台线程里查一次;没开、没到点、已经在查,什么都不做。立刻返回,不等网络。"""
    if not enabled() or not due():
        return False
    with _lock:
        if _running[0]:
            return False
        _running[0] = True

    def run():
        try:
            check_now()
        finally:
            _running[0] = False
    threading.Thread(target=run, name="seeu-upcheck", daemon=True).start()
    return True


def how_to_update():
    """按装法说怎么更新。"""
    try:
        from seeu.where import as_plugin, as_pip
        plugin, pip = as_plugin(), as_pip()
    except Exception:   # noqa: BLE001
        plugin = pip = False
    if pip:     # PyPI 装的
        return ("跟 AI 说「更新 SeeU」;或照装法自己更新:客户端里填 uvx seeu-computeruse@latest 的重开客户端即可,"
                "没写 @latest 的先运行 uv cache clean seeu-computeruse 再重开;uv tool / pipx 装的运行 uv tool upgrade / pipx upgrade seeu-computeruse")
    if plugin:
        return ("跟 AI 说「更新 SeeU」;或在 Claude Code 运行 claude plugin update seeu、"
                "Codex 运行 codex plugin marketplace upgrade seeu-computeruse,再新开一个会话")
    return f"跟 AI 说「更新 SeeU」;或自己运行 {_py()} -m seeu update"


def _py():
    return "python" if os.name == "nt" else "python3"     # Windows 上叫 python(同 README)


def notice():
    """有新版 → dict(latest, current, url, how);没有 / 没开 / 没查过 → None。只读记录,不联网。"""
    if not enabled():
        return None
    st = _load()
    latest, cur = str(st.get("latest") or ""), version.current()
    if not latest or not _vk(cur) or not _vk(latest) or _vk(latest) <= _vk(cur):
        return None
    return dict(latest=latest, current=cur, url=st.get("url") or RELEASES, how=how_to_update())


def how_en(n=None):
    """英文的「怎么更新」(按装法,同 how_to_update)。"""
    how = (n or {}).get("how") or how_to_update()
    if "uv cache clean" in how:     # PyPI 装的(英文原来只认插件版 / git 版,会叫人跑 python3 -m seeu update)
        return ("tell the AI \"update SeeU\"; if your client runs uvx seeu-computeruse@latest just restart it, otherwise run "
                "uv cache clean seeu-computeruse (uv tool / pipx: uv tool upgrade / pipx upgrade seeu-computeruse), then restart the AI app")
    return ("tell the AI \"update SeeU\", or run claude plugin update seeu (Claude Code) / "
            "codex plugin marketplace upgrade seeu-computeruse (Codex), then start a new session") if "plugin" in how \
        else f"tell the AI \"update SeeU\", or run {_py()} -m seeu update"


def notice_line():
    """给「检查」结果、工具结果末尾用的一句;没新版返回空串。"""
    n = notice()
    if not n:
        return ""
    how_en_ = how_en(n)
    return (f"🆕 A newer SeeU is out: v{n['latest']} (this one is v{n['current']}); it may fix bugs. Tell the user "
            f"(in their language) and ask whether to update — {how_en_}. Release notes: {n['url']}")
