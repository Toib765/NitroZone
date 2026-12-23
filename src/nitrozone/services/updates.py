"""One user-requested lookup. Never execute a download or follow a release-supplied URL."""

import json
import re
from urllib.error import HTTPError

from nitrozone.version import VERSION

RELEASES = "https://github.com/Toib765/NitroZone/releases/latest"
API = "https://api.github.com/repos/Toib765/NitroZone/releases/latest"


def update_message(release, current=VERSION):
    if (
        not isinstance(release, dict)
        or release.get("draft") is not False
        or release.get("prerelease") is not False
    ):
        raise ValueError("Expected a public stable release.")
    tag = release.get("tag_name")
    stable = re.fullmatch(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})", tag) if isinstance(tag, str) else None
    if not stable:
        raise ValueError("Unexpected release tag.")
    version = tuple(map(int, stable.groups()))
    base = tuple(map(int, current.partition("-")[0].split(".")))
    name = tag.removeprefix("v")
    if version > base or (version == base and "-rc." in current):
        assets = release.get("assets")
        if not isinstance(assets, list):
            raise ValueError("Expected the stable release assets.")
        uploaded = {
            item["name"]
            for item in assets
            if isinstance(item, dict) and isinstance(item.get("name"), str)
            and item.get("state") == "uploaded" and type(item.get("size")) is int and item["size"] > 0
        }
        setup = f"NitroZone-{name}-windows-x64-setup.exe"
        if not {setup, setup + ".sha256"} <= uploaded:
            return f"Version {name} is listed. The Windows installer or checksum is missing.", False
        return f"Version {name} is available on GitHub.", True
    if version < base:
        return f"Your build is ahead of the latest stable version ({name}).", False
    return "You have the latest stable version.", False


def check_latest():
    from urllib.request import Request, urlopen

    try:
        request = Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "NitroZone"})
        with urlopen(request, timeout=6) as response:
            raw = response.read(512 * 1024 + 1)
            if len(raw) > 512 * 1024:
                raise ValueError("Unexpected response size.")
            return update_message(json.loads(raw))
    except HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return "No public stable release was found.", False
        if exc.code in (403, 429):
            return "GitHub declined this check or limited requests. Try again later.", False
    except (ValueError, RecursionError):
        return "Could not verify the stable GitHub release details. Try again later.", False
    except OSError:
        pass
    return "GitHub could not be reached. Try again later.", False
