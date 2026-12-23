@echo off
setlocal
cd /d "%~dp0"
python -I scripts\build_windows.py
set "result=%ERRORLEVEL%"
if not defined CI if not "%result%"=="0" pause
exit /b %result%
