# -*- coding: utf-8 -*-
"""SeeU Linux 版 · 检查(python3 -m seeu 检查 [--fix])。只查不改;--fix 只做不要管理员密码的事(装 SeeU 自己的 GNOME 小插件)。"""
import os
import sys


from seeu.linux.lang import say as print, tx  # noqa: E402, A001   打印给人看的走中英文
from seeu.linux import distro  # noqa: E402   装软件命令按 apt / dnf 分

GRANT_WAIT = 120    # 检查 --fix 第一次要截图授权时,等用户点「允许」的上限(秒)


def shot_wait(fix, granted):
    """检查时截图等几秒:--fix 且系统没记着「允许过」(False / 查不到)→ 等用户点,GRANT_WAIT;否则 6 秒。"""
    return GRANT_WAIT if fix and granted is not True else 6


def _line(ok, name, msg):
    mark = {True: "✅", False: "❌", None: "—"}[ok]
    print(f"  {mark} {tx(name):<16} {tx(msg)}")
    return ok is not False


def env_warnings():
    """不满足 Linux 预览版要求的地方(接入时先说一声,别等跑检查才知道)。返回给人看的句子(中文,打印时自动转英文)。
    只看环境变量和 Python 版本,不碰屏幕、不连系统服务,接入 / 检查前都能放心调。"""
    from seeu.linux import shell
    out = []
    if sys.version_info < (3, 10):
        out.append(f"Python 是 {sys.version.split()[0]},SeeU 要 3.10 以上,先升级 Python 再用")
    desk = os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "?"
    if not shell.is_gnome():
        out.append(f"现在的桌面是 {desk},不是 GNOME;SeeU Linux 预览版只支持 GNOME(Ubuntu 默认桌面),"
                   "在这个桌面上接好了也看不了窗口、点不了按钮")
    elif shell.gnome_too_old():                         # 读 gnome-shell --version(读不到就跳过)
        out.append(shell.gnome_too_old())
    elif os.environ.get("XDG_SESSION_TYPE", "?") == "x11":
        out.append(X11_WHY)
    elif os.environ.get("XDG_SESSION_TYPE", "?") != "wayland":
        out.append(f"现在的显示方式是 {os.environ.get('XDG_SESSION_TYPE', '?')},SeeU Linux 预览版只在 GNOME + Wayland 上测过,"
                   "可能有用不了的地方(Ubuntu 登录界面右下角的齿轮里能选 Wayland)")
    return out


# X11 会话:小插件画的光圈 / 代理光标在 X11 下可能不穿透、挡住点击;小插件这次不改,先直说不支持
X11_WHY = "SeeU Linux 版只支持 Wayland 会话,X11 下光圈和代理光标可能挡住点击,请在登录界面选 Wayland 会话"


def _a11y_on():
    import subprocess
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "toolkit-accessibility"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        return {"true": True, "false": False}.get(out)
    except Exception:   # noqa: BLE001
        return None


def _a11y_set(on):
    import subprocess
    subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "toolkit-accessibility", "true" if on else "false"],
                   capture_output=True, timeout=10)


def main(argv=()):
    fix = "--fix" in argv
    from seeu.linux import shell, ocr
    print("SeeU 检查(Linux 版预览)")
    try:                                                         # 自动检查更新查到新版就说一句(只读记录,不联网;同 Mac)
        import builtins
        from seeu import upcheck
        from seeu.linux.lang import L
        n = upcheck.notice()
        if n:
            builtins.print("  " + L(f"🆕 有新版 v{n['latest']}(可能修了 bug):{n['how']}",
                                    f"🆕 New version v{n['latest']} is out (may fix bugs): {upcheck.how_en(n)}"),
                           flush=True)
    except Exception:   # noqa: BLE001
        pass
    good = True
    good &= _line(sys.version_info >= (3, 10), "Python", sys.version.split()[0]
                  + ("" if sys.version_info >= (3, 10) else ";要 3.10 以上,先升级 Python"))
    st = os.environ.get("XDG_SESSION_TYPE", "?")
    good &= _line(True if st == "wayland" else False if st == "x11" else None, "会话",
                  f"{st}({os.environ.get('XDG_CURRENT_DESKTOP', '?')})"
                  + ("" if st == "wayland" else ";" + X11_WHY if st == "x11" else ";第一版只在 GNOME + Wayland 上测过"))
    gnome = shell.is_gnome()
    too_old = shell.gnome_too_old()
    if too_old:
        good &= _line(False, "GNOME 版本", too_old)
    try:
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
        n = Atspi.get_desktop(0).get_child_count()
        good &= _line(n > 0, "辅助功能接口", f"AT-SPI 正常,读到 {n} 个程序" if n else "AT-SPI 读不到任何程序")
    except Exception as ex:   # noqa: BLE001
        good &= _line(False, "辅助功能接口", f"用不了({ex});装:{distro.install_cmd('atspi')}")
    # Qt(KDE 一系)、Electron(VS Code 这类)、Chrome 只在系统「辅助功能总开关」开着时才把控件交出来(GTK 一直交);
    # 开屏幕阅读器时系统打开的也是它(没开时 FeatherPad、VS Code 一个控件都读不到)。改完那些程序要重开才生效
    on = _a11y_on()
    if fix and on is False:
        _a11y_set(True)
        on = _a11y_on()
        if on:
            print("     已打开系统的辅助功能总开关;已经开着的 Qt / Electron / Chrome 程序要重开一次才读得到控件")
    good &= _line(on if on is not None else None, "辅助功能总开关",
                  "开着(Qt、Electron、Chrome 的控件也读得到)" if on else
                  ("关着:Qt、Electron(VS Code 这类)、Chrome 的控件读不到;运行 python3 -m seeu 检查 --fix 打开" if on is False else "读不到"))
    if not gnome:
        good &= _line(False, "GNOME 小插件", "现在不是 GNOME 桌面,第一版只支持 GNOME")
    elif too_old:
        pass                                     # 版本太低装了也加载不了,上面那行已经说了
    else:
        if fix and (not shell.installed() or not shell.enabled()):
            r = shell.install(touch_master=True)      # 用户主动 --fix:总开关关着也打开(会提示别的扩展跟着启用)
            print("     已装好 SeeU 的 GNOME 小插件" + (";🔴 要注销重新登录一次才生效" if r["relogin"] else ""))
            if r.get("all_on"):
                print("     " + shell.ALL_ON_NOTE)
        if shell.available():
            p = shell.ping()
            old = int(p.get("api") or 1) < shell.NEED_API
            good &= _line(None if old else True, "GNOME 小插件", f"在跑(GNOME {p.get('shell')},小插件第 {p.get('version')} 版)"
                          + (";是旧版,借鼠标和代理光标要新版:运行 python3 -m seeu 检查 --fix,再注销重新登录一次" if old else ""))
        else:
            good &= _line(False, "GNOME 小插件", shell.why_missing() + ("" if fix or "--fix" in shell.why_missing() else "(运行 python3 -m seeu 检查 --fix)"))
    # Debian 13 默认没装 Pillow,截完图裁不了 → 看画面只有清单没有截图、按位置点全报「还没截图」
    try:
        import PIL   # noqa: F401
        good &= _line(True, "图片处理库", "Pillow 在")
    except Exception:   # noqa: BLE001
        good &= _line(False, "图片处理库", "没装 Pillow,看画面拿不到截图、按位置点不了;装:" + distro.install_cmd("pil"))
    usable = gnome and not too_old
    if fix and not usable:
        # 不是 GNOME 桌面(或 GNOME 太老)时 --fix 不去弹系统的截图授权框:SeeU 在这里用不了,弹了只是打扰
        _line(None, "截图授权", "现在不是能用的 GNOME 桌面,没去弹授权框")
    else:
        try:
            from seeu.linux import shot
            # 原来一律只等 6 秒,用户第一次看到「允许应用截图吗?」来不及点,程序已经退了,
            # 点了「允许」系统也不记,下次又弹 → --fix 且还没允许过时,先说一声、最多等 2 分钟(跟远程操作那步一样等用户点完)
            wait = shot_wait(fix, shot._granted())
            if wait > 6:
                print("     如果弹出系统的「允许应用截图吗?」框,请点「允许」(只要点一次,最多等 2 分钟)")
            p = shot.full(timeout=wait)
            os.remove(p)
            good &= _line(True, "截图授权", "允许了")
        except Exception as ex:   # noqa: BLE001
            good &= _line(False, "截图授权", str(ex))
    _line(True if ocr.available() else None, "认字(可选)",
          ("Tesseract,语言:" + ",".join(ocr.langs())) if ocr.available() else "没装(读不到控件的窗口才用;" + distro.install_cmd("ocr") + ")")
    from seeu.linux import real
    m = real.mode()
    if m == "off":
        _line(None, "借真鼠标键盘", "设置是「关」:后台做不到时不借(python3 -m seeu 设置 借用鼠标 开)")
    else:
        if fix and not real.has_grant() and not usable:            # 跟上面截图授权一样:用不了的桌面上不弹框
            print("     现在不是能用的 GNOME 桌面,先不弹系统的「远程桌面」授权框")
        elif fix and not real.has_grant():
            print("     现在会弹出系统的「远程桌面」框:请打开「允许远程操作」,再点「共享」(SeeU 只在后台做不到时借一下,借的时候右上角会亮提示)")
            try:
                real.grant()
                print("     已允许,以后借鼠标不再弹框")
            except Exception as ex:   # noqa: BLE001
                print(f"     没拿到授权:{ex}")
        _line(True if real.has_grant() else None, "借真鼠标键盘",
              ("已允许远程操作" if real.has_grant() else "还没允许远程操作(要用时 SeeU 会说;运行 python3 -m seeu 检查 --fix 先允许)")
              + f";设置「借用鼠标」= {dict(on='开', ask='问我')[m]}")
    print("都齐了" if good else "有没齐的,按上面说的补")
    return 0 if good else 1
