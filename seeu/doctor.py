# -*- coding: utf-8 -*-
"""SeeU 检查授权:一条命令看本机缺哪些授权/开关,缺的逐项写怎么开。

    python3 -m seeu 检查            # 只查不改;没开着的浏览器不会被打开
    python3 -m seeu 检查 --open     # 另外把缺的那几项的系统设置页打开(只打开,勾选要你亲手)
    (MCP 的 seeu_check 带 --auto-open:只打开缺的第一项那一页,一分钟内不重复)

查什么:辅助功能、屏幕录制、后台点击私有接口、iPhone 镜像、每个装了的浏览器(开关 / 插件 / 自动化)、隐身 Chrome 专用配置的开关。
「怎么开」只从 isee.FIXES 固定清单里给(跟卡住时说的一样)。授权是给"运行这条命令的程序"的(Claude 或终端),不是 Python。
🔴 浏览器开着时会试一下开关,第一次可能弹「允许控制 Safari / Chrome」,点允许(跟 I See 开启体检一样)。
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

OK, BAD, NA = "✅", "❌", "—"


def _bundle_name(app_dir):
    """系统设置授权列表里显示的名字:是 .app 文件名(Claude 自带的 claude.app 包名叫「Claude Code」,设置里却显示「claude」)。"""
    return os.path.basename(app_dir)[:-4]


def _responsible():
    """问系统谁是本进程的负责进程(私有接口,只当加速层;拿不到返回 None,退回看父进程链)。"""
    try:
        import ctypes
        f = ctypes.CDLL(None).responsibility_get_pid_responsible_for_pid
        f.restype, f.argtypes = ctypes.c_int, [ctypes.c_int]
        r = f(os.getpid())
        if r <= 0:
            return None
        return subprocess.run(["ps", "-o", "comm=", "-p", str(r)], capture_output=True, text=True, timeout=3).stdout.strip() or None
    except Exception:
        return None


def host_app():
    """授权对象 = 系统认的"负责进程"。找不到返回 None。
    默认是父进程链里最外层的 .app(终端、Claude);但链里有 Claude 的 disclaimer 时,它下面那一个才是负责进程
    (Code 页 = Claude 自带的 claude.app;聊天页直接拉起 Python → 授权要给 Python;接 SeeU 小程序后 = SeeU)。"""
    chain, pid = [], os.getpid()
    for _ in range(20):
        try:
            out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception:
            break
        if not out:
            break
        ppid, comm = out.split(None, 1)
        chain.append(comm)
        if ppid in ("0", "1"):
            break
        pid = int(ppid)
    pick = _responsible()
    for i, comm in enumerate(chain if pick is None else []):
        if comm.endswith("/Helpers/disclaimer") and i > 0:
            pick = chain[i - 1]
            break
    if not pick:
        apps = [c for c in chain if ".app/" in c]
        pick = apps[-1] if apps else None
    if not pick:
        return None
    if "python" in os.path.basename(pick).lower():
        return "python3"            # 聊天页直接拉起 Python 后,设置里出现的是「python3」
    if ".app/" in pick:
        return _bundle_name(pick.rsplit(".app/", 1)[0] + ".app")
    return os.path.basename(pick)


def _w(s):
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _fix(key):
    from seeu import isee
    return isee.fix_plan(key)


# AI 调检查时(MCP,--auto-open)缺哪项就顺手把那一项的系统设置页打开 —— 只打开,开关仍要用户亲手点。
# 一次只开一页(第一项缺的,下一次检查再开下一页);同一页 OPEN_AGAIN_S 秒内不重复打开(AI 反复调检查时别一直把设置拽到前面)。
OPEN_AGAIN_S = 60


def _opened_recently(url, now=None):
    """url 在 OPEN_AGAIN_S 秒内打开过 → True;没有就记下这次、返回 False。记录文件坏了当没开过。"""
    from seeu_lib import home
    now = time.time() if now is None else now
    path = home("seeu_check_open.json")
    try:
        d = json.load(open(path, encoding="utf-8"))
        if not isinstance(d, dict):
            d = {}
    except Exception:
        d = {}
    if now - float(d.get(url, 0) or 0) < OPEN_AGAIN_S:
        return True
    d = {k: v for k, v in d.items() if isinstance(v, (int, float)) and now - v < 3600}
    d[url] = now
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(d, open(path, "w", encoding="utf-8"))
    except Exception:
        pass
    return False


def _who_in(text, who, en):
    """怎么开那句里的「运行 SeeU 的程序」换成真正要授权的程序名(标题说授权给 DeepSeek Harness,下面却写终端 / Claude)。"""
    if not who:
        return text
    if en:
        return text.replace("the program running SeeU (Terminal / Claude)", f"“{who}”").replace("the program running SeeU", f"“{who}”")
    return text.replace("运行 SeeU 的程序(终端 / Claude)", f"「{who}」").replace("运行 SeeU 的程序", f"「{who}」")


def _row(rows, ok, name, note="", fix=None, can_fix=True):
    """can_fix=False:标 ❌ 但用户没法照办(只是降级提示),结尾不算进「还缺」。"""
    rows.append(dict(ok=ok, name=name, note=note, fix=fix, can_fix=can_fix))


def check():
    """返回 [{ok: ✅/❌/—, name, note, fix(FIXES 键或 None)}]。"""
    rows = []
    try:                                 # 用 Homebrew / pyenv / conda 的 python3 跑检查,查的是那个 Python 的库,
        from seeu import install as _ins  # 跟 SeeU 真用的系统 Python 对不上(照着装了也一直是 ❌)→ 先说清
        if not _ins.system_python():
            _row(rows, BAD, "Python", f"你现在用的是 {sys.executable},不是系统自带的。SeeU 在 Mac 上用 /usr/bin/python3:"
                 "请改运行 /usr/bin/python3 -m seeu check(接入也用 /usr/bin/python3 -m seeu install auto)", can_fix=False)
    except Exception:
        pass
    try:                                 # Intel Mac:pyobjc 没装时下面两行只显示「查不到(ModuleNotFoundError)」,结尾还说「都齐了」
        from seeu import deps
        lack = [p for p in deps.missing() if p.startswith("pyobjc-")]
    except Exception:
        lack = []
    if lack:
        _row(rows, BAD, "Python 库(pyobjc)", "没装:授权、控件、截图都查不了、用不了。运行 " + deps._manual(lack))
    try:
        from seeu import ax
        t = ax.trusted()
    except Exception as e:
        t = None
        _row(rows, NA, "辅助功能", f"查不到({e.__class__.__name__})")
    if t is not None:
        _row(rows, OK if t else BAD, "辅助功能", "按控件点、读控件、后台打字" if t else "没有:原生 App 和浏览器的控件操作做不了",
             None if t else "accessibility")

    try:
        import Quartz
        s = bool(Quartz.CGPreflightScreenCaptureAccess())
        _row(rows, OK if s else BAD, "屏幕录制", "看画面、认字、取证" if s else "没有:画面是黑的,认字、看画面全废",
             None if s else "screen")
    except Exception as e:
        _row(rows, NA, "屏幕录制", f"查不到({e.__class__.__name__})")

    try:                                 # 截图、核实画面变没变都要这两个库,原来安装说明没写、这里也不查
        import cv2, numpy  # noqa: F401
        _row(rows, OK, "图像库(OpenCV、numpy)", "已装")
    except Exception:
        try:
            from seeu import deps
            cmd = deps._manual(["opencv-python-headless", "numpy"])
        except Exception:
            cmd = "/usr/bin/python3 -m pip install --user --only-binary=:all: opencv-python-headless numpy"
        _row(rows, BAD, "图像库(OpenCV、numpy)", "没装:截图、核实画面都会报错。运行 " + cmd)

    try:
        from seeu import bgclick
        a = bgclick.available()
        _row(rows, OK if a else BAD, "后台点击(SkyLight)", "可用" if a else "系统改了私有接口,只能退回真鼠标 + 让路", can_fix=False)
    except Exception as e:
        _row(rows, BAD, "后台点击(SkyLight)", f"加载失败({e.__class__.__name__}),只能退回真鼠标", can_fix=False)

    m = os.path.isdir("/System/Applications/iPhone Mirroring.app")
    _row(rows, OK if m else NA, "iPhone 镜像", "系统自带,已有" if m else "这台 Mac 没有(要 macOS 15+ 和配对的 iPhone)")

    rows += browsers()
    return rows


def _installed(app):
    return any(os.path.isdir(os.path.join(d, app + ".app")) for d in ("/Applications", os.path.expanduser("~/Applications")))


def _host_registered(app):
    from seeu.web import install
    d = install.found().get(app if app != "Brave Browser" else "Brave")
    if not d:
        return None
    try:
        return os.path.exists(os.path.join(d, "NativeMessagingHosts", install.HOST_NAME + ".json"))
    except OSError:
        return None


def browsers():
    from seeu.web import aejs, plugin_ready, plugin_old
    rows = []
    for app in ["Safari"] + sorted(aejs.CHROME_LIKE):
        if app != "Safari" and not _installed(app):
            continue
        chrome = app in aejs.CHROME_LIKE
        if not aejs.running(app):
            note = "没开着,开着时再查开关"
            if chrome:
                reg = _host_registered(app)
                note += ";插件中转" + ("已登记" if reg else "没登记(要插件路再装)" if reg is False else "查不到")
            _row(rows, NA, app, note)
            continue
        st = aejs.state(app)
        key = "aejs_safari" if app in aejs.SAFARI else "aejs_chrome"
        if st == "on":
            ok, note, fix = OK, "开关开着(读写网页)", None
        elif st == "switch_off":
            ok, note, fix = BAD, "开关没开:网页里只能靠辅助功能", key
        elif st == "denied":
            ok, note, fix = BAD, "系统没允许控制它", "automation"
        elif st == "timeout":
            ok, note, fix = BAD, "卡在系统授权弹窗上,去点「允许」", None
        elif st == "no_tab":
            ok, note, fix = NA, "没有窗口,判断不了开关", None
        else:
            ok, note, fix = NA, f"查不到({st})", None
        if chrome:
            info = plugin_ready(app)
            if info:
                note += ";插件在线 ✅"
                if plugin_old(info):
                    note += ";" + plugin_old(info)
                if ok == BAD and fix == key:      # 插件能顶开关
                    ok, fix = OK, None
                    note = note.replace("开关没开:网页里只能靠辅助功能", "开关没开(插件顶上)")
            else:
                note += ";插件不在线" + ("" if _host_registered(app) else "(中转没登记)")
        _row(rows, ok, app, note, fix)
    if _installed("Firefox"):            # 火狐没有开关那条路,只看插件
        info, reg = plugin_ready("Firefox"), _host_registered("Firefox")
        _row(rows, OK if info else NA, "Firefox", "插件在线" + (";" + plugin_old(info) if plugin_old(info) else "") if info else
             "插件不在线" + ("" if reg else "(中转没登记)") + ",网页里只能靠辅助功能")
    stealth_chrome(rows)
    cdp_apps(rows)
    return rows


def cdp_apps(rows):
    """本机哪些网页壳 App 能走调试端口(看 App 里带不带 Electron / CEF;不拉起,能不能真开端口要用时才知道)。"""
    try:
        from seeu import cdp, safety
        apps = [(n, k, b) for n, k, b in cdp.installed() if n != "Google Chrome"]
    except Exception as e:
        _row(rows, NA, "调试端口(网页技术做的 App)", f"查不到({e.__class__.__name__})")
        return
    ok = [n for n, k, b in apps if b not in safety.host_bundles()]
    if not ok:
        _row(rows, NA, "调试端口(网页技术做的 App)", "本机没有网页技术做的 App")
        return
    tested = [n for n in ok if n in cdp.TESTED]
    other = [n for n in ok if n not in cdp.TESTED]
    note = f"本机 {len(ok)} 个网页技术做的 App" + (",测过能藏着用:" + "、".join(tested) if tested else "") + (";没试(有的会禁掉):" + "、".join(other) if other else "")
    if len(ok) < len(apps):
        note += ";Claude 不碰"
    _row(rows, OK, "调试端口(网页技术做的 App)", note + ";只用 SeeU 专用那份,你自己开着的不碰")


def stealth_chrome(rows):
    """隐身 Chrome 专用配置的「允许 Apple 事件中的 JavaScript」(用过隐身 Chrome 才查;读偏好文件,不开 Chrome)。"""
    from seeu import stealth
    p = os.path.join(stealth.CHROME_PROFILE, "Default", "Preferences")
    if not os.path.exists(p):
        return
    try:
        on = bool(json.load(open(p, encoding="utf-8")).get("browser", {}).get("allow_javascript_apple_events"))
    except Exception:
        on = None
    if on is None:
        _row(rows, NA, "隐身 Chrome 开关", "查不到")
    else:
        _row(rows, OK if on else NA, "隐身 Chrome 开关",
             "开着(后备)" if on else "没开:不要紧,隐身 Chrome 读写页面走调试端口,这个开关只当后备")


def _register(rows):
    """经 SeeU 小程序跑、又缺授权时,向系统申请一次 → 「SeeU」出现在辅助功能 / 屏幕录制列表里(开关要用户亲手开)。"""
    miss = {r["fix"] for r in rows if r["fix"]}
    # 原来 import ApplicationServices(依赖里没有,本机和 Sonoma 虚拟机都没装)→ 报错被吞,两项都没申请成。
    # 改成直接从系统框架加载;两项分开,一项不成不连累另一项。
    try:
        if "accessibility" in miss:
            import objc
            from Foundation import NSBundle
            f = {}
            objc.loadBundleFunctions(NSBundle.bundleWithPath_("/System/Library/Frameworks/ApplicationServices.framework"), f,
                                     [("AXIsProcessTrustedWithOptions", b"Z@")])
            f["AXIsProcessTrustedWithOptions"]({"AXTrustedCheckOptionPrompt": True})
    except Exception:
        pass
    try:
        if "screen" in miss:
            import Quartz
            Quartz.CGRequestScreenCaptureAccess()
    except Exception:
        pass


def override_hint(url, name, en, ver=None):
    """macOS 27.3 起辅助功能那页叫「系统与App保护覆盖」:列表里没有的程序要点 + 手动加,不再是自己冒出来等着开。别的页 / 老系统返回空串。"""
    import platform
    try:
        v = tuple(int(x) for x in (ver or platform.mac_ver()[0]).split(".")[:2])
    except ValueError:
        return ""
    if "Privacy_Accessibility" not in str(url) or v < (27, 3):
        return ""
    n = name or ("the program running SeeU" if en else "运行 SeeU 的程序")
    return (f"On this page (“System & App Protection Override”), if “{n}” isn't in the list: click + at the bottom, pick it under "
            "“Recently Requested”, then “Override System Protections” and “Allow”." if en else
            f"这一页叫「系统与App保护覆盖」。列表里没有「{n}」的话:点底部的 +,在「最近请求」里选它,再点「覆盖系统保护」→「允许」。")


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    # 清单是给人看的,语言设成 English 时按 reason_en 的表转英文(中文时原样,不影响别的调用方)
    from seeu.i18n import lang
    if lang() == "en":
        from seeu.reason_en import to_en as _t
    else:
        _t = lambda x: x   # noqa: E731
    who = host_app()
    if who == "python3":
        print(_t("SeeU 检查授权 · 授权对象:python3(这家客户端直接拉起 Python;SeeU 小程序不在时才会这样,建议放回 seeu/launcher/SeeU.app,授权给「SeeU」)") + "\n")
    else:
        print(_t(f"SeeU 检查授权 · 授权对象:{who or '运行这条命令的程序'}(授权给它,不是给 Python)") + "\n")
    try:        # AI 在它自己的终端里跑检查、而它从没拉起过 SeeU → 先说「设置多半没生效」,别只报权限把人带偏
        from seeu import hosts
        if os.environ.get("SEEU_TASK_ID", "").startswith("mcp:"):     # 这就是被当工具拉起来的服务在跑检查,不出这条(免得自相矛盾)
            raise RuntimeError("in mcp")
        ns = hosts.not_started_line(en=lang() == "en")
        if ns:
            print(ns + "\n")
    except Exception:   # noqa: BLE001
        pass
    # PyPI(uvx)装的、客户端又是直接拉起它的(Claude 桌面版 / Code 页)→ 授权对象成了 uv / python 这种通用程序,
    # 给它开了等于以后用它跑的什么程序都有这两项权限 → 不教用户开,改说换装法;也不替用户打开设置页
    try:
        from seeu.where import as_pip
        bad_host = as_pip() and (who in ("python3", "uv", "uvx") or str(who or "").lower().startswith("python"))
    except Exception:   # noqa: BLE001
        bad_host = False
    if bad_host:
        print(("⚠️ Don't grant permissions to “{w}”: this client starts SeeU straight through uvx, so macOS would give them to "
               "“{w}”, a general tool (anything you run with it later would get them too). In Claude (desktop app or Claude Code), "
               "install SeeU as a plugin instead (permissions then go to Claude), or install it from GitHub as the README says. "
               "The uvx method is meant for clients such as Raycast, Cursor and VS Code, where permissions go to the client app.\n"
               if lang() == "en" else
               "⚠️ 别给「{w}」开权限:这家客户端用 uvx 直接拉起 SeeU,系统会把权限记在「{w}」这个通用工具上(以后用它跑的程序都能用)。"
               "在 Claude(桌面版、Claude Code)里请改用插件装(权限给 Claude),或照 README 从 GitHub 装;"
               "uvx 装法适合 Raycast、Cursor、VS Code 这类客户端(权限给客户端自己)。\n").format(w=who))
    from seeu import version
    from seeu.i18n import T
    print("  " + T("ver.line", v=version.current()) + "\n")   # 报问题时一眼看出是哪版
    try:                                                         # 自动检查更新查到新版就说一句(只读记录,不联网)
        from seeu import upcheck
        n = upcheck.notice()
        if n:
            print("  " + (f"🆕 New version v{n['latest']} is out (may fix bugs): {upcheck.how_en(n)}"
                          if lang() == "en" else f"🆕 有新版 v{n['latest']}(可能修了 bug):{n['how']}") + "\n")
    except Exception:   # noqa: BLE001
        pass
    rows = check()
    for r in rows:
        r["name"], r["note"] = _t(r["name"]), _t(r["note"])
    if who == "SeeU":
        _register(rows)
    w = max(_w(r["name"]) for r in rows)
    for r in rows:
        print(f"  {r['ok']} {r['name']}{' ' * (w - _w(r['name']))}  {r['note']}")
    todo = [r for r in rows if r["fix"]]
    bad = [r for r in rows if r["ok"] == BAD and not r["fix"] and r.get("can_fix", True)]   # 缺库这类 ❌ 没有「去哪开」,原来漏算、照样说「都齐了」
    if not todo and not bad:
        print("\n" + _t("都齐了(— 是没装/没开着、查不了的,不算缺)。"))
        return 0
    if bad:
        print("\n" + _t("还缺标 ❌ 的,照那一行说的办。"))
    if not todo:
        return 1
    if bad_host:            # 上面已经说了别开、换装法:不列开法、不打开设置页
        return 1
    print("\n" + _t("缺的,照这样开:"))
    seen, en = set(), lang() == "en"
    name = who if who and who != "python3" else ("python3" if who else None)
    auto = "--auto-open" in argv and "--open" not in argv and sys.platform == "darwin"
    opened = None
    more_pages = False
    for r in todo:
        if r["fix"] in seen:
            continue
        seen.add(r["fix"])
        f = _fix(r["fix"])
        how = _who_in(_t(f["how"]), name, en)
        print(f"  · {_t(f['name'])}: {how}" if en else f"  · {f['name']}:{how}")
        if f["open"]:
            print("    " + _t("设置页:") + (" " if en else "") + f"open \"{f['open']}\"")
            if "--open" in argv:
                # 系统设置一次只显示一页,一口气全开后开的会盖掉先开的 → 只开缺的第一项,其余下次再开
                if opened is None:
                    subprocess.Popen(["open", f["open"]])
                    opened = f
                else:
                    more_pages = True
            elif auto and opened is None:
                opened = f
                if not _opened_recently(f["open"]):
                    try:
                        subprocess.Popen(["open", f["open"]])
                    except Exception:
                        opened = False
                else:
                    opened, recent = "recent", f["open"]
    if auto:
        if isinstance(opened, dict):
            line = (f"Opened the “{_t(opened['name'])}” settings page for the user: they switch on “{name}” there themselves "
                    "(don't click inside it). System Settings shows one page at a time, so the next missing item's page opens "
                    "on the next check, after they finish this one."
                    if en else f"已替用户打开「{opened['name']}」的设置页:请用户在里面亲手打开「{name}」(开关别替用户点)。"
                    "系统设置一次只能显示一页:这一项开好后再检查一次,会打开下一项。") if name else (
                    f"Opened the “{_t(opened['name'])}” settings page; the user switches it on there themselves."
                    if en else f"已替用户打开「{opened['name']}」的设置页,开关请用户亲手打开。")
            print("\n" + line)
            h = override_hint(opened["open"], name, en)
            if h:
                print(h)
        elif opened == "recent":
            print("\n" + ("That settings page was opened less than a minute ago, so it wasn't opened again."
                          if en else "这个设置页一分钟内刚打开过,这次没再打开。"))
            h = override_hint(recent, name, en)
            if h:
                print(h)
    elif "--open" in argv and isinstance(opened, dict):
        print("\n" + (f"Opened the “{_t(opened['name'])}” settings page (System Settings shows one page at a time)."
                       + (" When it's switched on, run this check with --open again to open the next one." if more_pages else "")
                       if en else f"已打开「{opened['name']}」那一页设置(系统设置一次只能显示一页)。"
                       + ("这一项开好后,再运行一次这条检查(带 --open)打开下一项。" if more_pages else "")))
        h = override_hint(opened["open"], None, en)
        if h:
            print(h)
    elif "--open" not in argv and any(_fix(k)["open"] for k in seen):
        print("\n" + _t("加 --open 会把缺的第一项的设置页直接打开(只打开,勾选要你亲手;系统设置一次只能显示一页)。"))
    return 1


if __name__ == "__main__":
    sys.exit(main())
