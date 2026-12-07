@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo 界面启动中，若报错请把下面的信息发给我。

set "PY=%~dp0python\python.exe"
if not exist "%PY%" set "PY=%~dp0venv\Scripts\python.exe"

"%PY%" "%~dp0gui.py"
echo.
echo 窗口已关闭。
pause
