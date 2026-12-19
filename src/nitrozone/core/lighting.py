"""NitroCore LightingMixin component."""

from nitrozone.services.worker import on_worker
from nitrozone.effects.lid import static_logo


import nitroctl as n


class LightingMixin:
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
        if not self.window_visible or self.calibration_id:
            return
        cols = [f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}" for c in (z1, z2, z3, z4, logo)]
        self.bridge.fx_preview.emit(cols)

    def _on_fx_status(self, txt):
        if not self.worker.owns_thread():
            self.worker.submit(self._on_fx_status, txt, key="fx-status")
            return
        if self._led().get("fx_mode", "off") == "off":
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
            f"Brightness {led['brightness']}/4 (Fn Key)",
            "#00d4ff" if hw_on else "#94a3b8",
        )
        self.schedule_save()
        self._notify()

    def _stop_fx_only(self):
        self._led()["fx_mode"] = "off"
        if self.fx and self.fx.mode != "off":
            self.fx.set_mode("off")

    def _apply_hw_led(self, fade=False, update_appset=True):
        if not self.h:
            return
        if update_appset:  # a full write (effect, preset, power, fade) supersedes a pending post-drag commit
            self._cancel_led_commit()
        led = self._led()
        lvl = int(led.get("brightness", 4)) if led.get("on", True) else 0
        zones = [c.lstrip("#") for c in led["zones"]]
        logo = static_logo(led).lstrip("#")
        eff = led.get("effect", "static")
        sp = int(led.get("speed", 3))
        wb = bool(led.get("white_balance", True))

        prev = self._last_led_sent
        use_fade = fade and bool(led.get("smooth_fade", True))
        self._fading = use_fade
        if use_fade:
            n.smooth_fade_led(
                self.h,
                prev["zones"],
                prev["logo"],
                prev["level"],
                zones,
                logo,
                lvl,
                effect=eff,
                speed=sp,
                white_balance=wb,
                update_appset=update_appset,
                worker=self.worker,
                on_error=self._fade_error,
                on_done=self._end_fade,
            )
        else:
            if not n.send_led(self.h, eff, sp, lvl, zones, logo, white_balance=wb, update_appset=update_appset):
                self._lid_failed = True
                self.fx_status = "Lighting write failed / possibly partial"
                return False

        self._lid_failed = False
        self._last_led_sent = {"zones": list(zones), "logo": logo, "level": lvl}
        self.fx_status = "LEDs Off" if lvl == 0 else f"Hardware: {eff.title()}"

    def _end_fade(self):
        self._fading = False
        if hasattr(self, "worker"):
            self._sync_lid_timer()

    def _fade_error(self):
        self._lid_failed = True
        self._end_fade()
        self.fx_status = "Lighting write failed"
        self._notify()

    def _reset_idle_for_manual_led(self):
        self._idle_dimmed = False
        self.kbd_mon.touch()
        if self.fx:
            self.fx.idle_dimmed = False

    @on_worker
    def set_led_colors(self, zones, logo, smooth=False, lid_only=False):
        self._reset_idle_for_manual_led()
        led = self._led()
        was_on = led.get("on", True)
        if lid_only:
            if led.get("lid_mode") in ("off", "spectrum") or (
                led["fx_mode"] != "off" and led.get("lid_mode", "follow") == "follow"
            ):
                led["lid_mode"] = "solid"
            if led["fx_mode"] != "off" and was_on:
                led["logo"] = logo.lstrip("#").lower()
                self.schedule_save()
                self._notify()
                return
            zones = led["zones"]
        led["zones"] = [c.lstrip("#").lower() for c in zones]
        led["logo"] = logo.lstrip("#").lower()
        led["on"] = True
        if led["brightness"] == 0:
            led["brightness"] = 4
        if led.get("fx_mode", "off") != "off":
            self._stop_fx_only()
        # Drag tick (smooth=False): send just the frame; AppSettings are written once when the drag settles
        # (the picker's drag paths never send a final smooth=True commit, so a debounced commit does it).
        # If the LEDs were off, the very first tick must also write the 'on' flag, otherwise the Fn-sync poll reads
        # the stale 0 mid-drag, flips the UI back to OFF and the debounced commit aborts.
        commit_now = smooth or not was_on
        self._apply_hw_led(fade=smooth, update_appset=commit_now)
        if commit_now:
            self._cancel_led_commit()
        else:
            self._schedule_led_commit()
        self.schedule_save()
        self._notify()

    def _schedule_led_commit(self):
        self._led_pending = True
        self.worker.submit(self._commit_led_appset, key="led-commit", delay=0.5)

    def _cancel_led_commit(self):
        self._led_pending = False
        self.worker.cancel("led-commit")

    def _commit_led_appset(self):
        self._led_pending = False
        led = self._led()
        if not self.h or self._idle_dimmed or not led.get("on", True) or led.get("fx_mode", "off") != "off":
            return
        self._apply_hw_led(fade=False, update_appset=True)

    @on_worker
    def set_hw_effect(self, eff):
        self._reset_idle_for_manual_led()
        led = self._led()
        led["effect"] = eff
        led["on"] = True
        if led["brightness"] == 0:
            led["brightness"] = 4
        self._stop_fx_only()
        self._apply_hw_led(fade=(eff == "static"))
        self.schedule_save()
        self._notify()

    @on_worker
    def set_live_fx(self, mode, notify=False):
        self._reset_idle_for_manual_led()
        led = self._led()
        if mode == "off":
            self._stop_fx_only()
            self._apply_hw_led(fade=True)
            if notify:
                self.toast.show("Live FX Stopped", f"Restored {led['effect'].title()}", "#00d4ff")
            self.schedule_save()
            self._notify()
            return
        if not self._ensure_fx():
            return
        n.cancel_fade()
        self._end_fade()
        self._cancel_led_commit()
        brightness = int(led["brightness"]) or 4
        if not self.h or not n.write_appsettings(self.h, (2, 80, 1), (2, 35, brightness)):
            self.fx_status = "Live FX settings sync failed"
            self._notify()
            return
        led["on"] = True
        led["brightness"] = brightness
        led["fx_mode"] = mode
        self.fx.brightness = int(led["brightness"])
        self.fx.white_balance = bool(led.get("white_balance", True))
        self.fx.sens = float(led.get("sens", 1.5))
        self.fx.fps = int(led.get("fx_fps", 10))
        self.fx.set_mode(mode)
        self.fx_status = f"Live FX: {mode.replace('_', ' ').title()} ({self.fx.fps} FPS)"
        if notify:
            self.toast.show(f"Live FX: {mode.replace('_', ' ').title()}", f"Smoothness {self.fx.fps} FPS", "#ff2a6d")
        self.schedule_save()
        self._notify()

    @on_worker
    def toggle_led_power(self, force_state=None, notify=True):
        self._reset_idle_for_manual_led()
        led = self._led()
        target = (not led["on"]) if force_state is None else bool(force_state)
        led["on"] = target
        if not target:
            if self.fx and self.fx.mode != "off":
                self.fx.set_mode("off")
            self._apply_hw_led(fade=True)
        else:
            if led["brightness"] == 0:
                led["brightness"] = 4
            if led.get("fx_mode", "off") != "off" and self._ensure_fx():
                if not self.h or not n.write_appsettings(self.h, (2, 80, 1), (2, 35, int(led["brightness"]))):
                    led["on"] = False
                    self.fx_status = "Live FX settings sync failed"
                    self._notify()
                    return
                self.fx.brightness = int(led["brightness"])
                self.fx.white_balance = bool(led.get("white_balance", True))
                self.fx.fps = int(led.get("fx_fps", 10))
                self.fx.set_mode(led["fx_mode"])
                self.fx_status = f"Live FX: {led['fx_mode'].replace('_', ' ').title()} ({self.fx.fps} FPS)"
            else:
                self._apply_hw_led(fade=True)
        if notify:
            self.toast.show(
                f"LEDs: {'ON' if target else 'OFF'}", "Keyboard & Back Logo", "#22c55e" if target else "#94a3b8"
            )
        self.schedule_save()
        self._notify()

    @on_worker
    def update_led_param(self, key, val):
        led = self._led()
        if key == "brightness":
            self._reset_idle_for_manual_led()
            br = max(0, min(4, int(val)))
            led["brightness"] = br
            led["on"] = br > 0
            if self.fx:
                self.fx.brightness = br
                self.h.reset_fx_cache()
            if led.get("fx_mode", "off") != "off":
                if br == 0:
                    if self.fx:
                        self.fx.set_mode("off")
                    self._apply_hw_led(fade=False)
                else:
                    if not self.h or not n.write_appsettings(self.h, (2, 80, 1), (2, 35, br)):
                        self.fx_status = "Live FX settings sync failed"
                        self._notify()
                        return
                    if self.fx and self.fx.mode == "off":
                        self.fx.set_mode(led["fx_mode"])
            else:
                self._apply_hw_led(fade=False)
        elif key == "speed":
            led["speed"] = max(1, min(4, int(val)))
            if led.get("fx_mode", "off") == "off" and led["on"] and not self._idle_dimmed:
                self._apply_hw_led(fade=False)
        elif key == "white_balance":
            led["white_balance"] = bool(val)
            if self.fx:
                self.fx.white_balance = bool(val)
                self.h.reset_fx_cache()
            if led.get("fx_mode", "off") == "off" and led["on"] and not self._idle_dimmed:
                self._apply_hw_led(fade=False)
        elif key == "smooth_fade":
            led["smooth_fade"] = bool(val)
        elif key == "fx_fps":
            fps = max(4, min(15, int(val)))
            led["fx_fps"] = fps
            if self.fx:
                self.fx.fps = fps
                if self.fx.mode != "off":
                    self.fx_status = f"Live FX: {self.fx.mode.replace('_', ' ').title()} ({fps} FPS)"
                    self.bridge.fx_status.emit(self.fx_status)
        elif key == "sens":
            led["sens"] = round(float(val), 2)
            if self.fx:
                self.fx.sens = float(val)
        self.schedule_save()
        self._notify()
