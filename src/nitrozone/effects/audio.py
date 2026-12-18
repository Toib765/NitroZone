"""Optional Windows WASAPI renderer. Imports stay local to the audio thread."""

import time
from .colors import hsv_to_rgb, AUDIO_MODES


class AudioMixin:
    def _audio_loop(self):
        while self.running:
            self._audio_evt.wait()
            if not self.running:
                break
            try:
                import numpy as np
                import pyaudiowpatch as pyaudio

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
                        format=pyaudio.paInt16,
                        channels=channels,
                        rate=rate,
                        frames_per_buffer=chunk,
                        input=True,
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
                        generation, m0 = self._generation, self.mode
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
                        raw_bands = np.array(
                            [
                                float(np.mean(fft[2:8])),
                                float(np.mean(fft[8:24])),
                                float(np.mean(fft[24:96])),
                                float(np.mean(fft[96:360])),
                            ],
                            dtype=np.float32,
                        )

                        rolling_floor = rolling_floor * 0.92 + raw_bands * 0.08
                        rolling_peak = np.maximum(raw_bands, rolling_peak * 0.98)
                        rolling_peak = np.maximum(rolling_peak, rolling_floor + 1e-4)

                        norm = np.clip(
                            (raw_bands - rolling_floor * 0.55) / (rolling_peak - rolling_floor * 0.55), 0.0, 1.0
                        )
                        target = np.clip((norm**1.6) * self.sens, 0.0, 1.0)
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
                            hue_shift = (hue_shift + 0.006 + (bass_hit**2) * 0.09) % 1.0
                            base_v = max(0.15, peak)
                            z1 = hsv_to_rgb(hue_shift + 0.00, 1.0, max(base_v, b1))
                            z2 = hsv_to_rgb(hue_shift + 0.12, 1.0, max(base_v, b2))
                            z3 = hsv_to_rgb(hue_shift + 0.24, 1.0, max(base_v, b3))
                            z4 = hsv_to_rgb(hue_shift + 0.36, 1.0, max(base_v, b4))
                            logo = hsv_to_rgb(hue_shift + 0.48, 1.0, bass_hit)

                        self._apply(z1, z2, z3, z4, logo, expect_mode=m0, generation=generation)

                    stream.stop_stream()
                    stream.close()
            except ImportError as e:
                self._emit_status(f"Audio dependencies unavailable: {e}")
                self._audio_evt.clear()
            except Exception as e:
                self._emit_status(f"Audio wait: {e}")
                time.sleep(0.6)
