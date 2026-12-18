"""Backward-compatible import for scripts using the v2.0.6 module name."""

import sys
from nitrozone.core import controller

sys.modules[__name__] = controller
