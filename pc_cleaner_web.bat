@echo off
rem PC Cleaner web launcher (v0.11.0)
rem Double-click: start the local web console on 127.0.0.1 and open the default browser.
rem Usage: pc_cleaner_web.bat [--web-port 8765] [--no-browser] [--deep]
rem Close this window or press Ctrl+C to stop the web server.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title PC Cleaner Web

echo.
echo  正在启动 PC Cleaner 网页版 ...
echo.

set "PYTHONUTF8=1"

rem --- locate a usable Python 3.12+ interpreter ---
rem v0.11.0: prefer "py -3" but verify it really is Python 3.12+; otherwise fall back to python
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info.major*100+sys.version_info.minor>=312 else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info.major*100+sys.version_info.minor>=312 else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [ERROR] Python not found. Install Python 3.12+ first.
  echo.
  pause >nul
  exit /b 1
)

rem _launcher.py checks Python version and Windows platform, then cli --web starts the local web console.
%PY% "%~dp0_launcher.py" --web %*
set "EXIT_CODE=%ERRORLEVEL%"

echo.
echo 网页版已退出（退出码 %EXIT_CODE%）。
if not "%EXIT_CODE%"=="0" pause >nul
exit /b %EXIT_CODE%
