@echo off
setlocal
cd /d "%~dp0"

echo ==== NitroZone v3.1.4 (PySide6): build ====
echo Installing/verifying dependencies...
python -m pip install --upgrade pyinstaller -r requirements.txt
if errorlevel 1 (
    echo pip install failed.
    pause
    exit /b 1
)

echo Running device-free tests...
python -m unittest discover -s tests -b
if errorlevel 1 (
    echo Tests failed. Build stopped.
    pause
    exit /b 1
)

python scripts\check_demo.py
if errorlevel 1 (
    echo Qt UI check failed. Build stopped.
    pause
    exit /b 1
)

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo Building NitroZone.exe (PySide6 native)...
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
  --hidden-import nitrozone.ui.components ^
  --hidden-import nitrozone.effects.engine ^
  --hidden-import nitrozone.backends.windows.toast ^
  --collect-binaries pyaudiowpatch ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtWebEngineQuick ^
  --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtQuickWidgets ^
  --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.Qt3DRender ^
  --exclude-module PySide6.QtMultimedia ^
  --exclude-module PySide6.QtMultimediaWidgets ^
  --exclude-module PySide6.QtPdf ^
  --exclude-module PySide6.QtSql ^
  --exclude-module tkinter ^
  --exclude-module webview ^
  --exclude-module pythonnet ^
  --exclude-module pystray ^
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
