@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d C:\MamboVoice
"C:\MamboVoice\venv\Scripts\python.exe" "C:\MamboVoice\mambo.py" %*
echo.
pause
