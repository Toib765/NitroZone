# NitroZone 3.1.0 validation

## Automated results

The original 17 safety tests and 12 regression tests are unchanged from the review. Seven regression cases failed on the unmodified 2.0.6 baseline. All 29 pass on 3.1.0. The 16 service tests cover queue ordering, cancellation, shared telemetry, sensor validity, power retry limits, configuration migration, fan synchronization, the simulator and recovery.

Eleven more tests cover duplicate GPU requests in both modes, repeated queued commands, unknown topology, a display change during confirmation, hardware rejection, simulated restart isolation, AC and battery readings, chart history and a separate versioned settings backup.

Seven lighting tests cover the effect controls, the lights-off state, legacy music aliases and simulated frames. Eleven additional calibration tests cover isolated white zones, cancel, timeout, shutdown, driver loss, save failures and map persistence. Eight lid tests cover effect speed, frame composition, failure handling, power transitions, idle wake, firmware conflicts and snapshots. The total is **82** tests.

The hidden PySide6 check exercises the actual window, all four pages, synthetic readings, chart toggles, profile renaming, RGB preset restoration, zone editing, threshold validation, a manual charge limit, refresh selection, both directions of the GPU switch, cancellation, demo restarts, read-only states and exit. It also sends synthetic Windows message structures to the resume filter. The automated environment used Python 3.12 on Linux. Real Windows notifications, firmware, administrator elevation, OEM software, audio loopback and the Windows build and installer still require testing.

## AN516-74G1 lighting and branding

The UI check clicks the five brightness stops, drags the handle, checks Home, End and both arrow keys, and toggles lighting off and on at level 2. It compares the slider with the simulated controller and verifies that the labels fit in the card when resized. It checks the title, version, sample-data indicator and window icon across a power-mode change.

The lighting checks cover all 102 key centers, the six row lengths, clear WASD keys, both halves of the tall number-pad keys, the right arrow below 1, and the square lid. They check mouse and keyboard selection, Ctrl-click groups, selective color updates, the Nitro Wave sample and consecutive simulated Live FX frames.

The checks exercise the labels, dots and keyboard controls on enabled effects, including 0.1× changes between sensitivity labels. They also verify disabled controls ignore edits and retain their settings. At each window size, label boxes must fit in the slider without overlaps. Runtime checks use offscreen Qt at standard and 125% scale, with font discovery disabled, and with the minimal plugin at 125%.

The four tray icons were rendered and compared with v3.0.1 at 16, 20, 24, 32 and 40 pixels. All matched. On Windows, confirm that the window and tray use the classic N in the active power color. The executable and app header use the upright amber emblem. The lid preview should keep the chosen color independently of the power mode. The layout follows the photographed AN516-74G1. RGB zone edges are visual estimates. To compare them on hardware, use a static color on one zone at a time and check where adjacent keys pick up light. The simulator cannot verify this.

## Zone and lid checks in 3.1.0

The Qt check performs a drag, undoes it, moves a WASD key to a different zone, applies the map, checks the key actually selects the new channel, cancels a second edit and restores the original mapping. It checks that a Spectrum lid changes color over a static keyboard, that the speed slider works and that the independent lid control pauses under firmware Wave. It also changes the lid color while Music EQ runs.

The supplied CC40 logs contain 38 accepted lighting packets with operation 0x2C. Four consecutive pairs in the same process and file differ only at bytes 0x21 through 0x23. These are the lid RGB fields in the existing transport. Static animation tests compare the complete 256-byte packets and verify that the remaining 253 bytes stay identical. Live FX substitutes the fifth color before the existing frame is sent. No extra firmware command is used.

A successful DLL return shows command acceptance. The recordings cannot establish how the physical LEDs look or prove an independent firmware animation engine. On the target laptop, confirm the white pattern for each zone, then compare Review colors. Check that Static + Spectrum leaves all four keyboard colors fixed. Check that Music EQ + Solid holds the lid color and that Cancel restores the previous effect.

## Narrow-window regression in 3.0.0

The Windows build report showed a missing Qt font directory followed by an assertion on page index 1. The 3.0.0 check reproduced this failure on Linux with system font discovery disabled. At 854 × 600 the Lighting page needed 918 logical pixels in a 679-pixel viewport, a 239-pixel overflow. With standard fonts the same layout passed.

The 3.1.0 test uses the native Qt platform on Windows with the demo window and activity log kept hidden. Other systems default to the offscreen platform. Set `QT_QPA_PLATFORM` explicitly to test a different backend. Layout checks cover all four pages, the expanded color editor, wider toggle controls and a narrow-to-wide-to-narrow resize. Failures report the affected page, overflow and font information. The UI keeps normal scroll bars so the check can detect overflow.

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
- In the November 15 session beginning at 23:31:40, the GPU field reached raw 148 and returned to 42 in the next record. The cause is unknown. As a conservative display rule, zero and values with the high bit set are marked as unverified, displayed as raw values and excluded from charts and temperature lighting. This rule filters unreliable data. It defines no thermal safety limit.

## Physical verification

Keep the original Acer software available. Verify ordinary telemetry and the saved profiles first. Compare the displayed mode after Fn-key changes and confirm fan behavior with the OEM controls. Check AC changes and a genuine sleep/resume cycle with automation enabled. Confirm that selecting a profile leaves the manual battery limit unchanged. Only test a MUX change if a real GPU mode switch is intended. No automated check in this project requires a reboot.
