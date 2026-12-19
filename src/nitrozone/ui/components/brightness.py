"""Keyboard brightness with five labeled, directly selectable hardware levels."""

from .stepped_slider import SteppedSlider


class BrightnessSlider(SteppedSlider):
    TRACK_Y = 14
    LABEL_Y = 27
    LABEL_HEIGHT = 18
    HANDLE_RADIUS = 10

    def __init__(self):
        super().__init__("Keyboard brightness", 0, 4, format_level=lambda step: str(step) if step else "Off")
        self.setMinimumWidth(166)
        self.setAccessibleDescription("0 turns lighting off. Levels 1 through 4 increase brightness.")
        self.setToolTip("Click a level or use the arrow keys. Home turns lighting off. End selects maximum.")
