# Where to make a change

Start with `src/nitro_tray.py`. The paths below are relative to `src/nitrozone/`.

| Component | Files | Responsibility |
| --- | --- | --- |
| Application | `core/controller.py`, `core/view.py` | Create the selected device, own the session and publish detached UI state. |
| Power and fan choices | `modes.py` | Three mode labels, supported fan settings and handling of legacy Turbo profiles. |
| Cooling | `core/cooling.py`, `backends/windows/cooling_state.py`, `backends/windows/cooling.py` | Separate live readings from saved preferences, decode captured combinations, verify serialized requests. |
| Diagnostics | `ui/pages/diagnostics.py`, `backends/windows/battery_info.py` | Show raw cooling evidence and request battery data from Windows on demand. |
| Device actions | `core/devices.py`, `core/graphics.py` | Charging, MUX, refresh and app settings. |
| Acer switches | `core/switches.py` | Read switch groups independently and check keyboard, camera and refresh saver changes. |
| Profiles | `core/profiles.py`, `storage/state.py` | Apply and edit profiles, validate settings, create a backup and atomically replace state. |
| Lighting | `core/lighting.py`, `core/light_commit.py` | Coordinate LED edits, serialize transitions, check the final frame and publish accepted changes. |
| Evidence | `../nitro_observe.py` | Standalone Windows observer. Uses only two fixed OEM read entry points in guided studies. |
| Device queue | `services/worker.py` | Serialize tasks, replace stale keyed work, deliver the latest frame and cancel pending writes on exit. |
| Automation | `services/background.py`, `services/power.py`, `services/resume.py`, `ui/resume.py` | Probe readiness, monitor power and keyboard state, handle Windows resume notifications. |
| Telemetry | `backends/windows/sensors.py`, `services/telemetry.py` | Decode OEM bytes and share fresh readings with the UI and FX. |
| Windows transport | `backends/windows/compat.py`, `protocol.py` | Restrict device access, resolve the DLL, encode packets and check return codes. |
| Hardware commands | `backends/windows/hardware.py`, `fade.py` | Profile writes, charge controls, device switches and timed lighting frames. |
| Windows features | `backends/windows/display.py`, `keyboard.py`, `startup.py`, `system.py`, `toast.py` | Platform-specific display, input, login, process management and notification code. |
| Simulation | `backends/demo.py`, `core/controller.py` | In-memory device, synthetic sensor readings and demo-only Nitro Wave preset. |
| Effects | `effects/engine.py`, `audio.py`, `colors.py` | Generate animation frames, WASAPI audio effects and color conversions. |
| Qt shell | `ui/window.py`, `ui/actions.py`, `ui/refresh.py`, `ui/tray.py` | Sidebar, activity log, window events, connection state, demo views and tray. |
| Overview | `ui/pages/overview.py`, `ui/components/telemetry.py` | Profiles, cooling and per-device temperature and fan history. |
| Lighting page | `ui/pages/lighting.py`, `ui/components/color_studio.py` | Choose presets, drive the preview, edit colors and switch effects. |
| AN516-74G1 layout | `models/an516_74g1.py`, `ui/components/keymap.py` | Key order, legends, starting zones, test colors and map validation. Change the map version if the order changes. |
| Calibration | `ui/pages/calibration.py`, `ui/components/zone_editor.py`, `core/calibration.py` | Edit the draft, send temporary zone patterns, restore lighting and commit the reviewed map. |
| Lid effects | `effects/lid.py`, `core/lid.py`, `effects/engine.py` | Compose the fifth color on existing Live FX frames. For Static, run one bounded timer on the hardware worker. |
| Keyboard rendering | `ui/components/keyboard.py`, `ui/components/key_legends.py`, `ui/components/key_symbols.py` | Shared hit targets and drawing geometry, cached key legends, vector symbols and the square lid. |
| Lighting sliders | `ui/components/stepped_slider.py`, `ui/components/brightness.py`, `ui/effect_controls.py` | Dot and label positions, pointer input, brightness levels and control availability. |
| Battery page | `ui/pages/battery.py` | Windows AC state and battery percentage, manual thresholds and AC automation. |
| System page | `ui/pages/system.py` | GPU transition confirmation, pending state, refresh rates, input and startup. |
| App icon and lid | `ui/brand.py` | Shared upright emblem for the header, lid and executable. The classic tray N uses `ui/icons.py` and `ui/theme.py`. Run `python scripts\make_icon.py` from the project root after changing it to refresh `assets/nitro.ico` for Windows builds. |
| Styling | `ui/stylesheet.py`, `ui/theme.py`, `ui/icons.py`, `ui/components/layout.py`, `ui/components/responsive.py`, `ui/components/controls.py` | Shared QSS, vector artwork, layout helpers, choices and toggles. |

Each page builds its own widgets and renders values from a detached controller snapshot. An explicit selection activates a dropdown. Rendering a snapshot cannot trigger a selection command. The shared GPU transition check in `core/graphics.py` is used on both sides of the queue. All hardware writes still go through the worker.

## Windows packaging and maintenance

| Component | Files | Responsibility |
| --- | --- | --- |
| Packaging | scripts/build_windows.py, scripts/collect_notices.py | Cache build dependencies, package the application, collect notices and inspect the payload. |
| Installer | installer/NitroZone.iss | Fixed install path, shortcuts, legacy migration, upgrade and uninstall prompts. |
| User data | storage/state.py, storage/lifecycle.py, storage/legacy.py | Upgrade backups, opt-in record and selective cleanup. |
| Windows integration | backends/windows/maintenance.py, backends/windows/startup.py | Verify the desktop account and manage the installed sign-in task. |
| First launch and updates | ui/first_run.py, services/updates.py, ui/pages/system.py | Confirm hardware access and check for stable releases on request. |
| Local checks | scripts/check_cleanup.py, scripts/measure_demo.py | Read uninstall leftovers or time a simulated session. |
| Windows release checks | scripts/test_installer.py, .github/workflows/release.yml | Exercise real Setup in a disposable job and optionally prepare a GitHub draft. |

## Adding a device action

1. Keep hardware logic in the backend. Extend the simulated device and write a failure case.
2. Implement the controller action on the worker. Treat a successful device command and a successful OEM shared-memory update as distinct outcomes.
3. Call `self.request(self.core.action, ...)` from the window. Use `self._notify()` in the controller to publish an updated view. Qt reads a detached state snapshot.
4. Run the headless suite and the Qt check. A passing simulator cannot certify a new BIOS command.

The short compatibility modules under `src/` keep the existing regression runner and hardware API usable. New implementation code belongs under `nitrozone/`.
