"""Per-user upgrade and uninstall rules. No Qt, hardware calls or recursive deletion."""

import json
import re
import stat
from pathlib import Path

from . import legacy

CONSENT = "hardware-opt-in-v1"
_BACKUP = re.compile(r"state\.before-\d+\.\d+\.\d+(?:-rc\.\d+)?\.json")
_TEMP = re.compile(r"state-[a-z0-9_]{8}\.tmp")


def linked(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def ensure_plain_folder(folder):
    for part in (folder, *folder.parents):
        if linked(part):
            raise OSError("NitroZone data path contains a link or junction.")


def profile_file(name):
    return name == "state.json" or bool(_BACKUP.fullmatch(name))


def transient_file(name):
    return name in (CONSENT, "error.log", "error.log.old", "state.json.tmp") or bool(_TEMP.fullmatch(name))


def looks_like_profile(data):
    return isinstance(data, dict) and all(
        isinstance(data.get(key), dict) for key in ("profiles", "settings", "last_state")
    )


def check_profile(data):
    """The interactive launcher must not silently substitute a factory profile."""
    if not looks_like_profile(data) or not data["profiles"]:
        raise ValueError("Unrecognized NitroZone profile file.")
    if not isinstance(data.get("version", 1), int) or data.get("version", 1) > 4:
        raise ValueError("This profile needs a newer version of NitroZone.")
    snap = data["last_state"]
    if not isinstance(snap.get("led"), dict) or not all(
        isinstance(snap.get(k), str) and snap[k] for k in ("mode", "fan")
    ):
        raise ValueError("The saved startup settings are incomplete.")


def approved(folder):
    marker = folder / CONSENT
    state = folder / "state.json"
    return (
        state.is_file()
        and not linked(state)
        and not linked(marker)
        and marker.is_file()
        and marker.read_bytes() == b"enabled\n"
    )


def remember_choice(folder):
    folder.mkdir(exist_ok=True, parents=True)
    ensure_plain_folder(folder)
    marker = folder / CONSENT
    if linked(marker):
        raise OSError("Invalid authorization file.")
    marker.unlink(missing_ok=True)
    with marker.open("xb") as stream:
        stream.write(b"enabled\n")


def clean_user_data(folder: Path, *, remove_profiles=False):
    """Preserve unrelated files, even within the shared 'nitro' directory."""
    ensure_plain_folder(folder)
    if not folder.exists():
        return []
    skipped = []
    for item in folder.iterdir():
        name = item.name
        profile = profile_file(name)
        old = name in (legacy.PROFILE, legacy.LOG)
        if (profile or old) and not remove_profiles:
            continue
        if not (profile or old or transient_file(name)):
            continue
        try:
            if linked(item) or not item.is_file():
                skipped.append(name)
                continue
            if profile:
                check_profile(json.loads(item.read_text(encoding="utf-8-sig")))
            if old and not legacy.recognized(item):
                skipped.append(name)
                continue
            item.unlink()
        except (ValueError, OSError, RecursionError):
            skipped.append(name)
    if not any(folder.iterdir()):
        folder.rmdir()
    return skipped
