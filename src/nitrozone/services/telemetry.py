"""One sample producer for the dashboard and temperature lighting."""

from time import monotonic


class Telemetry:
    def __init__(self, read, clock=monotonic):
        self._read = read
        self._clock = clock
        self._sample = (float("-inf"), None)

    def invalidate(self):
        self._sample = (float("-inf"), None)

    def poll(self, interval=1.0):
        """Only the hardware worker may refresh the cache, including failed reads."""
        when, data = self._sample
        now = self._clock()
        if now - when >= interval:
            try:
                data = self._read()
            except Exception:
                self._sample = (now, None)
                raise
            if data.get("ret") != 12:
                data = None
            self._sample = (now, data)
        return data

    def latest(self):
        """The FX thread sees one immutable-by-convention snapshot or no sample."""
        when, data = self._sample
        return data if self._clock() - when <= 2.5 else None
