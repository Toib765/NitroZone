"""Frame computation stays off the I/O worker. Only the newest frame is queued."""

import math
import threading
import time
import nitroctl as _n
from .audio import AudioMixin
from .colors import AUDIO_MODES, ANIM_MODES, MODE_ALIASES, hsv_to_rgb, temp_to_rgb, demo_frame


class FxController(AudioMixin):
    def __init__(
        self,
        dchu_handle,
        on_preview=None,
        on_status=None,
        on_fn_sync=None,
        compose_frame=None,
        *,
        worker=None,
        temperature=None,
        demo=False,
    ):
        self.worker = worker
        self.temperature = temperature
        self.demo = demo
        self.on_battery = False
        self._generation = 0
        self._last_status = None
        self.h = dchu_handle
        self.on_preview = on_preview
        self.on_status = on_status
        self.on_fn_sync = on_fn_sync
        self.compose_frame = compose_frame

        self.mode = "off"
        self.running = True
        self.brightness = 4
        self.white_balance = True
        self.sens = 1.5
        self.fps = 10  # Adjustable 4..15 FPS
        self.paused_by_fn = False
        self.idle_dimmed = False

        self._send_lock = threading.Lock()  # serialises frame sends against mode changes
        self._anim_evt = threading.Event()
        self._audio_evt = threading.Event()
        threading.Thread(target=self._anim_loop, daemon=True).start()
        if not demo:
            threading.Thread(target=self._audio_loop, daemon=True).start()

    def _frame_interval(self):
        return 1.0 / max(4, min(15, int(self.fps)))

    def _emit_status(self, text):
        if self.on_status and self.running and text != self._last_status:
            self._last_status = text
            self.on_status(text)

    def set_mode(self, mode):
        mode = MODE_ALIASES.get(mode, mode)
        with self._send_lock:  # waits for a frame already being sent; later in-flight frames are dropped by _apply()
            self._generation += 1
            self.mode = mode
            self.paused_by_fn = False
            self.h.reset_fx_cache()
        if mode in AUDIO_MODES and not self.demo:
            self._anim_evt.clear()
            self._audio_evt.set()
            self._emit_status(f"Live FX: {mode.replace('_', ' ').title()} ({self.fps} FPS)")
        elif mode in ANIM_MODES or mode in AUDIO_MODES:
            self._audio_evt.clear()
            self._anim_evt.set()
            self._emit_status(f"Live FX: {mode.replace('_', ' ').title()} ({self.fps} FPS)")
        else:
            self._anim_evt.clear()
            self._audio_evt.clear()
            self._emit_status("Live FX: Off")

    def stop(self):
        self.running = False
        self.mode = "off"
        self._anim_evt.set()
        self._audio_evt.set()

    def _check_fn_sync(self):
        return not self.idle_dimmed and self.brightness > 0 and not self.paused_by_fn

    def sync_keyboard(self):
        """Poll shared settings from the controller worker, never an FX thread."""
        if self.idle_dimmed or self.brightness <= 0:
            return
        try:
            state = _n.get_led_hw_state(self.h)
        except _n.AppSettingsError:
            return
        on, level = state["on"], state["brightness"]
        if not on and not self.paused_by_fn:
            self.paused_by_fn = True
            self._emit_status("Live FX paused (Fn LED Off)")
            if self.on_fn_sync:
                self.on_fn_sync(False, self.brightness)
        elif on and (self.paused_by_fn or level != self.brightness):
            self.paused_by_fn = False
            self.brightness = level
            self.h.reset_fx_cache()
            self._emit_status(f"Live FX: {self.mode.replace('_', ' ').title()} ({self.fps} FPS)")
            if self.on_fn_sync:
                self.on_fn_sync(True, level)

    def _apply(self, *colors, expect_mode, generation):
        if self.worker:
            self.worker.frame(self._deliver, colors, expect_mode, generation)
        else:
            self._deliver(colors, expect_mode, generation)

    def _deliver(self, colors, mode, generation):
        with self._send_lock:
            if (
                not self.running
                or self.mode != mode
                or mode == "off"
                or generation != self._generation
                or not self._check_fn_sync()
            ):
                return
            if self.compose_frame:
                colors = self.compose_frame(colors)
                if colors is None:
                    return
            sent = self.h.send_zones_fast(
                *colors,
                brightness_idx=self.brightness,
                white_balance=self.white_balance,
                min_gap=max(0.05, self._frame_interval() * 0.85),
            )
        if sent and self.on_preview:
            self.on_preview(*colors)

    def _anim_loop(self):
        t = 0.0
        last_ts = time.monotonic()
        while self.running:
            self._anim_evt.wait()
            if not self.running:
                break
            now = time.monotonic()
            dt = min(0.35, max(0.01, now - last_ts))
            last_ts = now
            generation = getattr(self, "_generation", 0)
            m = self.mode

            if not self._check_fn_sync():
                time.sleep(0.25)
                continue

            interval = self._frame_interval()

            if getattr(self, "demo", False) and (m in AUDIO_MODES or m == "ambient"):
                t += dt
                self._apply(*demo_frame(t, m in AUDIO_MODES, self.sens), expect_mode=m, generation=generation)
                time.sleep(interval)
            elif m == "ambient":
                if self.on_battery:
                    interval = max(interval, 1 / 6)
                try:
                    from PIL import ImageGrab, Image

                    # Four horizontal regions and one logo average. No per-frame NumPy copy.
                    with ImageGrab.grab() as image:
                        stripes = image.convert("RGB") if image.mode != "RGB" else image
                        small = stripes.resize((4, 1), Image.Resampling.BOX, reducing_gap=3.0)
                        colors = [small.getpixel((i, 0)) for i in range(4)]
                        logo = tuple(sum(ch) // 4 for ch in zip(*colors, strict=True))
                    self._apply(*colors, logo, expect_mode=m, generation=generation)
                except Exception as exc:
                    self._emit_status(f"Screen capture unavailable: {exc}")
                    interval = max(interval, 1.0)
                time.sleep(max(0.03, interval - (time.monotonic() - now)))

            elif m == "temps":
                try:
                    read = getattr(self, "temperature", None)
                    s = read() if read else _n.status(self.h)
                    if not s or s.get("ret") != 12 or s.get("cpu") is None:
                        self._emit_status("Temp RGB • waiting for fresh telemetry")
                        time.sleep(1.0)
                        continue
                    if s.get("suspect"):
                        self._emit_status("Temp RGB • unverified sensor sample")
                        time.sleep(1.0)
                        continue
                    cpu_t, gpu_t = s["cpu"], s["gpu"]
                    c_rgb = temp_to_rgb(cpu_t)
                    g_rgb = temp_to_rgb(gpu_t) if gpu_t is not None else c_rgb
                    m_rgb = temp_to_rgb(max(cpu_t, gpu_t) if gpu_t is not None else cpu_t)
                    gtxt = f"{gpu_t}°C" if gpu_t is not None else "Sleep"
                    self._emit_status(f"Temp RGB • CPU {cpu_t}°C • GPU {gtxt}")
                    self._apply(c_rgb, c_rgb, g_rgb, g_rgb, m_rgb, expect_mode=m, generation=generation)
                except Exception as exc:
                    self._emit_status(f"Temp RGB unavailable: {exc}")
                time.sleep(1.0)

            elif m == "smooth_wave":
                t = (t + dt * 0.16) % 1.0
                z1 = hsv_to_rgb(t + 0.00, 1.0, 1.0)
                z2 = hsv_to_rgb(t + 0.12, 1.0, 1.0)
                z3 = hsv_to_rgb(t + 0.24, 1.0, 1.0)
                z4 = hsv_to_rgb(t + 0.36, 1.0, 1.0)
                logo = hsv_to_rgb(t + 0.48, 1.0, 1.0)
                self._apply(z1, z2, z3, z4, logo, expect_mode=m, generation=generation)
                time.sleep(max(0.01, interval - (time.monotonic() - now)))

            elif m == "cyberpunk":
                t += dt * 2.0
                p = (math.sin(t) + 1.0) / 2.0
                c1, c2 = (255, 0, 128), (0, 240, 255)
                mix = lambda a, b, k: (
                    int(a[0] * k + b[0] * (1 - k)),
                    int(a[1] * k + b[1] * (1 - k)),
                    int(a[2] * k + b[2] * (1 - k)),
                )
                z1 = mix(c1, c2, (math.sin(t + 0.0) + 1) / 2)
                z2 = mix(c1, c2, (math.sin(t + 1.0) + 1) / 2)
                z3 = mix(c1, c2, (math.sin(t + 2.0) + 1) / 2)
                z4 = mix(c1, c2, (math.sin(t + 3.0) + 1) / 2)
                logo = mix(c1, c2, p)
                self._apply(z1, z2, z3, z4, logo, expect_mode=m, generation=generation)
                time.sleep(max(0.01, interval - (time.monotonic() - now)))
