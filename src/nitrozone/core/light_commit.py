"""Keep pending lighting commands out of the durable store until acknowledged."""

from copy import deepcopy

import nitroctl as n
from nitrozone.effects.lid import static_logo


class LightCommitMixin:
    _drag_led = None
    _transition = None
    _fade_target = None

    def _edit_light(self):
        return deepcopy(self._drag_led or self._led())

    def _end_fade(self):
        # Invalidate callbacks even if a frame has already left the timer queue.
        self._transition = self._drag_led = self._fade_target = None
        self._fading = self._led_pending = False
        n.cancel_fade()
        if hasattr(self, "worker"):
            self.worker.cancel("fade")
            self.worker.cancel("led-commit")

    def _lighting_failed(self, message):
        self._end_fade()
        self._lid_failed = True
        self.fx_status = message
        print(message)
        self._notify()
        return False

    def _commit_led_appset(self):
        if self._drag_led is None:
            return False
        return self._send_light(self._drag_led)

    def _apply_hw_led(self, fade=False, update_appset=True):
        """Restore a confirmed state after idle without changing preferences."""
        return self._send_light(self._edit_light(), fade=fade, transient=not update_appset)

    def _send_light(self, led, *, fade=False, preset=None, toast=None, preview=False, transient=False):
        """Send on the existing worker. None indicates a pending fade or drag."""
        self._end_fade()
        if not self.h or not self.h.ready:
            return self._lighting_failed("Lighting unconfirmed. Driver unavailable.")
        if self.fx and self.fx.mode != "off":
            self.fx.set_mode("off")
        token = self._transition = object()
        level = int(led["brightness"]) if led["on"] else 0
        zones = [color.lstrip("#") for color in led["zones"]]
        logo = static_logo(led).lstrip("#")
        effect = led["effect"]
        partial = False
        result = None

        def sync_error():
            nonlocal partial
            partial = True

        def finish(ok):
            nonlocal result
            if token is not self._transition or self._stopped:
                return
            result = ok
            self._transition = self._fade_target = None
            self._fading = False
            if not ok:
                reason = (
                    "Lighting sent. OEM settings sync failed."
                    if partial
                    else "Lighting write failed. Device state unconfirmed."
                )
                self._lighting_failed(reason)
                return
            self._lid_failed = False
            if preview:
                # Fast frames never change saved colors or shared settings.
                self._drag_led = led
                self._led_pending = True
                self.fx_status = "Color preview"
                self.worker.submit(self._commit_led_appset, key="led-commit", delay=0.5)
            else:
                self._last_led_sent = {"zones": zones, "logo": logo, "level": level}
                self.fx_status = "LEDs Off" if level == 0 else f"Hardware: {effect.title()}"
                if not transient:
                    self._ls()["led"] = led
                    if preset is not None:
                        self.store["active_rgb_preset"] = preset
                    self.schedule_save()
                if preset is not None:
                    detail = f"{effect.title()} lighting applied" if level else "Lighting off"
                    self.toast.show(f"RGB Preset: {preset}", detail, "#" + led["logo"].lstrip("#"))
                elif toast:
                    self.toast.show(*toast)
            self._notify()

        options = {
            "white_balance": led["white_balance"],
            "update_appset": not (preview or transient),
            "on_sync_error": sync_error,
        }
        if fade and led["smooth_fade"]:
            self._fade_target = led
            self._fading = True
            self.fx_status = "Lighting change pending"
            self._notify()
            prev = self._last_led_sent
            n.smooth_fade_led(
                self.h,
                prev["zones"],
                prev["logo"],
                prev["level"],
                zones,
                logo,
                level,
                effect=effect,
                speed=led["speed"],
                worker=self.worker,
                on_error=lambda: finish(False),
                on_done=lambda: finish(True),
                **options,
            )
        else:
            try:
                ok = n.send_led(self.h, effect, led["speed"], level, zones, logo, **options)
            except OSError:
                ok = False
            finish(ok)
        return None if preview and result else result
