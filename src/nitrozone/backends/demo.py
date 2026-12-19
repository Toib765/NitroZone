"""In-memory device for --demo. Its transport never initializes a native DLL."""

import math
import time
from nitrozone.backends.windows.protocol import DryRun


class DemoDevice(DryRun):
    def __init__(self):
        super().__init__()
        self.charge = bytes([1, 70, 80])
        self._began = time.monotonic()
        self._mem.update(
            {(1, 1): b"\x03", (1, 36): bytes([2, 1, 2]), (1, 6): b"\x01", (2, 80): b"\x01", (2, 35): b"\x04"}
        )

    def set(self, cmd, data):
        return True

    def ex(self, data256, quiet=False):
        out = bytearray(64)
        if data256[0] == 0x1F:
            self.charge = bytes(data256[1:4])
        elif data256[0] == 0x1E:
            out[:3] = self.charge
        return True, bytes(out)

    def _reading(self, secs):
        power = {4: 0, 3: 1, 2: 2}.get(self.read_appset(1, 1)[0], 1)
        cooling = {1: 5000, 6: 2700}.get(self.read_appset(4, 5)[0], 1500 + 350 * power)
        if self.read_appset(4, 9)[0]:
            cooling = 1100

        def wave(t):
            return math.sin(t / 5) * 3 + math.sin(t * 1.06) * 1.7 + math.sin(t * 1.87) * 1.5

        return {
            "cpu": round(44 + power * 7 + wave(secs)),
            "gpu": round(39 + power * 6 + wave(secs / 1.1 + 4) * 0.8),
            "fan1": round(cooling + 32 * wave(secs - 3)),
            "fan2": round(cooling + 30 * wave(secs + 1)),
        }

    def history(self, now):
        """Populate the first minute of the simulated session only."""
        return [dict(self._reading(now - self._began + t), timestamp=now + t) for t in range(-58, 0, 2)]

    def get_buffer(self, cmd):
        if cmd != 12:
            return -1, bytes(64)
        sample = self._reading(time.monotonic() - self._began)
        data = bytearray(64)
        for offset, duty, key in ((2, 16, "fan1"), (4, 19, "fan2")):
            rpm = sample[key]
            data[offset : offset + 2] = round(2156220 / rpm).to_bytes(2, "big")
            data[duty] = min(255, round(255 * rpm / 5300))
        data[18] = sample["cpu"]
        data[21] = sample["gpu"]
        data[25] = 1
        return 12, bytes(data)


class DemoKeyboard:
    def touch(self):
        pass

    def idle_seconds(self):
        return 0

    def stop(self):
        pass


class DemoToast:
    enabled = True

    def show(self, title, subtitle="", accent=None):
        if self.enabled:
            print(f"[Demo] {title}  {subtitle}")

    def stop(self):
        pass
