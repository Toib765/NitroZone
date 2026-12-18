"""Backward-compatible import for scripts using the v2.0.6 module name."""

import sys
from nitrozone.effects import engine

sys.modules[__name__] = engine
