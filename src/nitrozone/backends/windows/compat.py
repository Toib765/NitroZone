"""Fail closed before loading the OEM DLL. No hardware probing or overrides."""

import os

SUPPORTED_MODELS = frozenset({"AN516-74G1", "ACER NITRO AN516-74G1", "NITRO AN516-74G1"})


def read_identity():
    if os.name != "nt":
        raise RuntimeError("NitroZone hardware access requires Windows")
    import winreg

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as key:

        def value(name):
            try:
                return str(winreg.QueryValueEx(key, name)[0]).strip()
            except OSError:
                return ""

        return {
            name: value(name) for name in ("SystemManufacturer", "SystemProductName", "BIOSVersion", "BaseBoardProduct")
        }


def validate_identity(identity):
    model = identity.get("SystemProductName", "").strip().upper()
    manufacturer = identity.get("SystemManufacturer", "").strip().upper()
    if model not in SUPPORTED_MODELS or manufacturer not in {"ACER", "ACER INC.", "ACER INC"}:
        raise RuntimeError(
            f"Unsupported or unidentified system ({manufacturer or 'unknown vendor'}): {model or '(unknown)'}. Hardware access blocked."
        )
    return identity


def require_supported_hardware():
    identity = validate_identity(read_identity())
    print(
        f"Model whitelist matched: {identity['SystemProductName']}; BIOS: {identity.get('BIOSVersion') or 'unknown'} (firmware revision not independently verified)"
    )
    return identity
