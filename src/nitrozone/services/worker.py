"""One owner for device I/O, controller state and delayed commits."""

from collections import OrderedDict
from concurrent.futures import Future
from functools import partial, wraps
from threading import Condition, Thread, current_thread
from time import monotonic
import traceback


class HardwareWorker:
    """FIFO commands plus replaceable items. Never block Qt on normal actions.

    A keyed task has at most one waiting instance. Replacement moves it to
    the back so that an intervening command keeps its order. Frame delivery
    runs after control work. A transaction always runs to completion.
    """

    def __init__(self, on_error=None):
        self._cv = Condition()
        self._queue = OrderedDict()
        self._delayed = {}
        self._frame = None
        self._closing = False
        self._cleanup = None
        self._on_error = on_error
        self._thread = Thread(target=self._run, name="NitroZone-Hardware", daemon=True)
        self._thread.start()

    def owns_thread(self):
        return current_thread() is self._thread

    def call(self, fn, *args, **kwargs):
        if self.owns_thread():
            return fn(*args, **kwargs)
        # Keep arguments meant for fn separate from queue options like 'key'.
        return self.submit(partial(fn, *args, **kwargs)).result()

    def submit(self, fn, *args, key=None, delay=0, **kwargs):
        future = Future()
        job = (future, partial(fn, *args, **kwargs))
        key = object() if key is None else key
        with self._cv:
            if self._closing:
                future.cancel()
                return future
            self._remove(key)
            if delay > 0:
                self._delayed[key] = (monotonic() + delay, job)
            else:
                self._queue[key] = job
            self._cv.notify()
        return future

    def frame(self, fn, *args):
        """Drop superseded live RGB frames, including during slow profile switches."""
        with self._cv:
            if not self._closing:
                self._frame = (None, partial(fn, *args))
                self._cv.notify()

    def _remove(self, key):
        old = self._queue.pop(key, None)
        if key in self._delayed:
            _, old = self._delayed.pop(key)
        if old is not None:
            old[0].cancel()
        return old is not None

    def cancel(self, key):
        with self._cv:
            return self._remove(key)

    def _next(self):
        with self._cv:
            while not self._closing:
                now = monotonic()
                wait = None
                if self._delayed:
                    key = min(self._delayed, key=lambda k: self._delayed[k][0])
                    due, job = self._delayed[key]
                    wait = due - now
                    if wait <= 0:
                        del self._delayed[key]
                        self._queue[key] = job
                if self._queue:
                    return self._queue.popitem(last=False)[1]
                if self._frame:
                    frame, self._frame = self._frame, None
                    return frame
                self._cv.wait(wait)
        return None

    def _run(self):
        while (job := self._next()) is not None:
            future, action = job
            if future is not None and not future.set_running_or_notify_cancel():
                continue
            try:
                result = action()
            except Exception as exc:
                if future is not None:
                    future.set_exception(exc)
                if self._on_error:
                    self._on_error(exc)
                else:
                    traceback.print_exc()
            else:
                if future is not None:
                    future.set_result(result)
        if self._cleanup:
            self._cleanup()

    def close(self, cleanup=None, timeout=5):
        """Cancel queued writes. Finalize on the device thread after any active call."""
        with self._cv:
            if not self._closing:
                self._closing = True
                self._cleanup = cleanup
                for key in [*self._queue, *self._delayed]:
                    self._remove(key)
                self._frame = None
                self._cv.notify_all()
        if not self.owns_thread():
            self._thread.join(timeout)
        return not self._thread.is_alive()


def on_worker(fn):
    """Keep the synchronous controller API usable by scripts and nested commands."""

    @wraps(fn)
    def run(self, *args, **kwargs):
        worker = getattr(self, "worker", None)
        if worker is None or worker.owns_thread():
            return fn(self, *args, **kwargs)
        return worker.call(fn, self, *args, **kwargs)

    return run
