# NitroZone

<div align="center">

**A lightweight, native control center for Acer Nitro laptops**

PySide6/Qt · System Tray · BIOS/EC Controls · Live Telemetry · RGB Lighting

</div>

NitroZone replaces the Acer Nitro Control Center with a small, native Windows application. It provides power profiles, fan controls, hardware telemetry, battery charge limits, RGB lighting, Live FX, and a few useful hardware switches through Acer/Insyde's verified DCHU interface.

> [!IMPORTANT]
> NitroZone uses low-level BIOS/EC calls. It is currently verified primarily on **Acer Nitro AN516-74G1** with an i5-14450HX, RTX 5050, and 165 Hz display. Other Clevo/Insyde-based Nitro models may differ.

## Highlights

| Area | Available controls |
| :--- | :--- |
| Power | Quiet, Entertainment, Performance, and Turbo |
| Cooling | Auto, Maximum, Noiseless, and custom mode fan curves |
| Telemetry | CPU/GPU temperature, fan speed, fan duty, battery voltage, and current |
| Battery | BIOS charge limits from 40% to 95% start, with 100% stop; or full charge |
| Display | Refresh-rate switching and MSHybrid/discrete GPU MUX switching |
| Keyboard | RGB zones, logo, effects, brightness, idle dimming, and keyboard lock switches |
| Live FX | Music EQ, Music Wave, Ambilight, temperature RGB, smooth wave, and Cyberpunk |
| Automation | Three global profiles, RGB presets, AC/battery switching, startup task, and tray mode |

## Requirements

| Requirement | Details |
| :--- | :--- |
| OS | 64-bit Windows 10 or Windows 11 |
| Python | 64-bit Python for running or rebuilding from source |
| Privileges | Administrator access for the DLL bridge, installation, and scheduled startup |
| OEM driver | A matching Acer/Insyde `InsydeDCHU.dll` is required |
| Platform | Clevo/Insyde Nitro hardware; OEM command support varies by model |

## OEM DLL

`InsydeDCHU.dll` is proprietary and is **not included** in this repository. Place a DLL that matches your laptop's OEM installation in `src\InsydeDCHU.dll`, or let the installer search for it in these locations:

```text
C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll
C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll
```

The app also searches:

1. Its executable directory
2. `C:\Program Files\NitroZone`
3. The two Control Center locations above

Do not copy a DLL from a different laptop model unless you have verified that it is compatible.

## Quick Start

### Option A: Build and install

1. Copy the matching OEM DLL to `src\InsydeDCHU.dll`.
2. Open Command Prompt or PowerShell in the repository folder.
3. Run `build.bat`.
4. Run `install.bat` and approve the elevation prompt.

The app is installed to `C:\Program Files\NitroZone` and registered with Windows Task Scheduler to start silently three seconds after logon.

### Option B: Run from source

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
| `DLL not found` | Confirm `src\InsydeDCHU.dll` exists or copy the OEM DLL beside `NitroZone.exe` |
| No controls or telemetry respond | Make sure Acer Nitro Control Center services are stopped or not conflicting; verify DLL/model compatibility |
| App does not survive reboot | Run `install.bat` again and confirm the `NitroZone` scheduled task exists |
| GPU MUX switch does not apply | The MUX mode normally requires a restart; approve the Windows restart prompt |
| Saved settings changed unexpectedly | Preserve `%APPDATA%\nitro\state.json`; it is independent of the installed program files |
| Multiple instances open | NitroZone blocks duplicate instances automatically |

For a non-destructive first check, open [the source entry point](src/nitro_tray.py) and confirm which DLL is being loaded in `%APPDATA%\nitro\error.log`.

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
- Hardware support is model-specific: commands that work on AN516-74G1 may not exist or may behave differently on another model.
- Restart the app after an OEM driver update or DLL replacement.
- Back up custom BIOS settings before testing fan or MUX features.

Use these controls at your own risk. Unsupported BIOS/EC writes can affect thermals, battery behavior, or system stability.
