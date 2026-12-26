"""一键接入 / 移除 SeeU(MCP + Skill)。第一版,支持 Codex、Claude(Claude Code 和桌面版 Code 页共用一份设置);
加 Cursor、Trae、VS Code(Copilot):这三家没有命令,直接改它们的 mcp.json(只加/删 seeu 这一条,别的不动)。

    python3 -m seeu 接入                 # 看哪家已接
    python3 -m seeu 接入 自动            # 认出是哪家 AI 在运行这条命令就接哪家(给 AI 自己装用)
    python3 -m seeu 接入 codex
    python3 -m seeu 接入 claude [--本项目]   # 默认所有项目;--本项目 只给当前文件夹
    python3 -m seeu 接入 cursor|trae|vscode|kilo
    python3 -m seeu 移除 codex|claude|cursor|trae|vscode|kilo
    python3 -m seeu 接入 千问|raycast     # 这两家只能在它们界面上加:留「SeeU 装在这儿」的纸条 + 打印怎么加
加 Kilo Code:VS Code 插件 / 命令行都读 ~/.config/kilo/kilo.jsonc 的「mcp」(格式跟别家不同,见 _entry)。

做的事:找到那家的命令 → 备份设置 → 用那家自带的命令接 MCP → 装 Skill(没装过才装)→ 试连 → 查授权、说清授给谁。
记录放 ~/.seeu/seeu_接入.json,备份放 ~/.seeu/seeu_接入备份/。
🔴 `codex mcp add/remove` 会重写整份 config.toml(打乱顺序、丢空的 args = []),所以移除时设置没被别人改过就整份拿备份恢复。
"""
import hashlib
import re
import json
import os
import shutil
import subprocess
import sys
import time
from seeu_lib import home   # 状态/日志目录统一取法(SEEU_HOME,没设 = ~/.seeu;开源包里默认 ~/.seeu)

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "mcp_server.py")
SKILL = os.path.join(HERE, "skill")
STATE = home("seeu_接入.json")
BAK = home("seeu_接入备份")
NAME = "seeu"

CLIENTS = {
    "codex": dict(label="Codex", cmd="codex", app="ChatGPT", config="~/.codex/config.toml", skills="~/.codex/skills",
                  get="https://developers.openai.com/codex(装好后终端里能运行 codex)"),
    "claude": dict(label="Claude", cmd="claude", app="Claude", config="~/.claude.json", skills="~/.claude/skills",
                   get="https://claude.com/claude-code(装好后终端里能运行 claude)"),
}
# 改 mcp.json 接入的几家(Cursor / Trae / VS Code,逐个接通过;加 Kilo):没有命令行,接入 = 往 mcp.json 里加一条。root = 放服务的键(VS Code 叫 servers,别家 mcpServers)。
# apps = 认 App 用的 .app 名(按顺序找第一个装了的);config 跟着 App 走。授权对象 = 系统设置里显示的名字。
JSON_CLIENTS = {
    "cursor": dict(label="Cursor", apps={"Cursor": "~/.cursor/mcp.json"}, root="mcpServers",
                   get="https://cursor.com/download",
                   hint="打开 Cursor(开着的话 ⌘Q 退出再开,开着时它不重读设置)。"),
    "trae": dict(label="Trae", apps={"Trae CN": "~/Library/Application Support/Trae CN/User/mcp.json",
                                     "Trae": "~/Library/Application Support/Trae/User/mcp.json"}, root="mcpServers",
                 get="https://www.trae.cn(国内版)或 https://www.trae.ai(国际版)",
                 hint="Trae 开着也会自己读到,几秒内连上。(国际版 Trae 还没测过)"),
    "vscode": dict(label="VS Code", apps={"Visual Studio Code": "~/Library/Application Support/Code/User/mcp.json"},
                   root="servers", get="https://code.visualstudio.com(Copilot 已内置,登录 GitHub 就能用)",
                   hint="VS Code 里 ⌃⌘I 打开 Copilot 对话(Agent 模式)。第一次用会问「信任工作区」,"
                        "每个 SeeU 工具第一次用会问「Allow tool from seeu?」,都点允许。"),
    # Kilo 是 VS Code 插件(也有命令行),不是 App → 认法见 _json_app;设置是用户级 ~/.config/kilo/kilo.jsonc
    "kilo": dict(label="Kilo Code", apps={}, root="mcp", get="VS Code 插件市场搜 Kilo Code(或 https://kilo.ai)",
                 hint="Kilo 不会自己重读设置(新开对话也读不到):VS Code 里 ⌘⇧P →"
                      "「Kilo Code: Reload Config and Skills」,再新开一个 Kilo 对话。"),
    # Google 反重力(独立 App 2.x)读的全局配置是 ~/.gemini/config/mcp_config.json(反重力 App 自带说明里写明);
    #   2.0 以前的老位置 ~/.gemini/antigravity/mcp_config.json 现在不读 —— 让 AI 自己加时它写错过,重开后接不上。
    #   这个文件反重力 / Gemini 应用常先建成 0 字节空文件,_json_read 当成没有配置。
    "antigravity": dict(label="Antigravity", apps={"Antigravity": "~/.gemini/config/mcp_config.json"}, root="mcpServers",
                        get="https://antigravity.google/download",
                        hint="⌘Q 完全退出反重力再打开,然后新开一个对话(开着的老对话里没有 SeeU 的工具)。"
                             "在「Plugins → Installed → MCP Servers」里能看到 seeu 就是接上了。"),
}
ALL = list(CLIENTS) + list(JSON_CLIENTS)
# 父进程里出现这些 App 名 = 正在这家里跑
HOST_APPS = {"Claude": "claude", "ChatGPT": "codex", "Codex": "codex", "Cursor": "cursor", "Trae CN": "trae",
             "Trae": "trae", "Visual Studio Code": "vscode", "kilo": "kilo", "Antigravity": "antigravity"}
# Kilo 插件在 VS Code 里跑,父进程链 = 它自带的 kilo 程序 → VS Code;不认 kilo 会被当成 VS Code(Copilot)接错地方
HOST_BINS = ("kilo",)


SYS_PY_DIRS = ("/Applications/Xcode", "/Library/Developer/CommandLineTools", "/usr/bin/", "/System/Library/Frameworks/Python")


def system_python(exe=None):
    """Mac 上这个 Python 是不是系统自带的那个(/usr/bin/python3 和它转去的 Xcode / 命令行工具里的真身)。"""
    exe = exe or sys.executable
    return exe.startswith(SYS_PY_DIRS) or os.path.realpath(exe).startswith(SYS_PY_DIRS)


def _python():
    """写进设置的 Python:系统那个是 /usr/bin/python3 转到 Xcode / 命令行工具里的真身,真身路径升级就变 → 写入口那个。
    装了 Homebrew / pyenv / conda 的 Mac,终端里的 python3 不是系统那个;README 第 1 步把库装进了系统 Python,
    这里却把 Homebrew 的写进客户端 → 连得上、真用时缺库,「检查」给的命令又是已经跑过的那条,绕不出来。
    Mac 上一律写系统那个(插件启动器、README、检查给的命令都是它)。"""
    exe = sys.executable
    if os.path.exists("/usr/bin/python3") and (exe.startswith(("/Applications/Xcode", "/Library/Developer/CommandLineTools"))
                                              or not system_python(exe)):
        if not system_python(exe):
            _p(f"注意:你现在用的是 {exe},SeeU 在 Mac 上用系统自带的 /usr/bin/python3,接入时写的是它"
               "(库要装在它下面:/usr/bin/python3 -m pip install --user …,见 README)")
        return "/usr/bin/python3"
    return exe


def _p(s):
    print(s, flush=True)


def other_client_hint():
    """install auto 认不出客户端时补的那段。ZCode:原来只列一键接入的几家,模型照字面
    把这几家列成选项去问用户;Mac 那次是模型自己想到改配置。→ 直接告诉 AI 把 SeeU 加进它自己这家的 MCP 设置。"""
    import json as _json
    snip = _json.dumps({"mcpServers": {"seeu": {"command": _python(), "args": [SERVER]}}}, ensure_ascii=False)
    return ("不在这几家(别的支持 MCP 的 AI 客户端,如 ZCode、DeepSeek、Kimi):不用问用户接哪家,直接把 SeeU 加进"
            "你自己这家的 MCP 设置(本机 stdio 服务,用户级),再按你那家的规矩重新加载或新开对话:\n"
            f"  {snip}\n"
            "  设置文件在哪、外层键名叫什么以你那家的说明为准;只加 seeu 这一条,别动别的。\n"
            # 反重力:AI 凭印象写进了老版本的位置(反重力 2.0 起读 ~/.gemini/config/mcp_config.json),重开后接不上,
            #   还在终端里跑 check 说「权限没开」把用户带偏
            "  要写进你这一版实际在读的那个设置文件:拿不准就先查你自己的说明,别凭印象(同一家换过版本,位置可能变了)。\n"
            # 反重力:AI 加完配置只在终端跑了 check,缺的授权只列出来、没打开设置页,用户不知道去哪开
            f"  加好以后运行 {_python()} -m seeu check --open:缺的授权会打开那一页系统设置,把要开给谁原样告诉用户,"
            "开关请用户亲手打开(别替用户点)。系统设置一次只能显示一页:缺两项时先请用户开好这一页,再运行一次打开下一项。"
            "开完要完全退出你这个客户端再打开。\n"
            "  重开后新开一个对话,用 SeeU 的 seeu_check 工具核对;你没有 seeu_ 开头的工具,就是设置没生效(多半写错了文件),"
            "回去查设置文件的位置,别改在终端里跑 check 代替。\n"
            "Not one of these (another MCP client)? Don't ask the user which one: add SeeU to your own client's MCP settings "
            "(a local stdio server, user level) with the command and args above, then reload or start a new conversation. "
            "Write it to the settings file your version actually reads: if unsure, check your own docs first instead of going "
            "from memory (the location may have changed between versions). "
            f"Then run {_python()} -m seeu check --open: it opens the System Settings page for a missing permission; tell the user "
            "which app to switch on, word for word, and let them flip the switch themselves (don't click it for them). System "
            "Settings shows one page at a time: if two are missing, let the user finish this page, then run it again for the next. "
            "They must quit your client completely and reopen it afterwards. After that, start a new conversation and check with "
            "SeeU's seeu_check tool; if you have no seeu_ tools, the settings didn't take effect (most likely the wrong file): "
            "go back and check the file location instead of running check in a terminal.")


def _toml_norm(path, drop=None):
    """粗略把 toml 拆成 {(节, 键): 值},不管顺序;空 args、120 / 120.0 这类写法差别抹平。drop = 不比较的节(如 SeeU 自己那节)。
    Codex:接入后 App 会把整份设置重排一遍,按逐字比就误判成「用户改过」,不敢整份还原。"""
    out, sec = {}, ""
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return None
    for ln in lines:
        t = ln.strip()
        if not t or t.startswith("#"):
            continue
        if t.startswith("[") and t.endswith("]"):
            sec = t.strip("[]").strip()
            continue
        if drop and (sec == drop or sec.startswith(drop + ".")):
            continue
        if "=" not in t:
            return None                      # 多行数组之类看不懂 → 放弃,按老办法
        k, v = (x.strip() for x in t.split("=", 1))
        if k == "args" and v == "[]":
            continue
        if re.fullmatch(r"-?\d+\.0", v):
            v = v[:-2]
        out[(sec, k)] = v
    return out


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


RUN_TIMEOUT_CODE = 124


def _run(args, timeout=60, cwd=None):
    """超时 / 起不来(命令没了、cwd 没了)不再抛 traceback,返回 (非 0, 一句话原因)。"""
    if cwd and not os.path.isdir(cwd):
        cwd = None
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired:
        return RUN_TIMEOUT_CODE, f"{os.path.basename(str(args[0]))} {timeout} 秒没回话(超时)"
    except OSError as ex:
        return 127, f"{os.path.basename(str(args[0]))} 运行不了({type(ex).__name__}: {ex})"
    return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()


def host_chain():
    """父进程链上所有 .app 的名字(由近到远)。"""
    names, pid = [], os.getppid()
    for _ in range(20):
        try:
            out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True,
                                 timeout=3).stdout.strip()
        except Exception:
            break
        if not out:
            break
        ppid, comm = out.split(None, 1)
        n = os.path.basename(comm.split(".app/")[0]) if ".app/" in comm else os.path.basename(comm)
        if (".app/" in comm or n in HOST_BINS) and n not in names:
            names.append(n)
        if ppid in ("0", "1"):
            break
        pid = int(ppid)
    return names


def current_client():
    if os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("ANTIGRAVITY_LS_ADDRESS"):   # 同 Windows,先认反重力的环境变量
        return "antigravity"
    for n in host_chain():
        if n in HOST_APPS:
            return HOST_APPS[n]
    return None


# ---------------------------------------------------------------- 查看

def _codex_has():
    code, out = _run(["codex", "mcp", "get", NAME], timeout=30)
    return code == 0


def _claude_has(cwd=None):
    code, out = _run(["claude", "mcp", "get", NAME], timeout=60, cwd=cwd)
    return code == 0


def status():
    st = _load()
    _p("SeeU 接入情况(MCP + Skill):")
    for key, c in CLIENTS.items():
        if not shutil.which(c["cmd"]):
            _p(f"  {c['label']:<8} —  没装 {c['cmd']} 命令")
            continue
        rec = st.get(key)
        has = _codex_has() if key == "codex" else _claude_has()
        if rec:
            where = "只给 " + rec["cwd"] if rec.get("scope") == "local" else "所有项目"
            _p(f"  {c['label']:<8} ✅ 已接({rec['time']},{where})" if key == "claude" else
               f"  {c['label']:<8} ✅ 已接({rec['time']})")
        elif has:
            _p(f"  {c['label']:<8} ✅ 已接(不是这条命令接的)")
        else:
            _p(f"  {c['label']:<8} —  没接")
    for key, c in JSON_CLIENTS.items():
        app, cfg = _json_app(key)
        if not app:
            _p(f"  {c['label']:<8} —  没装")
            continue
        has = NAME in (_servers(_json_read(cfg) or {}, c["root"]) or {})
        rec = st.get(key)
        _p(f"  {c['label']:<8} ✅ 已接({rec['time']})" if rec and has else
           f"  {c['label']:<8} ✅ 已接(不是这条命令接的)" if has else f"  {c['label']:<8} —  没接")
    cur = current_client()
    if cur:
        _p(f"\n现在是在 {_label(cur)} 里运行。接这家:python3 -m seeu 接入 {cur}")
    else:
        _p(f"\n接入:python3 -m seeu 接入 {'|'.join(ALL)}   移除:python3 -m seeu 移除 {'|'.join(ALL)}")
    return 0


# ---------------------------------------------------------------- 试连 + 授权

def probe():
    """自己当客户端连一次服务:初始化 + 列工具。返回工具个数,连不上返回 None。"""
    try:
        p = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, cwd="/")
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "seeu-install"}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
        out, _ = p.communicate("\n".join(json.dumps(m) for m in msgs) + "\n", timeout=20)
        for line in out.splitlines():
            r = json.loads(line)
            if r.get("id") == 2:
                return len(r["result"]["tools"])
    except Exception:
        return None
    return None


def _auth_hint(key):
    """查授权;说清在那家 App 里用要授给谁(授权跟着启动的程序走,不跟 Python)。"""
    from seeu import doctor
    who = doctor.host_app() or "运行这条命令的程序"
    rows = {r["name"]: r for r in doctor.check()}
    need = [n for n in ("辅助功能", "屏幕录制") if n in rows]
    miss = [n for n in need if rows[n]["ok"] != doctor.OK]
    app = CLIENTS[key]["app"]
    if miss:
        _p(f"   ❌ {who} 缺:{'、'.join(miss)}(运行 python3 -m seeu 检查 看怎么开)")
    else:
        _p(f"   ✅ {who} 的辅助功能、屏幕录制都开了")
    # 授权跟着系统认的「负责进程」走,每种用法各不相同
    if key == "claude":
        _p("   ⚠️ 在别处用时授权给的不是同一个:Claude 客户端 Code 页 →「claude」(客户端自带的那个,小写);"
           "聊天页 →「SeeU」(SeeU 小程序,首次会自己出现在列表里);终端里用 claude 命令 → 那个终端")
    elif who != app:
        _p(f"   ⚠️ 在 {app} 里用时,要给「{app}」也开这两项:系统设置 → 隐私与安全性 → 辅助功能 / 屏幕录制 → 打开 {app}")
        _p("      (新版 macOS 里「辅助功能」叫「设备控制和数据访问」或「系统与App保护覆盖」(英文 Device Control and Data Access 或 System & App Protection Override),「屏幕与系统录音」叫「录屏与系统录音」)")
        _p("      (在终端里用 codex 命令的话,授权给的是那个终端)")


# ---------------------------------------------------------------- Skill

def _skill_install(key):
    """装 Skill:目标没有才建软链接;已有就不动(可能是用户自己的)。返回 True = 这次装的。"""
    d = os.path.expanduser(os.path.join(CLIENTS[key]["skills"], NAME))
    if os.path.lexists(d):
        same = os.path.islink(d) and os.path.realpath(d) == os.path.realpath(SKILL)
        _p(f"④ Skill 已经在了 → {d}{'' if same else '(不是 SeeU 这份,没动)'}")
        return False
    os.makedirs(os.path.dirname(d), exist_ok=True)
    os.symlink(SKILL, d)
    _p(f"④ Skill 已装 → {d}")
    return True


def _skill_remove(key, rec):
    d = os.path.expanduser(os.path.join(CLIENTS[key]["skills"], NAME))
    if rec.get("skill") and os.path.islink(d) and os.path.realpath(d) == os.path.realpath(SKILL):
        os.unlink(d)
        _p(f"· Skill 已拿掉 → {d}")
    elif os.path.lexists(d):
        _p(f"· Skill 不是这条命令装的,留着 → {d}")


# ---------------------------------------------------------------- 接入

def install(key, local=False):
    c = CLIENTS[key]
    _p(f"SeeU 接入 {c['label']}\n")
    exe = shutil.which(c["cmd"])
    if not exe:
        _p(f"① 没找到 {c['cmd']} 命令。先装 {c['label']}:{c['get']},装好再运行这条。")
        return 1
    _p(f"① 找到 {c['cmd']} 命令 ✅")
    st = _load()
    if st.get(key) or (_codex_has() if key == "codex" else _claude_has(os.getcwd() if local else None)):
        _p(f"已经接过了。要重接先运行:python3 -m seeu 移除 {key}")
        return 0
    cfg = os.path.expanduser(c["config"])
    os.makedirs(BAK, exist_ok=True)
    bak = os.path.join(BAK, f"{key}-{time.strftime('%m%d-%H%M%S')}{os.path.splitext(cfg)[1]}")
    if os.path.exists(cfg):
        shutil.copy2(cfg, bak)
        _p(f"② 已备份设置 → {bak}")
    else:
        bak = None
        _p("② 还没有设置文件,不用备份")
    rec = dict(time=time.strftime("%m-%d %H:%M"), backup=bak)
    if key == "codex":
        code, out = _run(["codex", "mcp", "add", NAME, "--", _python(), SERVER])
        rec["after_sha"] = _sha(cfg)
    else:
        scope = "local" if local else "user"
        rec.update(scope=scope, cwd=os.getcwd() if local else None)
        code, out = _run(["claude", "mcp", "add", "-s", scope, NAME, "--", _python(), SERVER])
    if code != 0:
        _p(f"③ 接 MCP 失败:{out[-300:]}")
        return 1
    _p("③ MCP 已接上 ✅" + ("(只给 " + os.getcwd() + ")" if local else ""))
    rec["skill"] = _skill_install(key)
    st[key] = rec
    _save(st)
    n = probe()
    _p(f"⑤ 试连一次 {'✅ 能连上,' + str(n) + ' 个工具' if n else '❌ 连不上(运行 python3 -m seeu mcp 看报错)'}")
    _p("⑥ 检查授权:")
    _auth_hint(key)
    _p(f"\n好了。{'新开一个会话,' if key == 'claude' else '打开 Codex '}说一句「用 SeeU 看一下访达」试试。")
    if key == "codex":
        _p("注意:Codex 每次调 SeeU 会弹框让你批准,点允许就行。")
    _p(f"不想用了:python3 -m seeu 移除 {key}")
    return 0 if n else 1


# ---------------------------------------------------------------- 改 mcp.json 的三家(Cursor / Trae / VS Code)

def _label(key):
    return (CLIENTS.get(key) or JSON_CLIENTS[key])["label"]


def _kilo_cfg():
    """Kilo 的用户级设置:已有 kilo.jsonc / kilo.json 用哪个,都没有就新建 kilo.jsonc(Kilo 自己默认写这个)。"""
    d = os.path.expanduser("~/.config/kilo")
    for n in ("kilo.jsonc", "kilo.json"):
        if os.path.exists(os.path.join(d, n)):
            return os.path.join(d, n)
    return os.path.join(d, "kilo.jsonc")


def _kilo_app():
    """Kilo 装了没 + 授权算在谁头上:正在哪个 App 里跑就是它;不在跑时装了 VS Code 插件 = VS Code;只有命令行 = 终端。"""
    import glob
    ext = glob.glob(os.path.expanduser("~/.vscode/extensions/kilocode.kilo-code-*"))
    if not (ext or shutil.which("kilo") or os.path.isdir(os.path.expanduser("~/.config/kilo"))):
        return None
    chain = host_chain()
    if "kilo" in chain:
        apps = [n for n in chain[chain.index("kilo") + 1:] if n in HOST_APPS or n == "Terminal"]
        if apps:
            return apps[0]
    return "Visual Studio Code" if ext else "终端"


def _json_app(key):
    """(装了的 .app 名, 设置文件路径);没装 (None, None)。"""
    if key == "kilo":
        app = _kilo_app()
        return (app, _kilo_cfg()) if app else (None, None)
    for name, cfg in JSON_CLIENTS[key]["apps"].items():
        for d in ("/Applications", os.path.expanduser("~/Applications")):
            if os.path.isdir(os.path.join(d, name + ".app")):
                return name, os.path.expanduser(cfg)
    return None, None


def _json_read(path):
    """读 mcp.json。没有文件返回 {};读不懂(比如带注释)返回 None。"""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            txt = f.read()
        d = json.loads(txt) if txt.strip() else {}
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None       # 整份不是 {…}(写成了数组等)也当读不懂


def _servers(d, root):
    """设置里放服务的那一栏。没有 / 写成 null → {};写成了别的类型(数组、字符串)→ None(当读不懂,不动)。"""
    v = d.get(root)
    if v is None:
        return {}
    return v if isinstance(v, dict) else None


def _json_write(path, d):
    """原子写(先写同目录临时文件再 os.replace),写到一半出错不会留下半个设置文件;
    设置文件是软链接(dotfiles 管理)时写到它指向的真文件,链接本身保留。"""
    real = os.path.realpath(path)
    os.makedirs(os.path.dirname(real), exist_ok=True)
    tmp = f"{real}.{os.getpid()}.seeu.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
            f.write("\n")
        try:
            shutil.copymode(real, tmp)          # 保留原文件权限
        except OSError:
            pass
        os.replace(tmp, real)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _entry(key):
    if key == "kilo":   # Kilo 的写法:command 是一整个数组,没有 args;type 叫 local
        return {"type": "local", "command": [_python(), SERVER], "enabled": True}
    e = {"command": _python(), "args": [SERVER]}
    return {"type": "stdio", **e} if key == "vscode" else e


def _has_ancestor(pid, name, depth=30):
    """进程链往上(最多 depth 层)有没有叫 name 的程序(只比程序名)。"""
    try:
        for _ in range(depth):
            out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.strip()
            if not out:
                return False
            ppid, _, comm = out.partition(" ")
            if os.path.basename(comm.strip()) == name:
                return True
            pid = int(ppid)
            if pid <= 1:
                return False
    except Exception:   # noqa: BLE001
        return False
    return False


def _stop_running(app, only_under=None, skip_under=None):
    """停掉这家 App 拉起的 SeeU。三家都察觉不到设置被删,拉起的 SeeU 一直挂着,要停掉才算移除干净。
    认法:命令行里有 mcp_server.py 的进程,系统记的「负责进程」在这个 .app 里(跟授权同一套)。"""
    try:
        import ctypes
        f = ctypes.CDLL(None).responsibility_get_pid_responsible_for_pid
        f.restype, f.argtypes = ctypes.c_int, [ctypes.c_int]
        out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return 0
    n = 0
    for ln in out.splitlines():
        pid, _, cmd = ln.strip().partition(" ")
        if SERVER not in cmd or "disclaimer" in cmd or int(pid) == os.getpid():
            continue
        r = f(int(pid))
        path = subprocess.run(["ps", "-o", "comm=", "-p", str(r)], capture_output=True, text=True, timeout=3).stdout
        # Kilo 和 Copilot 都在 VS Code 里跑 —— 移除 Kilo 只停 kilo 底下的,移除 VS Code 跳过 kilo 底下的
        if only_under and not _has_ancestor(int(pid), only_under):
            continue
        if skip_under and _has_ancestor(int(pid), skip_under):
            continue
        if f"/{app}.app/" in path:
            try:
                os.kill(int(pid), 15)
                n += 1
            except OSError:
                pass
    return n


def install_json(key):
    c = JSON_CLIENTS[key]
    _p(f"SeeU 接入 {c['label']}\n")
    app, cfg = _json_app(key)
    if not app:
        _p(f"① 没找到 {c['label']}。先装:{c['get']},装好再运行这条。")
        return 1
    _p(f"① 找到 {app} ✅")
    d = _json_read(cfg)
    if d is not None and _servers(d, c["root"]) is None:
        d = None                                    # 「mcpServers」写成了别的类型:不动它,请用户手改
    if d is None:
        snip = json.dumps({c["root"]: {NAME: _entry(key)}}, ensure_ascii=False)
        _p(f"② 设置文件读不懂(可能带注释):{cfg}\n   请手动在「{c['root']}」里加一条 seeu,写法 :\n   {snip}")
        return 1
    st = _load()
    if NAME in _servers(d, c["root"]):
        _p(f"已经接过了。要重接先运行:python3 -m seeu 移除 {key}")
        return 0
    rec = dict(time=time.strftime("%m-%d %H:%M"), config=cfg, created=not os.path.exists(cfg), backup=None)
    if rec["created"]:
        _p("② 还没有设置文件,新建一个")
    else:
        os.makedirs(BAK, exist_ok=True)
        rec["backup"] = os.path.join(BAK, f"{key}-{time.strftime('%m%d-%H%M%S')}.json")
        shutil.copy2(cfg, rec["backup"])
        _p(f"② 已备份设置 → {rec['backup']}")
    if not isinstance(d.get(c["root"]), dict):      # 「mcpServers": null 时原来这里崩
        d[c["root"]] = {}
    d[c["root"]][NAME] = _entry(key)
    _json_write(cfg, d)
    _p(f"③ MCP 已接上 ✅ → {cfg}")
    st[key] = rec
    _save(st)
    n = probe()
    _p(f"④ 试连一次 {'✅ 能连上,' + str(n) + ' 个工具' if n else '❌ 连不上(运行 python3 -m seeu mcp 看报错)'}")
    _p(f"⑤ 授权:在 {c['label']} 里用时,系统把授权算在「{app}」头上。"
       f"\n   系统设置 → 隐私与安全性 → 辅助功能、屏幕与系统录音 → 都打开「{app}」,开完 ⌘Q 重开 {app}。"
       f"\n   (新版 macOS 里「辅助功能」叫「设备控制和数据访问」或「系统与App保护覆盖」(英文 Device Control and Data Access 或 System & App Protection Override),「屏幕与系统录音」叫「录屏与系统录音」)"
       f"\n   也可以先不开:在 {c['label']} 里让它调一次 seeu_check,缺什么它会照原话告诉你。")
    _p(f"\n好了。{c['hint']}\n然后说一句「用 SeeU 看一下访达」试试。")
    _p(f"不想用了:python3 -m seeu 移除 {key}")
    return 0 if n else 1


def _mine(rec, text):
    """设置里这条叫 seeu 的是不是这份 SeeU 接的:内容里指着这份的 mcp_server.py;或者有接入记录、而且那条仍是
    「python + …/seeu/mcp_server.py」这种接入命令写出来的样子(SeeU 文件夹挪过位置时也认,好让用户移除后重接)。
    原来没有接入记录也照删,可能删掉用户手配的、或另一份 SeeU 接的那条。
    原来有接入记录就不看内容 → 接入后用户把那条改成了别的写法(npx / uvx 启动…),移除时会把用户手写的删掉。"""
    t = str(text)
    if SERVER in t:
        return True
    return bool(rec) and bool(_OURS_RE.search(t))


_OURS_RE = re.compile(r"seeu[/\\]+mcp_server\.py")       # 接入命令写进去的那条都指着某个 seeu 文件夹里的 mcp_server.py


_GONE_RE = re.compile(r"\bno\b[^\n]*\bserver\b[^\n]*\bfound\b|not found|does ?n[o']t exist", re.I)   # 「没有这条」的各种说法
_SCOPE_RE = re.compile(r"scope:\s*(user|local|project)\b|-s\s+(user|local|project)\b", re.I)


def _claude_scope(text):
    """从 `claude mcp get` 的输出里认这条接在哪个范围(「Scope: User config」或末尾那句「… remove "seeu" -s user」);认不出返回 None。"""
    m = _SCOPE_RE.search(str(text))
    return (m.group(1) or m.group(2)).lower() if m else None


def _trim_backups(key):
    """移除成功后:这一家的设置备份只留最近一份。"""
    from seeu.common import cfg_backup
    msg = cfg_backup.said(*cfg_backup.keep_latest(BAK, key))
    if msg:
        _p(msg[0])


def uninstall_json(key):
    c = JSON_CLIENTS[key]
    st = _load()
    rec = st.get(key) or {}
    _p(f"SeeU 移除 {c['label']}\n")
    app, cfg = _json_app(key)
    cfg = rec.get("config") or cfg
    if not cfg:
        _p(f"没装 {c['label']},不用移除")
        return 0
    d = _json_read(cfg)
    if d is None:
        _p(f"· 设置文件读不懂,没动:{cfg}。请手动删掉「{c['root']}」里的 seeu")
        return 1
    servers = _servers(d, c["root"])
    if servers is None:
        _p(f"· 设置文件里「{c['root']}」那一栏格式不对,没动:{cfg}。请手动删掉里面的 seeu")
        return 1
    if NAME not in servers:
        _p("· 设置里本来就没有 SeeU")
    elif not _mine(rec, json.dumps(servers[NAME], ensure_ascii=False)):
        _p(f"· 设置里有一条叫 seeu 的,但不是这份 SeeU 接的"
           + ("(接入之后被改成了别的写法)" if rec else f"(没有接入记录,也没指着 {SERVER})") + ",没动。"
           f"\n  真要删:打开 {cfg},手动删掉「{c['root']}」里的 seeu"
           + (",删完再运行一次这条(把接入记录清掉)" if rec else ""))
        _p("\n没有要移除的。")
        return 0
    else:
        if os.path.isfile(cfg):             # 动设置之前先留一份(原来移除不备份)
            try:
                os.makedirs(BAK, exist_ok=True)
                bk = os.path.join(BAK, f"{key}-移除前-{time.strftime('%m%d-%H%M%S')}.json")
                shutil.copy2(cfg, bk)
                _p(f"· 已备份设置 → {bk}")
            except OSError as ex:
                _p(f"· 备份设置失败({ex}),没动。要删可以手动:打开 {cfg},删掉「{c['root']}」里的 seeu")
                return 1
        servers.pop(NAME)
        if not servers:
            d.pop(c["root"], None)
        if rec.get("created") and not d:
            os.remove(cfg)
            _p("· MCP 已拿掉,设置文件是接入时新建的,已删掉 ✅")
        elif rec.get("backup") and _json_read(rec["backup"]) == d:
            shutil.copy2(rec["backup"], cfg)
            _p("· MCP 已拿掉,设置文件恢复成接入前的原样 ✅")
        else:
            _json_write(cfg, d)
            _p("· MCP 已拿掉(接入后设置里还加了别的,只删了 seeu 这一条)")
    k = _stop_running(app or c["label"], only_under="kilo" if key == "kilo" else None,
                      skip_under="kilo" if key == "vscode" else None)
    _p(f"· 停掉了 {c['label']} 拉起的 SeeU({k} 个)。{c['label']} 察觉不到设置被删,不停它会一直挂着" if k else
       f"· {c['label']} 没在跑 SeeU")
    st.pop(key, None)
    _save(st)
    _trim_backups(key)
    _p("\n移除完了。")
    return 0


# ---------------------------------------------------------------- 移除

def uninstall(key):
    c = CLIENTS[key]
    st = _load()
    rec = st.get(key) or {}
    _p(f"SeeU 移除 {c['label']}\n")
    if not shutil.which(c["cmd"]):
        _p(f"没找到 {c['cmd']} 命令,不用移除")
        return 0
    cfg = os.path.expanduser(c["config"])
    found_scope, none_there = None, False
    if rec:                                 # 有接入记录也看一眼那条现在是不是还是接入命令写的样子;
        try:                                # 被用户改成了别的写法(npx / uvx 启动…)就不删。查不出来的照旧按记录删
            _cwd = rec.get("cwd") if rec.get("cwd") and os.path.isdir(rec.get("cwd")) else None
            code, out = _run([c["cmd"], "mcp", "get", NAME], timeout=60, cwd=_cwd)
        except Exception:   # noqa: BLE001
            code, out = None, ""
        if code == 0 and not _mine(rec, out):
            _p(f"· 设置里有一条叫 seeu 的,但不是这份 SeeU 接的(接入之后被改成了别的写法),没动。"
               f"\n  真要删:{c['cmd']} mcp remove {NAME},删完再运行一次这条(把接入记录清掉)")
            _p("\n没有要移除的。")
            return 0
    if not rec:                             # 没有接入记录 → 先看那条是不是指着这份 SeeU,不是就不删
        try:
            code, out = _run([c["cmd"], "mcp", "get", NAME], timeout=60)
        except Exception as ex:             # 查不出来(超时等):没有记录又看不清是谁的,就不删
            _p(f"· 查不出设置里那条 seeu 是谁接的({type(ex).__name__}),没动。稍后再试,或手动:{c['cmd']} mcp remove {NAME}")
            return 1
        # 只认「没有这条服务」的说法;「命令 / 文件找不到」这类不算(那是命令本身出错,照样不删)
        gone = code != 0 and re.search(r"no mcp server|no (such )?server|seeu[^\n]*not found|not found[^\n]*seeu", out, re.I)
        if code != 0 and not gone:          # 命令本身出错(老版本没有 get、报别的错):同样看不清是谁的,不删
            _p(f"· 查不出设置里有没有 seeu、是谁接的({out[-200:] or '命令出错'}),没动。手动:{c['cmd']} mcp remove {NAME}")
            return 1
        if code == 0 and not _mine(rec, out):
            _p(f"· 设置里有一条叫 seeu 的,但不是这份 SeeU 接的(没有接入记录,也没指着 {SERVER}),没动。"
               f"\n  真要删:{c['cmd']} mcp remove {NAME}")
            _skill_remove(key, rec)
            _p("\n没有要移除的。")
            return 0
        found_scope, none_there = (_claude_scope(out) if code == 0 else None), code != 0
    if key == "codex":
        same = rec.get("backup") and rec.get("after_sha") and _sha(cfg) == rec["after_sha"]
        if not same and rec.get("backup"):
            a, b = _toml_norm(cfg, "mcp_servers." + NAME), _toml_norm(rec["backup"])
            same = a is not None and a == b      # 只是被重排过,内容跟接入前一样
        if same:
            shutil.copy2(rec["backup"], cfg)
            ok = _sha(cfg) == _sha(rec["backup"])
            _p("· MCP 已拿掉,设置文件恢复成接入前的原样" + (" ✅(跟备份逐字一致)" if ok else " ❌ 跟备份对不上"))
        else:
            code, out = _run(["codex", "mcp", "remove", NAME])
            if code != 0 and "not found" not in out.lower():
                _p(f"· 拿掉 MCP 失败:{out[-300:]}")
                return 1
            _p("· MCP 已拿掉" + ("。接入后你改过别的设置,所以没整份恢复;顺序可能被打乱,内容没变" if rec else ""))
    else:
        # 没有接入记录时原来把 user、local 两个范围各删一遍 —— 查到并核对过的只有 get 显示的那一条,
        # 另一个范围里同名的可能是用户手配的。现在:有记录按记录的范围;没记录按 get 显示的范围;
        # 范围认不出就不带范围删(只有一处时照删;两处同名时 claude 自己会停下来让选,不会多删)。
        # 补充:①记录里没写范围(老记录)也先问一次 get;②删完再问一次,别的范围里还有一条也指着这份 SeeU 就接着删
        #   (最多三个范围),不是这份的不碰;③删失败而且不是「本来就没有」→ 明说没拿掉、返回 1、接入记录留着。
        cwd = rec.get("cwd") or None
        if cwd and not os.path.isdir(cwd):         # 记的项目文件夹没了,原来这里崩(cwd 不存在)
            _p(f"· 接入时记的项目文件夹已经不在了({cwd}),改在当前位置删")
            cwd = None

        def ask():
            try:
                c, o = _run(["claude", "mcp", "get", NAME], timeout=60, cwd=cwd)
            except Exception:
                return None
            return (_claude_scope(o) or "") if c == 0 and SERVER in str(o) else None

        scope = rec.get("scope") or found_scope
        if not none_there and not scope and rec:
            scope = ask() or None                        # 老记录:问不出来就不带范围删
        done = False
        for _ in range(0 if none_there else 3):
            code, out = _run(["claude", "mcp", "remove"] + (["-s", scope] if scope else []) + [NAME], cwd=cwd)
            if code == RUN_TIMEOUT_CODE:            # 超时 ≠ 本来就没有,明说没拿掉、记录留着
                _p(f"· 没拿掉({out})。稍后再试,或手动:claude mcp remove {NAME} -s user(或 local / project)")
                return 1
            if code != 0:
                # 带范围删时 claude 的说法是「No user-scoped MCP server found …」这类,各版本还不一样;
                # 认不出说法时不猜,再问一次:设置里已经没有指着这份 SeeU 的那条了,就当「本来就没有」照旧走完
                # (不然用户自己先删过的话,这里报没拿掉、记录留着,「接入」又说先移除,两头走不通)。
                if done or _GONE_RE.search(out) or ask() is None:
                    break
                _p(f"· 没拿掉({out[-300:] or '命令出错'})。手动:claude mcp remove {NAME} -s user(或 local / project)")
                return 1
            done = True
            if rec.get("scope"):
                break                                    # 有记录、记了范围:只删那一条
            more = ask()                                 # None = 没有了 / 剩下的不是这份 SeeU 接的
            if more is None:
                break
            scope = more or None
        _p("· MCP 已拿掉" if done else "· 设置里本来就没有 SeeU")
    _skill_remove(key, rec)
    st.pop(key, None)
    _save(st)
    _trim_backups(key)
    _p("\n移除完了。")
    return 0


POINTER = home("seeu_server.json")
QIANWEN_HOW = ("千问(5.2 起)的设置不在文件里,要在它界面上加一次:\n"
               "  左上切到「工作」→ 左栏「连接」→ 右上「+ 添加」→「手动填写配置」\n"
               "  服务器名称:seeu    命令:npx -y seeu-computeruse\n"
               "  (要先装 Node.js:https://nodejs.org;千问只认 npx 启动的工具,这个小启动包会找到本机的 SeeU)")


RAYCAST_HOW = (   # 加「Search Servers 搜 seeu」装法(上架后表单自动填好);试用写法照 README
    "Raycast 的 MCP 设置不在文件里,要在它界面上加一次(要 Raycast Pro,新用户有 7 天试用;要先装 Node.js:https://nodejs.org):\n"
    "  最省事:按 Option+空格 唤出 Raycast → 输入「Search Servers」回车(第一次没有这个命令的话,先在 Raycast 商店里\n"
    "  装「Model Context Protocol Registry」扩展)→ 搜 seeu → 选中 SeeU 按回车(Install Server…)\n"
    "  → 选 Raycast → 表单已自动填好,⌘回车 保存(在扩展商店里搜不到,SeeU 不是扩展)\n"
    "  也可以自己填:搜「Install MCP Server」→ 名称 SeeU、Transport 选 Standard Input/Output、\n"
    "  Command 填 npx、Arguments 填 -y seeu-computeruse → ⌘回车 安装(这个小启动包会找到本机的 SeeU)\n"
    "  再给「Raycast」打开辅助功能(新版 macOS 里叫「设备控制和数据访问」或「系统与App保护覆盖」)和屏幕与系统录音(新版叫「录屏与系统录音」)(系统问「绕过窗口选择器」时点允许),然后退出 Raycast 再打开。\n"
    "  用法:在 Raycast AI 里输入 @SeeU 再说要做什么;第一次说 SeeU 调不了的话,新开一个对话。\n"
    "Raycast keeps MCP servers in its own UI (needs Raycast Pro; 7-day trial for new users; needs Node.js: https://nodejs.org).\n"
    "  Easiest: open Raycast → type \"Search Servers\" and press Return (if that command isn't there yet, first install\n"
    "  the \"Model Context Protocol Registry\" extension from the Raycast Store) → search seeu → select SeeU and press Return\n"
    "  (Install Server…) → choose Raycast → the form is filled in for you, press Cmd+Return (the Store won't find it: SeeU is not an extension).\n"
    "  Or fill it in yourself: Install MCP Server → Name SeeU, Transport Standard Input/Output, Command npx,\n"
    "  Arguments -y seeu-computeruse → Cmd+Return.\n"
    "  Then give Raycast Accessibility and Screen & System Audio Recording\n"
    "  (allow the screen-picker bypass prompt), quit and reopen Raycast, and type @SeeU in Raycast AI.")
RAYCAST_REMOVE = ("Raycast 里删:唤出 Raycast → 搜「Manage MCP Servers」→ 选 SeeU → ⌘K →「Uninstall」。\n"
                  "In Raycast: Manage MCP Servers → select SeeU → Cmd+K → Uninstall.")


def write_pointer():
    """留一张「SeeU 装在这儿」的纸条,给 npm 启动包 seeu-computeruse 找(千问只认 npx 启动命令)。
    内容:用哪个 Python、服务在哪。接入 / 每次服务启动都写一次(装的位置挪了也能跟上)。写不了就算了。"""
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
            old = json.load(open(POINTER, encoding="utf-8"))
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


def main(cmd, args):
    names = [a for a in args if not a.startswith("-")]
    if cmd not in ("移除", "uninstall", "remove"):
        write_pointer()
    if names and names[0] in ("千问", "qianwen", "qwen"):
        _p(QIANWEN_HOW if cmd not in ("移除", "uninstall", "remove") else
           "千问的连接在它自己的界面里删:左上「工作」→ 左栏「连接」→ seeu 那张卡片的「…」→「删除」。")
        return 0
    if names and names[0] in ("raycast", "Raycast"):   # Raycast 也只能在界面上加,走 npm 启动包(同千问)
        _p(RAYCAST_HOW if cmd not in ("移除", "uninstall", "remove") else RAYCAST_REMOVE)
        return 0
    local = any(a in ("--本项目", "--local", "--project") for a in args)
    if cmd in ("移除", "uninstall", "remove"):
        if not names or names[0] not in ALL:
            _p(f"要说移除哪家:python3 -m seeu 移除 {'|'.join(ALL)}")
            return 2
        return uninstall_json(names[0]) if names[0] in JSON_CLIENTS else uninstall(names[0])
    if not names:
        return status()
    if names[0] in ("自动", "auto"):      # 给 AI 自己装用:认出是哪家在运行这条命令,就接哪家
        cur = current_client()
        if not cur:
            _p(f"认不出是在哪家 AI 里运行的。是这几家就写明:python3 -m seeu 接入 {'|'.join(ALL)}")
            _p(other_client_hint())
            return 2
        return install_json(cur) if cur in JSON_CLIENTS else install(cur, local)
    if names[0] not in ALL:
        _p(f"不认识「{names[0]}」,现在支持:{'、'.join(ALL)}")
        return 2
    return install_json(names[0]) if names[0] in JSON_CLIENTS else install(names[0], local)
