"""Read-only cooling evidence for AN516-74G1. Never infer a policy from RPM."""

from dataclasses import dataclass

from .protocol import AppSettingsError, ID_TO_MODE, serialized

AUTO = {"quiet": 0x80, "ent": 0x02, "perf": 0x08}
FAN_CODES = {"max": 0x10, "custom": 0x04, "noiseless": 0x40, "turbo_fan": 0x20}
# Only the bits observed in isolation have a meaning. Never mask or combine them.
_BY_CODE = {code: key for key, code in FAN_CODES.items()}
_FLAGS = {"auto": (0, 0), "max": (1, 0), "custom": (6, 0), "noiseless": (0, 1), "turbo_fan": (0, 0)}


@dataclass(frozen=True)
class Cooling:
    mode: str = "unknown"
    fan: str = "unknown"
    code: int | None = None
    mode_id: int | None = None
    override: int | None = None
    noiseless: int | None = None
    reason: str = "Waiting for a fresh reading."

    @property
    def confirmed(self):
        return not self.reason and self.mode in AUTO and self.fan in _FLAGS


def decode(code, mode_id, override, noiseless):
    mode = ID_TO_MODE.get(mode_id, "unknown")
    args = (code, mode_id, override, noiseless)
    if mode == "unknown":
        return Cooling("unknown", "unknown", *args, "Power mode ID missing or unknown.")
    if code in AUTO.values() and code != AUTO[mode]:
        return Cooling("unknown", "unknown", *args, "Power mode and device status disagree.")
    fan = "auto" if code == AUTO[mode] else _BY_CODE.get(code)
    if fan is None:
        return Cooling(mode, "unknown", *args, "Unrecognized cooling status.")
    if (
        (fan == "noiseless" and mode != "ent")
        or (fan == "turbo_fan" and mode != "perf")
        or (fan == "custom" and mode == "quiet")
    ):
        return Cooling("unknown", "unknown", *args, "Fan status and power mode disagree.")
    if None in (override, noiseless):
        return Cooling(mode, "unknown", *args, "Acer fan settings unavailable.")
    if (override, noiseless) != _FLAGS[fan]:
        return Cooling(mode, "unknown", *args, "Fan status and Acer settings disagree.")
    return Cooling(mode, fan, *args, "")


def field(h, group, key):
    try:
        data = h.read_appset(group, key, 1)
        return data[0] if isinstance(data, (bytes, bytearray)) and len(data) == 1 else None
    except (AppSettingsError, OSError, IndexError):
        return None


def from_status(h, code):
    # The caller already owns the transport lock and the current status buffer.
    return decode(code, field(h, 1, 1), field(h, 4, 5), field(h, 4, 9))


def valid_status(ret, buf):
    return ret == 12 and isinstance(buf, (bytes, bytearray)) and len(buf) >= 27 and any(buf[:27])


@serialized
def raw_status(h):
    try:
        ret, buf = h.get_buffer(0x0C)
    except OSError:
        h.ready = False
        return None
    if not valid_status(ret, buf):
        h.ready = False
        return None
    h.ready = True
    return buf[26]


@serialized
def read_cooling(h):
    code = raw_status(h)
    if code is None:
        return Cooling(reason="No valid device reply.")
    return from_status(h, code)
