@echo off
cd /d "%~dp0..\.." || exit /b 1
python -m experiments.policy_lab
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "report\policy\index.html"
