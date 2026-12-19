"""Widget exports used by the app and launcher."""

from nitrozone.ui.theme import DARK_QSS, apply_dark_titlebar, make_tray_icon, set_accent

from .color_studio import ColorStudio
from .controls import ToggleSwitch, install_no_wheel

__all__ = [
    "DARK_QSS",
    "ColorStudio",
    "ToggleSwitch",
    "apply_dark_titlebar",
    "install_no_wheel",
    "make_tray_icon",
    "set_accent",
]
