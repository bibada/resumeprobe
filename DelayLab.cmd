@echo off
cd /d "%~dp0"
python uncertainty.py
if errorlevel 1 goto failed
python verify_delay.py
if errorlevel 1 goto failed
start "" "report\uncertainty\index.html"
exit /b 0
:failed
pause
exit /b 1
