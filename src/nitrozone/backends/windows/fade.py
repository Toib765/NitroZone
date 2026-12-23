"""A fade yields between frames, never spawning threads to write the device."""

import time
from .protocol import hex_to_tuple


def start_fade(h, send, valid, before, after, final, steps, step_delay, white_balance, worker, on_error, on_done):
    def scale(colors, level):
        return [tuple(channel if level else 0 for channel in hex_to_tuple(c)) for c in colors]

    old, old_level = before
    new, new_level = after
    start, end = scale(old, old_level), scale(new, new_level)
    brightness = new_level or old_level or 4

    def tick(index):
        if not valid():
            return
        final_frame = index >= steps
        try:
            if final_frame:
                accepted = send(h, **final)
            else:
                k = index / steps
                k = k * k * (3 - 2 * k)
                cols = [tuple(round(a + (b - a) * k) for a, b in zip(c1, c2)) for c1, c2 in zip(start, end)]
                accepted = h.send_zones_fast(
                    *cols, brightness_idx=brightness, white_balance=white_balance, force=True
                )
        except OSError:
            accepted = False
        if not valid():
            return
        if not accepted:
            if on_error:
                on_error()
            return
        if final_frame:
            if on_done:
                on_done()
            return
        if worker:
            worker.submit(tick, index + 1, key="fade", delay=step_delay)
        else:
            time.sleep(step_delay)
            tick(index + 1)

    tick(1)
