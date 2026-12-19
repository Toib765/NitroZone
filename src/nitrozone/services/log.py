import os
import time
import threading

ERROR_LOG_MAX_BYTES = 512 * 1024


def _rotate_error_log(log_path):
    try:
        if os.path.exists(log_path) and os.path.getsize(log_path) >= ERROR_LOG_MAX_BYTES:
            os.replace(log_path, log_path + ".old")
    except OSError:
        pass


class LogCapture:
    """Line-buffered, timestamped stdout capture for the Activity Log terminal."""

    def __init__(self, bridge):
        self._bridge = bridge
        self._lines = []
        self._partial = ""
        self._lock = threading.Lock()

    def write(self, s):
        if not s:
            return
        emitted = []
        with self._lock:
            self._partial += s
            while "\n" in self._partial:
                line, self._partial = self._partial.split("\n", 1)
                if line.strip():
                    stamped = f"[{time.strftime('%H:%M:%S')}] {line}\n"
                    self._lines.append(stamped)
                    emitted.append(stamped)
            if len(self._lines) > 400:
                self._lines = self._lines[-250:]
        for line in emitted:
            self._bridge.log_line.emit(line)

    def flush(self):
        pass

    def clear(self):
        with self._lock:
            self._lines.clear()
            self._partial = ""

    def getvalue(self):
        # unittest's buffered runner inspects stdout while a controller is active.
        return self.dump()

    def dump(self):
        with self._lock:
            return "".join(self._lines)
