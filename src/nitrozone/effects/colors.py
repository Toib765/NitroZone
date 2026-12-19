import colorsys

AUDIO_MODES = ("music_eq", "music_wave")
ANIM_MODES = ("ambient", "temps", "smooth_wave", "cyberpunk")
MODE_ALIASES = {"music_bars": "music_eq", "music_pulse": "music_wave"}


def hsv_to_rgb(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (int(r * 255), int(g * 255), int(b * 255))


def temp_to_rgb(temp_c):
    t = max(0.0, min(1.0, (temp_c - 35.0) / 50.0))
    hue = (1.0 - t) * 0.60
    return hsv_to_rgb(hue, 1.0, 1.0)


def demo_frame(t, music, sensitivity=1.5):
    """Generate color bars locally. Demo never samples audio or screen pixels."""
    import math

    speed = 1.8 if music else 0.35
    gain = sensitivity / 1.5 if music else 1.0
    return [
        hsv_to_rgb(t * 0.12 + index / 5, 0.9, gain * (0.6 + 0.4 * math.sin(t * speed + index))) for index in range(5)
    ]
