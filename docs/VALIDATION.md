# NitroZone 2.1.0 validation

## Automated results

The original 17 safety tests and 12 regression tests are unchanged from the review. Seven regression cases failed on the unmodified 2.0.6 baseline. All 29 passed on 2.1.0. The 16 new tests cover queue ordering, cancellation, shared telemetry, sensor validity, power retry limits, configuration migration, fan synchronization, the simulator and recovery.

The offscreen PySide6 check exercises the actual window, both tabs, synthetic readings, buttons, global profiles, RGB preset restoration, a manual charge limit, refresh selection, deferred GPU switching and exit. It also sends synthetic Windows message structures to the resume filter. The automated environment used Python 3.12 on Linux. Real Windows notifications, firmware, administrator elevation, OEM software, audio loopback and the Windows build and installer still require testing.

## Seven regressions

| Scenario | Expected behavior |
| --- | --- |
| Custom fan table rejected | Report the failed request, display Auto if recovery succeeded and Unconfirmed if recovery failed. |
| Clock jumps forward | Only a genuine Windows resume message may request wake restoration. |
| Power-source change fails | Retry once after two more stable samples. Pause further attempts until the source changes again. |
| Invalid temperature reply | Suppress the lighting frame and mark the reading unavailable. |
| Fn power hotkey | Clear a now-incompatible fan selection without sending an extra speculative fan command. |
| Live RGB preset | Stop the previous effect before installing and starting the selected effect. |
| GPU switching | Ask for confirmation, record the pending selection on success and leave restart to the user. |

## Acer capture cross-check

The offline checker scans text files and decodes previously recorded replies. It does not replay commands. To run it locally, point it at a directory containing the original `dchu_log_*.txt` files.

```powershell
python scripts\check_captures.py "C:\path\to\captures"
```

The 12 supplied files included several processes. Only CC40 records contributed to the figures below. The archive excludes the original captures, runtime state, vendor DLL and capture utility.

- The checker decoded 1,525 status replies. It identified 321 sleeping-GPU markers and one unverified temperature byte.
- All 1,085 observed CC40 AppSettings reads returned 4096. All 910 writes returned 1.
- The November 15 session beginning at 23:56:11 shows Noiseless using group 4, key 9 set to 1 with key 5 cleared. Maximum used key 5 set to 1. The existing Turbo and Performance bytes are distinct. The recording does not establish the final EC behavior for Turbo combined with Maximum.
- Of 12 observed fan-table payloads, five exactly matched the built-in Entertainment table and three matched Performance. Four differed. They were excluded from the built-in curves.
- In the November 15 session beginning at 23:31:40, the GPU field reached raw 148 and returned to 42 in the next record. The cause is unknown. As a conservative display rule, zero and values with the high bit set are marked as unverified, displayed as raw values and excluded from charts and temperature lighting. This is a data quality check, not a thermal safety limit.

## Physical verification

Keep the original Acer software available. Verify ordinary telemetry and the saved profiles first. Compare the displayed mode after Fn-key changes and confirm fan behavior with the OEM controls. Check AC changes and a genuine sleep/resume cycle with automation enabled. Confirm that selecting a profile leaves the manual battery limit unchanged. Only test a MUX change if a real GPU mode switch is intended. No automated check in this project requires a reboot.
