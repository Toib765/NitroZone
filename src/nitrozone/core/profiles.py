"""NitroCore ProfilesMixin component."""

import json

import nitroctl as n
from nitrozone import modes as w
from nitrozone.services.worker import on_worker


class ProfilesMixin:
    def _check_edit(self):
        if getattr(self, "_fading", False) or getattr(self, "_led_pending", False):
            self.bridge.notice.emit("Lighting", "Let the lighting change finish before editing saved presets.")
            return False
        return True

    @on_worker
    def apply_global_profile(self, name):
        prof = self.store["profiles"].get(name)
        if not prof:
            return
        if not self.h:
            self.toast.show("Profile unavailable", "BIOS driver not connected", "#ff2a6d")
            return
        snap = n._sanitize_snapshot(prof)
        if w.needs_review(snap["mode"], snap["fan"]):
            self._notify()
            return False, w.LEGACY_NOTE
        self._reset_idle_for_manual_led()
        self._end_fade()
        if self.fx:
            self.fx.set_mode("off")
        if not n.apply_snapshot(
            self.h, snap, wait=False, stop_event=self.stop_evt, on_result=self._snapshot_result
        ):
            self.external_cooling = True
            self._lid_failed = True
            self.fx_status = "Profile failed. Live FX paused"
            self.toast.show(f"Profile failed: {name}", "Check device status", "#ff2a6d")
            self._notify()
            return
        self._hardware_applied = True
        self._lid_failed = False
        self.store["last_state"] = snap
        self._last_led_sent = self._current_led_state()
        led = self._led()
        fx_m = led.get("fx_mode", "off")
        if led.get("on", True) and fx_m != "off":
            # The static packet succeeded. Only mark the live mode after its sync succeeds.
            led["fx_mode"] = "off"
            if not self.set_live_fx(fx_m, notify=False):
                self.toast.show("Profile incomplete", "Live FX did not start", "#ff2a6d")
                self.schedule_save()
                self._notify()
                return False
        else:
            self.fx_status = "LEDs Off" if not led["on"] else f"Hardware: {led['effect'].title()}"
        self.store["active_profile"] = name
        _, acc, _, _ = w.MODE_META[snap["mode"]]
        self.toast.show(f"Profile: {name}", f"{snap['mode'].title()} • Fan {snap['fan'].title()}", acc)
        self.schedule_save()
        self._notify()

    @on_worker
    def save_global_profile(self):
        if not self._check_edit():
            return False
        if w.needs_review(self._ls().get("mode"), self._ls().get("fan")):
            return False, w.LEGACY_NOTE
        if not self.h or self._startup_pending or self._wake_pending:
            return False, "Wait for a fresh cooling reading."
        self.refresh_cooling()
        if not self.cooling.confirmed or self.cooling.fan == "turbo_fan":
            return False, "Choose a confirmed, writable fan setting first."
        if self.external_cooling and self.cooling.fan == "custom":
            return False, "An external Custom curve cannot be copied. Choose a built-in setting first."
        name = self.store.get("active_profile") or self.store["profile_order"][0]
        self.store["active_profile"] = name
        snap = json.loads(json.dumps(self._ls()))
        snap.update(mode=self.cooling.mode, fan=self.cooling.fan)
        snap.pop("charge", None)
        self.store["profiles"][name] = snap
        self._commit_save()
        self.toast.show(f"Saved: {name}", "Global profile updated", "#00d4ff")
        self._notify()

    @on_worker
    def repair_turbo_profile(self, name, mode):
        """Only edit the stored copy. Applying a profile is a separate action."""
        prof = self.store["profiles"].get(name)
        if not prof or mode not in n.ALL_MODES or not w.needs_review(prof.get("mode"), prof.get("fan")):
            return False, "Choose a saved Turbo profile and a valid power mode."
        self.store["profiles"][name] = {**prof, "mode": mode, "fan": "auto"}
        try:
            self._commit_save()
        except OSError:
            self.store["profiles"][name] = prof
            raise
        self._notify()
        return True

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
        target = json.loads(json.dumps(preset))
        if target["on"] and target["fx_mode"] != "off":
            # The engine starts asynchronously. Only report selection, never a verified frame.
            if not self.set_live_fx(target["fx_mode"], notify=False, target=target):
                return False
            self._ls()["led"] = target
            self.store["active_rgb_preset"] = name
            self.toast.show(f"RGB Preset: {name}", "Live FX selected", "#" + target["logo"])
            self.schedule_save()
            self._notify()
            return True
        return self._send_light(target, fade=True, preset=name)

    @on_worker
    def save_rgb_preset(self):
        if not self._check_edit():
            return False
        name = self.store.get("active_rgb_preset") or self.store["rgb_preset_order"][0]
        self.store["active_rgb_preset"] = name
        self.store["rgb_presets"][name] = json.loads(json.dumps(self._led()))
        self._commit_save()
        self.toast.show(f"RGB Saved: {name}", "Lighting preset updated", "#00d4ff")
        self._notify()

    @on_worker
    def new_rgb_preset(self, name):
        if not self._check_edit():
            return False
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
        if not self._check_edit():
            return False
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
        if not self._check_edit():
            return False
        cur = self.store.get("active_rgb_preset")
        if len(self.store["rgb_preset_order"]) <= 1 or cur not in self.store["rgb_presets"]:
            return False
        self.store["rgb_presets"].pop(cur)
        self.store["rgb_preset_order"].remove(cur)
        self.store["active_rgb_preset"] = self.store["rgb_preset_order"][0]
        self._commit_save()
        self._notify()
        return True
