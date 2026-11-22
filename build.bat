@echo off
setlocal
cd /d "%~dp0"

echo ==== NitroZone v1.1: build ====
echo Installing/verifying build tools...
python -m pip install --upgrade pyinstaller -r requirements.txt
if errorlevel 1 (
    echo pip install failed.
    pause
    exit /b 1
)

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo Building NitroZone.exe (may take 1-2 minutes)...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onedir ^
  --noconsole ^
  --uac-admin ^
  --name NitroZone ^
  --icon "%CD%\assets\nitro.ico" ^
  --distpath "%CD%\dist" ^
  --workpath "%CD%\build" ^
  --specpath "%CD%\build" ^
  --paths "%CD%\src" ^
  --hidden-import nitro_fx ^
  --hidden-import nitro_toast ^
  --hidden-import pystray._win32 ^
  --collect-all webview ^
  --collect-all pythonnet ^
  --collect-all clr_loader ^
  --collect-binaries pyaudiowpatch ^
  --add-data "%CD%\src\ui;ui" ^
  --add-data "%CD%\assets\nitro.ico;." ^
  "%CD%\src\nitro_tray.py"

if errorlevel 1 (
    echo Build FAILED.
    pause
    exit /b 1
)

if exist "src\InsydeDCHU.dll" (
    copy /y "src\InsydeDCHU.dll" "dist\NitroZone\InsydeDCHU.dll" >nul
)

echo.
echo BUILD OK: dist\NitroZone\NitroZone.exe
echo Now double-click install.bat
pause