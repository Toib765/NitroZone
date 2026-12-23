"""Serialized cooling transactions. Only reads are retried while the device settles."""

import time
from dataclasses import dataclass

from nitrozone.modes import LEGACY_NOTE, TURBO_FAN_NOTE, fan_available, needs_review

from .cooling_state import AUTO, FAN_CODES, Cooling, field, raw_status, read_cooling
from .protocol import MODES, fan_table, serialized, write_appsettings


@dataclass(frozen=True)
class FanResult:
    ok: bool
    actual: str
    message: str = ""
    reading: Cooling = Cooling()
    attempted: bool = False


def _failed(message, reading=None, *, attempted=True):
    reading = reading or Cooling(reason=message)
    return FanResult(False, reading.fan, message, reading, attempted)


def _guard(h, expected_mode, stop, *, active_mode=None, active_fan=None):
    if stop and stop.is_set():
        return _failed("Cancelled.", attempted=False)
    before = read_cooling(h)
    if not before.confirmed:
        return _failed(before.reason, before, attempted=False)
    if before.fan == "turbo_fan":
        return _failed(TURBO_FAN_NOTE, before, attempted=False)
    if expected_mode and before.mode != expected_mode:
        return _failed("Power mode changed in Acer. Check the new mode first.", before, attempted=False)
    if stop and stop.is_set():
        return _failed("Cancelled.", before, attempted=False)
    # Use the same fresh, locked reading as the write guard. An active
    # mode can have any compatible fan setting, including externally set Custom.
    if before.mode == active_mode or before.fan == active_fan:
        return FanResult(True, before.fan, "Already active.", before, attempted=False)
    return None


def _sync_fan(h, fan):
    value = {"auto": 0, "max": 1, "custom": 6, "noiseless": 0}[fan]
    entries = [(4, 9, int(fan == "noiseless")), (4, 5, value)]
    if fan == "auto":
        entries.extend([(4, 72, 0), (4, 76, 0)])
    return write_appsettings(h, *entries)


def _verify(h, mode, fan, stop, *, changing_mode=False):
    # Status must change independently of our own AppSettings writes. A transport
    # success code or a value echoed from shared memory cannot certify the device.
    target = AUTO[mode] if fan == "auto" else FAN_CODES[fan]
    for delay in (0, 0.15, 0.35, 0.6):
        if stop and stop.wait(delay):
            return _failed("Cooling check cancelled.")
        if delay and not stop:
            time.sleep(delay)
        code = raw_status(h)
        if code is None:
            return _failed("No valid reply after the cooling command.")
        if code == target:
            break
    else:
        reason = f"Expected status 0x{target:02X}, received 0x{code:02X}. Check Acer."
        return _failed(reason, Cooling(code=code, reason=reason))
    if stop and stop.is_set():
        return _failed("Cooling check cancelled.")
    mid = MODES[mode][0]
    if not changing_mode and field(h, 1, 1) != mid:
        return _failed("Power mode changed or could not be checked. Acer settings left alone.")
    if changing_mode:
        if not write_appsettings(h, (1, 16, mid), (1, 1, mid)):
            return _failed("Device accepted the mode. Acer settings sync failed.")
    if not _sync_fan(h, fan):
        return _failed("Device accepted the fan change. Acer settings sync failed.")
    current = read_cooling(h)
    if not current.confirmed or (current.mode, current.fan) != (mode, fan):
        return _failed(current.reason or "The device reported a different cooling setting.", current)
    return FanResult(True, fan, "Cooling status and Acer settings agree.", current, True)


@serialized
def apply_mode(h, name, *, stop_event=None, skip_active=False):
    if name not in MODES:
        return _failed("Unsupported power mode.", attempted=False)
    result = _guard(h, None, stop_event, active_mode=name if skip_active else None)
    if result:
        return result
    _, mbyte, fbyte = MODES[name]
    commands = ([mbyte, 0, 0, 0x19], [0, 0, 0, 0x0E], [fbyte, 0, 0, 0x01])
    try:
        for command in commands:
            if (stop_event and stop_event.is_set()) or not h.set(0x79, bytes(command)):
                return _failed("Power command incomplete. Check Acer.")
        return _verify(h, name, "auto", stop_event, changing_mode=True)
    except OSError:
        return _failed("Power change interrupted. Check Acer.")


def set_mode(h, name):
    return apply_mode(h, name).ok


@serialized
def apply_fan(h, what, mode="ent", *, stop_event=None, skip_active=False):
    if needs_review(mode, what):
        return _failed(LEGACY_NOTE if mode == "turbo" else TURBO_FAN_NOTE, attempted=False)
    if not fan_available(mode, what):
        return _failed("Unsupported fan setting.", attempted=False)
    result = _guard(h, mode, stop_event, active_fan=what if skip_active else None)
    if result:
        return result
    try:
        if what == "custom":
            if not h.set(0x79, bytes([6, 0, 0, 1])):
                return _failed("Custom fan command rejected.")
            if stop_event and stop_event.is_set():
                return _failed("Custom command interrupted. Check cooling in Acer.")
            try:
                accepted = h.ex(fan_table(mode))[0]
            except OSError:
                accepted = False
            if not accepted:
                # Never send the recovery blind if the driver disappeared or
                # another controller selected a different policy during the call.
                if stop_event and stop_event.is_set():
                    return _failed("Custom recovery interrupted. Check cooling in Acer.")
                if raw_status(h) != FAN_CODES["custom"] or field(h, 1, 1) != MODES[mode][0]:
                    return _failed("Custom rejected. Recovery skipped. Check cooling in Acer.")
                if (stop_event and stop_event.is_set()) or not h.set(0x79, bytes([0, 0, 0, 1])):
                    return _failed("Custom and Auto recovery incomplete. Check cooling in Acer.")
                recovery = _verify(h, mode, "auto", stop_event)
                if not recovery.ok:
                    return _failed("Custom rejected. " + recovery.message, recovery.reading)
                return FanResult(
                    False, "auto", "Custom table rejected. Auto verified.", recovery.reading, True
                )
        else:
            val = {"auto": 0, "max": 1, "noiseless": 8}[what]
            if mode == "perf" and not h.set(0x79, bytes([MODES[mode][1], 0, 0, 0x19])):
                return _failed("Performance fan command rejected.")
            if (stop_event and stop_event.is_set()) or not h.set(0x79, bytes([val, 0, 0, 1])):
                return _failed("Fan command incomplete. Check Acer.")
        return _verify(h, mode, what, stop_event)
    except OSError:
        return _failed("Fan change interrupted. Check Acer.")


def set_fan(h, what, mode="ent"):
    result = apply_fan(h, what, mode)
    if not result.ok:
        print(result.message)
    return result.ok
