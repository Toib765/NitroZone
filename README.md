# NitroZone

Control power modes, fans, four-zone RGB lighting and battery charging on the **Acer Nitro AN516-74G1**. See CPU and GPU temperatures and fan speeds in one dashboard.

**[Download for Windows x64](https://github.com/Toib765/NitroZone/releases)** · [User guide](docs/GUIDE.md) · [Report a bug](https://github.com/Toib765/NitroZone/issues/new/choose)

## Install

**AN516-74G1 only · Windows 10 or 11 (64-bit)**

Keep Acer Control Center and its DCHU driver installed. You can use the installer without setting up Python or Git.

1. Open [Releases](https://github.com/Toib765/NitroZone/releases) and expand **Assets**. Download the file ending in `-windows-x64-setup.exe` and its matching `.sha256` file. Skip the source archives.
2. [Verify the checksum](docs/RELEASING.md#verify-a-download), then run Setup. The test build is unsigned and asks for administrator access.
3. Open **NitroZone** from Start. Choose **Try demo** to explore without changing your laptop’s settings. Review the cooling settings before enabling hardware controls.

<p align="center">
  <a href="docs/overview.png"><img src="docs/overview.png" width="640" alt="NitroZone demo showing temperatures, fan speeds and the Quiet, Entertainment and Performance modes"></a>
</p>

## Update or uninstall

- **Update** — Open **System → Check for updates** for stable releases. Quit NitroZone from the tray, then run the new installer over your current copy to keep your profiles.
- **Uninstall** — Go to **Settings → Apps → Installed apps → NitroZone → Uninstall**. Choose **Keep profiles** or **Delete profiles**. Any charge limit saved in the BIOS stays in effect.

NitroZone is an independent project. [Build from source](docs/GUIDE.md#build-on-windows) · [Release guide](docs/RELEASING.md)
