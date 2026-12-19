"""The upright Nitro lid emblem for the RGB preview, header and executable."""

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF, QRadialGradient

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

# Front view of a Nitro lid. Both uprights are vertical and the right stem
# extends below the left one. Center the whole bounding box, including the tip.
_MARK = QPolygonF(
    [
        QPointF(0, 0),
        QPointF(39, 53),
        QPointF(54, 16),
        QPointF(54, 102),
        QPointF(30, 141),
        QPointF(30, 76),
        QPointF(17, 57),
        QPointF(17, 97),
        QPointF(0, 81),
    ]
)


def draw_lid_mark(painter, square, color=None, *, glow=True):
    """Draw inside a square, preserving the upright aspect ratio at any scale."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(square.center())
    size = min(square.width(), square.height())
    painter.setPen(Qt.PenStyle.NoPen)
    if glow:
        light = QColor(color or "#ffad3d")
        light.setAlpha(54)
        halo = QRadialGradient(0, 0, size * 0.49)
        halo.setColorAt(0, light)
        light.setAlpha(0)
        halo.setColorAt(1, light)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(0, 0), size * 0.49, size * 0.49)
    scale = size * (0.74 if color is None else 0.61) / _MARK.boundingRect().height()
    painter.scale(scale, scale)
    painter.translate(-_MARK.boundingRect().center())
    if color is None:
        amber = QLinearGradient(0, 0, 54, 141)
        amber.setColorAt(0, QColor("#ffda85"))
        amber.setColorAt(0.5, QColor("#ffb64b"))
        amber.setColorAt(1, QColor("#ff922a"))
        painter.setBrush(amber)
    else:
        painter.setBrush(color)
    painter.drawPolygon(_MARK)
    painter.restore()


@lru_cache(maxsize=len(ICON_SIZES))
def badge(size):
    """Header and executable artwork. The tray uses the classic power-mode N."""
    image = QPixmap(size, size)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 64, size / 64)
    tile = QRectF(1, 1, 62, 62)
    background = QLinearGradient(0, 0, 48, 64)
    background.setColorAt(0, QColor("#302722"))
    background.setColorAt(1, QColor("#15171e"))
    painter.setBrush(background)
    painter.setPen(QPen(QColor("#5e4731"), 1.5))
    painter.drawRoundedRect(tile, 14, 14)
    draw_lid_mark(painter, tile)
    painter.end()
    return image


@lru_cache(maxsize=1)
def app_icon():
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(badge(size))
    return icon
