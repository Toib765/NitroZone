"""Compare observer labels with the NitroZone decoder offline. No driver required."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nitrozone.backends.windows.cooling_state import decode
from nitrozone.modes import FAN_LABELS, POWER_LABELS


def observation(row):
    raw = row.get("status_26")
    shared = row.get("shared") or {}
    if not isinstance(raw, str) or not re.fullmatch(r"0x[0-9A-Fa-f]{2}", raw):
        return "Unconfirmed"
    fields = [shared.get(k) for k in ("mode_id", "override", "noiseless")]
    if not all(type(value) is int for value in fields):
        return "Unconfirmed"
    reading = decode(int(raw, 16), *fields)
    if not reading.confirmed:
        return "Unconfirmed"
    fan = "Automatic" if reading.fan == "auto" else FAN_LABELS[reading.fan]
    return f"{POWER_LABELS[reading.mode]} / {fan}"


def replay(report):
    if report["system"]["model"] != "Acer Nitro AN516-74G1" or report["schema"] not in (
        "nitro-windows-observer-2",
        "nitro-windows-observer-3",
    ):
        raise ValueError("Unsupported report")
    if report["study"] not in {"guided", "modes", "fans", "turbo", "noiseless", "custom"}:
        raise ValueError("Expected a cooling study")
    total = matched = skipped = 0
    for index, window in enumerate(report["windows"], 1):
        rows = window["samples"]
        label = window["requested"]
        if window["observed"] not in ("marked_ready", "confirmed") or not rows:
            print(f"Step {index} skipped or unconfirmed by the operator")
            skipped += 1
            continue
        results = Counter(observation(row) for row in rows)
        extra = [r["shared"].get("turbo_candidate") for r in rows if "turbo_candidate" in r["shared"]]
        summary = ", ".join(f"{name} x{n}" for name, n in results.items())
        matched += results[label]
        total += len(rows)
        print(f"Step {index}  {results[label]}/{len(rows)} match  |  {summary}")
        if extra:
            print("    Acer 4/8 readings", extra)
    print(f"{matched}/{total} samples match the requested labels. Skipped steps {skipped}.")
    print("Matching a label does not prove how Acer activates a setting.")
    return matched, total, skipped


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Observer JSON file")
    args = parser.parse_args()
    try:
        replay(json.loads(args.report.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        parser.error("Choose an AN516-74G1 cooling report from nitro_observe or the guided capture.")
