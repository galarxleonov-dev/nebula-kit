"""Painting and export of colours, gradients and combos; file-type icons for files."""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.controls import tagged
from ui.i18n import t


def stops_of(kind, colors, stops):
    n = len(colors)
    if kind == "gradient" and len(stops) == n:
        return list(zip(stops, colors))
    return [(i / max(1, n - 1), c) for i, c in enumerate(colors)]


def paint_swatch(p, rect, kind, hex_color, colors, stops, radius=0.0, flat_bottom=False):
    """kind: color | gradient | combo. Gradients run diagonally (135 degrees); combos are equal vertical bands."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    ext = rect.adjusted(0, 0, 0, radius if flat_bottom else 0)
    path.addRoundedRect(ext, radius, radius)
    p.setClipPath(path)
    if kind == "gradient" and colors:
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        for pos, col in stops_of(kind, colors, stops):
            g.setColorAt(min(1.0, max(0.0, pos)), QColor(col))
        p.fillRect(rect, g)
    elif kind == "combo" and colors:
        w = rect.width() / len(colors)
        for i, col in enumerate(colors):
            p.fillRect(QRectF(rect.left() + i * w, rect.top(), w + 1, rect.height()), QColor(col))
    else:
        p.fillRect(rect, QColor(hex_color or "#444444"))
    p.restore()


class SwatchWidget(QWidget):
    def __init__(self, radius=6.0, flat_bottom=False):
        super().__init__()
        self.kind, self.hex, self.colors, self.stops = "color", "#444444", [], []
        self.radius, self.flat_bottom = radius, flat_bottom

    def set_data(self, kind, hex_color="", colors=(), stops=()):
        self.kind, self.hex, self.colors, self.stops = kind, hex_color, list(colors), list(stops)
        self.update()

    def set_item(self, item):
        self.set_data(item.kind if item.kind in ("gradient", "combo") else "color", item.hex, item.colors, item.stops)

    def paintEvent(self, e):
        p = QPainter(self)
        paint_swatch(p, QRectF(self.rect()), self.kind, self.hex, self.colors, self.stops, self.radius, self.flat_bottom)
        p.end()


def render_image(item, size=512):
    img = QImage(size, size, QImage.Format.Format_RGB32)
    p = QPainter(img)
    kind = item.kind if item.kind in ("gradient", "combo") else "color"
    paint_swatch(p, QRectF(0, 0, size, size), kind, item.hex, item.colors, item.stops)
    p.end()
    return img


def svg_text(item, size=512):
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
    if item.kind == "gradient" and item.colors:
        stops = "".join(f'<stop offset="{pos * 100:.1f}%" stop-color="{c}"/>' for pos, c in
                        stops_of("gradient", item.colors, item.stops))
        return (head + f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">{stops}</linearGradient></defs>'
                f'<rect width="{size}" height="{size}" fill="url(#g)"/></svg>')
    if item.kind == "combo" and item.colors:
        w = size / len(item.colors)
        return head + "".join(f'<rect x="{i * w:.2f}" width="{w + 1:.2f}" height="{size}" fill="{c}"/>'
                              for i, c in enumerate(item.colors)) + "</svg>"
    return head + f'<rect width="{size}" height="{size}" fill="{item.hex}"/></svg>'


def css_text(item):
    if item.kind == "gradient" and item.colors:
        parts = ", ".join(f"{c} {pos * 100:.0f}%" for pos, c in stops_of("gradient", item.colors, item.stops))
        return f"linear-gradient(135deg, {parts})"
    if item.kind == "combo":
        return ", ".join(item.colors)
    return item.hex


# ------------------------------------------------------------------ file type icons
TYPE_COLORS = {"pdf": "#E5484D", "py": "#3776AB", "js": "#D4A21A", "ts": "#3178C6", "json": "#8E8E9A", "xml": "#6B5CE0",
               "psd": "#31A8FF", "ai": "#FF9A00", "zip": "#8E8E9A", "7z": "#8E8E9A", "rar": "#8E8E9A", "rhai": "#6B5CE0",
               "txt": "#8E8E9A", "md": "#8E8E9A", "mp3": "#1DB954", "wav": "#1DB954", "m4a": "#1DB954", "flac": "#1DB954",
               "mp4": "#E5484D", "mov": "#E5484D", "mkv": "#E5484D", "svg": "#FFB13B", "fig": "#A259FF", "doc": "#2B79D7",
               "docx": "#2B79D7", "xls": "#1D8F4E", "xlsx": "#1D8F4E", "ppt": "#D35230", "pptx": "#D35230", "ttf": "#8E8E9A",
               "otf": "#8E8E9A", "exe": "#6B5CE0", "blend": "#EA7600", "ipv": "#6B5CE0", "af": "#6B5CE0"}


def file_icon_pixmap(path, size=96):
    """A document icon with a folded corner and a coloured extension band, like a file manager shows."""
    ext = Path(path).suffix.lower().lstrip(".") or "file"
    color = QColor(TYPE_COLORS.get(ext, "#8E8E9A"))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size * 2
    w, h, x0, y0, fold = s * 0.62, s * 0.8, s * 0.19, s * 0.1, s * 0.16
    body = QPainterPath()
    body.moveTo(x0, y0); body.lineTo(x0 + w - fold, y0); body.lineTo(x0 + w, y0 + fold)
    body.lineTo(x0 + w, y0 + h); body.lineTo(x0, y0 + h); body.closeSubpath()
    p.setBrush(QColor("#E9E9F0")); p.setPen(Qt.PenStyle.NoPen); p.drawPath(body)
    corner = QPainterPath()
    corner.moveTo(x0 + w - fold, y0); corner.lineTo(x0 + w - fold, y0 + fold); corner.lineTo(x0 + w, y0 + fold); corner.closeSubpath()
    p.setBrush(QColor("#B8B8C6")); p.drawPath(corner)
    band = QRectF(x0 - s * 0.05, y0 + h * 0.5, w * 0.78, h * 0.22)
    p.setBrush(color); p.drawRoundedRect(band, 4, 4)
    f = QFont("Helvetica"); f.setBold(True); f.setPixelSize(int(band.height() * (0.58 if len(ext) < 5 else 0.44)))
    p.setFont(f); p.setPen(QColor("white"))
    p.drawText(band, Qt.AlignmentFlag.AlignCenter, ext.upper()[:5])
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm.scaled(size * 2, size * 2, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def badge_label(text):
    return tagged(QLabel(text), "hexBadge")


class CardSwatch(SwatchWidget):
    """Swatch for cards: paints the colour and shows a small badge (hex or count) in the lower left."""

    def __init__(self, item):
        super().__init__(radius=8.0, flat_bottom=True)
        self.set_item(item)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 10, 10, 10)
        v.addStretch(1)
        row = QHBoxLayout()
        label = item.hex if item.kind == "color" else t("n_points" if item.kind == "gradient" else "n_colors", n=len(item.colors))
        row.addWidget(badge_label(label))
        row.addStretch(1)
        v.addLayout(row)


def _unused(_p=QPointF):
    return _p
