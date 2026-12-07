@echo off
chcp 65001 >nul
set "PY=C:\MamboVoice\venv\Scripts\python.exe"

if not exist "%PY%" (
    echo Python environment not found: %PY%
    pause
    exit /b 1
)

"%PY%" "C:\MamboVoice\dub\video2mambo.py" %*

echo.
pause
