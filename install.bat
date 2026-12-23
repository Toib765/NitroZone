@echo off
setlocal
cd /d "%~dp0"
python -I scripts\launch_setup.py
if errorlevel 1 (
    pause
    exit /b 1
)
