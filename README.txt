# ⚡ NitroZone

A lightweight, native **PySide6 (Qt)** control center for **Acer Nitro** laptops (Clevo/Insyde DCHU platform), built to replace the bloated stock Acer Nitro Control Center.

Runs as a single native process at **~30–45 MB RAM** and **0% idle CPU** in the system tray, using only verified hardware signals captured from Acer's official software.

---

## 📊 Feature Matrix

### ✅ Working & Verified
| Category | Feature | Details |
| :--- | :--- | :--- |
| **Performance** | Power Modes | **Quiet**, **Entertainment**, **Performance** (Auto fan by default), and **Turbo** with live `Fn`-key sync |
| **Cooling** | Fan Control | **Auto**, **Maximum**, **Noiseless** *(Entertainment)*, and **Custom Default Curve** *(Entertainment / Performance)* |
| **Telemetry** | Live Sensors & 60s Graphs | Real-time CPU/GPU temps, fan RPMs, MSHybrid **`GPU: Sleep`** detection, and 60-second area sparklines (pauses completely in tray) |
| **Battery** | BIOS Charge Limit | Manual charge threshold (`40%–95%` start, up to `100%` stop) or **Full Charge (100%)** — persisted in BIOS, never overwritten on boot or profile switch |
| **Hardware** | GPU MUX & Switches | **Discrete GPU Only** ↔ **MSHybrid** switch (with restart confirmation), **60 Hz / 165 Hz** refresh toggle, **Win-Key Lock**, **Fn-Key Lock**, **Swap Win-Fn**, and **Camera Hardware Kill-Switch** |
| **Lighting** | 4-Zone + Logo Studio | SV Color Square + Hue bar, direct **R/G/B** sliders & Hex input, multi-zone selection, **True White** calibration, smooth fade transitions, and **8 hardware effects** (`0%` CPU) |
| **Live FX** | Reactive RGB | WASAPI loopback **Music EQ** & **Music Wave**, **Screen Ambilight**, **CPU/GPU Temp RGB**, **Smooth Wave**, and **Cyberpunk** with adjustable **4–15 FPS** smoothness and `Fn` LED-off sync |
| **UX & Automation** | Profiles, OSD & Smart Dim | 3 customizable **Global Profiles**, independent **RGB Presets**, Windows 11 click-through **OSD Toast** notifications, AC/Battery auto-switching, and **built-in laptop keyboard** idle auto-dim |

### 🚧 Work in Progress & Planned
| Feature | Status | Notes |
| :--- | :--- | :--- |
| **Custom Fan Curve Editor** | Planned | Interactive visual temperature-to-RPM editor writing directly to the verified `0x29` fan table |
| **Per-Game Auto-Profiles** | Planned | Optional automatic profile switching when full-screen games launch and exit |
| **Broader Nitro Compatibility** | WIP | Verified on **Acer Nitro AN516-74G1** (i5-14450HX + RTX 5050); testing on other Clevo/Insyde Nitro models welcome |

### ❌ Intentionally Excluded / Not Supported
| Feature | Reason |
| :--- | :--- |
| **Direct Manual Fan Duty / EC Probing** | Avoids unverified EC writes and raw port I/O (`powerlife.dll`) for hardware safety |
| **Quiet-Mode Live dGPU Kill-Switch** | Handled outside `InsydeDCHU.dll` by OEM `FnKey.exe`; use **MSHybrid** MUX mode for automatic NVIDIA sleep |
| **Volume / Brightness / Blue Light Sliders** | Handled natively by Windows (`Win + A`) without needing DCHU hooks |

---

## 🛠️ Setup & Installation

### Prerequisites
1. **Windows 10 / 11 (64-bit)** with Administrator privileges (required by `InsydeDCHU.dll` to access the BIOS ACPI bridge).
2. **Copy `InsydeDCHU.dll` locally:** Because `InsydeDCHU.dll` is proprietary to Acer/Insyde, it is not included in this repository. Copy it from your laptop's OEM Control Center folder into `src\InsydeDCHU.dll`:
   * `C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll` *(or `C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll`)*

### Run from Source
```powershell
pip install -r requirements.txt
python src\nitro_tray.py