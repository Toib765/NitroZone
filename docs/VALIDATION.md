# NitroZone 3.1.5-rc.2 validation

## Device-free checks

Run `python -m unittest discover -s tests -b` and `python scripts/check_demo.py` from the source root. The tests cover three-mode selection, saved profile migration, cooling readback, offline observer comparisons and battery reports. The device-free checks exercise the command paths with simulated hardware.

| Test | Expected outcome |
| --- | --- |
| Upgrade or reinstall | Follow the [Windows checklist](WINDOWS-RC.md). Confirm retention of profile bytes and test the two uninstall options separately. |
| Check for updates | Only offer a newer stable release with nonempty, uploaded Windows installer and SHA-256 assets. Handle timeouts and unavailable GitHub results. |
| Switch away from Lighting | Stop UI preview events while retaining the last live frame for display and restoration. |
| Poll with lid animation | At most one shared keyboard check on a dashboard tick. Check for 120 background ticks per simulated minute. |
| Choose Performance twice with Maximum fans | Overview and tray preserve Maximum. No extra device or shared settings writes. |
| Unplug or plug in during sleep | Two fresh matching source samples precede the new automatic rule. Skip the previous cooling profile. |
| Source keeps changing during wake | After five inconclusive source samples, skip saved cooling. Wait for stable readings before switching. |
| Wake during a zone test | Discard test colors and request one lighting restore after the driver responds. |
| Fn Lock changed outside the app | Changing Windows key lock keeps the current Fn and swap values. Bad input blocks the entire switch command. |
| Missing switch reading | Other switches and charging still load. Reopening the page retries the read. |
| Minimize and restore | A simulated minute yields 30 foreground or 12 background status reads with effects off. Temperature RGB still gets 60. Restore requests fresh data. |
| Reject Wave from Static | The controller and the selector stay on Static. No save or shared settings change. |
| Reject Nitro Red from Pure White | Pure White stays active. No success notification. |
| Reject an intermediate or final fade frame | No success callback. A superseded callback cannot overwrite the next choice. |
| Accept an LED frame and fail OEM sync | Show the partial result. Keep the last saved state. The physical light may already have changed. |
| Request 60–75 while the demo device still reports 70–80 | One request and one read, then show the reported 70–80 window and flag a mismatch. |
| Read failure or zero-filled reply | Show Unconfirmed. A manual refresh issues a read. |
| Saved Turbo with any fan choice | Block restoration, including startup and resume. Do not send a command or guess the intended mode. |
| Repair a Turbo profile | Cancel leaves the profile alone. Confirm saves the selected mode with Automatic, keeps lighting, and sends no hardware command. |
| Performance | Show Turbo fan disabled under fans. Keep the Maximum option separate. Check the tray and AC and battery lists for three power modes. |
| Acer or hotkey change | Update the UI and tray from the current reading. Preserve saved choices. Skip the old cooling setting on resume after an external change. |
| Turbo fan active | Show a checked, disabled fan item. Block cooling changes. Leave Acer available to return to Automatic. |
| Wrong, stale or missing reply | Retry only valid status reads while waiting. Stop on driver loss. No automatic resend of a possibly accepted request. |
| Custom rejected | Only attempt Auto if the driver still reports Custom under the same mode. Verify recovery separately. |
| Battery report | Simulated values in demo. Unavailable for missing cycle counts or unusable capacity data. No charge command. |
| Observer | Check the exact model, skip unavailable stages, stop on missing status or AC loss during a cooling study, and exclude ambiguous comparisons. |

The hidden Qt check covers five pages, rejected selections, charge refresh, tray state, keyboard and lid controls, saved presets, layout changes, GPU switching and exit. Python and offscreen Qt tests cannot certify a Windows installation, OEM library loading, hardware response, audio, native notifications or sleep/resume. Run the [Windows checks](WINDOWS-EVIDENCE.md) before publishing.

## AN516-74G1 lighting and branding

The UI check clicks the five brightness stops, drags the handle, checks Home, End and both arrow keys, and toggles lighting off and on at level 2. It compares the slider with the simulated controller and verifies that the labels fit in the card when resized. It checks the title, version, sample-data indicator and window icon across a power-mode change.

The lighting checks cover all 102 key centers, the six row lengths, clear WASD keys, both halves of the tall number-pad keys, the right arrow below 1, and the square lid. They check mouse and keyboard selection, Ctrl-click groups, selective color updates, the Nitro Wave sample and consecutive simulated Live FX frames.

The checks exercise the labels, dots and keyboard controls on enabled effects, including 0.1× changes between sensitivity labels. They also verify disabled controls ignore edits and retain their settings. At each window size, label boxes must fit in the slider without overlaps. Runtime checks use offscreen Qt at standard and 125% scale, with font discovery disabled, and with the minimal plugin at 125%.

The three power choices use green, cyan and amber tray icons. On Windows, confirm that the window and tray use the classic N in the active power color. The executable and app header use the upright amber emblem. The lid preview should keep the chosen color independently of the power mode. The layout follows the photographed AN516-74G1. RGB zone edges are visual estimates. To compare them on hardware, use a static color on one zone at a time and check where adjacent keys pick up light. The simulator cannot verify this.

## Zone and lid checks in 3.1.0

The Qt check performs a drag, undoes it, moves a WASD key to a different zone, applies the map, checks the key actually selects the new channel, cancels a second edit and restores the original mapping. It checks that a Spectrum lid changes color over a static keyboard, that the speed slider works and that the independent lid control pauses under firmware Wave. It also changes the lid color while Music EQ runs.

The supplied CC40 logs contain 38 accepted lighting packets with operation 0x2C. Four consecutive pairs in the same process and file differ only at bytes 0x21 through 0x23. These are the lid RGB fields in the existing transport. Static animation tests compare the complete 256-byte packets and verify that the remaining 253 bytes stay identical. Live FX substitutes the fifth color before the existing frame is sent. No extra firmware command is used.

A successful DLL return shows command acceptance. The recordings cannot establish how the physical LEDs look or prove an independent firmware animation engine. On the target laptop, confirm the white pattern for each zone, then compare Review colors. Check that Static + Spectrum leaves all four keyboard colors fixed. Check that Music EQ + Solid holds the lid color and that Cancel restores the previous effect.

## Narrow-window regression in 3.0.0

The Windows build report showed a missing Qt font directory followed by an assertion on page index 1. The 3.0.0 check reproduced this failure on Linux with system font discovery disabled. At 854 × 600 the Lighting page needed 918 logical pixels in a 679-pixel viewport, a 239-pixel overflow. With standard fonts the same layout passed.

The UI test uses the native Qt platform on Windows with the demo window and activity log kept hidden. Other systems default to the offscreen platform. Set `QT_QPA_PLATFORM` explicitly to test a different backend. Layout checks cover all five pages, the expanded color editor, wider toggle controls and a narrow-to-wide-to-narrow resize. Failures report the affected page, overflow and font information. The UI keeps normal scroll bars so the check can detect overflow.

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
- The November 15 session beginning at 23:56:11 shows Noiseless using group 4, key 9 set to 1 with key 5 cleared. Maximum used key 5 set to 1. A captured sequence containing `0x42` was previously interpreted as a fourth power mode. Acer shows three power modes and a separate Turbo fan choice. The unlabeled capture alone cannot establish the meaning of the command. This version omits that write.
- Of 12 observed fan-table payloads, five exactly matched the built-in Entertainment table and three matched Performance. Four differed. They were excluded from the built-in curves.
- In the November 15 session beginning at 23:31:40, the GPU field reached raw 148 and returned to 42 in the next record. The cause is unknown. As a conservative display rule, zero and values with the high bit set are marked as unverified, displayed as raw values and excluded from charts and temperature lighting. This rule filters unreliable data. It defines no thermal safety limit.

## Recorded cooling comparisons

On the supplied AN516-74G1 report (BIOS V1.06, OEM DLL 1.0.0.1), the decoder matched 45 of 45 requested labels across nine windows. This was one operator-guided run. Five readings of a single selection do not constitute five independent activations. The guided report covered the three Automatic settings, Turbo fan and Maximum. Three later reports added 45 matched readings across Turbo fan, Custom and Noiseless with a return to Automatic in each run. See the [Windows evidence guide](WINDOWS-EVIDENCE.md).

Across the 12 historical files, status 0x20 appeared 30 times. In one session the adjacent changes were 0x04 → 0x20 and 0x20 → 0x10. These transitions alone cannot establish a reliable command to return to Automatic. See [the evidence guide](WINDOWS-EVIDENCE.md) for the table, limits and offline checks.

## Physical verification

Keep the original Acer software available. Verify ordinary telemetry and the saved profiles first. Compare the displayed mode after Fn-key changes and confirm fan behavior with the OEM controls. Check AC changes and a genuine sleep/resume cycle with automation enabled. Confirm that selecting a profile leaves the manual battery limit unchanged. Only test a MUX change if a real GPU mode switch is intended. No automated check in this project requires a reboot.
