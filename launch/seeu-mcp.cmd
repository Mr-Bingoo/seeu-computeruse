@echo off
rem SeeU plugin launcher for Windows (Claude Code / Codex plugin): starts SeeU's MCP server with Python.
rem SeeU on Windows needs Python 3.10 or newer (same as the README).
rem Prefer `python` (the same Python the docs tell you to `python -m pip install` into);
rem fall back to the py launcher (`py -3`) only when `python` is missing, too old, or is the Microsoft Store stub.
rem The check passes arguments, so the Store stub only prints a message (to nul) instead of opening the Store.
setlocal
set "SEEU_DIR=%~dp0.."
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto use_python
where py >nul 2>nul
if errorlevel 1 goto no_py
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto use_py
:no_py
rem No Python 3.10+ found. If `python` or `py -3` runs at all it is too old: say so (on stderr, stdout belongs to MCP).
python -c "import sys" >nul 2>nul
if not errorlevel 1 goto too_old
where py >nul 2>nul
if errorlevel 1 goto use_python
py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto use_python
:too_old
echo SeeU needs Python 3.10 or newer. Please install it from python.org, then restart the AI app. 1>&2
exit /b 1
rem Nothing works: run python anyway so the user sees the system's own message.
:use_python
python "%SEEU_DIR%\seeu\win\mcp_server.py" %*
exit /b %errorlevel%
:use_py
py -3 "%SEEU_DIR%\seeu\win\mcp_server.py" %*
exit /b %errorlevel%
