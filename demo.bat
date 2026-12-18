@echo off
setlocal
cd /d "%~dp0"
python src\nitro_tray.py --demo
if errorlevel 1 (
    echo Check Python and install the demo dependency with python -m pip install PySide6-Essentials
    pause
    exit /b 1
)
