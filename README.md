# NitroZone 2.1.0

A Python and PySide6 control center for the Acer Nitro AN516-74G1. This source release keeps the two familiar pages, **Performance & System** and **Lighting Studio**. It adds an isolated simulator, moves device work off the Qt thread and fixes seven regression checks from 2.0.6.

## Try it without building

Extract the ZIP, open PowerShell in the folder that contains `build.bat`, and use your existing Python 3.12 installation. The simulator requires only PySide6 Essentials. A full PySide6 installation already includes it.

```powershell
python -m pip install PySide6-Essentials
python src\nitro_tray.py --demo
```

You can also double-click **demo.bat** after installing the dependency. The window shows a DEMO badge. Source demo mode needs no administrator privileges. It runs separately from any installed copy, uses in-memory profiles, and leaves the real settings file alone. The simulated screen and music effects generate their own colors. They never open your screen or audio device. Power, fan, GPU, camera, display, autostart and battery actions affect the simulation only. Startup tasks, Acer process management, the system keyboard monitor and actual suspend events are inactive. Close the demo to discard its changes.

Try Gaming, select Maximum, then switch to Quiet. In Lighting Studio, choose Music EQ, save a new RGB preset, choose Static and reload your preset. Select a charge window and switch global profiles to check that the charge window stays unchanged.

## Run the tests

Double-click **run_tests.bat** or run these commands. The first command runs all 45 standard-library tests. The second is a shortcut to the original 12 regression checks.

```powershell
python -m unittest discover -s tests -v -b
python test_nitrozone_regressions.py
```

The optional Qt check uses an offscreen demo window. It needs the same dependency as the demo.

```powershell
python scripts\check_demo.py
```

See [validation notes](docs/VALIDATION.md) for test coverage, capture analysis and the remaining Windows checks. The [component guide](docs/COMPONENTS.md) identifies which files to edit.

## Upgrade from 2.0.6

1. Choose **Quit** from the old NitroZone tray menu to let it save. Keep the old working copy until you have checked the new version.
2. Extract this release into a fresh folder. Use the demo first.
3. Hardware mode reads the same `%APPDATA%\nitro\state.json` as the earlier version. If this file exists, NitroZone makes a one-time copy named `state.before-2.1.0.json` in the same directory before loading it. An existing backup is left untouched.
4. If you need to revert, exit NitroZone, preserve your current settings file separately, and copy the backup back to `state.json` before starting the old version.

Global profile names and order, independent RGB presets, lighting parameters, automation preferences and preferred charge thresholds use the existing schema. A manual charge limit stays separate from startup, wake and profile writes.

## Hardware mode on Windows

> **Hardware validation is still required for this release.** The original target is the Acer Nitro AN516-74G1 with an Intel Core i5-14450HX, RTX 5050 Laptop GPU and 165 Hz display. Access requires an exact supported Acer vendor and model string. The BIOS version is logged. Firmware revisions have not been independently certified. Leave the matching Acer software and drivers installed.

The real app uses the existing Acer/Insyde DCHU interface on 64-bit Windows 10 or 11. The proprietary DLL is excluded from this archive. The app searches the source or application directory and the existing NitroZone and Acer locations, including `C:\Program Files (x86)\ControlCenter\DCHU` and `C:\Program Files (x86)\ControlCenter`. Use only the matching OEM DLL for your machine. Hardware mode can reapply saved settings at launch.

You can inspect the Windows model strings in PowerShell without accessing the embedded controller.

```powershell
Get-ItemProperty 'HKLM:\HARDWARE\DESCRIPTION\System\BIOS' | Select-Object SystemManufacturer,SystemProductName,BIOSVersion,BaseBoardProduct
```

Install the dependencies using 64-bit Python. Run the second command from an administrator PowerShell only when you intend to control the real laptop.

```powershell
python -m pip install -r requirements.txt
python src\nitro_tray.py
```

The optional `--minimized` flag starts the hardware app in the tray. A second hardware launch requests the existing window. Closing it normally hides it in the tray. Choose **Quit** to exit. If the driver fails to answer, wait for reconnection and select a profile manually. The activity log shows the compatibility result and any reported errors.

## Controls

| Area | Behavior |
| --- | --- |
| Power | Quiet, Entertainment, Performance and Turbo. Power changes select Auto fans. |
| Cooling | Auto and Maximum. Noiseless requires Entertainment. Built-in Custom curves require Entertainment or Performance. A failed custom table triggers one Auto recovery attempt. Check the OEM controls if the fan state is unconfirmed. |
| Sensors | CPU and GPU temperatures, GPU sleep indication, fan speeds and duty readings. The dashboard and temperature lighting share readings. |
| Battery | Apply a manual charge window or select Full Charge. The start value must be below the stop value. |
| Graphics | Windows refresh rates and the MSHybrid or discrete GPU switch. The currently displayed GPU mode is an estimate. An accepted change shows as pending for the session. Restart manually when ready. |
| Keyboard | Four zones plus lid logo, hardware effects, colors, brightness, speed, idle dimming, key locks and key swap. |
| Live FX | Music EQ, Music Wave, Ambilight, Temperature, Smooth Wave and Cyberpunk. Ambilight uses Windows screen capture and is capped at six frames per second on detected battery power. |
| Automation | Global and RGB profiles, AC or battery mode switching, optional resume restoration, tray controls and logon startup. |

**Keep Acer CC closed** is off for new settings. Existing preferences are preserved. When explicitly enabled it can terminate the CC40.exe UI process while the device is ready and a profile has applied successfully. This does not remove OEM services or drivers. Avoid competing changes from two control centers.

## Optional Windows build

Run `build.bat` to install build dependencies, test the source and package `dist\NitroZone\NitroZone.exe` with PyInstaller. The build replaces the local build and dist directories. A matching DLL already at `src\InsydeDCHU.dll` is copied into the distribution. The Windows executable retains the administrator manifest. Use the source demo to avoid an elevation prompt.

Run `install.bat` only when ready to replace the installed build. It installs under Program Files, registers the logon task, creates the Start Menu shortcut and starts the real app. `uninstall.bat` removes the installation and scheduled task while retaining user settings. Frozen application errors are logged in `%APPDATA%\nitro\error.log`.

The simulator also runs with a compatible Qt desktop on Linux. Real Linux hardware controls remain outside this release.
