"""SeeU 浏览器助手 · 安装 / 卸载本机中转程序

  python3 -m seeu.web.install            找出本机装了的 Chrome 同内核浏览器和火狐,逐个登记中转程序,再教怎么加载插件
  python3 -m seeu.web.install firefox    登记完直接让火狐弹出安装框
  python3 -m seeu.web.install uninstall  撤销登记

登记 = 往浏览器自己的 NativeMessagingHosts 目录放一个 com.seeu.bridge.json,写明中转程序在哪、只许我们这个插件连。
"""
import json
import os
import re
import stat
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOST_NAME = "com.seeu.bridge"
EXT_ID = "lbofonjjcompipempkdfpdbbfjanmgff"     # 由 extension/manifest.json 里的 key 算出,固定不变
GECKO_ID = "browser-helper@seeu-computeruse"     # 火狐插件的编号,🔴 签过名就不能再改
# 火狐自己每天来这里看有没有新版(自己分发的插件才要)。🔴 装出去的旧版只认这个地址,不能挪、不能改名
FOX_UPDATES = "https://raw.githubusercontent.com/Mr-Bingoo/seeu-computeruse/main/firefox/updates.json"
SUPPORT = os.path.expanduser("~/Library/Application Support")
BROWSER_DIRS = {
    "Google Chrome": "Google/Chrome",
    "Microsoft Edge": "Microsoft Edge",
    "Brave": "BraveSoftware/Brave-Browser",
    "Arc": "Arc/User Data",
    "Chromium": "Chromium",
    "Vivaldi": "Vivaldi",
}
FIREFOX = "Firefox"          # 火狐自己的资料在 Firefox/,中转程序却登记在 Mozilla/(那个文件夹平时没有,登记时建)


# 插件版的代码文件夹每次更新都会换位置 → 中转程序和插件文件抄一份到固定的地方再登记,
# 不然更新后浏览器找不到中转程序、「加载已解压的扩展程序」选的那个文件夹也没了。host.py 只用标准库,单拿出来能跑。
STABLE = os.path.expanduser("~/.seeu/seeu_web/app")     # 同 host.py 的 DIR,不跟 SEEU_HOME


def _plugin():
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
        from seeu.where import as_plugin
        return as_plugin(HERE)
    except Exception:   # noqa: BLE001
        return False


def _sync(src, dst):
    """把 src(文件或文件夹)抄到 dst,只抄内容不一样的;dst 里多出来的文件删掉。"""
    import filecmp
    import shutil
    if os.path.isfile(src):
        try:
            same = os.path.isfile(dst) and filecmp.cmp(src, dst, shallow=False)
        except OSError:                      # 正比着被别的任务换掉 / 删掉了:当不一样,再抄一遍
            same = False
        if not same:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = f"{dst}.{os.getpid()}.{threading.get_ident()}.tmp"      # 几个 SeeU 同时启动会同时抄:名字不能一样,不然互相踩
            try:
                shutil.copyfile(src, tmp)
                os.replace(tmp, dst)
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return
    os.makedirs(dst, exist_ok=True)
    names = {n for n in os.listdir(src) if not re.search(r"\.tmp$", n)}
    for n in names:
        if not n.startswith("."):
            _sync(os.path.join(src, n), os.path.join(dst, n))
    for n in set(os.listdir(dst)) - names:
        p = os.path.join(dst, n)
        try:
            if n.endswith(".tmp") and time.time() - os.path.getmtime(p) < 60:      # 别的任务正抄到一半的
                continue
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except FileNotFoundError:            # 别的任务先删了
            pass


def base():
    """中转程序和插件文件所在的文件夹:git 版 = 代码旁边;插件版 = 抄到 STABLE。"""
    if not _plugin():
        return HERE
    _sync(os.path.join(HERE, "host.py"), os.path.join(STABLE, "host.py"))
    _sync(os.path.join(HERE, "extension"), os.path.join(STABLE, "extension"))
    return STABLE


def firefox_manifest(m):
    """Chrome 那份插件清单 → 火狐那份。代码是同一份,只有清单不一样。"""
    m = {k: v for k, v in m.items() if k not in ("key", "minimum_chrome_version")}
    m["background"] = {"scripts": ["background.js"]}
    # Mozilla 的规定:交给本机程序也算「传输」,要照实申报(网址、标题 = browsingActivity;网页内容 = websiteContent)。
    # 火狐 140 起才自带同意框,再老的要自己做一套 → 最低 140
    m["browser_specific_settings"] = {"gecko": {"id": GECKO_ID, "strict_min_version": "140.0", "update_url": FOX_UPDATES,
                                                "data_collection_permissions": {"required": ["browsingActivity", "websiteContent"]}}}
    return m


def build_firefox(dst=None):
    """拼一份火狐能装的插件文件夹(默认放 ~/.seeu/seeu_web/app/extension-firefox),返回路径。内容没变就不重写。"""
    import shutil
    import tempfile
    dst = dst or os.path.join(STABLE, "extension-firefox")
    t = tempfile.mkdtemp(prefix="seeu_ff_")
    try:
        src = os.path.join(t, "e")
        shutil.copytree(os.path.join(HERE, "extension"), src, ignore=shutil.ignore_patterns(".*"))
        p = os.path.join(src, "manifest.json")
        with open(p, encoding="utf-8") as f:
            m = firefox_manifest(json.load(f))
        with open(p, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, indent=2)
        _sync(src, dst)
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return dst


def refresh():
    """插件版服务启动时调:登记过(STABLE 在)就把新版的中转程序、插件文件抄过去。没登记过不动。
    火狐那份两种版本都放在 STABLE,拼过就跟着换新。"""
    if _plugin() and os.path.isdir(STABLE):
        base()
    if os.path.isdir(os.path.join(STABLE, "extension-firefox")):
        build_firefox()


def _wrapper():
    """Chrome 要一个能直接执行的文件:写个小 sh 包一下(用系统 Python,-I 不读用户环境)。"""
    p = os.path.join(base(), "host.sh")
    with open(p, "w") as f:
        f.write('#!/bin/sh\nexec /usr/bin/python3 -I "$(dirname "$0")/host.py" "$@"\n')
    os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return p


def found():
    r = {name: os.path.join(SUPPORT, d) for name, d in BROWSER_DIRS.items() if os.path.isdir(os.path.join(SUPPORT, d))}
    if os.path.isdir(os.path.join(SUPPORT, "Firefox")):
        r[FIREFOX] = os.path.join(SUPPORT, "Mozilla")
    return r


def firefox_xpi():
    """Mozilla 签过名的火狐插件(跟代码一起带着)。🔴 extension/ 改一个字都要升版本、重新签名、换掉这个文件。"""
    return os.path.join(HERE, "firefox", "seeu-browser-helper.xpi")


def _firefox_app():
    """装的是哪个火狐(开发版、Nightly 跟正式版共用资料文件夹,程序名却不同)。都没看到就按正式版,装在别处的 open 自己会找。"""
    for n in ("Firefox", "Firefox Developer Edition", "Firefox Nightly"):
        if any(os.path.isdir(os.path.join(d, n + ".app")) for d in ("/Applications", os.path.expanduser("~/Applications"))):
            return n
    return "Firefox"


def install(only=None):
    """only="firefox":登记完直接让火狐弹出安装框(用户点「添加」),只说火狐的步骤。"""
    if only == "firefox" and FIREFOX not in found():
        print("没找到火狐,什么都没登记。还没装就先装;刚装好的先打开一次火狐,再来装插件。")
        return 1
    path = _wrapper()
    manifest = {"name": HOST_NAME, "description": "SeeU 浏览器助手本机中转", "path": path, "type": "stdio"}
    done = []
    for name, d in found().items():
        nd = os.path.join(d, "NativeMessagingHosts")
        os.makedirs(nd, exist_ok=True)
        with open(os.path.join(nd, HOST_NAME + ".json"), "w") as f:
            json.dump(dict(manifest, **({"allowed_extensions": [GECKO_ID]} if name == FIREFOX else
                                        {"allowed_origins": [f"chrome-extension://{EXT_ID}/"]})), f, ensure_ascii=False, indent=2)
        done.append(name)
    if not done:
        print("没找到能装插件的浏览器(Chrome / Edge / Brave / Arc / Chromium / Vivaldi / 火狐),先装一个再来。")
        return 1
    print("✅ 已登记中转程序:" + "、".join(done))
    if FIREFOX in done:
        import shlex
        import subprocess
        app, opened = _firefox_app(), False
        if only == "firefox":
            try:
                opened = subprocess.run(["open", "-a", app, firefox_xpi()], capture_output=True, timeout=20).returncode == 0
            except (OSError, subprocess.TimeoutExpired):       # 登记已经成了,打不开就照下面给命令
                pass
        print("\n火狐里装插件(要火狐 140 或更新的版本):")
        print("  1. 火狐会弹出安装框,点「添加」" if opened else "  1. 终端运行下面这行,火狐会弹出安装框,点「添加」:\n     open -a " + shlex.quote(app) + " " + shlex.quote(firefox_xpi()))
        print("  2. 打开要让 SeeU 操作的网站,点右上角拼图图标里的 SeeU,选「允许这个网站」,火狐再问一次时点允许")
        print("  装一次就行,以后有新版火狐会自己更新")
    if done == [FIREFOX] or only == "firefox" and FIREFOX in done:
        return 0
    print("\n接下来在浏览器里加载插件(" + ("火狐以外的," if FIREFOX in done else "") + "每个浏览器做一次):")
    print("  1. 地址栏打开 chrome://extensions(Edge 是 edge://extensions)")
    print("  2. 右上角打开「开发者模式」")
    print("  3. 点「加载已解压的扩展程序」,选这个文件夹:")
    print("     " + os.path.join(base(), "extension"))
    print("  4. 插件编号应该是 " + EXT_ID + "(不是的话中转程序会拒绝连接,告诉 SeeU 维护者)")
    print("  5. 打开要让 SeeU 操作的网站,点右上角拼图图标里的 SeeU,选「允许这个网站」")
    return 0


def uninstall():
    n = 0
    for d in found().values():
        p = os.path.join(d, "NativeMessagingHosts", HOST_NAME + ".json")
        if os.path.exists(p):
            os.remove(p)
            n += 1
    print(f"已撤销 {n} 个浏览器的登记;插件本身请在扩展程序页面里移除。")
    return 0


if __name__ == "__main__":
    sys.exit(uninstall() if sys.argv[1:2] == ["uninstall"] else install("firefox" if sys.argv[1:2] == ["firefox"] else None))
