@echo off
rem SeeU plugin launcher for Windows (Claude Code / Codex / Cursor plugin): starts SeeU's MCP server with Python.
rem SeeU on Windows needs Python 3.10 or newer (same as the README).
rem Prefer `python` (the same Python the docs tell you to `python -m pip install` into);
rem fall back to the py launcher (`py -3`) only when `python` is missing, too old, or is the Microsoft Store stub.
rem The check passes arguments, so the Store stub only prints a message (to nul) instead of opening the Store.
setlocal
rem Some clients start us with a PATH that has only their own helper folder (Cursor plugins do this), so neither the
rem system tools nor the user's Python can be found. Add back the Windows folders, then the system and user PATH from
rem the registry if still needed, after what we were given (what was first stays first).
if not defined SystemRoot set "SystemRoot=C:\Windows"
set "PATH=%PATH%;%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\WindowsPowerShell\v1.0"
rem Only when python still can't be found (clients that pass the normal PATH skip this). `py` alone is not enough to skip:
rem `py -3` may pick a different Python than the one the user ran `python -m pip install` with. When python is missing
rem but PATH is already long, a full PATH was passed, so adding it again would only risk cmd's line limit: skip then.
rem goto, not a ( ) block: PATH entries like "Program Files (x86)" break blocks.
where python >nul 2>nul
if not errorlevel 1 goto path_ready
rem (set + if defined, not a quoted compare: that one character may itself be a quote)
set "SEEU_T=%PATH:~2000,1%"
if defined SEEU_T goto path_ready
set "SEEU_MP="
set "SEEU_UP="
for /f "skip=2 tokens=2,*" %%A in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "SEEU_MP=%%B"
for /f "skip=2 tokens=2,*" %%A in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "SEEU_UP=%%B"
if defined SEEU_MP call set "PATH=%PATH%;%SEEU_MP%"
if defined SEEU_UP call set "PATH=%PATH%;%SEEU_UP%"
:path_ready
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
