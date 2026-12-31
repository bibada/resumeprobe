@echo off
cd /d "%~dp0..\.." || exit /b 1
python -m scripts.deepseek_demo --compare
pause
