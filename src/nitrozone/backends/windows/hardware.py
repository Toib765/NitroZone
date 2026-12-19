"""Verified EC commands, telemetry and serialized hardware transactions."""

import threading
import time
from .protocol import (
    LOCK,
    serialized,
    write_appsettings,
    EFFECTS,
    EFFECT_UI,
    ZONE_KEYS,
    LOGO_KEY,
    rgb,
    calibrate_rgb_tuple,
    led_block,
)
from .cooling import set_mode, set_fan as set_fan, apply_fan
from .fade import start_fade
from nitrozone.effects.lid import static_logo
from .sensors import status as status

_fade_lock = threading.Lock()
_fade_gen = 0


def cancel_fade():
    global _fade_gen
    with _fade_lock:
        _fade_gen += 1
        return _fade_gen


def set_boot_effect(h, on):
    ok = h.set(0x79, bytes([1 if on else 0, 0, 0, 0x1E]))
    print(f"boot LED effect {'ON' if on else 'OFF'} {'OK' if ok else 'FAILED'}")
    return ok


# ---------------------------------------------------------------- Lighting & Smooth Fade
@serialized
def send_led(
    h, effect, speed, level, zones_hex, logo_hex, white_balance=True, cancel_existing_fade=True, update_appset=True
):
    if cancel_existing_fade:
        cancel_fade()
    eff = EFFECTS[effect] if isinstance(effect, str) else effect
    zones_raw = [rgb(z) for z in zones_hex]
    logo_raw = rgb(logo_hex)
    zones = [bytes(calibrate_rgb_tuple(z, white_balance)) for z in zones_raw]
    logo = bytes(calibrate_rgb_tuple(logo_raw, white_balance))
    ok, _ = h.ex(led_block(eff, speed, level, zones, logo))
    if ok and update_appset:
        if level <= 0:
            entries = [(2, 80, 0)]
        else:
            entries = [(2, 80, 1), (2, 35, level), (2, 34, speed)]
            if isinstance(effect, str):
                entries.append((2, 32, EFFECT_UI[effect]))
            entries.extend((2, k, c) for k, c in zip(ZONE_KEYS, zones))
            entries.append((2, LOGO_KEY, logo))
        ok = write_appsettings(h, *entries)
    if update_appset:
        print(f"led {effect} speed={speed} bright={level} wb={int(white_balance)} {'OK' if ok else 'FAILED'}")
    return ok


def smooth_fade_led(
    h,
    from_zones,
    from_logo,
    from_level,
    to_zones,
    to_logo,
    to_level,
    effect="static",
    speed=3,
    white_balance=True,
    steps=6,
    step_delay=0.042,
    update_appset=True,
    worker=None,
    on_error=None,
    on_done=None,
):
    gen = cancel_fade()
    final = dict(
        effect=effect,
        speed=speed,
        level=to_level,
        zones_hex=to_zones,
        logo_hex=to_logo,
        white_balance=white_balance,
        cancel_existing_fade=False,
        update_appset=update_appset,
    )
    if effect != "static" and from_level > 0 and to_level > 0:
        steps = 1
    start_fade(
        h,
        send_led,
        lambda: gen == _fade_gen,
        ([*from_zones, from_logo], from_level),
        ([*to_zones, to_logo], to_level),
        final,
        steps,
        step_delay,
        white_balance,
        worker,
        on_error,
        on_done,
    )


@serialized
def get_led_hw_state(h):
    on = h.read_appset(2, 80, 1)[0] != 0
    br = h.read_appset(2, 35, 1)[0]
    return {"on": on, "brightness": max(1, min(4, br)) if br else 4}


# ---------------------------------------------------------------- Charge Limit (Manual Only)
def charge_get(h):
    blk = bytearray(256)
    blk[0] = 0x1E
    ok, out = h.ex(bytes(blk))
    if not ok:
        print("charge limit read FAILED (BIOS not ready)")
        return None
    res = {"on": bool(out[0]), "start": int(out[1]), "stop": int(out[2])}
    print(f"charge limit {'ON' if res['on'] else 'OFF'}: {res['start']}%-{res['stop']}%")
    return res


def charge_set(h, what, start=70, stop=80):
    blk = bytearray(256)
    blk[0] = 0x1F
    if what == "full":
        blk[1], blk[2], blk[3] = 0, 0x5F, 0x64
    else:
        if not (40 <= start <= 95 and start < stop <= 100):
            raise ValueError("start must be 40-95 and below stop (<=100)")
        blk[1], blk[2], blk[3] = 1, start, stop
    ok = h.ex(bytes(blk))[0]
    print(f"charge {what} {f'{start}-{stop}' if what != 'full' else ''} {'OK' if ok else 'FAILED'}")
    return ok


# ---------------------------------------------------------------- Verified Hardware Switches
def set_gpu_mux(h, target):
    val = {"discrete": 0x02, "mshybrid": 0x03}[target]
    blk = bytearray(256)
    blk[0] = 0x16
    blk[1] = val
    ok = h.ex(bytes(blk))[0]
    print(f"gpu_mux -> {target} {'OK' if ok else 'FAILED'}")
    return ok


def get_kbd_locks(h):
    raw = h.read_appset(1, 36, 3)
    b36 = raw[0] if raw[0] in (1, 2) else 2
    b37 = raw[1] if raw[1] in (1, 2) else 1
    b38 = raw[2] if raw[2] in (1, 2) else 2
    return {
        "fn_lock": (b36 == 2),
        "win_lock": (b37 == 2),
        "swap_win_fn": (b38 == 1),
    }


@serialized
def set_kbd_locks(h, fn_lock, win_lock, swap_win_fn):
    b36 = 0x02 if fn_lock else 0x01
    b37 = 0x02 if win_lock else 0x01
    b38 = 0x01 if swap_win_fn else 0x02
    blk = bytearray(256)
    blk[0], blk[1], blk[2], blk[3] = 0x19, b36, b37, b38
    ok = h.ex(bytes(blk))[0]
    if ok:
        ok = write_appsettings(h, (1, 36, bytes([b36, b37, b38])))
    print(f"kbd_locks fn={int(fn_lock)} win={int(win_lock)} swap={int(swap_win_fn)} {'OK' if ok else 'FAILED'}")
    return ok


def get_camera(h):
    return h.read_appset(1, 6, 1)[0] != 0


@serialized
def set_camera(h, on):
    v = 1 if on else 0
    ok = h.set(0x22, bytes([v, 0, 0, 0]))
    if ok:
        ok = write_appsettings(h, (1, 6, v))
    print(f"camera {'ON' if on else 'OFF'} {'OK' if ok else 'FAILED'}")
    return ok


def get_quiet_refresh_saver(h):
    return h.read_appset(1, 28, 1)[0] != 0


def set_quiet_refresh_saver(h, on):
    ok = write_appsettings(h, (1, 28, 1 if on else 0))
    print(f"quiet_refresh_saver {'ON' if on else 'OFF'} {'OK' if ok else 'FAILED'}")
    return ok


def wait_ready(h, wait=True, stop_event=None):
    for attempt in range(45 if wait else 1):
        if stop_event is not None and stop_event.is_set():
            return False
        if h.get_buffer(0x0C)[0] == 12:
            return True
        if wait and attempt < 44:
            if stop_event is not None:
                if stop_event.wait(1.0):
                    return False
            else:
                time.sleep(1.0)
    print("BIOS driver not answering; hardware application aborted")
    return False


def apply_snapshot(h, snap, wait=True, skip_mode=False, stop_event=None, on_cooling=None):
    # Never hold the hardware lock while waiting up to 45 seconds for readiness.
    if not wait_ready(h, wait, stop_event):
        return False
    with LOCK:
        if (stop_event is not None and stop_event.is_set()) or not wait_ready(h, False):
            return False
        if not skip_mode and snap.get("mode"):
            if not set_mode(h, snap["mode"]):
                return False
            if on_cooling:
                on_cooling(snap["mode"], "auto")
            time.sleep(0.2)
            if stop_event is not None and stop_event.is_set():
                return False
            fan = snap.get("fan")
            if fan and fan not in ("auto", "default", "unknown"):
                result = apply_fan(h, fan, snap["mode"])
                if on_cooling:
                    on_cooling(snap["mode"], result.actual)
                if not result.ok:
                    print(result.message)
                    return False
                time.sleep(0.15)
        if stop_event is not None and stop_event.is_set():
            return False
        led = snap.get("led")
        if led:
            lvl = led.get("brightness", 4) if led.get("on", True) else 0
            if not send_led(
                h,
                led.get("effect", "static"),
                led.get("speed", 3),
                lvl,
                led.get("zones", ["ffffff"] * 4),
                static_logo(led),
                white_balance=bool(led.get("white_balance", True)),
            ):
                return False
            time.sleep(0.15)
        return True
