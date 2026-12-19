# -*- coding: utf-8 -*-
"""设置文件(设置.json)的读和写,Mac / Windows / Linux 各入口共用。

这里只管两件事:把文件读成一组设置(读不出就把原来的异常抛出去)、整份安全地写回。
🔴 读不出时算什么,各入口不一样、由各入口自己定(借用鼠标 → 问我;自动检查更新 → 开;I See → 关;语言 → 跟系统;
光圈和颜色 → 默认;监看小窗 → 开),这里不替它们拿主意。文件在哪由 seeu/where.py 的 settings_file() 定。
只用标准库。
"""
import json
import os
from collections import OrderedDict


def load(path, ordered=False, bom=True, not_dict="not a dict"):
    """读出一组设置(字典)。文件不在 → FileNotFoundError;内容坏了 → json 自己的异常;不是字典 → ValueError(not_dict)。
    ordered:保留键的顺序(要改完写回去的地方用)。bom:认不认记事本存的带 BOM 的文件(个别老入口不认,照原样留着)。"""
    with open(path, encoding="utf-8-sig" if bom else "utf-8") as f:
        d = json.load(f, object_pairs_hook=OrderedDict) if ordered else json.load(f)
    if not isinstance(d, dict):
        raise ValueError(not_dict)
    return d


def save(path, d, mkdir=False):
    """整份写回:先写旁边的临时文件再换上去(写到一半断了不会留下半份)。写不成抛 OSError。mkdir:文件夹不在先建。"""
    if mkdir:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def env(name):
    """读环境变量:没设、或者值是空的 / 全是空格 → None(都当「没设」,v2.0.0 结果约定 4.7)。有值原样返回。"""
    v = os.environ.get(name)
    return v if v is not None and v.strip() else None
