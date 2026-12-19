# NitroZone 3.1.0

NitroZone is a native Python and PySide6 control center for the Acer Nitro AN516-74G1. Version 3.1.0 adds a guided keyboard zone test and independent software effects for the lid. Existing profiles and colors load with the lid set to Follow. The previous version's tray and window icons stay unchanged.

![Power-mode colors for Quiet, Entertainment, Performance and Turbo](docs/tray.png)

![NitroZone Overview with simulated readings](docs/overview.png)

[Lighting](docs/lighting.png) · [Battery](docs/battery.png) · [System with discrete graphics active](docs/system.png)

## Try it without building

Extract the ZIP, open PowerShell in the folder that contains `build.bat`, and use your existing Python 3.12 installation. The simulator requires only PySide6 Essentials. A full PySide6 installation already includes it.

```powershell
python -m pip install PySide6-Essentials
python src\nitro_tray.py --demo
```

You can also double-click **demo.bat** after installing the dependency. Look for **Sample data** and the **Windows demo** selector in the header. Source demo mode needs no administrator privileges. It runs separately from any installed copy, uses in-memory profiles, and leaves the real settings file alone. The simulated screen and music effects generate their own colors. They never open your screen or audio device. Power, fan, GPU, camera, display, autostart and battery actions affect the simulation only. Startup tasks, Acer process management, the system keyboard monitor and actual suspend events are inactive. Close the demo to discard its changes.

### Select keyboard zones and the lid

Click a key or its zone label to select a zone. Ctrl-click other keys, zone labels or the lid to group them. Use **Select all** for the whole keyboard and lid. You can also tab to each zone label and press Space. The four zones and the lid keep their own colors.

The six rows follow the photographed AN516-74G1 layout, including translucent WASD caps, the short right Shift, a full-height arrow cluster, Alt Gr, Copilot and the narrow number pad with double-height + and Enter. The case power button sits outside the RGB deck. Hover over a key for its legends and zone.

Each click selects a whole lighting zone. The starting map estimates the edge keys from photos. Calibrate the map against your own keyboard to refine those assignments. Firmware effects display their configured colors. Live FX displays the frames NitroZone sends to the controller.

To see the colors from the screenshot, run **demo.bat**, open **Lighting** and select **Nitro Wave** under **Preset**. Change **Hardware** to **Static** and **Lid** to **Breathe**. This sample exists only in the simulator. The four colors from left to right are `#0ef6a1`, `#159bff`, `#ffbaaa` and `#ff4cd7`, with `#00d4ff` on the lid.

### Calibrate the keyboard on your AN516-74G1

![Zone 1 in the simulator](docs/calibration.png)

1. In Windows hardware mode, open **Lighting → Calibrate**. The first screen previews the current assignments. Only **Start test** changes the lighting.
2. Start the test. One physical zone should light up white at brightness 2. The other zones and the lid should go dark. Live FX pauses during the test. Cancel if the laptop shows a different pattern.
3. Compare the white keys with the diagram. Click or drag across missing keys to assign them to the current zone. To move a key out of this zone, choose its actual zone and click the key there. Where colors blend, pick the zone that lights the key most strongly.
4. Continue through zones 2, 3 and 4. **Undo** or **Ctrl+Z** reverses a stroke. **Reset layout** restores the original photo-based assignments in the draft.
5. Select **Review** to compare all four colors. Return to a zone to fix a key. Each zone must have at least one key. Select **Save map** when they match.

The map controls the preview and click targets for all profiles. The keyboard still has four physical channels. The program cannot detect illuminated keys automatically. In demo mode, **Use in demo** keeps your changes for the current session only.

Saving, canceling, pressing Esc, or waiting three minutes after a test step requests restoration of the previous lighting. Temporary colors are excluded from profiles and Acer AppSettings. If the driver goes offline, the draft is discarded and restoration waits for a successful readiness check. If restoration fails, check the activity log and reselect the original effect once the driver is ready.

### Run the lid independently

Choose **Hardware → Static** or start **Live FX**. Use the **Lid** menu and select just the lid tile to edit its color. Editing that tile preserves a running keyboard Live FX effect.

| Lid setting | Behavior |
| --- | --- |
| Follow | Keep the usual lid color or use the logo color from the current Live FX frame. |
| Solid | Hold the saved lid color, even when Live FX changes the keyboard. |
| Breathe | Fade the selected lid color in and out. |
| Pulse | Produce two soft peaks in the selected lid color. |
| Spectrum | Cycle the lid through the color wheel. |
| Off | Send black to the lid and keep the keyboard on. |

**Lid speed** replaces effect speed when a lid animation is active. Choose 1–4. Selecting a color while the lid is Off or in Spectrum switches it to Solid. Save the RGB preset or global profile if you want it to recall the new mode and speed.

NitroZone supplies the animation while it runs, including in the tray. The static keyboard uses up to 10 frames per second on AC and 6 on battery after power detection. Live FX uses its existing frames, so Temperature updates the lid only once per second. The master lighting switch, brightness and idle dimming affect both surfaces.

Acer's built-in animated effects share a single effect setting between keyboard and lid. The app pauses the independent lid setting during those effects. Return to Static or Live FX to resume it. The capture evidence and physical checks are in [validation notes](docs/VALIDATION.md).

### Effect sliders

Click a dot or its number, drag the handle, or use the arrow keys. Some labels hide in narrow windows to prevent overlap. The dots and available values stay the same.

- **Effect speed** has four levels, from 1 to 4.
- **Live FX rate** runs from 4 to 15 FPS in steps of 1 FPS.
- **Sensitivity** runs from 0.5× to 3.5×. The labeled dots mark 0.5× intervals. Use the track or arrow keys for 0.1× steps.

Lid speed is also available during Live FX for an animated lid. Unavailable controls stay dimmed and keep their saved values. Hover over a control for an explanation.

| Lighting mode | Available effect sliders |
| --- | --- |
| Lighting off | None |
| Static | Lid speed for an animated lid |
| Animated hardware effect | Effect speed |
| Music EQ or Music wave | Live FX rate and sensitivity |
| Ambilight, Smooth wave or Cyberpunk | Live FX rate |
| Temperature | None. The effect reads the latest sensor data once per second. |

### Try the brightness control

On **Lighting**, click a dot or its label to select **Off**, **1**, **2**, **3** or **4**. Drag the handle to snap to a level. Use the arrow keys for single steps, **Home** for Off or **End** for maximum. To turn the lights off temporarily and keep your previous level, use the switch beside **Select all**.

### Try the GPU fix

Open **System** in the Windows demo and choose **Switch to Discrete GPU only**. Select **Confirm switch**, then **Simulate restart**. The current mode now reads **Discrete GPU only** and the only switch offered is **Switch to MSHybrid**. Neither action restarts Windows. You can test cancellation and both directions in this session.

Use the top-right selector in the demo to see a read-only CachyOS preview or simulate an offline driver. These views share the same in-memory Windows simulator. They do not implement Linux hardware access.

### Navigate the new interface

| Page | Actions |
| --- | --- |
| **Overview** · Ctrl+1 | Select a profile, power mode or fan setting. Click an RPM reading to swap its chart between temperature and speed. Open the three-dot profile menu to save or rename. |
| **Lighting** · Ctrl+2 | Click a key or the lid. Ctrl-click to group zones. Choose a swatch or open **Custom color** for HSV, hex and RGB. Manage independent presets from the three-dot menu. Select a hardware effect or Live FX. |
| **Battery** · Ctrl+3 | Check the battery level, set a manual charge window and configure automatic AC and battery power modes. The circular arrow reads the stored charge limit. |
| **System** · Ctrl+4 | Change graphics routing, refresh rate, keyboard locks, camera and app behavior. The active GPU mode is shown as a label. Only the alternative can be selected. |

The activity log opens from the lower left. Try a manual limit in the demo, switch profiles, and check that the limit stays unchanged.

## Run the tests

Double-click **run_tests.bat** or run these commands. The first command runs all 63 standard-library tests. The second is a shortcut to the original 12 regression checks.

```powershell
python -m unittest discover -s tests -v -b
python test_nitrozone_regressions.py
```

The Qt check runs a hidden demo window with native fonts on Windows. It needs the same dependency as the demo.

```powershell
python scripts\check_demo.py
```

See [validation notes](docs/VALIDATION.md) for test coverage, capture analysis and the remaining Windows checks. The [component guide](docs/COMPONENTS.md) identifies which files to edit.

## Upgrade from an earlier version

1. Choose **Quit** from the old NitroZone tray menu to let it save. Keep the old working copy until you have checked the new version.
2. Extract this release into a fresh folder. Use the demo first.
3. Hardware mode reads the same `%APPDATA%\nitro\state.json` as the earlier version. If this file exists, NitroZone makes a one-time copy named `state.before-3.1.0.json` in the same directory before loading it. An existing backup is left untouched.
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
| Graphics | Windows refresh rates and the MSHybrid or discrete GPU switch. Windows display adapters provide an estimate of GPU routing. Unknown mode blocks switching. The worker checks the estimate again before writing. A successful change blocks further requests for this app session. Restart Windows manually when ready. |
| Keyboard | Four zones plus lid logo, hardware effects, colors, brightness, speed, idle dimming, key locks and key swap. |
| Live FX | Music EQ, Music Wave, Ambilight, Temperature, Smooth Wave and Cyberpunk. Ambilight uses Windows screen capture and is capped at six frames per second on detected battery power. |
| Automation | Global and RGB profiles, AC or battery mode switching, optional resume restoration, tray controls and logon startup. |

**Keep Acer Control Center closed** is off for new settings. Existing preferences are preserved. When explicitly enabled it can terminate the CC40.exe UI process while the device is ready and a profile has applied successfully. This does not remove OEM services or drivers. Avoid competing changes from two control centers.

The GPU estimate is based on active Windows display adapters. External displays may affect the result. Check the estimate against Acer software if uncertain. The app has no independent firmware readback for pending changes. Quitting NitroZone clears the session indicator, and does not cancel an accepted firmware request.

## Rebuilding after the 3.0.0 Lighting error

Extract 3.1.0 into a fresh folder. If the previous build already installed all dependencies, run `build.bat` again. It runs the 82 device-free tests and the Qt UI check before packaging. To run only the UI check from PowerShell, use `python scripts\check_demo.py`. Keep the existing Windows fonts and Python installation. The check needs no manual font downloads.

## Optional Windows build

Run `build.bat` to install build dependencies, test the source and package `dist\NitroZone\NitroZone.exe` with PyInstaller. The build replaces the local build and dist directories. A matching DLL already at `src\InsydeDCHU.dll` is copied into the distribution. The Windows executable retains the administrator manifest. Use the source demo to avoid an elevation prompt.

Run `install.bat` only when ready to replace the installed build. It installs under Program Files, registers the logon task, creates the Start Menu shortcut and starts the real app. `uninstall.bat` removes the installation and scheduled task while retaining user settings. Frozen application errors are logged in `%APPDATA%\nitro\error.log`.

The simulator also runs with a compatible Qt desktop on Linux. Real Linux hardware controls remain outside this release.
