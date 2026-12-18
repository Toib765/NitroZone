# Where to make a change

Start with `src/nitro_tray.py`. The paths below are relative to `src/nitrozone/`.

| Component | Files | Responsibility |
| --- | --- | --- |
| Application | `core/controller.py`, `core/view.py` | Create the selected device, own the session and publish detached UI state. |
| Device actions | `core/devices.py` | Power, fans, charging, MUX, refresh, keyboard, camera and app settings. |
| Profiles | `core/profiles.py`, `storage/state.py` | Apply and edit profiles, validate settings, create a backup and atomically replace state. |
| Lighting | `core/lighting.py` | Coordinate LED edits, presets, dimming and Live FX. |
| Device queue | `services/worker.py` | Serialize tasks, replace stale keyed work, deliver the latest frame and cancel pending writes on exit. |
| Automation | `services/background.py`, `services/power.py`, `ui/resume.py` | Probe readiness, monitor power and keyboard state, handle Windows resume notifications. |
| Telemetry | `backends/windows/sensors.py`, `services/telemetry.py` | Decode OEM bytes and share fresh readings with the UI and FX. |
| Windows transport | `backends/windows/compat.py`, `protocol.py` | Restrict device access, resolve the DLL, encode packets and check return codes. |
| Hardware commands | `backends/windows/cooling.py`, `hardware.py`, `fade.py` | Fan transactions, profile writes, charge controls, device switches and timed lighting frames. |
| Windows features | `backends/windows/display.py`, `keyboard.py`, `startup.py`, `system.py`, `toast.py` | Platform-specific display, input, login, process management and notification code. |
| Simulation | `backends/demo.py` | In-memory device and changing synthetic sensor readings. |
| Effects | `effects/engine.py`, `audio.py`, `colors.py` | Generate animation frames, WASAPI audio effects and color conversions. |
| Qt interface | `ui/window.py`, `ui/pages/`, `ui/actions.py`, `ui/refresh.py`, `ui/tray.py` | Window shell, pages, interactions, UI updates and tray menu. |
| Styling | `ui/stylesheet.py`, `ui/theme.py`, `ui/components/` | QSS, shared colors, tray icons, color picker, keyboard zone tiles, switches and charts. |

## Adding a device action

1. Keep hardware logic in the backend. Extend the simulated device and write a failure case.
2. Implement the controller action on the worker. Treat a successful device command and a successful OEM shared-memory update as distinct outcomes.
3. Call `self.request(self.core.action, ...)` from the window. Use `self._notify()` in the controller to publish an updated view. Qt reads a detached state snapshot.
4. Run the headless suite and the Qt check. A passing simulator cannot certify a new BIOS command.

The short compatibility modules under `src/` keep the existing regression runner and hardware API usable. New implementation code belongs under `nitrozone/`.
