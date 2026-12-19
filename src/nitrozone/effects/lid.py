"""Software lid layer for the existing five-color static packet."""

import math
from .colors import hsv_to_rgb

LID_MODES = {
    "follow": "Follow",
    "solid": "Solid",
    "breathe": "Breathe",
    "pulse": "Pulse",
    "spectrum": "Spectrum",
    "off": "Off",
}
ANIMATED = ("breathe", "pulse", "spectrum")
PERIODS = (7.5, 5.2, 3.6, 2.4)


def allows_lid(led):
    # A firmware animation owns both surfaces. Never overwrite it with static packets.
    return led.get("fx_mode", "off") != "off" or led.get("effect", "static") == "static"


def lid_active(led):
    return bool(led.get("on") and led.get("brightness") and allows_lid(led))


def static_logo(led):
    if led.get("effect", "static") == "static" and led.get("lid_mode") == "off":
        return "000000"
    return led.get("logo", "00d4ff")


def lid_color(led, source, seconds):
    """Compose in uncorrected RGB. The device applies white calibration once."""
    mode = led.get("lid_mode", "follow")
    if mode == "follow" or not allows_lid(led):
        return source
    if mode == "off":
        return (0, 0, 0)
    base = tuple(bytes.fromhex(led["logo"].lstrip("#")))
    if mode not in ANIMATED:
        return base
    phase = (seconds / PERIODS[led.get("lid_speed", 2) - 1]) % 1.0
    if mode == "spectrum":
        return hsv_to_rgb(phase, 0.96, 1.0)
    if mode == "pulse":
        # A soft double pulse, with a darker rest between pairs.
        gain = 0.10 + 0.90 * (
            math.exp(-(((phase - 0.20) / 0.09) ** 2)) + 0.62 * math.exp(-(((phase - 0.46) / 0.12) ** 2))
        )
    else:
        gain = 0.54 + 0.46 * math.cos(phase * math.tau)
    return tuple(min(255, round(c * gain)) for c in base)
