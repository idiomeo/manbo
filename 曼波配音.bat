@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PYW=%~dp0python\pythonw.exe"
if not exist "%PYW%" set "PYW=%~dp0venv\Scripts\pythonw.exe"
if not exist "%PYW%" (
    echo 找不到 Python 运行环境，请重新安装本程序。
    pause
    exit /b 1
)

start "" "%PYW%" "%~dp0gui.py"
