# NitroZone

<div align="center">

**A lightweight, native control center for Acer Nitro laptop**

PySide6/Qt · System Tray · BIOS/EC Controls · Live Telemetry · RGB Lighting

</div>

NitroZone is an independent companion app that offers a simpler interface for selected Acer Nitro controls. It uses the OEM Acer/Insyde DCHU interface already installed on your laptop; it does not install or replace Acer's drivers.

> [!IMPORTANT]
> **Verified on one laptop only:** Acer Nitro **AN516-74G1**, with an **Intel Core i5-14450HX**, **NVIDIA GeForce RTX 5050**, and **165 Hz display**. This is the developer's laptop. Other models have not been verified, even if they use a similar Clevo/Insyde platform.

> [!CAUTION]
> NitroZone sends low-level BIOS/embedded-controller (EC) commands. Unsupported commands or incompatible OEM DLLs may cause hardware controls to behave unexpectedly. Use only with a matching OEM installation, and keep Acer's original software and drivers installed. You are responsible for changes made with this app.

## What works on the verified laptop

These are the app's current capabilities, verified on the single model listed above. Availability on other laptops is unknown.

| Area | Current capability |
| :--- | :--- |
| Power | Quiet, Entertainment, Performance, and Turbo modes |
| Cooling | Auto, Maximum, Noiseless, and built-in custom fan curves for supported modes |
| Telemetry | CPU/GPU temperatures, fan speeds and duty, battery voltage/current, and dGPU sleep detection |
| Battery | Manual BIOS charge threshold (40–95% start, up to 100% stop) or Full Charge |
| Display and GPU | Windows-reported refresh-rate switching; MSHybrid/discrete GPU MUX switching with restart |
| Keyboard | Four-zone and logo RGB, eight hardware effects, color studio, brightness, idle dimming, Fn/Win locks, and key swap |
| Live FX | Music EQ/Wave, screen Ambilight, CPU/GPU temperature colors, Smooth Wave, and Cyberpunk |
| Automation | Three global profiles, RGB presets, AC/battery power switching, tray operation, and optional logon startup |

| Not available yet | Status |
| :--- | :--- |
| Interactive custom fan-curve editor | Planned; the app currently uses its built-in verified curves |
| Per-game automatic profiles | Planned |
| Linux support | Future work; currently Windows-only |
| Bundled replacement for Acer's drivers or a standalone driver package | Not provided; NitroZone relies on the OEM installation |

## Requirements

| Requirement | Details |
| :--- | :--- |
| OS | 64-bit Windows 10 or Windows 11 |
| Python | 64-bit Python for building or running from source |
| Privileges | Administrator access for the DLL bridge, installation, and scheduled startup |
| OEM driver | A matching Acer/Insyde `InsydeDCHU.dll` is required |
| Tested laptop | Acer Nitro AN516-74G1 (i5-14450HX, RTX 5050, 165 Hz display) |

## Before you install: keep Acer's drivers

NitroZone does **not** replace Acer's Nitro Control Center drivers or install its own drivers. Leave the Acer Nitro Control Center and its driver components installed. NitroZone does not uninstall them.

To avoid two control-center interfaces competing, NitroZone closes the Acer Control Center **UI process** (`CC40.exe`) while NitroZone is running (this behavior is enabled by default). This does not uninstall Acer software or stop/remove its driver components. Once NitroZone is closed, you can launch the Acer UI again.

`InsydeDCHU.dll` is proprietary and is **not included** in this repository. NitroZone needs the matching DLL from your existing OEM installation. Common locations are:

```text
C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll
C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll
```

The installer also checks those OEM locations automatically. If your DLL is somewhere else, copy the matching file to `src\InsydeDCHU.dll` before building. Do not use a DLL from a different laptop model.

## First-time installation (Windows)

This repository currently provides build-and-install scripts rather than a ready-made installer download.

1. **Check compatibility.** NitroZone has only been verified on the Acer Nitro AN516-74G1 listed above. If you have another model, do not assume that its BIOS/EC controls are compatible.
2. **Keep the Acer software installed.** Do not uninstall Acer Nitro Control Center or its drivers. NitroZone uses the OEM DCHU DLL and driver components.
3. **Get the project files.** Download or clone this repository, then extract it if needed. Open the project folder containing `build.bat` and `install.bat`.
4. **Install 64-bit Python 3** if it is not already installed. Ensure the `python` command is available in Command Prompt or PowerShell.
5. **Check for the OEM DLL.** Make sure `InsydeDCHU.dll` exists in one of the locations above. If it is installed in a different location, copy it to `src\InsydeDCHU.dll`.
6. **Build the app.** Double-click `build.bat` or run it from the project folder. The script installs/verifies the Python packages and creates `dist\NitroZone\NitroZone.exe`.
7. **Install NitroZone.** Double-click `install.bat` and approve the Windows administrator prompt. The installer copies NitroZone to `C:\Program Files\NitroZone`, creates a Start Menu shortcut, and registers a logon startup task.
8. **Open NitroZone.** It starts in the system tray after installation. Select the NitroZone icon to open its control window.

On later sign-ins, the scheduled task starts NitroZone minimized to the tray. To build or install from a terminal, run:

```powershell
.\build.bat
.\install.bat
```

### Run from source instead

For development or a quick source run, install the requirements and launch the app from an elevated (Administrator) terminal in the repository folder:

```powershell
py -3 -m pip install -r requirements.txt
py -3 src\nitro_tray.py
```

To start directly in the system tray:

```powershell
py -3 src\nitro_tray.py --minimized
```

## Main Controls

### Power and fans

- Choose Quiet, Entertainment, Performance, or Turbo.
- Use Auto, Maximum, or Noiseless fan behavior.
- Custom fan curves are available for Entertainment and Performance.
- Profile switches update the selected power/fan state, but not the manual BIOS charge limit.

### Battery charge limit

NitroZone can set a start threshold of 40–95% and a stop threshold up to 100%. `Full Charge` restores 100% charging.

The charge limit is written to the BIOS only when you change it manually. It is not overwritten during startup, wake, mode changes, or profile application.

### GPU and display

- `Discrete GPU Only` and `MSHybrid` MUX switching is supported.
- Changing the MUX mode requires a Windows restart.
- Refresh-rate switching uses the refresh rates reported by Windows.

### Keyboard lighting

- Four RGB zones plus the back-lid logo
- Static, breathing, cycle, wave, random, dance, tempo, and blink effects
- Color studio with HSV square, hue strip, RGB sliders, hex input, and presets
- Adjustable brightness and transition speed
- Built-in keyboard idle dimming

### Live FX

| Mode | Source |
| :--- | :--- |
| Music EQ | WASAPI loopback audio spectrum |
| Music Wave | WASAPI loopback audio waveform |
| Ambilight | Screen color sampling |
| Temperature | CPU/GPU temperature mapping |
| Smooth Wave | Generated smooth color animation |
| Cyberpunk | Generated high-contrast animated colors |

Live FX is event-driven and pauses or reduces work when hidden or idle where applicable.

## Profiles and saved state

NitroZone stores local settings, global profiles, and RGB presets in:

```text
%APPDATA%\nitro\state.json
```

Runtime and startup logs are stored under the same directory:

```text
%APPDATA%\nitro\
```

Profiles contain power/fan and RGB preferences. The manual charge-limit setting is deliberately kept separate and is not included in profile snapshots.

## Building

`build.bat` creates a one-directory PyInstaller package in `dist\NitroZone`.

```powershell
build.bat
```

The build:

- Installs or verifies PyInstaller and packages in `requirements.txt`
- Packages `src\nitro_tray.py` as `NitroZone.exe`
- Uses an administrator-required launcher
- Includes `assets\nitro.ico`
- Copies `src\InsydeDCHU.dll` into the distribution when it is available

Then install with:

```powershell
install.bat
```

## Uninstall

Run `uninstall.bat` and approve the elevation prompt. It removes:

- The NitroZone installation folder
- The `NitroZone` Task Scheduler entry
- The NitroZone Start Menu shortcut

Saved profiles remain in `%APPDATA%\nitro` unless you remove that folder manually.

## Troubleshooting

| Problem | What to check |
| :--- | :--- |
| `DLL not found` | Confirm the matching OEM DLL is in `src\InsydeDCHU.dll`, beside `NitroZone.exe`, or in one of the listed Acer locations |
| No controls or telemetry respond | Confirm Acer's OEM software/drivers are still installed, the matching DLL is available, and the laptop is the verified model |
| App does not survive reboot | Run `install.bat` again and confirm the `NitroZone` scheduled task exists |
| GPU MUX switch does not apply | The MUX mode normally requires a restart; approve the Windows restart prompt |
| Saved settings changed unexpectedly | Preserve `%APPDATA%\nitro\state.json`; it is independent of the installed program files |
| Multiple instances open | NitroZone blocks duplicate instances automatically |

For a non-destructive first check, open NitroZone, click **Show Activity Log** on the Performance & System page, and confirm that the `connected: ...` line shows the DLL path you expect. (`%APPDATA%\nitro\error.log` only records crashes.)

## Project layout

| Path | Purpose |
| :--- | :--- |
| `src/nitro_tray.py` | Qt window, tray icon, background supervisor, automation, and app entry point |
| `src/nitroctl.py` | DCHU wrapper, telemetry, profiles, persistence, and hardware helpers |
| `src/nitro_widgets.py` | Dark theme, color studio, sparklines, toggles, and custom widgets |
| `src/nitro_fx.py` | Live lighting effects and audio/screen capture engines |
| `src/nitro_toast.py` | Click-through Windows OSD notifications |
| `scripts/install.ps1` | Elevated installation and startup-task setup |
| `scripts/uninstall.ps1` | Elevated uninstall logic |
| `assets/nitro.ico` | Application icon |

## Safety and compatibility

- NitroZone does not probe unknown DCHU command IDs.
- It uses command sequences reverse-engineered and verified against this app's target hardware.
- The only verified laptop is the Acer Nitro AN516-74G1 with an i5-14450HX, RTX 5050, and 165 Hz display. Support for other models is untested.
- NitroZone does not ship, replace, or uninstall Acer drivers. Keep the matching OEM software and driver components installed.
- Restart the app after an OEM driver update or DLL replacement.
- Back up custom BIOS settings before testing fan or MUX features.

Linux support and a possible standalone driver / OEM-software removal path are future investigations, not current features. Do not uninstall Acer's software or drivers based on this roadmap.
