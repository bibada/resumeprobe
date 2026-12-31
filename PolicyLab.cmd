@echo off
cd /d "%~dp0"
python policy_lab.py
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "report\policy\index.html"
