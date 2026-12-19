"""AN516-74G1 keyboard measured from the owner's left, center and right photos.

A letter pitch is one unit. The short function row and the narrower four-column
pad have their own pitches. The case power switch is outside the RGB keyboard.
"""

from typing import NamedTuple

MODEL = "AN516-74G1"
MAIN_WIDTH = 14.625
PAD_PITCH = 0.875
PAD_START = MAIN_WIDTH + 0.16
COLUMNS = PAD_START + 4 * PAD_PITCH
ROW_Y = (0.0, 0.78, 1.78, 2.78, 3.78, 4.78)
HEIGHT = ROW_Y[-1] + 1
# The labels follow the approximate color transitions on the photographed deck.
ZONE_EDGES = (0, 4.625, 8.875, MAIN_WIDTH + 0.08, COLUMNS)


class Key(NamedTuple):
    legend: str
    x: float
    y: float
    width: float
    height: float
    zone: int
    secondary: str = ""
    symbol: str = ""

    @property
    def keypad(self):
        return self.x >= PAD_START

    @property
    def clear(self):
        return self.legend in ("W", "A", "S", "D")


# Read the rows left to right. Zone membership follows the photographed
# transitions by row, rather than cutting every row into equal quarters.
# The LEDs diffuse across the edges, so boundary keys are estimates.
MAIN = (
    (("Esc", "F1", "F2", "F3", "F4"), ("F5", "F6", "F7", "F8"), ("F9", "F10", "F11", "F12", "PrtSc", "Ins", "Del")),
    (("`", "1", "2", "3", "4"), ("5", "6", "7", "8"), ("9", "0", "-", "=", "Backspace")),
    (("Tab", "Q", "W", "E"), ("R", "T", "Y", "U", "I"), ("O", "P", "[", "]", "\\")),
    (("Caps Lock", "A", "S", "D"), ("F", "G", "H", "J"), ("K", "L", ";", "'", "Enter")),
    (("Shift", "Z", "X", "C"), ("V", "B", "N", "M"), (",", ".", "/", "Shift", "↑")),
    (("Ctrl", "Fn", "Win", "Alt"), ("Space", "Alt Gr"), ("Copilot", "Ctrl", "←", "↓")),
)
# Empty cells are occupied by the key above them. The right arrow is below 1.
PAD = (
    ("Home", "End", "PgUp", "PgDn"),
    ("Num", "/", "*", "-"),
    ("7", "8", "9", "+"),
    ("4", "5", "6", None),
    ("1", "2", "3", "Enter"),
    ("→", "0", ".", None),
)
WIDTHS = {
    "`": 0.875,
    "Backspace": 1.75,
    "Tab": 1.375,
    "\\": 1.25,
    "Caps Lock": 1.625,
    "Enter": 2.0,
    "Space": 5.0,
}
SECONDARY = {
    "PrtSc": "SysRq",
    "Ins": "ScrLk",
    **dict(zip("`1234567890-=", "~!@#$%^&*()_+", strict=True)),
    "[": "{",
    "]": "}",
    "\\": "|",
    ";": ":",
    "'": '"',
    ",": "<",
    ".": ">",
    "/": "?",
}
PAD_SECONDARY = {
    "PgUp": "Pause",
    "PgDn": "Break",
    "Num": "Lk",
    "7": "Home",
    "8": "↑",
    "9": "PgUp",
    "4": "←",
    "6": "→",
    "1": "End",
    "2": "↓",
    "3": "PgDn",
    "0": "Ins",
    ".": "Del",
    "Enter": "↵",
}
SYMBOLS = {
    "F1": "Touchpad",
    "F2": "LCD",
    "F3": "Mute",
    "F5": "Volume down",
    "F6": "Volume up",
    "F7": "Displays",
    "F8": "Brightness down",
    "F9": "Brightness up",
    "F10": "Camera",
    "F11": "Airplane",
    "F12": "Sleep",
    "`": "Play or pause",
    "4": "Mute microphone",
    "5": "€",
    "Copilot": "Copilot",
    "Win": "Windows",
}
PAD_SYMBOLS = {"/": "Light cycle", "*": "Light power", "-": "Light down", "+": "Light up"}


def _layout():
    for row, groups in enumerate(MAIN):
        x, y = 0.0, ROW_Y[row]
        for zone, group in enumerate(groups):
            for legend in group:
                width = WIDTHS.get(legend, 1.0)
                if row == 0:
                    width = MAIN_WIDTH / 16
                elif legend == "Shift":
                    width = 2.125 if zone == 0 else 1.5
                elif legend == "Ctrl":
                    width = 1.125 if zone == 0 else 1.5
                yield Key(
                    legend,
                    x,
                    y,
                    width,
                    0.70 if row == 0 else 1.0,
                    zone,
                    SECONDARY.get(legend, ""),
                    SYMBOLS.get(legend, ""),
                )
                x += width
        for col, legend in enumerate(PAD[row]):
            if legend is None:
                continue
            height = 2.0 if legend in ("+", "Enter") else 0.70 if row == 0 else 1.0
            yield Key(
                legend,
                PAD_START + col * PAD_PITCH,
                y,
                PAD_PITCH,
                height,
                3,
                PAD_SECONDARY.get(legend, ""),
                PAD_SYMBOLS.get(legend, ""),
            )


KEYS = tuple(_layout())


# The key order is part of the saved layout. Change this ID if the order changes.
MAP_KEY = "an516_74g1_zones_v1"
FACTORY_MAP = tuple(key.zone for key in KEYS)
REVIEW_COLORS = ("14eea2", "259bff", "ffb76e", "fa48cd")


def valid_mapping(values):
    return (
        isinstance(values, (list, tuple))
        and len(values) == len(KEYS)
        and all(type(value) is int and 0 <= value < 4 for value in values)
        and len(set(values)) == 4
    )


def saved_map(settings):
    values = settings.get(MAP_KEY)
    return tuple(values) if valid_mapping(values) else FACTORY_MAP


def test_colors(step):
    if type(step) is not int or step not in range(5):
        raise ValueError("Select a keyboard zone or review all four.")
    if step == 4:
        return REVIEW_COLORS
    return tuple("ffffff" if i == step else "000000" for i in range(4))
