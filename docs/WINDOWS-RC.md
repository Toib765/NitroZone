# NitroZone 3.1.5-rc.2 for Windows x64

This candidate tests installation, upgrading and removal. Hardware support stays limited to the Acer Nitro AN516-74G1 with the matching Acer Control Center and DCHU driver. The installer is unsigned. Keep a working build and a separate backup of your profiles until you finish the checks.

## If you already uninstalled RC1

Apply the RC2 patch in the folder where the RC1 installer fix was applied. Keep the old folders in place for this test. In a regular PowerShell window, run the following command from the project folder.

```powershell
python -I .\scripts\check_cleanup.py --expect-delete
```

This only reads the installation paths, task registration, shortcuts and data filenames. It prints counts and up to 20 relative program filenames. A review message before RC2 is expected if old folders remain. Record the file count for comparison after the RC2 uninstall. Zero files means the folders are empty unless there are links or unreadable paths. Review any unexpected files before reinstalling. No need to recreate RC1.

## Build once on Windows

1. Start in the patched source folder with 64-bit Python 3.12. Install [Inno Setup 6.6 or newer in the 6.x series](https://jrsoftware.org/isdl.php) once. The build looks in both Program Files folders, the per-user Programs folder and PATH.
2. For the first RC2 build, skip the installer-only retry option. Open a normal PowerShell window here. Run **one** command, `.\release.bat`. It creates its own Python environment, verifies pinned dependencies, runs the tests and Qt checks, bundles the app, inspects the output and compiles Setup.
3. Look in `release` for `NitroZone-3.1.5-rc.2-windows-x64-setup.exe` and its `.exe.sha256` file. Run `.\install.bat` to verify the local checksum and launch Setup, or open the installer directly. Only Setup and the packaged app require elevation. Avoid running the build as an administrator.

The first build downloads the pinned packages even if you installed them globally. For later development work, run `.\build.bat` to reuse the environment and PyInstaller cache. It produces a local app folder for testing. Use the entire folder together. The release command already includes the build. Each stage prints the time it took.

## Optional measurement

After building, run the command below from the project. Leave the demo alone for about 22 seconds. It opens Overview, minimizes and exits automatically. The build can run without this step.

```powershell
.\.venv-nitro\Scripts\python.exe -I -B .\scripts\measure_demo.py
```

The timer covers source initialization through the first Qt event loop callback. Each idle sample reports process CPU time as a percentage of total logical processor time, plus the Windows working set at the end. This measures the source demo with sample sensors. Windows elevation, the packaged launcher and the Acer driver are outside the measurement. For comparisons, keep power mode and display scaling constant and use the median of three runs.

## Test an upgrade on your laptop

- [ ] If you have RC1 or 3.1.4 installed, note your selected power profile, sign-in preference, RGB preset, lid effect and any custom zone mapping. Right-click the tray icon and select **Quit** to flush changes.
- [ ] In File Explorer, open **%APPDATA%\nitro**. If present, copy the folder to a private backup location outside the project. Keep the backup off GitHub.
- [ ] Keep Acer Control Center installed. Run Setup using the same Windows administrator account, directly over the old build if installed. If it reports a missing OEM library, repair Acer Control Center before continuing. No need to uninstall 3.1.4 first.
- [ ] Check for a single **NitroZone** entry in Start. Run `& "$env:ProgramFiles\NitroZone\NitroZone.exe" --demo` in PowerShell. Try editing a profile and close the demo. The real settings file should still match your copy. On a fresh machine, Setup and the demo should leave the data folder absent.
- [ ] Open **NitroZone** from Start. Review the current cooling reading and startup choice. A previously approved installation can restore controls on launch. If a review appears, choose **Cancel** once. Neither hardware controls nor automatic startup restore should activate. After Cancel, open it again and choose **Enable controls** only when ready to restore cooling and lighting. A missing driver, unconfirmed cooling or active Turbo fan prevents first-time activation.
- [ ] In **Overview**, **Lighting** and **System**, check your saved profiles, preset names, zone assignments, lid settings and sign-in preference. Open **Diagnostics** and verify the cooling reading. The pre-upgrade copy is named **state.before-3.1.5-rc.2.json**. The original backup stays unchanged on later launches.
- [ ] Quit, rerun Setup, then confirm that Installed apps lists one NitroZone entry and your sign-in preference is unchanged. Check a sleep and wake cycle before daily use.

## Test the two removal choices

1. Quit the app from its tray menu and close any open demo. Go to **Settings → Apps → Installed apps → NitroZone → Uninstall**.
2. Select **Keep profiles** first. Run `python -I .\scripts\check_cleanup.py` after the uninstaller exits. Check that the program folder, installed entry, shortcuts and sign-in task are absent. Reinstall. Confirm your RGB presets, zone mapping and modes are intact and hardware control requires approval again.
3. Test **Delete profiles** only with disposable settings or a verified private backup. Run `python -I .\scripts\check_cleanup.py --expect-delete`. Review any reported files. Matching names alone cannot identify the owner. If you want to keep using NitroZone, reinstall from the same Setup file.

| Item | Keep profiles | Delete profiles |
| --- | --- | --- |
| Installed program, installer-owned shortcuts and registration | Remove | Remove |
| Matching NitroZone sign-in task, temporary files, error logs and consent | Remove | Remove |
| Recognized state.json and versioned backups with RGB presets and calibration | Keep | Remove |
| Legacy profile.json and apply.log that match the observed formats | Keep | Remove |
| Other users, unrelated files and tasks, unknown or damaged legacy formats | Leave alone | Leave alone |
| Acer software, drivers and firmware settings such as the charge limit | Leave alone | Leave alone |

An unattended uninstall keeps profiles by default. The automated deletion test opts in with `/PURGE=1`. Setup preserves the selected startup preference on upgrades. Uninstall removes the matching sign-in task in either case. After a reinstall, sign-in is an optional new choice.

The old BAT installer kept no complete file inventory. An identical legacy OEM DLL copy in NitroZone can be removed after upgrade. Different DLLs and untracked legacy files may remain. Windows can retain installation history. Personal backups, source checkouts and the downloaded installer stay wherever you put them. A blocked cleanup shows a warning. Never delete the whole Roaming folder.

## Recover

If Setup fails, check the existing installation before retrying. To return to 3.1.4 after a completed upgrade, quit NitroZone and uninstall the RC with **Keep profiles**. Save a copy of the current state. With the app closed, copy your known good 3.1.4 backup back to **%APPDATA%\nitro\state.json**. Reinstall the previous trusted build and check its sign-in setting. Reversing a Git patch only changes source files.

## Build on GitHub

Follow the [release instructions](RELEASING.md). A push to a release branch runs the installer checks. A manual run with an empty draft field also provides the installer for review. The workflow never publishes a release.

A hosted Windows run uses sample profiles. It cannot verify a physical fan response, a BIOS setting or an existing Acer driver.
