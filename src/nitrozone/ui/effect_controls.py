"""When a Lighting slider has no effect, explain why and preserve its value."""

from nitrozone.effects.colors import ANIM_MODES, AUDIO_MODES, MODE_ALIASES


def slider_hints(led):
    """An empty hint means the effect currently uses that parameter."""
    if not led["on"] or led["brightness"] <= 0:
        return dict.fromkeys(("speed", "fx_fps", "sens"), "Turn on the keyboard lighting first.")

    mode = MODE_ALIASES.get(led["fx_mode"], led["fx_mode"])
    hardware = mode == "off" and led["effect"] != "static"
    live_rate = mode in AUDIO_MODES or (mode in ANIM_MODES and mode != "temps")
    return {
        "speed": "" if hardware else "Select an animated hardware effect to change its speed.",
        "fx_fps": ""
        if live_rate
        else (
            "Temperature checks the latest reading once per second."
            if mode == "temps"
            else "Select a Live FX animation to adjust the frame rate."
        ),
        "sens": "" if mode in AUDIO_MODES else "Sensitivity applies to Music EQ and Music wave.",
    }
