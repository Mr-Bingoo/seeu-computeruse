# -*- coding: utf-8 -*-
"""三份 MCP 服务(Mac `seeu/mcp_server.py`、Windows `seeu/win/mcp_server.py`、Linux `seeu/linux/mcp_server.py`)共用的协议处理。

各平台的服务文件里留着同名的一行转接(`handle`、`_log`、`_wire`…),老的调用照旧。

带 `srv` 参数的函数:`srv` 是那份服务的模块本身。要用服务里的东西(工具表、`call_tool`、`_log`…)时每次现从 `srv` 上取,
这样测试临时换掉服务里的某个函数照样生效。

只用标准库;seeu 里别的模块在函数里面才 import。
"""
import json
import os
import time


def tool(name, desc, props, required=("app",)):
    return {"name": name, "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": list(required)}}


def route_note(parts):
    """记录里写上这一步走的哪条路(outcome | code | route | tried)。ZCode 两次 2 秒的假「送达」,
    记录里只有 delivered,查不出是哪条路判错。按到的控件名(hit)不记:可能是屏幕上的字,记录只放路线。"""
    first = next((p for p in parts if isinstance(p, str) and p.startswith("outcome:")), "")
    keep = []
    for ln in first.split("\n"):
        k, _, v = ln.partition(":")
        if k == "outcome":
            keep.insert(0, v.strip())
        elif k in ("code", "route", "tried"):
            keep.append(f"{k}={v.strip()}")
    return " | ".join(keep)


def log(path, name, a, ok, secs, note=""):
    """每次调用记一行(打的字只记长度);出错时记一句原因(以前只记 ERR,查不了)。记不成不管。"""
    try:
        safe = {k: (f"<{len(v)} 字>" if k == "text" and isinstance(v, str) else v) for k, v in a.items() if k != "why"}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%m-%d %H:%M:%S')} {name} {json.dumps(safe, ensure_ascii=False)} "
                    f"why={a.get('why', '')!r} {'ok' if ok else 'ERR'} {secs:.1f}s"
                    + (f" | {note[:300]}" if note else "") + "\n")
    except Exception:   # noqa: BLE001
        pass


def enter_line(v, tr=None):
    """打字结果里「回车按没按」给 AI 看的那一行(v2.0.0 结果约定 2.6,三个系统统一成三种说法):
    return key: pressed [(…)] / return key: NOT pressed — 原因 / return key: failed — 原因。
    v = 结果里的 enter:sent / delivered / delivered(借键盘) / newline / skipped[:原因] / failed[:原因];没有返回 None。
    tr:把原因翻成英文的函数(各平台自己的翻译,Linux 的原因是中文)。"""
    if not v:
        return None
    v = str(v)
    head, _, why = v.partition(":")
    why = (tr(why) if tr else why).strip() if why else ""
    if head in ("sent", "delivered") or head.startswith("delivered"):
        return "return key: pressed" + (" (with the real keyboard)" if "借键盘" in v else "")
    if head == "newline":
        return "return key: pressed (multi-line field: a line break was added, nothing was submitted)"
    if head == "skipped":
        return "return key: NOT pressed" + (f" — {why}" if why else "")      # 没写原因就不指向 reason(结果里可能没有那一行)
    if head == "failed":
        return "return key: failed" + (f" — {why}" if why else "")
    return f"return key: {tr(v) if tr else v}"


def missing_args(tools, name, a, extra=()):
    """AI 漏传必填参数时,动手前就用大白话说清缺哪个(原来到函数里才抛 KeyError,只回一句 missing argument: 'app')。
    三边都用(v2.0.0 3.6 起 Linux 也改用这里;Linux 的规则照旧:不是网页才要 app,经 extra 传进来)。"""
    t = next((t for t in tools if t.get("name") == name), None)
    need = (t or {}).get("inputSchema", {}).get("required") or []
    need = [k for k in extra if k not in need] + list(need)      # extra:工具表里不算必填、这次调用却少不了的(Windows 不是网页时的 app)
    miss = [k for k in need if a.get(k) is None]
    if not miss:
        return None
    return {"content": [{"type": "text", "text": "outcome: failed\nreason: " + name + " needs " + ", ".join(miss)
                         + (" — it was" if len(miss) == 1 else " — they were") + " not given. Nothing was done. "
                         "Call " + name + " again with " + ("it" if len(miss) == 1 else "them") + " filled in (see the tool's parameters)."}],
            "isError": True}


def news(state, content):
    """自动检查更新:每次调工具顺手看「到点该查了没」(到点才在后台线程查,不等网络);
    查到新版 → 这个服务进程里头一次的工具结果末尾交代 AI 转告用户(只说一次,seeu_check 里另外每次都说)。
    state = 那份服务的 `_NEWS`({"told": False})。"""
    try:
        from seeu import upcheck
        upcheck.maybe_check()
        if not state["told"]:
            line = upcheck.notice_line()
            if line:
                content.append({"type": "text", "text": line})
                state["told"] = True
    except Exception:   # noqa: BLE001
        pass


def _hello(srv, ci):
    """握手时记下客户端:环境变量里留名字(显示名由 sched 起:Claude、Claude2…,同名自动编号)、日志记原名(认不出的
    显示名照它配)、记下哪个 App 拉起了 SeeU(检查时发现「设置写了但没生效」)。"""
    os.environ["SEEU_TASK_CLIENT"] = str(ci["name"])[:40]
    srv._log("initialize", {"client": str(ci["name"])[:60], "client_version": str(ci.get("version") or "")[:20]}, True, 0.0)


def _note_host(ci):
    from seeu import hosts as _hosts
    _hosts.note_started(ci["name"])


def handle(srv, msg, linux_init=False):
    """处理一条 JSON-RPC 消息,返回回复(通知返回 None)。

    linux_init:握手那一段 Linux 版的写法跟 Mac / Windows 不一样,照原样留着 ——
      Mac / Windows:整段包在一个 try 里,先 setdefault SEEU_TASK_ID(多任务调度:这个服务进程 = 一个任务);
      Linux:握手时不设 SEEU_TASK_ID(main 里设),只有「记下哪个 App 拉起了 SeeU」那一步包在 try 里。"""
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if not isinstance(params, dict):
        params = {}
    if mid is None:                     # 通知(notifications/initialized 等):不回
        return None
    if method == "initialize":
        want = params.get("protocolVersion")
        if linux_init:
            ci = params.get("clientInfo") or {}
            if isinstance(ci, dict) and ci.get("name"):
                try:                    # v2.0.0:客户端名字里有坏字符(NUL、半个代理对)时记不成,别让握手失败(Mac / Windows 一直包着)
                    _hello(srv, ci)
                except Exception:   # noqa: BLE001
                    pass
                try:                    # 包起来,记不成不能耽误服务启动
                    _note_host(ci)
                except Exception:   # noqa: BLE001
                    pass
        else:
            try:
                os.environ.setdefault("SEEU_TASK_ID", f"mcp:{os.getpid()}")
                ci = params.get("clientInfo") or {}
                if isinstance(ci, dict) and ci.get("name"):
                    _hello(srv, ci)
                    _note_host(ci)
            except Exception:   # noqa: BLE001
                pass
        res = {"protocolVersion": want if want in srv.PROTOCOLS else srv.PROTOCOLS[-1],
               "capabilities": {"tools": {}},
               "serverInfo": {"name": "seeu", "version": srv.VERSION},
               "instructions": srv.INSTRUCTIONS}
    elif method == "ping":
        res = {}
    elif method == "tools/list":
        res = {"tools": srv.tool_list()}
    elif method == "tools/call":
        res = srv.call_tool(params.get("name"), params.get("arguments"))
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unsupported: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": res}


def wire(out):
    """回复转成一行。网页文字里有半个 emoji(孤立代理字符)时按 UTF-8 写不出去,
    原来异常没人接、整个服务退出 → 换成 � 再发。"""
    s = json.dumps(out, ensure_ascii=False)
    try:
        s.encode("utf-8")
        return s
    except UnicodeEncodeError:
        return "".join("�" if 0xD800 <= ord(c) <= 0xDFFF else c for c in s)


def serve(srv, lines, proto, flush_bad_json=True):
    """主循环:一行一条消息,读 → 解析 → srv.handle → 写一行。lines = 标准输入(逐行),proto = 只走协议的那个输出。
    flush_bad_json:坏 JSON 那句回完要不要另外 flush(Mac 版原来没写这一句,proto 是按行缓冲的,照原样留着)。"""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            proto.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                    "error": {"code": -32700, "message": "not JSON"}}) + "\n")
            if flush_bad_json:
                proto.flush()
            continue
        for m in (msg if isinstance(msg, list) else [msg]):
            if not isinstance(m, dict):     # 合法 JSON 但不是对象(1、null、"x")原来会让服务崩溃退出
                proto.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                        "error": {"code": -32600, "message": "not a JSON-RPC object"}}) + "\n")
                proto.flush()
                continue
            try:
                out = srv.handle(m)
            except (Exception, SystemExit) as ex:
                out = {"jsonrpc": "2.0", "id": m.get("id"), "error": {"code": -32603, "message": str(ex)}}
            if out is not None:
                proto.write(srv._wire(out) + "\n")
                proto.flush()
