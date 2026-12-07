@echo off
rem Stop the Mambo voice engine listening on port 9880 (used by installer/uninstaller).
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :9880 ^| findstr LISTENING') do taskkill /F /PID %%a >nul 2>&1
exit /b 0
