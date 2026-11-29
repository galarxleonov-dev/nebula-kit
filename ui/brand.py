"""The Nebula Kit beta wordmark: "Nebula Kit" in Neuroxa with a small "beta" at the top right (see ui/splash_layout.py
for the measurements). One drawing routine is used by the splash, the top bar, About and the Downloads dialog, so the
name looks the same everywhere."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from core import BRAND_BADGE, BRAND_TITLE
from ui import splash_layout as L

_fonts = {}


def make_font(family, px):
    key = (family, round(px, 2))
    if key not in _fonts:
        f = QFont(family)
        f.setPixelSize(max(1, int(round(px))))
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        _fonts[key] = f
    return _fonts[key]


def measure(family, px, text):
    return QFontMetricsF(make_font(family, px)).horizontalAdvance(text)


def draw_ops(p, ops):
    """Run the draw operations of splash_layout on a QPainter."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    for op in ops:
        if op[0] == "rect":
            _, x, y, w, h, rgb = op
            p.fillRect(QRectF(x, y, w, h), QColor(*rgb))
        else:
            _, family, px, x, base, rgb, text = op
            p.setFont(make_font(family, px))
            p.setPen(QColor(*rgb))
            p.drawText(QPointF(x, base), text)


class Wordmark(QWidget):
    """Wordmark at a given title size in pixels (the badge is a quarter of it)."""

    def __init__(self, title_px=28, parent=None):
        super().__init__(parent)
        self.title_px = title_px
        fm = QFontMetricsF(make_font(L.FONT_LOGO, title_px))
        self._base = fm.ascent() + 1
        _, w = L.wordmark_ops(measure, 0, 0, title_px, title=BRAND_TITLE, badge=BRAND_BADGE)
        self._size = QSize(int(w) + 4, int(fm.height()) + 2)
        self.setFixedSize(self._size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def sizeHint(self):
        return self._size

    def paintEvent(self, event):
        p = QPainter(self)
        ops, _ = L.wordmark_ops(measure, 0, self._base, self.title_px, title=BRAND_TITLE, badge=BRAND_BADGE)
        draw_ops(p, ops)
        p.end()


def brand_row(version_text="", title_px=22):
    """Wordmark with an optional muted line after it (used in About and the Downloads dialog)."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(10)
    h.addWidget(Wordmark(title_px))
    if version_text:
        lab = QLabel(version_text)
        lab.setObjectName("muted")
        h.addWidget(lab)
    h.addStretch(1)
    return w
