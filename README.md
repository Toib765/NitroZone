# NitroZone

Windows controls for the **Acer Nitro AN516-74G1**. Check temperatures and fan speeds, change power modes, save four-zone keyboard lighting and manage your charge limit from one dashboard.

[Windows downloads](https://github.com/Toib765/NitroZone/releases) · [User guide](docs/GUIDE.md) · [Report a problem](https://github.com/Toib765/NitroZone/issues/new/choose)

**Before installing** · Hardware controls require 64-bit Windows 10 or 11 on this exact model with Acer Control Center and its DCHU driver installed. NitroZone is an independent project. The installer does not include Acer drivers or firmware.

![NitroZone demo showing CPU and GPU readings, three power modes and Turbo fan under Fan control](docs/overview.png)

*The screenshot shows simulated readings. [Lighting](docs/lighting.png) · [Zone calibration](docs/calibration.png)*

## Install on Windows

1. Open [Releases](https://github.com/Toib765/NitroZone/releases) and expand **Assets**. Choose a stable release unless you want to test a pre-release. If you only see source archives, that version has no installer.
2. Download the file ending in **-windows-x64-setup.exe** and its **.exe.sha256** file. [Compare the checksum](docs/RELEASING.md#verify-a-download) before running Setup. The current test build is unsigned. Setup and the packaged app request administrator access. You do not need Python or Git for the installer.
3. Open **NitroZone** from Start. Select **Try demo** on first launch to explore with sample readings. Check the cooling status before you enable hardware controls. Approved launches can restore saved settings.

## What the controls do

| Area | What you can change |
| --- | --- |
| Power and cooling | Quiet, Entertainment or Performance. Fan options follow the mode. Turbo fan is read-only. If cooling is unconfirmed, check Acer before trying again. |
| Lighting | Save presets, calibrate the four keyboard zones and customize the lid. Music effects use audio output and Ambilight samples your screen while active. |
| Battery | Set charging thresholds manually. Switching profiles leaves the charge limit alone. Diagnostics estimates battery health when Windows provides capacities. |
| System | Change refresh rate, keyboard locks or GPU routing. Routing is an estimate. An accepted GPU switch requires a manual restart. |

## Update or uninstall

Use **System → Check for updates** to check GitHub for a newer stable installer. NitroZone never installs an update in the background. Quit from the tray and run the new Setup over your current copy. Back up **%APPDATA%\nitro** before testing a pre-release.

In **Windows Settings → Apps → Installed apps**, uninstall NitroZone and choose **Keep profiles** to reuse your settings or **Delete profiles** to remove recognized data for your account. The Acer software and hardware settings, including any charge limit, stay in place.

## From source

Use the [demo instructions](docs/GUIDE.md#try-it-without-building) to explore without hardware access. For development, see the [component map](docs/COMPONENTS.md), [Windows build guide](docs/GUIDE.md#build-on-windows), [test checklist](docs/WINDOWS-RC.md) and [release process](docs/RELEASING.md).
