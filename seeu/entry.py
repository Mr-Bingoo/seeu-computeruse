"""PyPI 包(seeu-computeruse)的命令入口。
    seeu-computeruse   直接起 MCP 服务(= python -m seeu mcp),给 AI 客户端填 uvx seeu-computeruse@latest 用
    seeu               SeeU 的命令行(= python -m seeu …),如 seeu check、seeu version
"""
import runpy
import sys


def cli():
    runpy.run_module("seeu", run_name="__main__", alter_sys=True)


def mcp():
    # 人在终端里试 --help / --version 时别起服务(起了会静静等输入,像卡住)
    if any(a in ("-h", "--help", "-V", "--version") for a in sys.argv[1:]):
        from seeu import version
        print(f"SeeU v{version.current()} — MCP server (stdio). Add it to your AI client: uvx seeu-computeruse@latest\n"
              "Other commands: uvx --from seeu-computeruse seeu check | version | update")
        return
    sys.argv[1:] = ["mcp"] + sys.argv[1:]
    cli()
