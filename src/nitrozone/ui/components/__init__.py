"""Public widget facade; individual implementations live in focused modules."""

from nitrozone.ui.theme import MODE_META, SWATCHES, DARK_QSS, set_accent, apply_dark_titlebar, make_tray_icon, make_card
from nitrozone.ui.components.controls import ToggleSwitch, SparklineChart, NoWheelFilter, install_no_wheel
from .zone_tile import ZoneTile
from .color_studio import ColorStudio

__all__ = [
    "MODE_META",
    "SWATCHES",
    "DARK_QSS",
    "set_accent",
    "apply_dark_titlebar",
    "make_tray_icon",
    "make_card",
    "ToggleSwitch",
    "SparklineChart",
    "NoWheelFilter",
    "install_no_wheel",
    "ZoneTile",
    "ColorStudio",
]
