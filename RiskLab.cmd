@echo off
cd /d "%~dp0"
python risk_lab.py
if errorlevel 1 goto failed
python verify_risk.py
if errorlevel 1 goto failed
start "" "report\risk\index.html"
exit /b 0
:failed
pause
exit /b 1
