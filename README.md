# NitroZone

> [!IMPORTANT]
> **Acer Nitro AN516-74G1 only. Tested on Windows 11 (64-bit).**
> To check your model, press **Win + R**, enter `msinfo32` and look for **AN516-74G1** under **System Model**.

> [!WARNING]
> **Use at your own risk.** NitroZone changes hardware settings. The developers offer no warranty and accept no responsibility for damage or data loss.

NitroZone is an independent Windows app for the Acer Nitro. Monitor CPU and GPU temperatures, adjust fan settings and switch between Quiet, Entertainment and Performance. You can also save RGB presets for the four keyboard zones and lid logo, or set a battery charge limit.

**[Download for Windows x64](https://github.com/Toib765/NitroZone/releases)** · [User guide](docs/GUIDE.md) · [Report a bug](https://github.com/Toib765/NitroZone/issues/new/choose)

<p align="center">
  <a href="docs/overview.png"><img src="docs/overview.png" width="640" alt="NitroZone dashboard with simulated temperatures, fan speeds and power modes"></a>
  <br>
  <em>Demo with sample readings</em> · <a href="docs/lighting.png">Lighting</a> · <a href="docs/battery.png">Battery</a>
</p>

## Install on Windows

Keep **Acer Control Center** and its **DCHU driver** installed. NitroZone uses them to communicate with your laptop. You don’t need Python or Git.

1. Open [Releases](https://github.com/Toib765/NitroZone/releases) and expand **Assets** under the version you want.
2. Download the file ending in `-windows-x64-setup.exe` and its matching `.exe.sha256` file. Skip the **Source code** downloads.
3. [Verify the installer’s checksum](docs/RELEASING.md#verify-a-download), then run the `.exe`. The 3.1.5-rc.2 installer is unsigned. Both Setup and the app request administrator access.
4. Open **NitroZone** from the Start menu.

## First launch

- **Try demo** lets you explore with sample data. It leaves your hardware settings unchanged.
- Choose **Enable controls** after reviewing the settings. NitroZone applies them to cooling and lighting now and on future launches.

If cooling shows **Unconfirmed** or **Turbo fan** is active, select **Automatic** under fan control in Acer Control Center, then reopen NitroZone.

## Update or uninstall

- To **update**, open **System → Check for updates** to find a newer stable release. Choose **Quit** from the NitroZone tray menu, then run the new installer. Your profiles carry over.
- To **uninstall**, go to **Settings → Apps → Installed apps → NitroZone → Uninstall**. Choose **Keep profiles** to reuse your settings later or **Delete profiles** to remove them. Any battery charge limit stays in effect.

[Build from source](docs/GUIDE.md#build-on-windows) · [Hardware findings](docs/WINDOWS-EVIDENCE.md) · [Release guide](docs/RELEASING.md)
