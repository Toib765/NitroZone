"""Offline, read-only validation of CC40 records from dchu_log_*.txt."""

import argparse
from collections import Counter
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nitrozone.backends.windows.sensors import status
from nitrozone.backends.windows.protocol import fan_table


class Capture:
    """Only two read methods exist. No native transport or hardware operations."""

    def __init__(self, sample):
        self.sample = sample

    def get_buffer(self, cmd):
        if cmd != 12:
            raise ValueError("Only temperature and fan status can be decoded")
        return 12, self.sample

    def read_appset(self, group, key, length):
        return bytes(length)


def summarize(folder):
    counts = Counter()
    tables = {fan_table(mode): mode for mode in ("ent", "perf")}
    for path in sorted(folder.glob("dchu_log_*.txt")):
        counts["capture files"] += 1
        previous = {}
        cooling = {}
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if "[CC40:" not in line:
                    continue
                code = re.search(r" (ReadAppSettings|WriteAppSettings) .* ret=(-?\d+)", line)
                if code:
                    counts[f"{code[1]} result {code[2]}"] += 1
                block = re.search(r"GetDCHU_Data_Buffer cmd=0xC\(12\) out=\[([a-f0-9 ]+)\] ret=12\b", line, re.I)
                if block:
                    sample = status(Capture(bytes.fromhex(block[1])))
                    if sample["ret"] != 12:
                        counts["short sensor records"] += 1
                        continue
                    counts["decoded sensor records"] += 1
                    current = sample["mode_byte"]
                    counts[f"status byte 26 = 0x{current:02X}"] += 1
                    # Adjacent successful readings from one process in one
                    # capture. A gap may span additional user actions.
                    tag = re.search(r"\[(CC40:\d+)\]", line)
                    if tag:
                        last = cooling.get(tag[1])
                        if last is not None and last != current and 0x20 in (last, current):
                            counts[f"adjacent status 0x{last:02X} to 0x{current:02X}"] += 1
                        cooling[tag[1]] = current
                    if sample["suspect"]:
                        counts["unverified sensor records"] += 1
                    if sample["gpu"] is None:
                        counts["GPU sleep markers"] += 1
                frame = re.search(r"\[(CC40:\d+)\] SetDCHU_DataEx .*?data=\[(2c [a-f0-9 ]+)\].*?ret=4\b", line, re.I)
                if frame:
                    packet = bytes.fromhex(frame[2])
                    if len(packet) == 256:
                        counts["accepted CC40 light packets"] += 1
                        last = previous.get(frame[1])
                        if (
                            last
                            and last[:33] == packet[:33]
                            and last[33:36] != packet[33:36]
                            and last[36:] == packet[36:]
                        ):
                            counts["only lid RGB changed"] += 1
                        previous[frame[1]] = packet
                table = re.search(r"SetDCHU_DataEx .*data=\[(29 [a-f0-9 ]+)\]", line, re.I)
                if table:
                    match = tables.get(bytes.fromhex(table[1]), "other")
                    counts[f"fan table {match}"] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder containing original DCHU text logs")
    args = parser.parse_args()
    result = summarize(args.folder)
    if not result:
        parser.error("No matching log files found")
    for name, count in sorted(result.items()):
        print(f"{name:<36} {count:>6}")
