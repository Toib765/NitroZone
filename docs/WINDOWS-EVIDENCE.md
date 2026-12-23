# NitroZone 3.1.4 · Windows evidence guide

Windows x64 on the Acer Nitro AN516-74G1 only. Keep the matching OEM software and driver installed. The dashboard can restore settings at startup. Use the separate observer for comparisons.

## The next short check

1. Quit NitroZone from its tray icon. Plug in the charger. Open **Acer Nitro Control Center → System Monitor**. Remember your starting settings.
2. Open the patched source folder containing `build.bat`. In the File Explorer address bar type `powershell` and press Enter.
3. Run one command. No build is needed.

```powershell
python -I .\src\nitro_observe.py --study turbo
```

4. Leave **Performance** selected at the top in Acer. Under **FAN speed control**, use the three settings below in order. Keep the workload and displays unchanged.

| Step | Fan setting in Acer |
| --- | --- |
| 1 | Automatic |
| 2 | Turbo fan |
| 3 | Automatic |

5. At each step, when Acer shows the requested setting, go back to PowerShell and press **Enter**. Wait for five samples. Type **y** if the setting stayed selected, **n** if it changed or **?** if unsure. Press Enter again.
6. If a choice is greyed out, use **s** and Enter to skip it. Use **q** and Enter to stop at any prompt. Stop if the behavior is unexpected. Restore your original settings in Acer when done.
7. The observer prints the location of a local `nitro-turbo-*.json` file. Review it before sharing. The extra **turbo_candidate** field records a byte the OEM app reads. It is for comparison only.

One round is enough for a first look. If all steps are available, `--cycles 3` repeats them. The separate `python src\nitro_tray.py --observe` shortcut runs an idle check before controller or Qt startup.

## What the cooling display checks

The device supplies byte 26 (zero-based) of the existing 0x0C reply. Three shared values come from Acer's mode ID (group 1, key 1), fan override (4, 5) and Noiseless flag (4, 9). Only exact combinations are used. RPM shows how quickly the fans are spinning. It cannot identify the policy.

| Byte 26 | Power mode ID | Override | Noiseless | Interpretation | Evidence |
| --- | --- | --- | --- | --- | --- |
| 0x08 | 2 | 0 | 0 | Performance / Automatic | Guided capture |
| 0x02 | 3 | 0 | 0 | Entertainment / Automatic | Guided capture |
| 0x80 | 4 | 0 | 0 | Quiet / Automatic | Guided capture |
| 0x20 | 2 | 0 | 0 | Performance / Turbo fan | Guided capture and older logs |
| 0x10 | Known mode | 1 | 0 | Maximum | Guided Performance run and older logs in Performance and Entertainment. Quiet still needs verification. |
| 0x04 | 2 or 3 | 6 | 0 | Custom | Guided Performance capture and older logs. Curve contents unknown. |
| 0x40 | 3 | 0 | 1 | Noiseless | Guided Entertainment capture and older logs. |

Unknown bytes, mixed flags and missing reads stay unconfirmed. A base mode may remain visible from Acer when the fan choice is unclear. A shared mode ID is supporting evidence, especially where several modes share a status byte. NitroZone cannot independently measure power policy or verify the shape of a fan curve.

The worker checks the current reading before a cooling request. It waits for the requested status with up to four reads over approximately 1.1 seconds, aborting on a missing reply. Only after that match does it update Acer's shared settings. It then checks the combined reading again. A repeated request for an already active setting can only confirm the resulting status. Partial writes are possible even if the check fails. Inspect Acer before trying again.

The tray follows the existing telemetry sample every five seconds when hidden. The dashboard refreshes roughly every two seconds. External observations do not rewrite saved settings. An external change suspends cooling restoration for that session until a successful NitroZone cooling selection. A new launch can still apply saved settings. External Custom curves cannot be saved from a status byte.

## Follow-up on BIOS V1.06

Three more AC-powered runs returned 45 consistent observations with no missing shared settings. Each included five readings before, during and after an Acer selection. They were single transitions in each direction.

| Selection | Device status sequence | Matching shared value |
| --- | --- | --- |
| Performance / Turbo fan | 0x08 → 0x20 → 0x08 | Group 4, key 8 went 0 → 1 → 0. Mode ID stayed at 2. |
| Performance / Custom | 0x08 → 0x04 → 0x08 | Override went 0 → 6 → 0. |
| Entertainment / Noiseless | 0x02 → 0x40 → 0x02 | Noiseless went 0 → 1 → 0. |

In the Turbo fan run, both median fan speeds were lower during Turbo than before it. The comparison is too short to infer a speed curve. A shared flag tracking a user action is insufficient evidence for a firmware write sequence. Keep Turbo fan read-only.

## Recheck a report offline

From the source folder, replace the sample paths with the actual JSON file or the folder containing the original DCHU text files. Neither script loads the OEM DLL.

```powershell
python -I .\scripts\replay_cooling.py ".\nitro-turbo-example.json"
python -I .\scripts\check_captures.py ".\captures"
```

The first command compares the production decoder with the requested labels in a guided or console report. Skips are listed separately. The second counts CC40 status values and adjacent changes involving 0x20 within one process and file. Gaps may hide intermediate actions.

## Battery report

Open **Diagnostics → Read battery**. For a Windows-only check from the patched source without building or launching the controller, open PowerShell in the folder with `build.bat` and run the command below.

```powershell
python -I .\scripts\check_battery.py
```

The check reads WMI once. If a full and design capacity pair is missing, it requests a local XML battery report from Windows powercfg. Only installed battery values are used. The temporary directory is removed after parsing or a failed attempt. Each source is limited to one unambiguous battery. Identifiers and usage history are excluded from the result. The check never loads the Acer DLL or changes charging settings.

Estimated health is full charge capacity divided by design capacity times 100. The current charge percentage does not enter the calculation. A zero or absent cycle count stays unavailable. A valid capacity pair still produces a health estimate. Values above 100% are retained. Absolute energy is shown only for measurements known to be in mWh.

## Other studies

Use one option per run with the same source script. A greyed-out option is a reason to skip that step.

| Option | What stays fixed | What to look for |
| --- | --- | --- |
| No options | Everything | Windows build, board, BIOS, OEM file versions when available, AC state and active monitor count. No OEM code loaded. |
| `--study idle` | Current settings | Five samples of temperature, RPM, GPU sleep marker and shared mode settings. No guided changes. |
| `--study modes` | AC power and Automatic | Performance → Entertainment → Performance → Quiet → Performance. |
| `--study custom` | AC power and Performance | Automatic → existing Custom → Automatic. Skip if editing the curve is required. |
| `--study noiseless` | AC power and Entertainment | Automatic → Noiseless → Automatic. |
| `--study fans` | AC power and Performance | Auto → Maximum → Auto. Does the candidate byte follow the fan policy with power fixed? Skip if Acer does not offer it. |
| `--study lid` | Static white keyboard, same brightness | Red → blue → red on the physical lid. Skip if Acer lacks separate lid controls. A setting changing in memory is only supporting evidence. |
| `--study brightness` | Static color | Change the Acer keyboard brightness from level 2 to 3 and back. Record whether the physical keys follow. |

## Reading a report

- Every study starts with the exact Acer model check. The observer uses the known ControlCenter installation folders under Program Files (x86). If no supported installation is present, keep the inventory and stop. Never download a replacement DLL from an issue thread.
- Guided studies load the installed OEM DLL and use only `GetDCHU_Data_Buffer(0x0C)` and selected `ReadAppSettings` calls already seen in CC40 captures. There are no setters, packet replays, firmware scans, raw register accesses, hooks or network uploads. The charge reader goes through a setter-shaped export, so the observer deliberately omits it. The normal app can still check a manual charge change.
- A failed status call stops the run. Failed shared reads are JSON null. A GPU sleep marker or an unverified temperature also yields null. RPM fields are numbered channels. Status byte 26 is zero-based and remains an observation.
- `summary.candidate_patterns` counts completed, operator-confirmed A → B → A cycles with stable values, consistent power source and monitor count. The lid study also requires unchanged keyboard colors, brightness, power flag and effect. An empty result can mean missing, unstable, skipped or unchanged input. Review those windows. Shared settings can lag the physical device.
- Keep the BIOS, board and OEM versions alongside the result. Review these labels before sharing. The collector omits usernames, machine identifiers, raw status packets and paths. It writes one timestamped JSON in the current folder, including partial results after a stopped study where possible.

## Evidence still needed

The historical CC40 logs contain four transitions that changed only the three lid color bytes. That supports investigating lid color separately. No independent lid brightness or second firmware animation engine has been established. Four modified OEM fan tables also differ from the built-in curves. Keep those comparisons offline until their units and safe boundaries are known.

For charge persistence, use the existing manual refresh on Windows with your normal saved limit. Compare before and after a normal restart. Do not change limits just to collect data. For GPU routing, compare the estimate with and without an external display while keeping the firmware selection fixed. No MUX switch is needed.

## Release checks for 3.1.4

Start with the device-free tests in [Validation](VALIDATION.md). Keep Acer Control Center available. Close other hardware control apps during these Windows checks.

1. Save your work and note the current settings. In NitroZone, choose Performance, then Maximum if available. Select Performance again from Overview and the tray. Check that Maximum stays selected. Restore the previous choices.
2. With automatic switching and wake restoration enabled, note the two rules. Put the laptop to sleep on AC, unplug it, then wake it. Check Diagnostics and the activity log. The battery rule should apply without a request for the old AC setting. Repeat in the other direction if practical.
3. Check the keyboard controls. Changing one lock should preserve the other two. Return the controls to their original values.
4. Minimize and restore the app. Temperatures and fan RPM should refresh promptly. Verify the battery report still shows the capacities from Windows.

If a check fails, record the power source, mode, fan setting and the relevant activity log lines. Stop on an unconfirmed cooling result and check Acer. Keep Turbo fan read-only. Do not publish an OEM DLL with the project.
