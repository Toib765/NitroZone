# ⚡ NitroZone

> A lightweight, tray-based control center for Acer Nitro laptops.

NitroZone replaces Acer Nitro Control Center with a faster, focused way to
manage performance, cooling, lighting, and battery charging from one place.
It stays in the Windows system tray, starts automatically at login, and uses
almost no CPU while idle.

## ✨ What it can do

| Area | Controls |
| --- | --- |
| ⚡ Performance | Quiet, Entertainment, Performance, and Turbo modes |
| ❄️ Cooling | Automatic, maximum, and supported custom fan modes |
| 🔋 Battery | Configurable charge limit or full-charge mode |
| 💡 Lighting | Keyboard and logo LEDs, RGB presets, and Live FX |
| 🎛️ Profiles | Save, rename, and quickly switch between global profiles |
| 🖥️ Tray control | Open the panel or change common settings without leaving the tray |
| 🔁 Automation | Apply profiles at login, switch modes on AC/battery, and re-apply after sleep |
| 📊 Monitoring | View CPU/GPU temperatures and fan speeds |

## 📁 Project layout

| Path | Purpose |
| --- | --- |
| `src\` | Python application, hardware controls, GUI, tray integration, and Live FX |
| `scripts\` | PowerShell installer/uninstaller and icon-generation script |
| `assets\nitro.ico` | NitroZone application and tray icon |
| `build.bat` | Builds the packaged `NitroCtl.exe` |
| `install.bat` | Installs the application with administrator rights |
| `uninstall.bat` | Removes the installation |
| `requirements.txt` | Python dependencies used by the build |

## 🚀 Install or update

### Option A — Build the packaged version

1. Make sure **64-bit Python** is installed and available on `PATH`.
2. If the project was copied from an Acer Control Center installation, place
   `InsydeDCHU.dll` in `src\`. The DLL can usually be found at:
   `C:\Program Files (x86)\ControlCenter`.
3. Double-click `build.bat`.
   The first build installs the required packages and may need internet access.
4. When the build completes, double-click `install.bat` and approve the
   administrator prompt.

The packaged executable is created at:

```text
dist\NitroCtl\NitroCtl.exe
```

### Option B — Install the Python version

If packaging fails, `install.bat` can still install the Python version. It
will use the source files in `src\` instead of the packaged executable.

After installation, the NitroZone icon appears near the Windows clock. Open it
from the tray, or use **Start menu → Nitro Control**.

## 🧭 First launch

1. Choose your preferred power mode, fan mode, lighting, and charge limit.
2. Save the setup with **Save current as startup profile**.
3. NitroZone applies the saved profile automatically after you sign in
   (usually within about 20 seconds).

Existing settings are reused automatically from:

```text
%APPDATA%\nitro\profile.json
```

## 🛠️ Automatic features

- Acer's `CC40.exe` window can be closed automatically if Acer's service opens
  it. Disable **Keep Acer Control Center closed** in the tray menu when needed;
  Fn-key functionality remains available.
- Live FX libraries load only after **Enable Live FX** is selected, keeping
  idle memory usage lower.
- AC/battery mode switching and sleep re-application are available in the tray
  settings and are disabled by default.

## 🗑️ Uninstall

Double-click `uninstall.bat` and approve the administrator prompt.

Your settings are kept in `%APPDATA%\nitro`. For a complete cleanup, remove
that folder after uninstalling.

## ⚠️ Compatibility notes

- Windows and a compatible Acer Nitro laptop are required.
- Hardware features depend on the laptop model and the available
  `InsydeDCHU.dll` driver interface.
- Use administrator approval when prompted by the installer.
