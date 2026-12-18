"""Decode the OEM telemetry buffer without guessing unknown temperature bytes."""
from .protocol import AppSettingsError, ID_TO_MODE, serialized


def _rpm(raw):
    return round(2156220 / raw) if raw else 0


@serialized
def status(h):
    r, b = h.get_buffer(0x0C)
    if r != 12 or len(b) < 27:
        return {"ret": r if r != 12 else -1, "cpu": None, "gpu": None, "hw_mode": None}
    gpu_awake = bool(b[25])
    gpu_raw = int(b[21])
    gpu_temp = None if (not gpu_awake and gpu_raw == 0x14) else gpu_raw
    # Keep unexplained values (including the captured GPU byte 0x94) visible
    # as raw diagnostics. Never mask a bit or turn them into RGB instructions.
    suspect = tuple(
        name
        for name, value in (("cpu", int(b[18])), ("gpu", gpu_temp))
        if value is not None and (value == 0 or value >= 0x80)
    )

    try:
        hw_id = h.read_appset(1, 1, 1)[0]
    except AppSettingsError:
        hw_id = None
    hw_mode = ID_TO_MODE.get(hw_id)
    if not hw_mode:
        if b[26] == 0x80:
            hw_mode = "quiet"
        elif b[26] == 0x02:
            hw_mode = "ent"
        elif b[26] == 0x08:
            hw_mode = "perf"

    return {
        "ret": r,
        "fan1": _rpm((b[2] << 8) | b[3]),
        "fan2": _rpm((b[4] << 8) | b[5]),
        "duty1": round(b[16] * 100 / 255),
        "duty2": round(b[19] * 100 / 255),
        "cpu": int(b[18]),
        "gpu": gpu_temp,
        "gpu_awake": gpu_awake,
        "suspect": suspect,
        "hw_mode": hw_mode,
        "mode_byte": int(b[26]),
    }
