"""Read Acer switches independently. Keyboard locks share one three-byte command."""

import nitroctl as n
from nitrozone.services.worker import on_worker

LOCK_NAMES = {"win_lock": "Win-Key Lock", "fn_lock": "Fn-Key Lock", "swap_win_fn": "Swap Win-Fn"}
_NAMES = {**LOCK_NAMES, "camera": "Camera", "quiet_hz": "Refresh Saver"}


def _read(h, key):
    """Return the entire group the associated write would affect."""
    try:
        if h and h.ready:
            if key in LOCK_NAMES:
                return n.get_kbd_locks(h)
            if key == "camera":
                return {"camera": n.get_camera(h)}
            return {"quiet_hz": n.get_quiet_refresh_saver(h)}
    except (n.AppSettingsError, OSError, IndexError, TypeError, ValueError) as exc:
        print(f"Could not read {_NAMES[key]} ({type(exc).__name__})")
    return dict.fromkeys(LOCK_NAMES) if key in LOCK_NAMES else {key: None}


def _write(h, key, values):
    if key in LOCK_NAMES:
        return n.set_kbd_locks(h, **values)
    if key == "camera":
        return n.set_camera(h, values[key])
    return n.set_quiet_refresh_saver(h, values[key])


class SwitchActions:
    def _read_switches(self):
        self.kbd_locks = _read(self.h, "fn_lock")
        self.camera_on = _read(self.h, "camera")["camera"]
        self.quiet_hz = _read(self.h, "quiet_hz")["quiet_hz"]

    @on_worker
    def refresh_switches(self):
        if self.h and self.h.ready and not (self._startup_pending or self._wake_pending):
            self._read_switches()
            self._notify()

    def _change_switch(self, key, target):
        if key not in _NAMES or (target is not None and type(target) is not bool):
            return False
        if self._startup_pending or self._wake_pending or self.stop_evt.is_set():
            self._notify()
            return False
        # Qt supplies the requested state. A second click or an Acer hotkey can
        # have changed the switch since Qt last drew it. Never toggle blindly.
        with n.LOCK:
            current = _read(self.h, key)
            ok = all(value is not None for value in current.values())
            if ok and target is None:
                target = not current[key]
            changed = ok and current[key] != target
            if changed:
                desired = {**current, key: target}
                try:
                    accepted = not self.stop_evt.is_set() and _write(self.h, key, desired)
                except (n.AppSettingsError, OSError):
                    accepted = False
                # This only checks the shared settings. The OEM provides no
                # independent physical switch readback here. Never retry a write.
                current = _read(self.h, key)
                ok = accepted and current == desired
        if key in LOCK_NAMES:
            self.kbd_locks = current
        elif key == "camera":
            self.camera_on = current[key]
        else:
            self.quiet_hz = current[key]
        if not ok:
            self.toast.show(f"{_NAMES[key]} unconfirmed", "Check the switch in Acer.", "#ff2a6d")
        elif changed and key != "quiet_hz":
            if key == "camera":
                accent = "#22c55e" if target else "#ff2a6d"
            else:
                accent = "#f59e0b" if target else "#94a3b8"
            self.toast.show(f"{_NAMES[key]}: {'ON' if target else 'OFF'}", "Acer settings updated", accent)
        self._notify()
        return ok

    @on_worker
    def toggle_kbd_lock(self, key, target=None):
        return key in LOCK_NAMES and self._change_switch(key, target)

    @on_worker
    def toggle_camera(self, target=None):
        return self._change_switch("camera", target)
