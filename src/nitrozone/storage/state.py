"""Persistent settings, profile validation, and atomic state storage."""

import os
import json
import threading
import tempfile
from nitrozone.models.an516_74g1 import MAP_KEY, valid_mapping
from nitrozone.effects.lid import LID_MODES
from nitrozone.modes import needs_review
from nitrozone.backends.windows.protocol import ALL_MODES, VALID_FANS, POWER_ID, EFFECTS, VALID_FX, FX_ALIASES

# ---------------------------------------------------------------- State, Profiles & RGB Presets
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "nitro")
STATE_PATH = os.path.join(DATA_DIR, "state.json")


def default_led(
    on=True,
    zones=None,
    logo="00d4ff",
    effect="static",
    fx_mode="off",
    brightness=4,
    speed=3,
    wb=True,
    sens=1.5,
    fx_fps=10,
    smooth_fade=True,
    lid_mode="follow",
    lid_speed=2,
):
    return {
        "on": bool(on),
        "effect": effect,
        "fx_mode": fx_mode,
        "speed": int(speed),
        "brightness": int(brightness),
        "zones": list(zones or ["ffffff", "ffffff", "ffffff", "ffffff"]),
        "logo": logo,
        "lid_mode": lid_mode,
        "lid_speed": int(lid_speed),
        "white_balance": bool(wb),
        "sens": float(sens),
        "fx_fps": int(fx_fps),
        "smooth_fade": bool(smooth_fade),
    }


def default_snapshot(mode="ent", fan="auto", led=None):
    return {
        "mode": mode,
        "fan": fan,
        "led": dict(led or default_led()),
    }


def default_rgb_presets():
    return (
        ["Pure White", "Cyber Dual", "Nitro Red"],
        {
            "Pure White": default_led(zones=["ffffff"] * 4, logo="00d4ff", wb=True),
            "Cyber Dual": default_led(zones=["ff0078", "a855f7", "00d4ff", "00d4ff"], logo="ff0078", wb=True),
            "Nitro Red": default_led(zones=["ff1744"] * 4, logo="ff1744", wb=True),
        },
    )


def default_state():
    daily = default_snapshot(mode="ent", fan="auto", led=default_led(zones=["ffffff"] * 4, logo="00d4ff"))
    gaming = default_snapshot(
        mode="perf", fan="auto", led=default_led(zones=["ff0050", "ff0050", "00d4ff", "00d4ff"], logo="ff0050")
    )
    night = default_snapshot(
        mode="quiet", fan="auto", led=default_led(brightness=1, zones=["ff9933"] * 4, logo="ff9933")
    )
    rgb_order, rgb_map = default_rgb_presets()
    return {
        "version": 4,
        "active_profile": "Daily",
        "profile_order": ["Daily", "Gaming", "Night"],
        "profiles": {"Daily": daily, "Gaming": gaming, "Night": night},
        "active_rgb_preset": rgb_order[0],
        "rgb_preset_order": rgb_order,
        "rgb_presets": rgb_map,
        "last_state": json.loads(json.dumps(daily)),
        "settings": {
            "block_cc": False,
            "reapply_on_wake": False,
            "auto_power": False,
            "ac_mode": "ent",
            "battery_mode": "quiet",
            "idle_dim_secs": 0,
            "boot_led": True,
            "toast_osd": True,
            "charge_start": 70,
            "charge_stop": 80,
        },
    }


def _clean_hex(val, fallback):
    if isinstance(val, str):
        s = val.strip().lstrip("#").lower()
        if len(s) == 6 and all(c in "0123456789abcdef" for c in s):
            return s
    return fallback


def _clamp_int(val, lo, hi, fallback):
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return fallback


def _clamp_float(val, lo, hi, fallback):
    try:
        v = float(val)
        if v != v:  # NaN
            return fallback
        return round(max(lo, min(hi, v)), 2)
    except (TypeError, ValueError):
        return fallback


def _sanitize_led(led, fallback=None):
    fb = fallback or default_led()
    if not isinstance(led, dict):
        return json.loads(json.dumps(fb))
    zones_in = led.get("zones")
    fb_zones = fb["zones"]
    if isinstance(zones_in, list):
        zones = [_clean_hex(zones_in[i] if i < len(zones_in) else None, fb_zones[i]) for i in range(4)]
    else:
        zones = list(fb_zones)
    lid = led.get("lid_mode")
    eff = led.get("effect")
    eff = eff if eff in EFFECTS else fb["effect"]
    fx_raw = FX_ALIASES.get(led.get("fx_mode"), led.get("fx_mode"))
    fx_m = fx_raw if fx_raw in VALID_FX else fb["fx_mode"]
    return {
        "on": bool(led.get("on", fb["on"])),
        "effect": eff,
        "fx_mode": fx_m,
        "speed": _clamp_int(led.get("speed"), 1, 4, fb["speed"]),
        "brightness": _clamp_int(led.get("brightness"), 0, 4, fb["brightness"]),
        "zones": zones,
        "lid_mode": lid if isinstance(lid, str) and lid in LID_MODES else "follow",
        "lid_speed": _clamp_int(led.get("lid_speed"), 1, 4, 2),
        "logo": _clean_hex(led.get("logo"), fb["logo"]),
        "white_balance": bool(led.get("white_balance", fb["white_balance"])),
        "sens": _clamp_float(led.get("sens"), 0.5, 3.5, fb["sens"]),
        "fx_fps": _clamp_int(led.get("fx_fps"), 4, 15, fb["fx_fps"]),
        "smooth_fade": bool(led.get("smooth_fade", fb["smooth_fade"])),
    }


def _sanitize_snapshot(snap, fallback=None):
    fb = fallback or default_snapshot()
    if not isinstance(snap, dict):
        return json.loads(json.dumps(fb))
    # Retain legacy Turbo as inert data. Falling back to Entertainment here
    # would silently apply a different mode when the user starts the app.
    mode = snap.get("mode")
    fan = snap.get("fan")
    if mode != "turbo" and mode not in ALL_MODES:
        mode = fb["mode"]
    if fan not in ("turbo", "turbo_fan") and fan not in VALID_FANS:
        fan = fb["fan"]
    if not needs_review(mode, fan) and (
        (fan == "custom" and mode not in POWER_ID) or (fan == "noiseless" and mode != "ent")
    ):
        fan = "auto"
    return {
        "mode": mode,
        "fan": fan,
        "led": _sanitize_led(snap.get("led"), fb["led"]),
    }


def load_state(path=None, *, strict=False):
    path = path or STATE_PATH
    st = default_state()
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                saved = json.load(f)
            if strict:
                from .lifecycle import check_profile

                check_profile(saved)
            if not isinstance(saved, dict):
                return st

            # Sanitize settings
            if isinstance(saved.get("settings"), dict):
                s_in = saved["settings"]
                cfg = st["settings"]
                # Carry forward extension preferences without skipping validation
                # of any key that can drive a device action.
                cfg.update({k: v for k, v in s_in.items() if k not in cfg and k != "idle_dim_mins"})
                if not valid_mapping(cfg.get(MAP_KEY)):
                    cfg.pop(MAP_KEY, None)
                for bk in ("block_cc", "reapply_on_wake", "auto_power", "boot_led", "toast_osd"):
                    if bk in s_in:
                        cfg[bk] = bool(s_in[bk])
                if s_in.get("ac_mode") in ALL_MODES:
                    cfg["ac_mode"] = s_in["ac_mode"]
                if s_in.get("battery_mode") in ALL_MODES:
                    cfg["battery_mode"] = s_in["battery_mode"]
                if "turbo" in (s_in.get("ac_mode"), s_in.get("battery_mode")):
                    # Never run a fallback automation until the user reviews it.
                    cfg["auto_power"] = False
                if "idle_dim_secs" in s_in:
                    cfg["idle_dim_secs"] = _clamp_int(s_in["idle_dim_secs"], 0, 3600, 0)
                elif "idle_dim_mins" in s_in:
                    cfg["idle_dim_secs"] = _clamp_int(s_in["idle_dim_mins"], 0, 60, 0) * 60
                ch_st = _clamp_int(s_in.get("charge_start"), 40, 95, 70)
                ch_sp = _clamp_int(s_in.get("charge_stop"), 50, 100, 80)
                if ch_st >= ch_sp:
                    ch_st, ch_sp = 70, 80
                cfg["charge_start"], cfg["charge_stop"] = ch_st, ch_sp

            # Sanitize last_state
            st["last_state"] = _sanitize_snapshot(saved.get("last_state"), st["last_state"])

            last = st["last_state"]
            if strict and any(last[k] != saved["last_state"][k] for k in ("mode", "fan")):
                raise ValueError("Unrecognized saved cooling settings.")
            if needs_review(last.get("mode"), last.get("fan")):
                st["settings"]["auto_power"] = False

            # Sanitize global profiles
            if isinstance(saved.get("profiles"), dict) and saved["profiles"]:
                clean_profs = {}
                for k, v in saved["profiles"].items():
                    if isinstance(k, str) and k.strip():
                        clean_profs[k.strip()[:16]] = _sanitize_snapshot(v)
                if clean_profs:
                    raw_order = saved.get("profile_order") if isinstance(saved.get("profile_order"), list) else []
                    order = [k for k in raw_order if k in clean_profs]
                    for k in clean_profs:
                        if k not in order:
                            order.append(k)
                    st["profiles"] = clean_profs
                    st["profile_order"] = order
            ap = saved.get("active_profile")
            st["active_profile"] = ap if ap in st["profiles"] else st["profile_order"][0]

            # Sanitize RGB presets
            if isinstance(saved.get("rgb_presets"), dict) and saved["rgb_presets"]:
                clean_rgb = {}
                for k, v in saved["rgb_presets"].items():
                    if isinstance(k, str) and k.strip():
                        clean_rgb[k.strip()[:16]] = _sanitize_led(v)
                if clean_rgb:
                    raw_ro = saved.get("rgb_preset_order") if isinstance(saved.get("rgb_preset_order"), list) else []
                    ro = [k for k in raw_ro if k in clean_rgb]
                    for k in clean_rgb:
                        if k not in ro:
                            ro.append(k)
                    st["rgb_presets"] = clean_rgb
                    st["rgb_preset_order"] = ro
            ar = saved.get("active_rgb_preset")
            st["active_rgb_preset"] = ar if ar in st["rgb_presets"] else st["rgb_preset_order"][0]

            return st
        except Exception as e:
            if strict:
                raise
            print("load_state error, using defaults:", e)
    return st


_STATE_WRITE_LOCK = threading.Lock()


def save_state(st, path=None):
    path = os.path.abspath(path or STATE_PATH)
    folder = os.path.dirname(path)
    with _STATE_WRITE_LOCK:
        os.makedirs(folder, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=folder, prefix="state-", suffix=".tmp", delete=False
            ) as f:
                tmp = f.name
                json.dump(st, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)


def load_with_backup(path=None, *, version="2.1.0", strict=False):
    """Keep a byte-for-byte pre-upgrade copy. Never replace an existing backup."""
    from pathlib import Path

    original = Path(path or STATE_PATH)
    if strict:
        from .lifecycle import ensure_plain_folder, linked

        ensure_plain_folder(original.parent)
        if linked(original) or (original.exists() and not original.is_file()):
            raise OSError("Invalid NitroZone profile path.")
    if original.is_file():
        backup = original.with_name(f"state.before-{version}.json")
        if strict and linked(backup):
            raise OSError("Invalid NitroZone backup path.")
        if not backup.exists():
            raw = original.read_bytes()
            try:
                with backup.open("xb") as fp:
                    fp.write(raw)
                    fp.flush()
                    os.fsync(fp.fileno())
            except FileExistsError:
                pass
    return load_state(original, strict=strict)
