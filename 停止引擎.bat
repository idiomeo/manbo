@echo off
chcp 65001 >nul
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :9880 ^| findstr LISTENING') do taskkill /F /PID %%a
echo 曼波语音引擎已停止。
pause
