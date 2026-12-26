# -*- coding: utf-8 -*-
"""编辑器 / 开发工具里的「运行、调试」入口(Mac / Windows / Linux 共用一份表)。

为什么拦:往编辑器里打一段代码、再按运行,等于执行任意命令,绕开了「不碰终端」。
拦什么:运行 / 调试的快捷键、叫这些名字的菜单项和按钮、往命令面板里打的运行类命令名。
不拦什么:在编辑器里打字、改代码、保存、切文件;别的程序里同样的键(F5 在浏览器里是刷新)。
拦不全:快捷键可以改、插件可以加按钮,这里只认各家默认的常见入口。只用标准库。
"""
import re

CODE = "run_in_editor"
REASON = "「{what}」是编辑器里的运行 / 调试,等于执行代码,SeeU 不按(这一步请你自己来)"
REASON_PALETTE = "要打的是编辑器命令面板里的运行 / 调试 / 任务 / 终端类命令,等于执行代码,SeeU 不打(这一步请你自己来)"

# ---------------------------------------------------------------- 哪一家(按程序名、包名、可执行文件名认;都小写比)
_FAMILIES = (
    ("vscode", re.compile(r"visual studio code|^code( - insiders)?(\.exe)?$|code - oss|vscodium|com\.microsoft\.vscode|com\.vscodium|"
                          r"^cursor(\.exe)?$|com\.todesktop\.230313mzl4w4u92|windsurf|\btrae\b|com\.trae\.|\bkiro\b|dev\.kiro\.|"
                          r"antigravity|qoder|codebuddy|positron|co\.posit\.positron|^void(\.exe)?$|com\.voideditor\.")),
    ("jetbrains", re.compile(r"jetbrains|intellij|^idea(64)?(\.exe)?$|pycharm|webstorm|goland|clion|\brider\b|phpstorm|rubymine|"
                             r"datagrip|rustrover|android studio|^studio(64)?(\.exe)?$|com\.google\.android\.studio")),
    ("xcode", re.compile(r"^xcode$|com\.apple\.dt\.xcode")),
    ("sublime", re.compile(r"sublime|com\.sublimetext\.|^subl$|^nova$|com\.panic\.nova|bbedit|com\.barebones\.bbedit")),
    ("sci", re.compile(r"matlab|rstudio|org\.rstudio\.")),
)


def family(*names):
    """这个程序是哪一家编辑器。names = 程序名、包名、可执行文件名(有几个给几个);都不是返回 None。"""
    for n in names:
        s = str(n or "").strip().lower()
        if not s:
            continue
        for fam, rx in _FAMILIES:
            if rx.search(s):
                return fam
    return None


# ---------------------------------------------------------------- 按键(各家默认)。键名、修饰键都用归一后的写法:
# 修饰键 cmd / ctrl / alt / shift;回车写 return(enter 也认)。plat:"mac" 或 "pc"(Windows、Linux)
def _k(key, *mods):
    return (key, frozenset(mods))


_KEYS = {
    ("vscode", "mac"): {_k("f5"): "开始调试", _k("f5", "ctrl"): "不调试直接运行", _k("b", "cmd", "shift"): "运行生成任务",
                        _k("n", "ctrl", "alt"): "运行代码"},
    ("vscode", "pc"): {_k("f5"): "开始调试", _k("f5", "ctrl"): "不调试直接运行", _k("b", "ctrl", "shift"): "运行生成任务",
                       _k("n", "ctrl", "alt"): "运行代码"},
    ("jetbrains", "mac"): {_k("r", "ctrl"): "运行", _k("d", "ctrl"): "调试", _k("r", "ctrl", "shift"): "运行当前文件",
                           _k("d", "ctrl", "shift"): "调试当前文件"},
    ("jetbrains", "pc"): {_k("f10", "shift"): "运行", _k("f9", "shift"): "调试", _k("f10", "ctrl", "shift"): "运行当前文件",
                          _k("f9", "ctrl", "shift"): "调试当前文件"},
    ("xcode", "mac"): {_k("r", "cmd"): "运行", _k("u", "cmd"): "测试", _k("i", "cmd"): "性能分析"},
    ("sublime", "mac"): {_k("b", "cmd"): "生成并运行", _k("r", "cmd"): "运行"},
    ("sublime", "pc"): {_k("b", "ctrl"): "生成并运行", _k("f7"): "生成并运行"},
    ("sci", "mac"): {_k("f5"): "运行脚本", _k("return", "cmd"): "运行当前行"},
    ("sci", "pc"): {_k("f5"): "运行脚本", _k("return", "ctrl"): "运行当前行"},
}


def key_hit(fam, plat, key, mods=()):
    """这一家编辑器里这个键是不是运行 / 调试。是 → 返回叫法;不是 → None。key、mods 要先归一。"""
    if not fam:
        return None
    k = str(key or "").strip().lower()
    if k == "enter":
        k = "return"
    return _KEYS.get((fam, plat), {}).get((k, frozenset(str(m).lower() for m in mods or ())))


def key_text(key, mods=()):
    """给人和 AI 看的按键写法(不分语言):cmd+shift+b、f5。"""
    order = {"ctrl": 0, "alt": 1, "shift": 2, "cmd": 3}
    ms = sorted({str(m).lower() for m in mods or ()}, key=lambda m: order.get(m, 9))
    return "+".join(ms + [str(key or "").strip().lower()])


# ---------------------------------------------------------------- 菜单项、按钮的名字(以这些词开头才算)
_NAME = re.compile(
    r"^\s*[▶▷►]?\s*(run|debug|start debugging|start without debugging|execute|"
    r"运行|執行|执行|调试|調試|偵錯|启动调试|開始偵錯|开始调试|开始执行|開始執行)(?![a-z])", re.I)
# 以这些词开头、但只是开面板 / 看输出、不执行的,不算
_NAME_OK = re.compile(r"^\s*(debug console|调试控制台|偵錯主控台|run configurations?…?$|"
                      r"运行配置|debug toolbar|调试工具栏)", re.I)
# 「Run and Debug」有两个:侧边栏图标只开面板,名字后面带快捷键「(⇧⌘D)」,放行;面板里那个大按钮就叫「Run and Debug」,
# 按下去真的运行,不放行。菜单里 View → Run and Debug 也只开面板,由 menu_hit 放行
_PANEL = r"^\s*(run and debug|运行和调试|執行與偵錯)"
_PANEL_ICON = re.compile(_PANEL + r"\s*[(（](?![^)）]*f5)[^)）]+[)）]", re.I)
_PANEL_ITEM = re.compile(_PANEL + r"\s*([(（]|$)", re.I)
_TOP_MENUS = {"run", "运行", "執行", "debug", "调试", "偵錯"}
_XCODE_PRODUCT = {"product", "产品", "產品"}
_XCODE_ITEMS = re.compile(r"^\s*(run|test|profile|运行|測試|测试|性能分析|效能分析)(?![a-z])", re.I)


def name_hit(name):
    """菜单项 / 按钮的名字是不是运行 / 调试。是 → 返回这个名字(截短);不是 → None。"""
    s = str(name or "")
    if _NAME.search(s) and not _NAME_OK.search(s) and not _PANEL_ICON.search(s):
        return s.strip()[:30]
    return None


def menu_hit(fam, path):
    """菜单路径(一级一级的名字)是不是运行 / 调试。顶层叫 Run / Debug 的整栏都算;Xcode 的 Product → Run / Test / Profile 也算。"""
    if not fam or not path:
        return None
    items = [str(p or "").strip() for p in path]
    top = items[0].split("(")[0].strip().lower()        # 「运行(R)」这种带助记键的
    if top in _TOP_MENUS and len(items) > 1:
        return " → ".join(items)[:40]
    if fam == "xcode" and top in _XCODE_PRODUCT and len(items) > 1 and _XCODE_ITEMS.search(items[-1]):
        return " → ".join(items)[:40]
    for p in items[1:] if len(items) > 1 else items:
        if top in _TOP_MENUS and len(items) == 1:
            break                                        # 只是点开顶层菜单看一眼,不算
        h = None if _PANEL_ITEM.search(p) else name_hit(p)
        if h:
            return h
    return None


# ---------------------------------------------------------------- 命令面板里打的命令名(VS Code 一家、JetBrains)
_PALETTE = re.compile(
    r"^\s*>?\s*("
    r"tasks?\s*:\s*run|run (build |test )?task|run active file|run selected text|run code|run python|run without debugging|"
    r"debug\s*:\s*(start|run)|start debugging|start without debugging|"
    r"terminal\s*:\s*(create|new|run|focus)|(create )?new terminal|python\s*:\s*run|"
    r"workbench\.action\.(debug|tasks|terminal)|"
    r"任务\s*[::]\s*运行|运行(生成|测试)?任务|运行活动文件|运行所选文本|运行代码|启动调试|开始调试|"
    r"终端\s*[::]\s*(创建|新建|运行)|(创建)?新(建)?终端"
    r")", re.I)
PALETTE_MAX = 80


def palette_hit(fam, text):
    """往编辑器里打的这段字,像不像命令面板里的运行 / 调试 / 任务 / 终端类命令名(短、单行、以命令名开头)。"""
    if fam not in ("vscode", "jetbrains"):
        return False
    s = str(text or "")
    if not s.strip() or len(s) > PALETTE_MAX or "\n" in s.strip() or "\r" in s.strip():
        return False
    return bool(_PALETTE.search(s))


# ---------------------------------------------------------------- 内置终端的输入框(按名字认;Windows 用,Mac / Linux 各有更细的认法)
_TERM_NAME = re.compile(r"^\s*(terminal|终端|終端機?)\s*(\d+\s*)?($|[,,::])|^\s*terminal input\b", re.I)
TERMINAL_REASON = "这是编辑器里嵌着的终端,往里打字 / 按键等于能执行任何命令,SeeU 不碰(这一步请你自己来)"
TERMINAL_CODE = "editor_terminal"


def looks_terminal_name(name):
    """控件名字形如「Terminal 1, cmd …」「Terminal input」「终端 2」。"""
    return bool(_TERM_NAME.search(str(name or "")))
