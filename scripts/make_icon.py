"""Render the Windows executable icon from the same artwork as the header."""

from pathlib import Path
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from nitrozone.ui.brand import ICON_SIZES, badge


def png(size):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not badge(size).save(buffer, "PNG"):
        raise RuntimeError(f"Failed to render the {size}px icon")
    return bytes(buffer.data())


def main():
    app = QApplication.instance() or QApplication([])
    dest = ROOT / "assets" / "nitro.ico"
    # ICO files hold one directory entry per resolution. A size byte of 0 denotes 256px.
    images = {n: png(n) for n in ICON_SIZES}
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    for n, data in images.items():
        header += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    dest.write_bytes(header + b"".join(images.values()))
    print("Created", dest)
    app.quit()


if __name__ == "__main__":
    main()
