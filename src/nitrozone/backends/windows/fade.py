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
        if index >= steps:
            if on_done:
                on_done()
            if not send(h, **final) and on_error:
                on_error()
            return
        k = index / steps
        k = k * k * (3 - 2 * k)
        cols = [tuple(round(a + (b - a) * k) for a, b in zip(c1, c2)) for c1, c2 in zip(start, end)]
        h.send_zones_fast(*cols, brightness_idx=brightness, white_balance=white_balance, force=True)
        if worker:
            worker.submit(tick, index + 1, key="fade", delay=step_delay)
        else:
            time.sleep(step_delay)
            tick(index + 1)

    tick(1)
