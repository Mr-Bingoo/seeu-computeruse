# -*- coding: utf-8 -*-
"""SeeU 三个系统共用的代码。

规矩:这里的模块只用 Python 标准库,顶层不引任何平台专用的东西(pyobjc、comtypes、gi…),Mac / Windows / Linux 都要能直接 import。
用到 seeu 里别的模块时在函数里面再 import。新加模块要写进 export_oss.py 的文件清单。
"""
