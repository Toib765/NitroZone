
import colorsys
import math
import threading
import time

import numpy as np
from PIL import ImageGrab
import pyaudiowpatch as pyaudio

import nitroctl as _n

AUDIO_MODES = ("music_eq", "music_wave")
ANIM_MODES = ("ambient", "temps", "smooth_wave", "cyberpunk")
MODE_ALIASES = {"music_bars": "music_eq", "music_pulse": "music_wave"}


def hsv_to_rgb(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (int(r * 255), int(g * 255), int(b * 255))


def temp_to_rgb(temp_c):
    t = max(0.0, min(1.0, (temp_c - 35.0) / 50.0))
    hue = (1.0 - t) * 0.60
    return hsv_to_rgb(hue, 1.0, 1.0)


class FxController:
    def __init__(self, dchu_handle, on_preview=None, on_status=None, on_fn_sync=None):
        self.h = dchu_handle
        self.on_preview = on_preview
        self.on_status = on_status
        self.on_fn_sync = on_fn_sync

        self.mode = "off"
        self.running = True
        self.brightness = 4
        self.white_balance = True
        self.sens = 1.5
        self.fps = 10  # Adjustable 4..15 FPS
        self.paused_by_fn = False
        self.idle_dimmed = False

        self._last_fn_poll = 0.0
        self._send_lock = threading.Lock()  # serialises frame sends against mode changes
        self._anim_evt = threading.Event()
        self._audio_evt = threading.Event()
        threading.Thread(target=self._anim_loop, daemon=True).start()
        threading.Thread(target=self._audio_loop, daemon=True).start()

    def _frame_interval(self):
        return 1.0 / max(4, min(15, int(self.fps)))

    def _emit_status(self, text):
        if self.on_status:
            self.on_status(text)

    def set_mode(self, mode):
        mode = MODE_ALIASES.get(mode, mode)
        with self._send_lock:  # waits for a frame already being sent; later in-flight frames are dropped by _apply()
            self.mode = mode
            self.paused_by_fn = False
            self.h.reset_fx_cache()
        if mode in AUDIO_MODES:
            self._anim_evt.clear()
            self._audio_evt.set()
            self._emit_status(f"Live FX: {mode.replace('_', ' ').title()} ({self.fps} FPS)")
        elif mode in ANIM_MODES:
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
        if self.idle_dimmed or self.brightness <= 0:
            return False
        now = time.monotonic()
        if now - self._last_fn_poll >= 0.50:
            self._last_fn_poll = now
            try:
                st = _n.get_led_hw_state(self.h)
                hw_on, hw_br = st["on"], st["brightness"]
                if not hw_on:
                    if not self.paused_by_fn:
                        self.paused_by_fn = True
                        self._emit_status("Live FX paused (Fn LED Off)")
                        if self.on_fn_sync:
                            self.on_fn_sync(False, self.brightness)
                    return False
                else:
                    if self.paused_by_fn:
                        self.paused_by_fn = False
                        self.h.reset_fx_cache()
                        self._emit_status(f"Live FX: {self.mode.replace('_', ' ').title()} ({self.fps} FPS)")
                        if self.on_fn_sync:
                            self.on_fn_sync(True, hw_br or self.brightness)
                    if 1 <= hw_br <= 4 and hw_br != self.brightness:
                        self.brightness = hw_br
                        if self.on_fn_sync:
                            self.on_fn_sync(True, hw_br)
            except Exception:
                pass
        return not self.paused_by_fn

    def _apply(self, z1, z2, z3, z4, logo, expect_mode=None):
        # A frame computed just before the mode changed (a blocked audio read, a screen grab) must never be
        # sent afterwards: it would overwrite the hardware effect / new FX the user just picked.
        with self._send_lock:
            if not self.running or self.mode == "off":
                return
            if expect_mode is not None and self.mode != expect_mode:
                return
            if not self._check_fn_sync():
                return
            min_gap = max(0.05, self._frame_interval() * 0.85)
            sent = self.h.send_zones_fast(
                z1, z2, z3, z4, logo,
                brightness_idx=self.brightness,
                white_balance=self.white_balance,
                min_gap=min_gap,
            )
        if sent and self.on_preview:
            self.on_preview(z1, z2, z3, z4, logo)

    def _audio_loop(self):
        while self.running:
            self._audio_evt.wait()
            if not self.running:
                break
            try:
                with pyaudio.PyAudio() as p:
                    try:
                        dev = p.get_default_wasapi_loopback()
                    except Exception:
                        wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
                        dev = p.get_device_info_by_index(wasapi["defaultOutputDevice"])
                        if not dev["isLoopbackDevice"]:
                            for lb in p.get_loopback_device_info_generator():
                                if dev["name"] in lb["name"]:
                                    dev = lb
                                    break

                    rate = int(dev["defaultSampleRate"])
                    channels = max(1, int(dev["maxInputChannels"]))
                    chunk = 2048
                    stream = p.open(
                        format=pyaudio.paInt16, channels=channels, rate=rate,
                        frames_per_buffer=chunk, input=True,
                        input_device_index=dev["index"],
                    )

                    window = np.hanning(chunk)
                    rolling_peak = np.array([0.01, 0.01, 0.01, 0.01], dtype=np.float32)
                    rolling_floor = np.array([0.002, 0.002, 0.002, 0.002], dtype=np.float32)
                    smooth_lvl = np.zeros(4, dtype=np.float32)
                    hue_shift = 0.0
                    next_send = 0.0
                    was_paused = False

                    while self.running and self.mode in AUDIO_MODES:
                        m0 = self.mode
                        if m0 not in AUDIO_MODES:  # mode changed between the loop check and this read
                            break
                        if not self._check_fn_sync():
                            # Dimmed / Fn-paused: stop pulling audio just to throw it away (same pacing as _anim_loop).
                            was_paused = True
                            time.sleep(0.25)
                            continue
                        if was_paused:
                            was_paused = False
                            next_send = 0.0
                            try:  # drop audio that piled up while paused so the first frame isn't stale
                                avail = stream.get_read_available()
                                if avail > 0:
                                    stream.read(avail, exception_on_overflow=False)
                            except Exception:
                                pass
                        raw = stream.read(chunk, exception_on_overflow=False)
                        now = time.monotonic()
                        if now < next_send:
                            continue
                        next_send = now + self._frame_interval()

                        if not self._check_fn_sync():
                            continue

                        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                        if channels > 1:
                            samples = samples.reshape(-1, channels).mean(axis=1)
                        if len(samples) < chunk:
                            continue

                        fft = np.abs(np.fft.rfft(samples[:chunk] * window)) / chunk
                        raw_bands = np.array([
                            float(np.mean(fft[2:8])),
                            float(np.mean(fft[8:24])),
                            float(np.mean(fft[24:96])),
                            float(np.mean(fft[96:360])),
                        ], dtype=np.float32)

                        rolling_floor = rolling_floor * 0.92 + raw_bands * 0.08
                        rolling_peak = np.maximum(raw_bands, rolling_peak * 0.98)
                        rolling_peak = np.maximum(rolling_peak, rolling_floor + 1e-4)

                        norm = np.clip((raw_bands - rolling_floor * 0.55) / (rolling_peak - rolling_floor * 0.55), 0.0, 1.0)
                        target = np.clip((norm ** 1.6) * self.sens, 0.0, 1.0)
                        smooth_lvl = np.where(target > smooth_lvl, target * 0.85 + smooth_lvl * 0.15, smooth_lvl * 0.50)

                        b1, b2, b3, b4 = [float(x) for x in smooth_lvl]
                        bass_hit = max(b1, b2)
                        peak = max(b1, b2, b3, b4)

                        if m0 == "music_eq":
                            hue_shift = (hue_shift + 0.015 + bass_hit * 0.05) % 1.0
                            z1 = hsv_to_rgb(0.00, 1.0, b1)
                            z2 = hsv_to_rgb(0.11, 1.0, b2)
                            z3 = hsv_to_rgb(0.35, 1.0, b3)
                            z4 = hsv_to_rgb(0.56, 1.0, b4)
                            logo = hsv_to_rgb(hue_shift, 1.0, peak)
                        else:
                            hue_shift = (hue_shift + 0.006 + (bass_hit ** 2) * 0.09) % 1.0
                            base_v = max(0.15, peak)
                            z1 = hsv_to_rgb(hue_shift + 0.00, 1.0, max(base_v, b1))
                            z2 = hsv_to_rgb(hue_shift + 0.12, 1.0, max(base_v, b2))
                            z3 = hsv_to_rgb(hue_shift + 0.24, 1.0, max(base_v, b3))
                            z4 = hsv_to_rgb(hue_shift + 0.36, 1.0, max(base_v, b4))
                            logo = hsv_to_rgb(hue_shift + 0.48, 1.0, bass_hit)

                        self._apply(z1, z2, z3, z4, logo, expect_mode=m0)

                    stream.stop_stream()
                    stream.close()
            except Exception as e:
                self._emit_status(f"Audio wait: {e}")
                time.sleep(0.6)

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
            m = self.mode

            if not self._check_fn_sync():
                time.sleep(0.25)
                continue

            interval = self._frame_interval()

            if m == "ambient":
                try:
                    img = ImageGrab.grab().resize((16, 9))
                    arr = np.asarray(img)[:, :, :3]
                    z1 = tuple(arr[:, 0:4].mean(axis=(0, 1)).astype(int))
                    z2 = tuple(arr[:, 4:8].mean(axis=(0, 1)).astype(int))
                    z3 = tuple(arr[:, 8:12].mean(axis=(0, 1)).astype(int))
                    z4 = tuple(arr[:, 12:16].mean(axis=(0, 1)).astype(int))
                    logo = tuple(arr.mean(axis=(0, 1)).astype(int))
                    self._apply(z1, z2, z3, z4, logo, expect_mode=m)
                except Exception:
                    pass
                time.sleep(max(0.03, interval - (time.monotonic() - now)))

            elif m == "temps":
                try:
                    s = _n.status(self.h)
                    cpu_t, gpu_t = s["cpu"], s["gpu"]
                    c_rgb = temp_to_rgb(cpu_t)
                    g_rgb = temp_to_rgb(gpu_t) if gpu_t is not None else c_rgb
                    m_rgb = temp_to_rgb(max(cpu_t, gpu_t) if gpu_t is not None else cpu_t)
                    gtxt = f"{gpu_t}°C" if gpu_t is not None else "Sleep"
                    self._emit_status(f"Temp RGB • CPU {cpu_t}°C • GPU {gtxt}")
                    self._apply(c_rgb, c_rgb, g_rgb, g_rgb, m_rgb, expect_mode=m)
                except Exception:
                    pass
                time.sleep(1.0)

            elif m == "smooth_wave":
                t = (t + dt * 0.16) % 1.0
                z1 = hsv_to_rgb(t + 0.00, 1.0, 1.0)
                z2 = hsv_to_rgb(t + 0.12, 1.0, 1.0)
                z3 = hsv_to_rgb(t + 0.24, 1.0, 1.0)
                z4 = hsv_to_rgb(t + 0.36, 1.0, 1.0)
                logo = hsv_to_rgb(t + 0.48, 1.0, 1.0)
                self._apply(z1, z2, z3, z4, logo, expect_mode=m)
                time.sleep(max(0.01, interval - (time.monotonic() - now)))

            elif m == "cyberpunk":
                t += dt * 2.0
                p = (math.sin(t) + 1.0) / 2.0
                c1, c2 = (255, 0, 128), (0, 240, 255)
                mix = lambda a, b, k: (int(a[0]*k + b[0]*(1-k)), int(a[1]*k + b[1]*(1-k)), int(a[2]*k + b[2]*(1-k)))
                z1 = mix(c1, c2, (math.sin(t + 0.0) + 1) / 2)
                z2 = mix(c1, c2, (math.sin(t + 1.0) + 1) / 2)
                z3 = mix(c1, c2, (math.sin(t + 2.0) + 1) / 2)
                z4 = mix(c1, c2, (math.sin(t + 3.0) + 1) / 2)
                logo = mix(c1, c2, p)
                self._apply(z1, z2, z3, z4, logo, expect_mode=m)
                time.sleep(max(0.01, interval - (time.monotonic() - now)))