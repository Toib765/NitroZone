NITRO CONTROL 1.0
=================
Replaces Acer Nitro Control Center for: power modes (Quiet / Entertainment / Performance / Turbo),
fan modes, keyboard + logo LEDs (+ Live FX), battery charge limit. Lives in the tray, starts by itself
at every login, uses almost no CPU while idle.

FOLDER
  src\        the program (Python files + InsydeDCHU.dll, the BIOS library from Acer's package)
  scripts\    installer / uninstaller / icon maker
  assets\     icon
  build.bat   step 1: builds NitroCtl.exe
  install.bat step 2: installs it (asks for administrator rights)
  uninstall.bat  removes it

INSTALL (3 steps)
  1. Close the old tray icon (right-click -> Quit). Not needed, the installer also does it.
  2. Double-click  build.bat   (needs internet once, takes a few minutes, creates dist\NitroCtl\NitroCtl.exe)
  3. Double-click  install.bat (click Yes on the administrator question)
  The icon appears near the clock. Double-click it (or Start menu -> Nitro Control) to open the panel.
  If build.bat fails, install.bat still works: it installs the Python version instead.

FIRST TIME AFTER INSTALL
  - Set your normal mode / fan / LED / charge limit in the panel, then press "Save current as startup profile".
  - From now on it is applied at every login (about 20 seconds after you sign in).
  - Your old profile is reused automatically (it lives in %APPDATA%\nitro\profile.json).

THINGS IT DOES ON ITS OWN
  - Closes Acer's Control Center window (CC40.exe) if Acer's service opens it. Untick
    "Keep Acer Control Center closed" in the tray menu to allow it. The Fn keys keep working.
  - Live FX libraries are only loaded when you click "Enable Live FX" (saves memory).
  - Auto-switch on plug/unplug and Re-apply after sleep exist but are OFF until you tick them in the tray.

NOT INCLUDED YET
  - GPU switch (Discrete / Hybrid) - waiting for the logs from Acer's app.
  - Refresh rate control, temperature/fan logger, restoring Live FX at login.

UPDATING LATER
  Replace the files in src\, run build.bat, run install.bat again. Settings are kept.

UNINSTALL
  Double-click uninstall.bat. (Settings in %APPDATA%\nitro are kept; delete that folder for a full clean-up.)

IF SOMETHING IS WRONG
  - No tray icon after install: open %APPDATA%\nitro\error.log and send it.
  - "BIOS driver not answering": the Acer/Clevo driver (AcpiBridge) must stay installed. Do not uninstall
    Acer's "ControlCenter 3.0 Package" - it contains that driver and the Fn-key helper.
  - Antivirus complains about NitroCtl.exe: programs made with PyInstaller are often flagged by mistake.
    Allow it, or install the Python version (delete the dist folder and run install.bat).
