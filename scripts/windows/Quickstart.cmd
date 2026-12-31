@echo off
cd /d "%~dp0..\.." || exit /b 1
python -m resumeprobe --compare --adaptive
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "report\compare\index.html"
