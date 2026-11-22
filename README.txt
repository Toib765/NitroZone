# ⚡ N I T R O Z O N E

### A clean, lightweight control center for Acer Nitro laptops

NitroZone is a Windows system-tray utility that gives you direct control over
the features that matter most: performance, cooling, battery health, keyboard
lighting, and Live FX.

It is designed to replace the clutter of Acer Nitro Control Center with a
small, fast panel that stays out of your way. NitroZone can start with Windows,
restore your preferred profile after login, and remain nearly idle until you
need it.

<br>

| ⚡ Performance | ❄️ Cooling | 🔋 Battery | 💡 Lighting |
| :---: | :---: | :---: | :---: |
| 4 power modes | Fan control | Charge limits | RGB + Live FX |

---

## ✦ Feature overview

| Feature | What you get |
| --- | --- |
| **Power modes** | **Quiet**, **Entertainment**, **Performance**, and **Turbo** presets |
| **Fan control** | Automatic, maximum, and model-supported custom fan control |
| **Battery protection** | Set a charge window such as **70–80%**, or switch back to 100% |
| **Keyboard & logo LEDs** | Toggle LEDs, change colors, adjust brightness, and use presets |
| **Live FX** | Music, screen, and temperature-reactive lighting effects |
| **Global profiles** | Save, rename, and switch between profiles such as Daily, Gaming, and Night |
| **Startup automation** | Apply a selected profile automatically after signing in |
| **AC / battery rules** | Optionally change performance mode when plugging in or unplugging |
| **Sleep recovery** | Re-apply the current hardware state after waking from sleep |
| **Hardware telemetry** | Read CPU/GPU temperatures and fan speeds |
| **Tray-first workflow** | Access common controls without keeping the main window open |

---

## 🎮 Control center at a glance

### Power modes

| Mode | Best for | Typical behavior |
| --- | --- | --- |
| 🌙 **Quiet** | Browsing, documents, battery life | Lower power and quieter operation |
| 🎬 **Entertainment** | Everyday use and media | Balanced performance |
| 🚀 **Performance** | Games and demanding workloads | More power and cooling |
| 🔥 **Turbo** | Short, maximum-performance sessions | Highest available performance |

### Cooling

| Fan setting | Description |
| --- | --- |
| **Auto** | Lets the laptop manage fan speed |
| **Maximum** | Runs the fans at maximum speed |
| **Custom** | Uses a supported custom curve in Entertainment or Performance mode |

### Charging

| Charging state | Description |
| --- | --- |
| **Charge limit** | Keeps charging inside a selected start/stop window, for example 70–80% |
| **Full charge** | Restores normal charging up to 100% |
| **Read hardware** | Reads the current charge configuration from the laptop |

### Lighting & Live FX

| Lighting control | Description |
| --- | --- |
| **LED power** | Turn keyboard and logo lighting on or off |
| **RGB presets** | Quickly apply built-in color themes |
| **Live FX** | React to music, the screen, or temperatures |
| **Smoothness** | Adjust Live FX update rate between 4 and 15 FPS |

Live FX components are loaded only when enabled, which keeps memory usage low
when lighting effects are not being used.

---

## 🧩 Profiles

Profiles make it easy to save a complete setup and switch it from the main
window or the tray menu.

| Profile example | Power | Cooling | Lighting |
| --- | --- | --- | --- |
| **Daily** | Entertainment | Auto | Comfortable brightness |
| **Gaming** | Performance | Auto or Custom | RGB gaming colors |
| **Night** | Quiet | Auto | Dim, warm lighting |

To create your own setup:

1. Select the power, fan, charge, and lighting settings you want.
2. Select **Save current as startup profile**.
3. NitroZone restores that profile after login.

Settings are stored locally at:

```text
%APPDATA%\nitro\profile.json
```

---

## 📦 Requirements

| Requirement | Details |
| --- | --- |
| **Operating system** | Windows |
| **Hardware** | Compatible Acer Nitro laptop |
| **Python** | 64-bit Python, available on `PATH` |
| **Driver library** | `InsydeDCHU.dll` from the Acer Control Center installation |
| **Build connection** | Internet access is needed once to download build dependencies |
| **Permissions** | Administrator approval is required during installation |

> **Important:** Hardware support depends on the laptop model and the driver
> interface exposed by its Acer package.

---

## 🚀 Installation

### 1. Prepare the driver library

If `InsydeDCHU.dll` is not already in `src\`, copy it from the Acer Control
Center installation, commonly:

```text
C:\Program Files (x86)\ControlCenter
```

The final source path should be:

```text
src\InsydeDCHU.dll
```

### 2. Build NitroZone

Double-click:

```text
build.bat
```

The build script:

1. Checks that Python is installed.
2. Checks that Python is 64-bit.
3. Installs the packages in `requirements.txt` and PyInstaller.
4. Creates the packaged application.

The packaged executable is written to:

```text
dist\NitroCtl\NitroCtl.exe
```

### 3. Install it

Double-click:

```text
install.bat
```

Approve the Windows administrator prompt. The application will be installed,
registered to start with Windows, and made available from the system tray.

If the packaged build fails, `install.bat` can fall back to running the Python
source version.

---

## 🔄 Updating

1. Replace or update the files in `src\`.
2. Run `build.bat`.
3. Run `install.bat` again.

Your profile and settings are kept in `%APPDATA%\nitro`, so reinstalling does
not normally remove them.

---

## 🛠️ Automatic behavior

| Setting | Default | Description |
| --- | :---: | --- |
| **Keep Acer Control Center closed** | On | Closes `CC40.exe` if Acer's service opens its control-center window |
| **Auto-switch mode on AC/Battery** | Off | Changes mode when the charger is connected or removed |
| **Re-apply after sleep** | Off | Restores the selected hardware state after waking |
| **Live FX** | Off | Loads the effect engine only when enabled |
| **Startup profile** | User-selected | Applies the saved profile after login |

The Acer control-center window can be allowed again from the tray menu.
Disabling it does not remove Fn-key support.

---

## 🗂️ Project layout

| Path | Role |
| --- | --- |
| `src\nitroctl.py` | Hardware driver wrapper, profiles, state, and charge control |
| `src\nitro_gui.py` | Main NitroZone control panel |
| `src\nitro_tray.py` | System-tray menu and startup handling |
| `src\nitro_fx.py` | Live FX engine |
| `src\InsydeDCHU.dll` | Acer hardware interface library |
| `scripts\install.ps1` | Installation logic |
| `scripts\uninstall.ps1` | Uninstallation logic |
| `scripts\make_icon.py` | Regenerates the application icon |
| `assets\nitro.ico` | NitroZone icon |
| `build.bat` | Creates the packaged build |
| `install.bat` | Starts installation as administrator |
| `uninstall.bat` | Starts uninstallation as administrator |
| `requirements.txt` | Build and runtime Python dependencies |

---

## 🗑️ Uninstall

Double-click:

```text
uninstall.bat
```

Approve the administrator prompt. The application is removed, but your
settings remain in `%APPDATA%\nitro`.

For a complete reset, remove this folder after uninstalling:

```text
%APPDATA%\nitro
```

---

## 🧯 Troubleshooting

| Problem | What to check |
| --- | --- |
| No tray icon appears | Check `%APPDATA%\nitro\error.log`, then try launching the Python version |
| Build says Python is missing | Install 64-bit Python and ensure it is available on `PATH` |
| Build fails | Confirm internet access, then run `build.bat` again |
| BIOS driver is not responding | Keep Acer's **ControlCenter 3.0 Package** installed; it provides the required driver and Fn-key helper |
| A feature is unavailable | Hardware controls vary by Acer Nitro model and driver version |
| Antivirus flags the EXE | PyInstaller-built applications can trigger false positives; use the Python version if necessary |
| Settings seem reset | Confirm `%APPDATA%\nitro\profile.json` still exists |

> Do not remove the Acer package that provides the hardware driver. NitroZone
> uses the driver interface; it does not replace the underlying firmware
> support.
