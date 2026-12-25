@echo off
REM Steven subsystem launcher: start backend + frontend, then open browser.
REM launch.py uses managed python/node (absolute paths) for child processes,
REM so only any python that can run launch.py (stdlib only) is needed here.
chcp 65001 >nul 2>&1
python "%~dp0launch.py" %*
if errorlevel 9009 py "%~dp0launch.py" %*
pause
