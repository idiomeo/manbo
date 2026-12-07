@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d C:\MamboVoice
echo 界面启动中，若报错请把下面的信息发给我。
"C:\MamboVoice\venv\Scripts\python.exe" "C:\MamboVoice\gui.py"
echo.
echo 窗口已关闭。
pause
