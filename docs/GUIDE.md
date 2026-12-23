# NitroZone user and developer guide

[Back to NitroZone](../README.md) · [Installer checks](WINDOWS-RC.md) · [Release instructions](RELEASING.md)

## Windows installation

**The current installer test build is unsigned.** See the [Windows test checklist](WINDOWS-RC.md) for the upgrade, both uninstall options and recovery.

- **Testers** can open the Windows x64 setup executable. Keep Acer Control Center installed. Open **NitroZone** in Start. On first launch, choose **Try demo** for a simulation. To upgrade, quit NitroZone from the tray and run Setup over the earlier installation.
- **First hardware launch** shows the current cooling reading and asks before enabling control. The sign-in task stays inactive until you approve. On a fresh install, sign-in startup and the desktop shortcut are optional.
- **Updates** are manual. Open **System → Check for updates** to query the latest stable GitHub release. The button to open GitHub appears when the newer release lists both the Windows installer and its checksum. Verify the download before running it. The app never downloads or replaces itself.
- **Uninstall** via Windows Installed apps. Select **Keep profiles** to reuse your saved settings or **Delete profiles** to remove recognized data for your Windows account. The uninstaller leaves the Acer driver and BIOS settings alone.

### Changes in 3.1.5-rc.2

- Setup creates one Start menu entry. For a simulated session at any time, run `& "$env:ProgramFiles\NitroZone\NitroZone.exe" --demo` in PowerShell.
- Uninstall checks for empty runtime folders and recognizes the old profile and application log formats. It leaves unrecognized files in place. Run `python -I .\scripts\check_cleanup.py` from a source checkout after uninstall for a read-only report.
- Lighting only sends live preview frames to its own page. The dashboard and lid share keyboard reads. Background checks run twice per second, while the device worker schedules animations separately.
- Builds report the largest packages and the size of Setup. See the [Windows checklist](WINDOWS-RC.md) for an optional startup, CPU and memory measurement.

## Stability changes in 3.1.4

- A repeated mode or fan click checks fresh device and Acer readings. When the selection is already active, it leaves hardware, shared settings and saved preferences alone. Selecting a profile still applies its own fan policy.
- With automatic AC switching enabled, wake waits for two matching power readings. A source change uses the new rule once. If Windows cannot confirm the source, NitroZone skips saved cooling and continues monitoring.
- Keyboard changes preserve the other two switches. If a switch is unavailable, reopen **System** or **Battery** to read it again. The readback checks Acer's shared settings. You can verify the physical result separately.
- Minimizing uses the tray polling interval of five seconds. Restoring refreshes the readings. Temperature RGB still gets one reading per second. The Windows battery report stays available when the Acer driver reconnects.

## Existing controls

- Hardware lighting changes commit after the final accepted frame and successful OEM settings sync. A partial result leaves the previous saved choice in place and displays a warning.
- Each accepted manual charge command gets one readback. A mismatch shows the returned setting. Missing or malformed data shows **Unconfirmed**. Use the circular arrow to refresh.
- Quiet, Entertainment and Performance are the three power modes. Overview and the tray follow the live fan setting, including changes made outside NitroZone. They use the device status and Acer’s shared settings. If the readings disagree, fan control pauses and shows **Unconfirmed**.
- **Turbo fan** is a read-only fan choice under Performance. Use Acer to return to **Automatic** before changing cooling in NitroZone. **Custom** identifies the active policy only. NitroZone cannot read the actual curve points.
- **Diagnostics** shows the current mode, fan setting, RPM, raw readings and last cooling request. **Read battery** estimates health from full and design capacities, even without a cycle counter. If WMI lacks the pair, NitroZone tries a temporary Windows battery report. Run `python -I .\scripts\check_battery.py` from this folder for a read-only check without launching the app.
- Old Turbo profiles stay on disk. Use **Overview → … → Repair Turbo profile** to choose a replacement power mode with Automatic fans. This keeps the profile's lighting and saves the change without applying it. Select the repaired profile separately to use it.
- When the last active state contains Turbo, startup restoration pauses until you select a valid power mode or profile. If that state or an AC or battery rule used Turbo, review both choices under **Battery** before enabling automatic switching again.
- For a read-only Windows investigation, use [the evidence guide](WINDOWS-EVIDENCE.md). Normal hardware startup can still apply saved settings. Use the separate observer when comparing Acer Control Center.

[Lighting](lighting.png) · [Battery](battery.png) · [System with discrete graphics active](system.png)

## Try it without building

Open PowerShell in the folder that contains `build.bat`, and use your existing Python 3.12 installation. The simulator requires only PySide6 Essentials. A full PySide6 installation already includes it.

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

![Zone 1 in the simulator](calibration.png)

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

Acer's built-in animated effects share a single effect setting between keyboard and lid. The app pauses the independent lid setting during those effects. Return to Static or Live FX to resume it. The capture evidence and physical checks are in [validation notes](VALIDATION.md).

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

### Preview a GPU switch

Open **System** in the Windows demo and choose **Switch to Discrete GPU only**. Select **Confirm switch**, then **Simulate restart**. The current mode now reads **Discrete GPU only** and the only switch offered is **Switch to MSHybrid**. Neither action restarts Windows. You can test cancellation and both directions in this session.

The demo selector has two choices, Windows and Offline. The offline view shows how the dashboard behaves when a driver disconnects.

### Navigate the new interface

| Page | Actions |
| --- | --- |
| **Overview** · Ctrl+1 | Select a profile, power mode or fan setting. Click an RPM reading to swap its chart between temperature and speed. Open the three-dot profile menu to save or rename. |
| **Lighting** · Ctrl+2 | Click a key or the lid. Ctrl-click to group zones. Choose a swatch or open **Custom color** for HSV, hex and RGB. Manage independent presets from the three-dot menu. Select a hardware effect or Live FX. |
| **Battery** · Ctrl+3 | Check the battery level, set a manual charge window and configure automatic AC and battery power modes. The circular arrow reads the stored charge limit. |
| **System** · Ctrl+4 | Change graphics routing, refresh rate, keyboard locks, camera and app behavior. The active GPU mode is shown as a label. Only the alternative can be selected. |
| **Diagnostics** · Ctrl+5 | Compare device and Acer readings. Refresh cooling or request a battery report without changing a setting. |

The activity log opens from the lower left. Try a manual limit in the demo, switch profiles, and check that the limit stays unchanged.

## Run the tests

Double-click **run_tests.bat** or run these commands. The first command runs the device-free suite. The second is a shortcut to the original 12 regression checks.

```powershell
python -m unittest discover -s tests -v -b
python -I -m unittest discover -s tests -p test_nitrozone_regressions.py -v -b
```

The Qt check runs a hidden demo window with native fonts on Windows. It needs the same dependency as the demo.

```powershell
python scripts\check_demo.py
```

See [validation notes](VALIDATION.md) for test coverage, capture analysis and the remaining Windows checks. The [component guide](COMPONENTS.md) identifies which files to edit.

## Upgrade from an earlier version

1. Choose **Quit** from the old NitroZone tray menu to let it save. Keep the old working copy until you have checked the new version.
2. Work in a separate source folder or a clean Git branch. Run the tests and demo first. Applying a source patch does not replace an installed executable.
3. Hardware mode reads the same `%APPDATA%\nitro\state.json` as the earlier version. If this file exists, NitroZone makes a one-time copy named `state.before-<version>.json` in the same directory before loading it. An existing backup is left untouched.
4. If you need to revert, exit NitroZone, preserve your current settings file separately, and copy the backup back to `state.json` before starting the old version.

Global profile names and order, independent RGB presets, lighting parameters, automation preferences and preferred charge thresholds use the existing schema. A manual charge limit stays separate from startup, wake and profile writes.

## Hardware mode on Windows

> **Hardware validation is still required for this release.** The original target is the Acer Nitro AN516-74G1 with an Intel Core i5-14450HX, RTX 5050 Laptop GPU and 165 Hz display. Access requires an exact supported Acer vendor and model string. The BIOS version is logged. Firmware revisions have not been independently certified. Leave the matching Acer software and drivers installed.

The real app uses the existing Acer/Insyde DCHU interface on 64-bit Windows 10 or 11. The proprietary DLL is excluded from this archive. The app searches only the Acer Control Center locations under the Windows Program Files (x86) folder, normally `C:\Program Files (x86)\ControlCenter\DCHU` and `C:\Program Files (x86)\ControlCenter`. Keep the matching Acer software installed. Hardware mode can reapply saved settings at launch after you opt in.

You can inspect the Windows model strings in PowerShell without accessing the embedded controller.

```powershell
Get-ItemProperty 'HKLM:\HARDWARE\DESCRIPTION\System\BIOS' | Select-Object SystemManufacturer,SystemProductName,BIOSVersion,BaseBoardProduct
```

Install the dependencies using 64-bit Python. Run the second command from an administrator PowerShell only when you intend to control the real laptop.

```powershell
python -m pip install -r requirements.txt
python src\nitro_tray.py
```

After approval, the optional `--minimized` flag starts the hardware app in the tray. Start-at-sign-in changes require the installed executable. A second hardware launch requests the existing window. Closing it normally hides it in the tray. Choose **Quit** to exit. If the driver fails to answer, wait for reconnection and select a profile manually. The activity log shows the compatibility result and any reported errors.

## Controls

| Area | Behavior |
| --- | --- |
| Power | Quiet, Entertainment and Performance. Changing modes selects Auto fans. Selecting the active mode again preserves the current fan setting. |
| Cooling | Auto and Maximum are separate from Turbo fan. Only use Turbo fan in Acer if selectable. Noiseless requires Entertainment. Built-in Custom curves require Entertainment or Performance. After a rejected table, one Auto recovery is allowed only if the device still reports Custom and the power mode is unchanged. Check the OEM controls if the fan state is unconfirmed. |
| Sensors | CPU and GPU temperatures, GPU sleep indication, fan speeds and duty readings. The dashboard and temperature lighting share readings. |
| Battery | Apply a manual charge window or select Full Charge. The start value must be below the stop value. |
| Graphics | Windows refresh rates and the MSHybrid or discrete GPU switch. Windows display adapters provide an estimate of GPU routing. Unknown mode blocks switching. The worker checks the estimate again before writing. A successful change blocks further requests for this app session. Restart Windows manually when ready. |
| Keyboard | Four zones plus lid logo, hardware effects, colors, brightness, speed, idle dimming, key locks and key swap. |
| Live FX | Music EQ, Music Wave, Ambilight, Temperature, Smooth Wave and Cyberpunk. Ambilight uses Windows screen capture and is capped at six frames per second on detected battery power. |
| Automation | Global and RGB profiles, AC or battery mode switching, optional resume restoration, tray controls and logon startup. |

**Keep Acer Control Center closed** is off for new settings. Existing preferences are preserved. When explicitly enabled it can terminate the CC40.exe UI process while the device is ready and a profile has applied successfully. This does not remove OEM services or drivers. The guard pauses when cooling is unconfirmed or Turbo fan is detected. Avoid competing changes from two control centers.

The GPU estimate is based on active Windows display adapters. External displays may affect the result. Check the estimate against Acer software if uncertain. The app has no independent firmware readback for pending changes. Quitting NitroZone clears the session indicator, and does not cancel an accepted firmware request.

## Build on Windows

Use 64-bit Python 3.12. Run **build.bat** for an incremental developer build or **release.bat** for a clean app build and the installer. The release command requires Inno Setup 6.6+ from the 6.x series. Both run the device-free tests and Qt checks. The first run sets up the isolated environment. Build output shows the duration of each stage.

The local app is in **dist\NitroZone**. The installer and SHA-256 file are in **release**. Use **install.bat** to check the checksum and start the installer. **uninstall.bat** opens Windows Installed apps. The packaged executable requests administrator privileges. The source demo can run without elevation.

Follow the [Windows checklist](WINDOWS-RC.md) for manual hardware checks and the [release instructions](RELEASING.md) for GitHub Actions. Keep private reports, captures and OEM files out of public releases.
