"""Source checkout convenience wrapper. End users launch the installer directly."""

import hashlib
import os
import runpy
from pathlib import Path

build = runpy.run_path(str(Path(__file__).with_name("build_windows.py")))
exe = build["RELEASE"] / build["FILENAME"]
digest = exe.with_suffix(".exe.sha256")
if not exe.is_file() or not digest.is_file():
    raise SystemExit("Run release.bat first, then open the installer in release.")
with exe.open("rb") as stream:
    if (
        digest.read_text(encoding="ascii").strip()
        != f"{hashlib.file_digest(stream, 'sha256').hexdigest()}  {exe.name}"
    ):
        raise SystemExit("Checksum mismatch. Rerun release.bat.")
os.startfile(exe)
