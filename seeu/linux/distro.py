# -*- coding: utf-8 -*-
"""SeeU Linux 版 · 认发行版,给提示里的装软件命令(为 Fedora / Debian 补测加)。

Ubuntu / Debian 一家用 apt,Fedora 一家用 dnf,Arch 一家用 pacman,openSUSE 一家用 zypper;
认不出来不猜(原来按 apt,Arch / openSUSE 上给的是错命令),只说「用你的包管理器装 xxx」。
提示里只换命令那一段,前后的中文照旧(英文对照表按片段换,不受影响)。
"""

MANAGERS = ("apt", "dnf", "pacman", "zypper")
# 每样东西在各家的包名:(apt, dnf, pacman, zypper, 认不出发行版时说的名字)
PKGS = {
    "ocr": ("tesseract-ocr tesseract-ocr-chi-sim", "tesseract tesseract-langpack-chi_sim",
            "tesseract tesseract-data-chi_sim", "tesseract-ocr tesseract-ocr-traineddata-chinese_simplified",
            "Tesseract 和它的简体中文语言包"),
    "atspi": ("python3-gi gir1.2-atspi-2.0", "python3-gobject at-spi2-core", "python-gobject at-spi2-core",
              "python3-gobject typelib-1_0-Atspi-2_0", "PyGObject 和 AT-SPI(Atspi 2.0)的接口包"),
    "git": ("git", "git", "git", "git", "git"),
    "pil": ("python3-pil", "python3-pillow", "python-pillow", "python3-Pillow", "Python 的 Pillow"),   # 截图裁剪要用;Debian 的 GNOME 默认没装
}
_CMD = {"apt": "sudo apt install", "dnf": "sudo dnf install", "pacman": "sudo pacman -S", "zypper": "sudo zypper install"}
UNKNOWN = "用你的包管理器装 "


def _os_release(path="/etc/os-release"):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                k, _, v = ln.strip().partition("=")
                if k:
                    out[k] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def manager(path="/etc/os-release"):
    """'apt'(Ubuntu / Debian 一家)、'dnf'(Fedora / RHEL)、'pacman'(Arch 一家)、'zypper'(openSUSE / SLES);认不出返回 None。"""
    r = _os_release(path)
    ids = (r.get("ID", "") + " " + r.get("ID_LIKE", "")).lower().split()
    if any(x in ("fedora", "rhel", "centos") for x in ids):
        return "dnf"
    if any(x in ("arch", "archlinux", "manjaro", "endeavouros") for x in ids):
        return "pacman"
    if any(x in ("suse", "opensuse", "sles") or x.startswith("opensuse") for x in ids):
        return "zypper"
    if any(x in ("debian", "ubuntu") for x in ids):
        return "apt"
    return None


def browser_cmd(path="/etc/os-release"):
    """装 Chromium 的命令:Ubuntu 只有 snap 版(apt 的 chromium-browser 只是跳去 snap);别的各用各家的包管理器。"""
    m = manager(path)
    if m is None:
        return UNKNOWN + "Chromium"
    if m == "apt":
        r = _os_release(path)
        return "sudo snap install chromium" if r.get("ID", "").lower() == "ubuntu" else "sudo apt install chromium"
    return f"{_CMD[m]} chromium"


def install_cmd(what, path="/etc/os-release"):
    """如 install_cmd('ocr') → 'sudo dnf install tesseract tesseract-langpack-chi_sim';认不出发行版 → '用你的包管理器装 …'。"""
    m = manager(path)
    if m is None:
        return UNKNOWN + PKGS[what][-1]
    return f"{_CMD[m]} {PKGS[what][MANAGERS.index(m)]}"
