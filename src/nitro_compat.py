"""Backward-compatible import for scripts using the v2.0.6 module name."""

import sys
from nitrozone.backends.windows import compat

sys.modules[__name__] = compat
