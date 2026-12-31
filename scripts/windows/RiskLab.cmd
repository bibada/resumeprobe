@echo off
cd /d "%~dp0..\.." || exit /b 1
python -m experiments.risk_lab
if errorlevel 1 goto failed
python -m scripts.verify_risk
if errorlevel 1 goto failed
start "" "report\risk\index.html"
exit /b 0
:failed
pause
exit /b 1
