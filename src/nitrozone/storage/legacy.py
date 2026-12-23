"""Recognize the two pre-state.json artifacts observed on the AN516-74G1.

The roaming folder name is shared. A matching filename alone proves nothing.
Do not import hardware components here or use old settings for restoration.
"""

import json
import re

PROFILE = "profile.json"
LOG = "apply.log"
_MODES = ("ent", "quiet", "perf", "turbo")
_FLAGS = ("reapply_on_wake", "block_cc", "auto_power")
_EFFECT = r"(?:static|breathing|cycle|wave|random|dance|tempo|blink)"
_RECORD = re.compile(
    r"--- [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}\n"
    r"mode (?:ent|quiet|perf|turbo) OK\n"
    rf"led {_EFFECT} speed [1-4] bright [0-4] OK\n"
    r"charge limit [0-9]{2}-(?:[0-9]{2}|100) OK"
)


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate profile field")
    return data


def _profile(data):
    if not isinstance(data, dict) or set(data) != {
        "mode", "fan", *_FLAGS, "ac_mode", "battery_mode", "led", "charge"
    }:
        return False
    led, charge = data["led"], data["charge"]
    return (
        all(data[key] in _MODES for key in ("mode", "ac_mode", "battery_mode"))
        and data["fan"] in ("auto", "max", "custom", "noiseless")
        and all(type(data[key]) is bool for key in _FLAGS)
        and isinstance(led, dict)
        and set(led) == {"effect", "speed", "brightness", "zones", "logo"}
        and isinstance(led["effect"], str)
        and re.fullmatch(_EFFECT, led["effect"]) is not None
        and type(led["speed"]) is int and 1 <= led["speed"] <= 4
        and type(led["brightness"]) is int and 0 <= led["brightness"] <= 4
        and isinstance(led["zones"], list) and len(led["zones"]) == 4
        and all(isinstance(c, str) and re.fullmatch("[0-9a-fA-F]{6}", c) for c in (*led["zones"], led["logo"]))
        and isinstance(charge, dict)
        and set(charge) == {"what", "start", "stop"}
        and charge["what"] == "limit"
        and type(charge["start"]) is int and type(charge["stop"]) is int
        and 0 < charge["start"] < charge["stop"] <= 100
    )


def recognized(path):
    """Caller checks for ordinary files first. Refuse mixed logs and partial records."""
    if path.name not in (PROFILE, LOG):
        return False
    limit = 16384 if path.name == PROFILE else 1024 * 1024
    with path.open("rb") as stream:
        payload = stream.read(limit + 1)
    if len(payload) > limit:
        return False
    text = payload.decode("utf-8-sig")
    if path.name == PROFILE:
        return _profile(json.loads(text, object_pairs_hook=_unique))
    lines = text.replace("\r\n", "\n").strip("\n").split("\n")
    lines = [line for line in lines if line]
    return bool(lines) and all(
        _RECORD.fullmatch("\n".join(lines[i:i + 4])) for i in range(0, len(lines), 4)
    )
