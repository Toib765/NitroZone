"""Collect installed wheel license files without including a developer environment."""

import shutil
import sys
from importlib import metadata
from pathlib import Path

target = Path(__file__).resolve().parents[1] / "dist/NitroZone/notices"


def collect():
    target.mkdir(parents=True, exist_ok=True)
    manifest = [
        "NitroZone includes the following packages. See the accompanying notices.",
        f"CPython {sys.version.split()[0]}   https://www.python.org/",
    ]
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", target / "Python-LICENSE.txt")
    for package in ("PySide6-Essentials", "shiboken6", "numpy", "Pillow", "PyAudioWPatch", "PyInstaller"):
        dist = metadata.distribution(package)
        manifest.append(f"{package} {dist.version}   https://pypi.org/project/{package}/{dist.version}/")
        copied = 0
        for f in dist.files or ():
            if ".." in f.parts or f.is_absolute():
                continue
            if not (
                f.name.lower().startswith(("license", "copying", "notice", "copyright"))
                or "licenses" in [s.lower() for s in f.parts]
            ):
                continue
            src = Path(dist.locate_file(f))
            if not src.is_file() or src.suffix.lower() not in ("", ".txt", ".md", ".rst", ".html"):
                continue
            out = target / package / Path(*f.parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, out)
            copied += 1
        if not copied:
            manifest.append(f"Review required for {package}. No license text was found in the wheel.")
            print(manifest[-1])
    (target / "THIRD-PARTY.txt").write_text("\n".join(manifest) + "\n", encoding="utf-8")


if __name__ == "__main__":
    collect()
