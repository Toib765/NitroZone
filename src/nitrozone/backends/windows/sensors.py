"""Decode the OEM telemetry buffer without guessing unknown temperature bytes."""
from .cooling_state import from_status, valid_status
from .protocol import serialized


def _rpm(raw):
    return round(2156220 / raw) if raw else 0


@serialized
def status(h):
    try:
        r, b = h.get_buffer(0x0C)
    except OSError:
        r, b = -1, b""
    if not valid_status(r, b):
        h.ready = False
        return {"ret": r if r != 12 else -1, "cpu": None, "gpu": None, "hw_mode": None}
    h.ready = True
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

    observed = from_status(h, b[26])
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
        "hw_mode": None if observed.mode == "unknown" else observed.mode,
        "hw_fan": observed.fan,
        "cooling": observed,
        "mode_byte": int(b[26]),
    }
