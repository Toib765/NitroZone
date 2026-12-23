"""Power and fan choices for Acer Nitro AN516-74G1 on Windows."""

POWER_LABELS = {"quiet": "Quiet", "ent": "Entertainment", "perf": "Performance"}
MODE_META = {
    "quiet": ("Quiet Mode", "#22c55e", "#22c55e", "#86efac"),
    "ent": ("Entertainment Mode", "#00d4ff", "#00d4ff", "#7df9ff"),
    "perf": ("Performance Mode", "#f59e0b", "#f59e0b", "#fde047"),
}

FAN_LABELS = {"auto": "Auto", "max": "Maximum", "noiseless": "Noiseless", "custom": "Custom", "turbo_fan": "Turbo fan"}
TURBO_FAN_NOTE = "Turbo fan is read-only. Select Automatic in Acer Control Center before changing cooling here."

LEGACY_NOTE = (
    "Turbo fan belongs under fan control. Choose a power mode to resume. "
    "For a saved profile, use Overview > ... > Repair Turbo profile."
)


def needs_review(mode, fan):
    """Keep old entries intact but never infer a replacement power or fan command."""
    return mode == "turbo" or fan in ("turbo", "turbo_fan")


def fan_available(mode, fan):
    if mode not in POWER_LABELS:
        return False
    return (
        fan in ("auto", "max")
        or (fan == "custom" and mode in ("ent", "perf"))
        or (fan == "noiseless" and mode == "ent")
    )
