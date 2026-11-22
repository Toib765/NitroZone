@echo off
setlocal
cd /d "%~dp0"
echo ==== Nitro Control: build ====
where python >nul 2>&1 || (echo Python was not found on PATH. & pause & exit /b 1)
python -c "import struct,sys; sys.exit(0 if struct.calcsize('P')==8 else 1)" || (echo You need 64-bit Python. & pause & exit /b 1)

echo Installing build tools (needs internet, once)...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt pyinstaller || goto :fail

echo Building NitroCtl.exe (a few minutes)...
python -m PyInstaller --noconfirm --clean --onedir --windowed --uac-admin ^
  --name NitroCtl --icon "%~dp0assets\nitro.ico" ^
  --distpath "%~dp0dist" --workpath "%~dp0build" --specpath "%~dp0build" ^
  --paths "%~dp0src" --hidden-import pystray._win32 --collect-all pyaudiowpatch ^
  "%~dp0src\nitro_tray.py" || goto :fail

echo.
echo BUILD OK  -^>  dist\NitroCtl\NitroCtl.exe
echo Now double-click install.bat
pause
exit /b 0

:fail
echo.
echo BUILD FAILED. You can still run install.bat - it will fall back to running from Python.
pause
exit /b 1
