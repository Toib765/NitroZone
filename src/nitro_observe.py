"""Windows evidence collector for Acer Nitro AN516-74G1. Standard library only.

Use --study modes for the three Acer power modes with Automatic fans.
Use --study turbo separately for Turbo fan under Performance, if selectable.
No arguments gives an inventory only. This script never loads the tray app.
"""

import argparse
import ctypes as C
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

MODELS = {"AN516-74G1", "NITRO AN516-74G1", "ACER NITRO AN516-74G1"}
STUDIES = {
    "inventory": (),
    "idle": ("Leave the current settings unchanged",),
    "modes": (
        "Performance / Automatic",
        "Entertainment / Automatic",
        "Performance / Automatic",
        "Quiet / Automatic",
        "Performance / Automatic",
    ),
    "turbo": (
        "Performance / Automatic",
        "Performance / Turbo fan",
        "Performance / Automatic",
    ),
    "custom": (
        "Performance / Automatic",
        "Performance / Custom",
        "Performance / Automatic",
    ),
    "noiseless": (
        "Entertainment / Automatic",
        "Entertainment / Noiseless",
        "Entertainment / Automatic",
    ),
    "fans": (
        "Performance / Automatic",
        "Performance / Maximum",
        "Performance / Automatic",
    ),
    "lid": (
        "Static / white keyboard / red lid",
        "Static / white keyboard / blue lid",
        "Static / white keyboard / red lid",
    ),
    "brightness": ("Static / level 2", "Static / level 3", "Static / level 2"),
}
ON_AC = {"modes", "fans", "turbo", "custom", "noiseless"}
# Only previously observed CC40 reads. A shared preference is not an EC readback.
COOLING = {"mode_id": (1, 1, 1), "override": (4, 5, 1), "noiseless": (4, 9, 1)}
LIGHT = {"effect": (2, 32, 1), "level": (2, 35, 1), "enabled": (2, 80, 1)}
COLORS = {
    name: (2, k, 3)
    for name, k in zip(("z1", "z2", "z3", "z4", "lid"), (85, 89, 93, 10, 13))
}
SYSTEM32 = 0x800
DLL_DIR = 0x100
U8 = C.c_ubyte
BLOCK = C.POINTER(U8)


class StopStudy(Exception):
    """Fixed messages only. Never write native exception strings into the report."""


def identity():
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS"
    ) as key:

        def value(name):
            try:
                return str(winreg.QueryValueEx(key, name)[0]).strip()
            except OSError:
                return ""

        return {
            name: value(name)
            for name in (
                "SystemManufacturer",
                "SystemProductName",
                "BaseBoardProduct",
                "BIOSVersion",
            )
        }


def check_model(info):
    if (
        info.get("SystemManufacturer", "").strip().upper()
        not in {"ACER", "ACER INC", "ACER INC."}
        or info.get("SystemProductName", "").strip().upper() not in MODELS
    ):
        raise StopStudy("Expected an Acer Nitro AN516-74G1. No OEM library loaded.")


def system_dll(name):
    return C.WinDLL(name, use_last_error=True, winmode=SYSTEM32)


def oem_root():
    # Ask Windows for Program Files (x86), ignoring environment and working directory.
    path = C.create_unicode_buffer(260)
    folder = system_dll("shell32.dll").SHGetFolderPathW
    folder.argtypes = [C.c_void_p, C.c_int, C.c_void_p, C.c_ulong, C.c_wchar_p]
    if folder(None, 0x2A, None, 0, path) or not path.value:
        raise StopStudy("Cannot locate Program Files (x86).")
    return Path(path.value) / "ControlCenter"


def approved_file(root, name):
    candidate = root / name
    try:
        # Never follow a redirected ControlCenter directory or a linked DLL.
        if (
            candidate.is_absolute()
            and candidate.is_file()
            and candidate.resolve(strict=True) == candidate
        ):
            return candidate
    except (OSError, RuntimeError):
        pass
    return None


def file_version(path):
    if not path:
        return None
    try:
        api = system_dll("version.dll")
        size = api.GetFileVersionInfoSizeW(str(path), None)
        if not 0 < size <= 4 * 1024 * 1024:
            return None
        data = C.create_string_buffer(size)
        value, length = C.c_void_p(), C.c_uint()
        if not api.GetFileVersionInfoW(str(path), 0, size, data):
            return None
        if not api.VerQueryValueW(data, "\\", C.byref(value), C.byref(length)):
            return None
        if not value.value or length.value < 16:
            return None
        magic, _, hi, lo = (C.c_uint32 * 4).from_address(value.value)
        if magic == 0xFEEF04BD:
            return f"{hi >> 16}.{hi & 65535}.{lo >> 16}.{lo & 65535}"
    except (OSError, AttributeError):
        pass
    return None


def inventory():
    if sys.platform != "win32" or C.sizeof(C.c_void_p) != 8:
        raise StopStudy("Run with 64-bit Python on Windows.")
    info = identity()
    check_model(info)
    root = oem_root()
    choices = ("DCHU/InsydeDCHU.dll", "InsydeDCHU.dll")
    files = {
        name: approved_file(root, name)
        for name in (*choices, "CC40.exe", "DCHU/DCHUService.exe")
    }
    selected = next((name for name in choices if files[name]), None)

    def label(key):
        value = info.get(key, "")
        return value if re.fullmatch(r"[a-zA-Z0-9._() -]{1,40}", value) else None

    summary = {
        "model": "Acer Nitro AN516-74G1",
        "bios": label("BIOSVersion"),
        "board": label("BaseBoardProduct"),
        "windows_build": sys.getwindowsversion().build,
        "oem_files": {
            name: {"found": bool(path), "version": file_version(path)}
            for name, path in files.items()
        },
        "selected_library": selected,
    }
    return summary, files.get(selected)


def power():
    # SYSTEM_POWER_STATUS has four initial BYTEs followed by two DWORDs.
    status = (U8 * 12)()
    valid = system_dll("kernel32.dll").GetSystemPowerStatus(status)
    return {
        "ac": {0: False, 1: True}.get(status[0]) if valid else None,
        "battery_pct": status[2] if valid and status[2] <= 100 else None,
        "display_count": system_dll("user32.dll").GetSystemMetrics(80) or None,
    }


def reserve_session():
    # Same session name as the tray. No signal to an existing controller.
    kernel = system_dll("kernel32.dll")
    create = kernel.CreateMutexW
    create.argtypes = [C.c_void_p, C.c_int, C.c_wchar_p]
    create.restype = C.c_void_p
    C.set_last_error(0)
    handle = create(None, 0, r"Local\NitroZoneTray")
    if not handle or C.get_last_error() == 183:
        if handle:
            kernel.CloseHandle(C.c_void_p(handle))
        raise StopStudy(
            "Use Quit in the NitroZone tray or close the other observer first."
        )
    return handle


class Reader:
    """The only OEM entry points used in this file are the two getters below."""

    def __init__(self, path):
        lib = C.CDLL(str(path), winmode=DLL_DIR | SYSTEM32)
        self._status = lib.GetDCHU_Data_Buffer
        self._status.argtypes = [C.c_int, BLOCK]
        self._status.restype = C.c_int
        self._shared = lib.ReadAppSettings
        self._shared.argtypes = [C.c_int, C.c_int, C.c_int, BLOCK]
        self._shared.restype = C.c_int

    def sample(self, study):
        data = (U8 * 1024)()
        if self._status(0x0C, data) != 12 or not any(data[:27]):
            raise StopStudy("No valid status reply. Collection stopped without retry.")
        row = decode(data)
        fields = LIGHT if study in ("lid", "brightness") else COOLING
        if study == "turbo":
            # CC40 reads a single byte here. Keep this candidate out of the control path.
            fields = {**fields, "turbo_candidate": (4, 8, 1)}
        if study == "lid":
            fields = {**fields, **COLORS}
        row["shared"] = {}
        for key, (group, index, size) in fields.items():
            buf = (U8 * 32)()
            code = self._shared(group, index, size, buf)
            value = buf[0] if size == 1 else bytes(buf[:size]).hex()
            row["shared"][key] = value if code == 4096 else None
        return row


def decode(data):
    def rpm(offset):
        raw = data[offset] * 256 + data[offset + 1]
        return round(2156220 / raw) if raw else 0

    sleep = data[25] == 0 and data[21] == 0x14
    return {
        "status_26": f"0x{data[26]:02X}",
        "fan1_rpm": rpm(2),
        "fan2_rpm": rpm(4),
        "cpu_c": data[18] if 0 < data[18] < 128 else None,
        "gpu_c": data[21] if not sleep and 0 < data[21] < 128 else None,
        "gpu_sleep_marker": sleep,
    }


def summarize(report):
    # A stable A-B-A sequence is one repeat, even if each stage has many samples.
    windows = report["windows"]

    def stable_value(w):
        rows = w["samples"]
        if w["observed"] != "confirmed" or len(rows) != 5:
            return None
        if report["study"] in ON_AC:
            values = {r["status_26"] for r in rows}
        else:
            values = {
                r["shared"].get("lid" if report["study"] == "lid" else "level")
                for r in rows
            }
        return next(iter(values)) if len(values) == 1 else None

    # Each power comparison has its own return to Performance. Do not join
    # adjacent rounds or let a skipped step move the following labels.
    triples = []
    steps = STUDIES[report["study"]]
    groups = []
    if len(steps) >= 3:
        for start in range(0, len(windows), len(steps)):
            for offset in range(0, len(steps) - 2, 2):
                group = windows[start + offset : start + offset + 3]
                if (
                    tuple(w["requested"] for w in group) == steps[offset : offset + 3]
                    and len({w["cycle"] for w in group}) == 1
                ):
                    groups.append(group)
    for group in groups:
        rows = [r for w in group for r in w["samples"]]
        if len({(r["ac"], r["display_count"]) for r in rows}) != 1:
            continue
        if any(r["ac"] is None or not r["display_count"] for r in rows):
            continue
        if report["study"] == "lid":
            # Compare only while the shared keyboard, effect and level all stayed fixed.
            fields = ("z1", "z2", "z3", "z4", "effect", "enabled", "level")
            keyboard = {tuple(r["shared"].get(k) for k in fields) for r in rows}
            if len(keyboard) != 1 or None in next(iter(keyboard)):
                continue
        a, b, c = [stable_value(w) for w in group]
        if a is not None and b is not None and a == c and a != b:
            triples.append(f"{group[1]['requested']} | {a} -> {b} -> {c}")
    return {
        "complete_windows": sum(len(w["samples"]) == 5 for w in windows),
        "pattern_source": {"brightness": "shared.level", "lid": "shared.lid"}.get(
            report["study"], "status_26"
        ),
        "candidate_patterns": dict(Counter(triples)),
        "missing_shared_values": sum(
            v is None
            for w in windows
            for r in w["samples"]
            for v in r["shared"].values()
        ),
    }


def choice(prompt, message, options):
    while True:
        answer = prompt(message).strip().lower()
        if answer == "q":
            raise StopStudy("Ended by operator.")
        if answer in options:
            return answer
        print("Use one of the choices shown below. Press Enter after each answer.")


def collect(report, reader, cycles, prompt=input, sleep=time.sleep, context=power):
    study = report["study"]
    start = time.monotonic()
    if study == "idle":
        cycles = 1
    for cycle in range(1, cycles + 1):
        for number, label in enumerate(STUDIES[study], 1):
            if study in ON_AC and context()["ac"] is not True:
                raise StopStudy("AC power is required for this comparison.")
            print(f"\nStep {number} of {len(STUDIES[study])}  |  Round {cycle} of {cycles}")
            if study in ON_AC:
                mode, fan = label.split(" / ")
                print(f"  Acer > System Monitor > Top right     {mode}")
                print(f"  FAN speed control                     {fan}")
                print("  Already selected? Leave it as it is. Come back here.")
                if fan == "Custom":
                    print("  Keep the existing curve. Skip if Acer asks you to edit it.")
            else:
                print(label)
            reply = ""
            if study != "idle":
                reply = choice(
                    prompt,
                    "Ready? Press Enter. Greyed out? Type s + Enter. Quit with q + Enter. ",
                    ("", "s"),
                )
            window = {
                "cycle": cycle,
                "requested": label,
                "samples": [],
                "observed": "unconfirmed",
            }
            report["windows"].append(window)
            if study != "idle" and reply == "s":
                window["observed"] = "skipped"
                continue
            print("Reading for about 4 seconds. Leave Acer unchanged...", flush=True)
            for i in range(5):
                if i:
                    sleep(1)
                observation = context()
                if study in ON_AC and observation["ac"] is not True:
                    raise StopStudy("AC power unavailable. Stopped.")
                sample = reader.sample(study)
                window["samples"].append(
                    {
                        "seconds": round(time.monotonic() - start, 2),
                        **observation,
                        **sample,
                    }
                )
            if study != "idle":
                question = (
                    "Do both names still match in Acer"
                    if study in ON_AC
                    else "Did the lighting stay as requested"
                )
                verdict = choice(
                    prompt,
                    question + "? Type y, n or ? then Enter (q to finish): ",
                    ("y", "n", "?"),
                )
                window["observed"] = {"y": "confirmed", "n": "different"}.get(
                    verdict, "unconfirmed"
                )
            latest = window["samples"][-1]
            print("Fan readings (RPM):", latest["fan1_rpm"], latest["fan2_rpm"])
            if study == "turbo":
                print("Extra Acer reading:", latest["shared"]["turbo_candidate"])
            if study in ("lid", "brightness"):
                print("Shared settings:", latest["shared"])
            else:
                print(
                    "Status byte 26:",
                    " ".join(r["status_26"] for r in window["samples"]),
                )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--study", choices=STUDIES, default="inventory")
    parser.add_argument(
        "--cycles",
        type=int,
        choices=(1, 2, 3),
        default=1,
        help="rounds to record (default 1)",
    )
    args = parser.parse_args(argv)
    report = {"schema": "nitro-windows-observer-2", "study": args.study, "windows": []}
    try:
        report["system"], library = inventory()
        report["initial"] = power()
    except (OSError, StopStudy) as exc:
        print(
            str(exc)
            if isinstance(exc, StopStudy)
            else "Could not read the Windows inventory."
        )
        return 1

    status, handle = "complete", None
    try:
        if args.study != "inventory":
            if library is None:
                raise StopStudy("No approved ControlCenter DLL found. Inventory only.")
            handle = reserve_session()
            if args.study in ON_AC and report["initial"]["ac"] is not True:
                raise StopStudy("Use AC power for this study. Inventory only.")
            print(
                "Use only Acer Control Center. Skip unavailable settings. Keep workload and displays unchanged."
            )
            print("Remember your starting settings and restore them in Acer when done.")
            if args.study == "modes":
                print(
                    "Keep Automatic throughout. We return to Performance after each comparison."
                )
            elif args.study == "turbo":
                print(
                    "Keep Performance throughout. Turbo fan is a fan choice. Skip it if unavailable."
                )
            elif args.study == "custom":
                print("Leave Performance on. Keep your existing Custom profile unchanged.")
            elif args.study == "noiseless":
                print("Leave Entertainment on. Skip Noiseless if you cannot select it.")
            collect(report, Reader(library), args.cycles)
    except StopStudy as exc:
        status = str(exc)
    except (EOFError, KeyboardInterrupt):
        status = "Interrupted by operator."
    except (OSError, AttributeError):
        status = "OEM read or load unavailable. Check the original Acer installation."
    finally:
        if handle:
            system_dll("kernel32.dll").CloseHandle(C.c_void_p(handle))
    report["outcome"] = status
    report["summary"] = summarize(report)
    path = Path(f"nitro-{args.study}-{datetime.now():%Y%m%d-%H%M%S-%f}.json")
    try:
        with path.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
    except OSError:
        print("Cannot save report here. Use a writable folder.")
        return 1
    print("Study result:", status)
    print("Saved here (review before sharing):", path.absolute())
    if report["summary"]["candidate_patterns"]:
        print(
            "Observed A-B-A cycles (correlation only):",
            report["summary"]["candidate_patterns"],
        )
    if args.study not in ("inventory", "idle"):
        print("Restore your previous settings in Acer Control Center now.")
    return int(status != "complete")


if __name__ == "__main__":
    sys.exit(main())
