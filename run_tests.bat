@echo off
setlocal
cd /d "%~dp0"
python -m unittest discover -s tests -v -b
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
