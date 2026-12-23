"""NitroCore LightingMixin component."""

import nitroctl as n
from nitrozone.services.worker import on_worker

from .light_commit import LightCommitMixin


class LightingMixin(LightCommitMixin):
    def _ensure_fx(self):
        if self.fx:
            return True
        if not self.h:
            return False
        try:
            from nitrozone.effects import engine as nitro_fx

            self.fx = nitro_fx.FxController(
                self.h,
                worker=self.worker,
                temperature=self.telemetry.latest,
                demo=self.demo,
                on_preview=self._on_fx_preview,
                on_status=self._on_fx_status,
                on_fn_sync=self._on_fx_fn_sync,
                compose_frame=self._compose_live,
            )
            led = self._led()
            self.fx.brightness = int(led.get("brightness", 4))
            self.fx.white_balance = bool(led.get("white_balance", True))
            self.fx.sens = float(led.get("sens", 1.5))
            self.fx.fps = int(led.get("fx_fps", 10))
            return True
        except Exception as e:
            print("Live FX load error:", e)
            return False

    def _on_fx_preview(self, z1, z2, z3, z4, logo):
        if self.fx and self.fx.mode != "off":
            self._last_live_frame = (self.fx._generation, (z1, z2, z3, z4, logo))
        if not self.window_visible or not self.preview_enabled or self.calibration_id:
            return
        cols = [f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}" for c in (z1, z2, z3, z4, logo)]
        self.bridge.fx_preview.emit(cols)

    def replay_preview(self):
        """A steady live effect can go many frames without a new device write."""
        frame = self._last_live_frame
        if frame and self.fx and self.fx.mode != "off" and frame[0] == self.fx._generation:
            if not self._idle_dimmed and self._led()["on"] and not self.fx.paused_by_fn:
                self._on_fx_preview(*frame[1])

    def _on_fx_status(self, txt):
        if not self.worker.owns_thread():
            self.worker.submit(self._on_fx_status, txt, key="fx-status")
            return
        if self._lid_failed or self._fading or self._led().get("fx_mode", "off") == "off":
            return
        self.fx_status = txt
        self.bridge.fx_status.emit(txt)

    def _on_fx_fn_sync(self, hw_on, hw_br):
        led = self._led()
        led["on"] = bool(hw_on)
        if 1 <= hw_br <= 4:
            led["brightness"] = int(hw_br)
        self.toast.show(
            f"LEDs: {'ON' if hw_on else 'OFF'}",
            f"Brightness {led['brightness']}/4 (external)",
            "#00d4ff" if hw_on else "#94a3b8",
        )
        self.schedule_save()
        self._notify()

    def _reset_idle_for_manual_led(self):
        self._idle_dimmed = False
        self.kbd_mon.touch()
        if self.fx:
            self.fx.idle_dimmed = False

    @on_worker
    def set_led_colors(self, zones, logo, smooth=False, lid_only=False):
        self._reset_idle_for_manual_led()
        led = self._edit_light()
        was_on = led["on"]
        if lid_only:
            if led.get("lid_mode") in ("off", "spectrum") or (
                led["fx_mode"] != "off" and led.get("lid_mode", "follow") == "follow"
            ):
                led["lid_mode"] = "solid"
            if led["fx_mode"] != "off" and was_on:
                led["logo"] = logo.lstrip("#").lower()
                self._ls()["led"] = led
                self.schedule_save()
                self._notify()
                return
            zones = led["zones"]
        led.update(
            zones=[c.lstrip("#").lower() for c in zones],
            logo=logo.lstrip("#").lower(),
            on=True,
            brightness=led["brightness"] or 4,
            fx_mode="off",
        )
        # The first frame after power-on must sync the OEM on flag immediately.
        return self._send_light(led, fade=smooth, preview=not smooth and was_on)

    @on_worker
    def set_hw_effect(self, eff):
        self._reset_idle_for_manual_led()
        led = self._edit_light()
        led.update(effect=eff, on=True, brightness=led["brightness"] or 4, fx_mode="off")
        return self._send_light(led, fade=eff == "static")

    @on_worker
    def set_live_fx(self, mode, notify=False, *, target=None):
        self._reset_idle_for_manual_led()
        led = target if target is not None else self._edit_light()
        if mode == "off":
            led["fx_mode"] = "off"
            toast = ("Live FX Stopped", f"Restored {led['effect'].title()}", "#00d4ff")
            return self._send_light(led, fade=True, toast=toast if notify else None)
        self._end_fade()
        if not self.h or not self.h.ready or not self._ensure_fx():
            return self._lighting_failed("Live FX unavailable")
        brightness = int(led["brightness"]) or 4
        try:
            ok = n.write_appsettings(self.h, (2, 80, 1), (2, 35, brightness))
        except OSError:
            ok = False
        if not ok:
            if self.fx.mode != "off":
                self.fx.set_mode("off")
            return self._lighting_failed("Live FX settings sync failed")
        led.update(on=True, brightness=brightness, fx_mode=mode)
        self.fx.brightness = brightness
        self.fx.white_balance = bool(led["white_balance"])
        self.fx.sens = float(led["sens"])
        self.fx.fps = int(led["fx_fps"])
        self._lid_failed = False
        if self.fx.mode != mode or self.fx.paused_by_fn:
            self.fx.set_mode(mode)
        else:
            self.h.reset_fx_cache()
        self.fx_status = f"Live FX: {mode.replace('_', ' ').title()} ({self.fx.fps} FPS)"
        # A preset publishes both its name and its settings in the caller.
        if target is None:
            self._ls()["led"] = led
            if notify:
                self.toast.show(
                    f"Live FX: {mode.replace('_', ' ').title()}", f"Smoothness {self.fx.fps} FPS", "#ff2a6d"
                )
            self.schedule_save()
            self._notify()
        return True

    @on_worker
    def toggle_led_power(self, force_state=None, notify=True):
        self._reset_idle_for_manual_led()
        led = self._edit_light()
        enabled = (not led["on"]) if force_state is None else bool(force_state)
        led["on"] = enabled
        if enabled:
            led["brightness"] = led["brightness"] or 4
            if led["fx_mode"] != "off":
                return self.set_live_fx(led["fx_mode"], notify=notify)
        toast = (
            f"LEDs: {'ON' if enabled else 'OFF'}",
            "Keyboard & Back Logo",
            "#22c55e" if enabled else "#94a3b8",
        )
        return self._send_light(led, fade=True, toast=toast if notify else None)

    @on_worker
    def update_led_param(self, key, val):
        led = self._edit_light()
        if key == "brightness":
            self._reset_idle_for_manual_led()
            br = max(0, min(4, int(val)))
            led.update(brightness=br, on=br > 0)
            if led["fx_mode"] != "off" and br:
                if not self.set_live_fx(led["fx_mode"], target=led):
                    return False
            else:
                return self._send_light(led)
        elif key in ("speed", "white_balance"):
            led[key] = max(1, min(4, int(val))) if key == "speed" else bool(val)
            if led["fx_mode"] == "off" and led["on"] and not self._idle_dimmed:
                return self._send_light(led)
            if key == "white_balance" and self.fx:
                self.fx.white_balance = led[key]
                self.h.reset_fx_cache()
        elif key == "smooth_fade":
            led[key] = bool(val)
        elif key == "fx_fps":
            led[key] = max(4, min(15, int(val)))
            if self.fx:
                self.fx.fps = led[key]
                if self.fx.mode != "off":
                    self.fx_status = f"Live FX: {self.fx.mode.replace('_', ' ').title()} ({self.fx.fps} FPS)"
                    self.bridge.fx_status.emit(self.fx_status)
        elif key == "sens":
            led[key] = round(float(val), 2)
            if self.fx:
                self.fx.sens = float(val)
        else:
            return False
        # Local preferences must never promote an uncommitted drag to last_state.
        if key == "brightness":
            self._ls()["led"] = led
        else:
            self._led()[key] = led[key]
            for pending in (self._drag_led, self._fade_target):
                if pending is not None:
                    pending[key] = led[key]
        self.schedule_save()
        self._notify()
        return True
