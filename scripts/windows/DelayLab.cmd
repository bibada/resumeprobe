@echo off
cd /d "%~dp0..\.." || exit /b 1
python -m experiments.uncertainty
if errorlevel 1 goto failed
python -m scripts.verify_delay
if errorlevel 1 goto failed
start "" "report\uncertainty\index.html"
exit /b 0
:failed
pause
exit /b 1
