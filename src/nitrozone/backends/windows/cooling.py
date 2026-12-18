"""Power and fan transactions. Report recovery separately from requested success."""

from dataclasses import dataclass

from .protocol import ALL_MODES, MODES, TURBO_BYTE, POWER_ID, VALID_FANS, fan_table, serialized, write_appsettings


@dataclass(frozen=True)
class FanResult:
    ok: bool
    actual: str
    message: str = ""


def _sync_fan(h, fan):
    # CC40 stores Noiseless separately from the regular override.
    value = {"auto": 0, "max": 1, "custom": 6, "noiseless": 0}[fan]
    entries = [(4, 9, int(fan == "noiseless")), (4, 5, value)]
    if fan == "auto":
        entries.extend([(4, 72, 0), (4, 76, 0)])
    return write_appsettings(h, *entries)


@serialized
def set_mode(h, name):
    if name not in ALL_MODES:
        return False
    if name == "turbo":
        mid = 2
        commands = ([TURBO_BYTE, 0, 0, 0x19], [0, 0, 0, 0x01])
    else:
        mid, mbyte, fbyte = MODES[name]
        commands = ([mbyte, 0, 0, 0x19], [0, 0, 0, 0x0E], [fbyte, 0, 0, 0x01])
    ok = all(h.set(0x79, bytes(cmd)) for cmd in commands)
    if ok:
        ok = write_appsettings(h, (1, 16, mid), (1, 1, mid)) and _sync_fan(h, "auto")
    print(f"mode {name} (fan auto) {'OK' if ok else 'FAILED / possibly partial'}")
    return ok


@serialized
def apply_fan(h, what, mode="ent"):
    rejected = FanResult(False, "unknown", "Fan command failed. Current fan mode is unconfirmed.")
    if mode not in ALL_MODES or what not in VALID_FANS:
        return rejected
    if what == "custom":
        if mode not in POWER_ID or not h.set(0x79, bytes([6, 0, 0, 1])):
            return rejected
        try:
            accepted = h.ex(fan_table(mode))[0]
        except OSError as exc:
            print("Fan table error:", exc)
            accepted = False
        if not accepted:
            # The EC already enabled custom mode. Never publish a rejected table.
            if h.set(0x79, bytes([0, 0, 0, 1])):
                synced = _sync_fan(h, "auto")
                msg = "Custom table rejected. Returned to Auto."
                if not synced:
                    msg += " OEM settings sync failed."
                return FanResult(False, "auto", msg)
            return FanResult(False, "unknown", "Custom and Auto both failed. Check cooling in Acer Control Center.")
    elif what == "noiseless":
        if mode != "ent" or not h.set(0x79, bytes([8, 0, 0, 1])):
            return rejected
    else:
        val = 1 if what == "max" else 0
        if mode in ("perf", "turbo"):
            mode_byte = TURBO_BYTE if mode == "turbo" else 0x02
            if not h.set(0x79, bytes([mode_byte, 0, 0, 0x19])):
                return rejected
        if not h.set(0x79, bytes([val, 0, 0, 1])):
            return rejected
    if not _sync_fan(h, what):
        return FanResult(False, what, "Fan command accepted, but OEM settings sync failed.")
    return FanResult(True, what)


def set_fan(h, what, mode="ent"):
    """Boolean interface preserved for scripts."""
    result = apply_fan(h, what, mode)
    if not result.ok:
        print(result.message)
    return result.ok
