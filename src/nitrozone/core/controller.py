"""Composition root for the real and simulated NitroZone controllers."""

import sys
import threading

import nitroctl as n
from nitrozone.version import VERSION
from nitrozone.backends.demo import DemoDevice, DemoKeyboard, DemoToast
from nitrozone.services.log import LogCapture
from nitrozone.services.worker import HardwareWorker, on_worker
from nitrozone.services.telemetry import Telemetry
from nitrozone.services.background import BackgroundMixin
from nitrozone.storage.state import load_with_backup
from .cooling import CoolingActions
from .devices import DeviceActions
from .switches import SwitchActions, LOCK_NAMES
from .lighting import LightingMixin
from .calibration import CalibrationMixin
from .lid import LidMixin
from .profiles import ProfilesMixin
from .view import ViewState, charge_window


class NitroCore(
    CoolingActions, DeviceActions, SwitchActions, LightingMixin, LidMixin, CalibrationMixin, ProfilesMixin, BackgroundMixin
):
    def __init__(self, dll_path, bridge, start_hidden=False, *, demo=False):
        self.demo = demo
        self.dll_path = dll_path
        self.bridge = bridge
        self.start_hidden = start_hidden
        self.window_visible = not start_hidden
        self.preview_enabled = True  # Qt narrows this to the Lighting page.
        self.quitting = self._stopped = False
        self.stop_evt = threading.Event()
        self.connection_error = ""
        self._hardware_applied = False
        self.fx = self.h = None
        self.store = n.default_state() if demo else load_with_backup(version=VERSION, strict=True)
        self.logger = LogCapture(bridge)
        self._stdout = sys.stdout
        sys.stdout = self.logger
        self._save_pending = self._led_pending = False
        self._idle_dimmed = self._fading = False
        self._startup_pending = False
        self._wake_pending = False
        self._probe_count = 0
        self.history = []
        self.charge_state = None
        self.pending_mux = None
        self.kbd_locks = dict.fromkeys(LOCK_NAMES)
        self.camera_on = self.quiet_hz = None
        self.fx_status = "Hardware: Static"
        self._last_led_sent = self._current_led_state()
        self.telemetry = Telemetry(lambda: n.status(self.h))
        self.worker = HardwareWorker(self._worker_error)
        try:
            self.worker.call(self._open_device)
            self.view = ViewState(self)
        except Exception:
            self.worker.close()
            sys.stdout = self._stdout
            raise

    def _open_device(self):
        if self.demo:
            self.h = DemoDevice()
            self._read_switches()
            self.cooling = n.status(self.h)["cooling"]
            # A four-color reference for comparing the AN516-74G1 preview
            # against the physical deck. Only the in-memory demo gets this preset.
            self.store["rgb_presets"]["Nitro Wave"] = n.default_led(
                zones=["0ef6a1", "159bff", "ffbaaa", "ff4cd7"], logo="00d4ff", effect="wave", speed=2
            )
            self.store["rgb_preset_order"].append("Nitro Wave")
            self.device_labels = ("Acer Nitro  AN516-74G1", "Core i5-14450HX", "GeForce RTX 5050")
            self.store["settings"]["block_cc"] = False
            self.toast = DemoToast()
            self.kbd_mon = DemoKeyboard()
            self.autostart_on = False
            self.gpu_mux = "mshybrid"
            self.cur_hz, self.avail_hz = 165, [60, 165]
            print("DEMO • simulated readings and controls • no device access or saved changes")
            return
        from nitrozone.backends.windows.toast import ToastManager

        from nitrozone.backends.windows.display import device_labels

        self.device_labels = device_labels()
        self.toast = ToastManager()
        self.toast.enabled = bool(self.store["settings"].get("toast_osd", True))
        self.autostart_on = n.is_autostart_enabled()
        self.gpu_mux = n.detect_gpu_mux()
        self.cur_hz, self.avail_hz = n.get_display_refresh_info()
        self.kbd_mon = n.LaptopKeyboardMonitor(on_activity=self._on_laptop_kbd_activity)
        try:
            self.h = n.Dchu(self.dll_path)
            print(f"NitroZone v{VERSION} connected to {self.dll_path}")
        except Exception as exc:
            self.connection_error = str(exc)
            print("Hardware unavailable:", exc)

    def _worker_error(self, exc):
        print(f"Controller error ({type(exc).__name__}): {exc}")
        if not self._stopped:
            self.bridge.notice.emit("NitroZone", str(exc))

    def _notify(self):
        if hasattr(self, "worker"):
            self._sync_lid_timer()
            self.view = ViewState(self)
        self.bridge.state_changed.emit()

    def post(self, fn, *args, key=None, **kwargs):
        """Qt commands are asynchronous, including failures and status updates."""

        def execute():
            if self.stop_evt.is_set():
                return
            # A queued cooling command can itself probe and re-enable the
            # transport. Keep stale UI clicks out of the wake sequence.
            if self._wake_pending and fn in (self.set_power_mode, self.set_fan_mode, self.apply_global_profile):
                return False
            if self.calibration_id and fn not in (self.test_zone, self.finish_calibration, self.resume):
                return False
            result = fn(*args, **kwargs)
            if isinstance(result, tuple) and not result[0] and result[1]:
                self.bridge.notice.emit("NitroZone", result[1])
            return result

        return self.worker.submit(execute, key=key)

    def _ls(self):
        return self.store["last_state"]

    def _led(self):
        return self._ls()["led"]

    def preferred_charge_window(self):
        return charge_window(self.store)

    def _current_led_state(self):
        led = self._led()
        return {
            "zones": list(led["zones"]),
            "logo": led["logo"],
            "level": int(led["brightness"]) if led.get("on", True) else 0,
        }

    def schedule_save(self):
        if not self.demo and not self._stopped:
            self._save_pending = True
            self.worker.submit(self._commit_save, delay=0.45, key="save")

    @on_worker
    def _commit_save(self):
        if self.demo:
            return
        self.worker.cancel("save")
        self._save_pending = True
        # All store mutations and snapshot saves run on this one worker.
        n.save_state(self.store)
        self._save_pending = False

    def _on_laptop_kbd_activity(self):
        if self._idle_dimmed and not self._stopped:
            self.worker.submit(self._wake_from_idle_dim, key="keyboard-wake")

    def _wake_from_idle_dim(self):
        if not self._idle_dimmed:
            return
        self._idle_dimmed = False
        if not self.h or not self._led().get("on", True):
            return
        if self.fx:
            self.fx.idle_dimmed = False
            self.h.reset_fx_cache()
        if self._led().get("fx_mode", "off") == "off":
            self._apply_hw_led(fade=True, update_appset=False)
            self._sync_lid_timer()

    def _finish(self):
        self._end_fade()
        try:
            if self.calibration_id:
                self.finish_calibration(self.calibration_id)
            elif self._lid_queued and self.h and self.h.ready and not self._idle_dimmed:
                self._restore_base_light()
        except Exception as exc:
            print("Could not restore lighting at exit", exc)
        if self.fx:
            self.fx.stop()
        try:
            if self._save_pending:
                self._commit_save()
        except Exception as exc:
            print("Final save failed:", exc)
        finally:
            self.kbd_mon.stop()
            self.toast.stop()

    def stop(self):
        if self._stopped:
            return
        self._stopped = self.quitting = True
        self.stop_evt.set()
        if not self.worker.close(self._finish):
            print("Timed out waiting for a hardware call to finish", file=sys.stderr)
        supervisor = getattr(self, "_supervisor", None)
        if supervisor and supervisor.is_alive():
            supervisor.join(timeout=1)
        if sys.stdout is self.logger:
            sys.stdout = self._stdout
