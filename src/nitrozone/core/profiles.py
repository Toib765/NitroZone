"""NitroCore ProfilesMixin component."""

import json
from nitrozone.services.worker import on_worker


import nitroctl as n
from nitrozone import modes as w


class ProfilesMixin:
    @on_worker
    def apply_global_profile(self, name):
        prof = self.store["profiles"].get(name)
        if not prof:
            return
        if not self.h:
            self.toast.show("Profile unavailable", "BIOS driver not connected", "#ff2a6d")
            return
        snap = n._sanitize_snapshot(prof)
        self._reset_idle_for_manual_led()
        self._cancel_led_commit()
        n.cancel_fade()
        self._end_fade()
        if self.fx:
            self.fx.set_mode("off")
        if not n.apply_snapshot(self.h, snap, wait=False, stop_event=self.stop_evt, on_cooling=self._remember_cooling):
            self._lid_failed = True
            self.fx_status = "Profile failed. Live FX paused"
            self.toast.show(f"Profile failed: {name}", "Check device status", "#ff2a6d")
            self._notify()
            return
        self._hardware_applied = True
        self._lid_failed = False
        self.store["active_profile"] = name
        self.store["last_state"] = snap
        self._last_led_sent = self._current_led_state()
        led = self._led()
        fx_m = led.get("fx_mode", "off")
        if led.get("on", True) and fx_m != "off":
            self.set_live_fx(fx_m, notify=False)
        else:
            self.fx_status = "LEDs Off" if not led["on"] else f"Hardware: {led['effect'].title()}"
        _, acc, _, _ = w.MODE_META[snap["mode"]]
        self.toast.show(f"Profile: {name}", f"{snap['mode'].title()} • Fan {snap['fan'].title()}", acc)
        self.schedule_save()
        self._notify()

    @on_worker
    def save_global_profile(self):
        name = self.store.get("active_profile") or self.store["profile_order"][0]
        self.store["active_profile"] = name
        snap = json.loads(json.dumps(self._ls()))
        snap.pop("charge", None)
        self.store["profiles"][name] = snap
        self._commit_save()
        self.toast.show(f"Saved: {name}", "Global profile updated", "#00d4ff")
        self._notify()

    @on_worker
    def rename_global_profile(self, new_name):
        old = self.store.get("active_profile") or self.store["profile_order"][0]
        new_name = (new_name or "").strip()[:16]
        if not new_name or new_name == old or new_name in self.store["profiles"]:
            return False
        self.store["profiles"][new_name] = self.store["profiles"].pop(old)
        idx = self.store["profile_order"].index(old)
        self.store["profile_order"][idx] = new_name
        self.store["active_profile"] = new_name
        self._commit_save()
        self._notify()
        return True

    @on_worker
    def apply_rgb_preset(self, name):
        preset = self.store["rgb_presets"].get(name)
        if not preset:
            return
        self._reset_idle_for_manual_led()
        self._stop_fx_only()
        self.store["active_rgb_preset"] = name
        self._ls()["led"] = json.loads(json.dumps(preset))
        led = self._led()
        if not led.get("on", True):
            self._apply_hw_led(fade=True)
        elif led.get("fx_mode", "off") != "off":
            self.set_live_fx(led["fx_mode"], notify=False)
        else:
            self._apply_hw_led(fade=True)
        acc = "#" + led["logo"].lstrip("#")
        self.toast.show(f"RGB Preset: {name}", f"{led.get('effect', 'static').title()} lighting applied", acc)
        self.schedule_save()
        self._notify()

    @on_worker
    def save_rgb_preset(self):
        name = self.store.get("active_rgb_preset") or self.store["rgb_preset_order"][0]
        self.store["active_rgb_preset"] = name
        self.store["rgb_presets"][name] = json.loads(json.dumps(self._led()))
        self._commit_save()
        self.toast.show(f"RGB Saved: {name}", "Lighting preset updated", "#00d4ff")
        self._notify()

    @on_worker
    def new_rgb_preset(self, name):
        name = (name or "").strip()[:16]
        if not name or name in self.store["rgb_presets"] or len(self.store["rgb_preset_order"]) >= 6:
            return False
        self.store["rgb_preset_order"].append(name)
        self.store["rgb_presets"][name] = json.loads(json.dumps(self._led()))
        self.store["active_rgb_preset"] = name
        self._commit_save()
        self._notify()
        return True

    @on_worker
    def rename_rgb_preset(self, new_name):
        old = self.store.get("active_rgb_preset")
        new_name = (new_name or "").strip()[:16]
        if not old or not new_name or new_name == old or new_name in self.store["rgb_presets"]:
            return False
        self.store["rgb_presets"][new_name] = self.store["rgb_presets"].pop(old)
        idx = self.store["rgb_preset_order"].index(old)
        self.store["rgb_preset_order"][idx] = new_name
        self.store["active_rgb_preset"] = new_name
        self._commit_save()
        self._notify()
        return True

    @on_worker
    def delete_rgb_preset(self):
        cur = self.store.get("active_rgb_preset")
        if len(self.store["rgb_preset_order"]) <= 1 or cur not in self.store["rgb_presets"]:
            return False
        self.store["rgb_presets"].pop(cur)
        self.store["rgb_preset_order"].remove(cur)
        self.store["active_rgb_preset"] = self.store["rgb_preset_order"][0]
        self._commit_save()
        self._notify()
        return True
