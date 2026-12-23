"""Local AN516-74G1 battery check using the same reader as Diagnostics. No Qt or OEM DLL."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nitrozone.backends.windows import battery_info, compat


def main():
    try:
        compat.validate_identity(compat.read_identity())
    except (RuntimeError, OSError):
        print("Run this check on the Acer Nitro AN516-74G1 in Windows.")
        return 2
    print("Reading the battery from Windows. This may take up to 20 seconds.")
    row = battery_info.read_battery()
    print("Source and status  ", row.description)
    print("Full / design      ", row.capacity_text)
    print("Estimated health   ", "Unavailable" if row.health is None else f"{row.health:.1f}%")
    print("Charge cycles      ", row.cycles or "Unavailable")
    return 0 if row.health is not None else 1


if __name__ == "__main__":
    sys.exit(main())
