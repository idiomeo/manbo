@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY=%~dp0python\python.exe"
if not exist "%PY%" set "PY=%~dp0venv\Scripts\python.exe"
if not exist "%PY%" (
    echo 找不到 Python 运行环境，请重新安装本程序。
    pause
    exit /b 1
)

"%PY%" "%~dp0dub\video2mambo.py" %*

echo.
pause
