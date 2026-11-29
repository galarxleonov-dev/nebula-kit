"""Gradient and combo editors. Gradient points can be dragged along the bar (closer or farther) or typed in;
both editors hold at most MAX_COLORS (12) colours and at least MIN_COLORS (2)."""
import re

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QColorDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from core import MAX_COLORS, MIN_COLORS, normalize_hex
from ui.controls import C, icon_btn, notice, tagged
from ui.i18n import t
from ui.icons import icon

HEX_RE = re.compile(r"#?[0-9A-Fa-f]{6}\b")


def mix(c1, c2, f):
    a, b = QColor(c1), QColor(c2)
    return QColor(round(a.red() + (b.red() - a.red()) * f), round(a.green() + (b.green() - a.green()) * f),
                  round(a.blue() + (b.blue() - a.blue()) * f)).name().upper()


def pick_color(parent, start):
    col = QColorDialog.getColor(QColor(start), parent, t("pick_color"))
    return col.name().upper() if col.isValid() else None


class GradientBar(QWidget):
    """The gradient strip with one marker per point. Drag a marker to move it; click the strip to add a point."""
    changed = Signal()
    selected = Signal(int)
    PAD = 12

    def __init__(self):
        super().__init__()
        self.points = []          # [[pos 0..1, "#RRGGBB"], ...]
        self.sel = 0
        self._drag = None
        self.setMinimumHeight(62)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _bar(self):
        return QRectF(self.PAD, 6, self.width() - 2 * self.PAD, 28)

    def _x(self, pos):
        b = self._bar()
        return b.left() + pos * b.width()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        b = self._bar()
        g = QLinearGradient(b.topLeft(), b.topRight())
        for pos, col in sorted(self.points):
            g.setColorAt(min(1.0, max(0.0, pos)), QColor(col))
        p.setPen(QPen(C["border"], 1))
        p.setBrush(g)
        p.drawRoundedRect(b, 6, 6)
        for i, (pos, col) in enumerate(self.points):
            x = self._x(pos)
            on = i == self.sel
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(C["accent_hi"] if on else C["muted"])
            p.drawPolygon(QPolygonF([QPointF(x, b.bottom() + 1), QPointF(x - 5, b.bottom() + 8), QPointF(x + 5, b.bottom() + 8)]))
            p.setPen(QPen(QColor("white") if on else C["border"], 2 if on else 1))
            p.setBrush(QColor(col))
            p.drawRoundedRect(QRectF(x - 8, b.bottom() + 8, 16, 16), 3, 3)
        p.end()

    def _hit(self, x):
        best, dist = None, 11
        for i, (pos, _) in enumerate(self.points):
            d = abs(self._x(pos) - x)
            if d < dist:
                best, dist = i, d
        return best

    def mousePressEvent(self, e):
        x = e.position().x()
        i = self._hit(x)
        if i is None and len(self.points) < MAX_COLORS and self._bar().adjusted(-4, 0, 4, 30).contains(e.position()):
            pos = min(1.0, max(0.0, (x - self._bar().left()) / self._bar().width()))
            pts = sorted(self.points)
            col = pts[-1][1]
            for (p0, c0), (p1, c1) in zip(pts, pts[1:]):
                if p0 <= pos <= p1:
                    col = mix(c0, c1, (pos - p0) / max(1e-6, p1 - p0))
            self.points.append([pos, col])
            i = len(self.points) - 1
            self.changed.emit()
        if i is not None:
            self.sel = i
            self._drag = i
            self.selected.emit(i)
            self.update()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            b = self._bar()
            self.points[self._drag][0] = min(1.0, max(0.0, (e.position().x() - b.left()) / b.width()))
            self.update()
            self.changed.emit()

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            cur = self.points[self._drag]
            self.points.sort(key=lambda q: q[0])
            self.sel = self.points.index(cur)
            self._drag = None
            self.changed.emit()
            self.selected.emit(self.sel)
            self.update()


class ColorRow(QFrame):
    """One colour: swatch (opens the picker), hex field, optional position, delete."""
    edited = Signal()
    removed = Signal()
    picked = Signal()

    def __init__(self, color, pos=None, can_delete=True):
        super().__init__()
        self.setObjectName("row")
        self.color = color
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 4, 4, 4)
        h.setSpacing(8)
        self.sw = QPushButton()
        self.sw.setFixedSize(28, 22)
        self.sw.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sw.clicked.connect(self._pick)
        self.hex = QLineEdit(color)
        self.hex.setMaximumWidth(100)
        self.hex.textEdited.connect(self._typed)
        h.addWidget(self.sw)
        h.addWidget(self.hex)
        self.pos = None
        if pos is not None:
            self.pos = QSpinBox()
            self.pos.setRange(0, 100)
            self.pos.setSuffix(" %")
            self.pos.setValue(round(pos * 100))
            self.pos.editingFinished.connect(self.edited.emit)
            h.addWidget(self.pos)
        h.addStretch(1)
        self.del_btn = icon_btn("trash", t("delete"), 28)
        self.del_btn.setEnabled(can_delete)
        self.del_btn.clicked.connect(self.removed.emit)
        h.addWidget(self.del_btn)
        self._paint()

    def _paint(self):
        self.sw.setStyleSheet(f"background: {self.color}; border: 1px solid #32323A; border-radius: 4px;")

    def _typed(self, text):
        v = normalize_hex(text)
        if v:
            self.color = v
            self._paint()
            self.edited.emit()

    def _pick(self):
        v = pick_color(self, self.color)
        if v:
            self.color = v
            self.hex.setText(v)
            self._paint()
            self.picked.emit()
            self.edited.emit()


class GradientEditor(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        head = QHBoxLayout()
        self.count = tagged(QLabel(""), "muted")
        head.addWidget(self.count)
        head.addStretch(1)
        for label, fn in ((t("distribute"), self.distribute), (t("reverse"), self.reverse)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            head.addWidget(b)
        self.add_btn = QPushButton(t("add_point"))
        self.add_btn.setIcon(icon("plus"))
        self.add_btn.clicked.connect(self.add_point)
        head.addWidget(self.add_btn)
        v.addLayout(head)
        self.bar = GradientBar()
        self.bar.changed.connect(self._bar_changed)
        self.bar.selected.connect(lambda _i: None)
        v.addWidget(self.bar)
        v.addWidget(tagged(QLabel(t("gradient_hint")), "muted"))
        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(4)
        v.addLayout(self.rows_box)
        self.set_points(["#6B5CE0", "#E1559C", "#FF8A3D"], [0.0, 0.45, 1.0])

    # -- API
    def colors(self):
        return [c for _, c in sorted(self.bar.points)]

    def stops(self):
        return [round(p, 4) for p, _ in sorted(self.bar.points)]

    def set_points(self, colors, stops):
        n = len(colors)
        stops = stops if len(stops) == n else [i / max(1, n - 1) for i in range(n)]
        self.bar.points = [[float(s), c] for s, c in zip(stops, colors)]
        self.bar.sel = 0
        self._rebuild()
        self.changed.emit()

    def add_point(self):
        if len(self.bar.points) >= MAX_COLORS:
            notice(self, t("max_colors", n=MAX_COLORS))
            return
        pts = sorted(self.bar.points)
        gaps = [(pts[i + 1][0] - pts[i][0], i) for i in range(len(pts) - 1)]
        _, i = max(gaps) if gaps else (0, 0)
        pos = (pts[i][0] + pts[i + 1][0]) / 2 if gaps else 0.5
        col = mix(pts[i][1], pts[i + 1][1], 0.5) if gaps else "#FFFFFF"
        self.bar.points.append([pos, col])
        self.bar.sel = len(self.bar.points) - 1
        self._rebuild()
        self.changed.emit()

    def distribute(self):
        pts = sorted(self.bar.points)
        for i, q in enumerate(pts):
            q[0] = i / max(1, len(pts) - 1)
        self.bar.points = pts
        self._rebuild()
        self.changed.emit()

    def reverse(self):
        for q in self.bar.points:
            q[0] = 1.0 - q[0]
        self.bar.points.sort(key=lambda q: q[0])
        self._rebuild()
        self.changed.emit()

    # -- internals
    def _bar_changed(self):
        self._rebuild()
        self.changed.emit()

    def _rebuild(self):
        while self.rows_box.count():
            w = self.rows_box.takeAt(0).widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()
        pts = sorted(self.bar.points)
        for i, (pos, col) in enumerate(pts):
            row = ColorRow(col, pos, can_delete=len(pts) > MIN_COLORS)
            row.edited.connect(lambda r=row, k=i: self._row_edited(k, r))
            row.removed.connect(lambda k=i: self._remove(k))
            self.rows_box.addWidget(row)
        self.bar.points = [list(q) for q in pts]
        self.count.setText(t("points_of", n=len(pts), m=MAX_COLORS))
        self.add_btn.setEnabled(len(pts) < MAX_COLORS)
        self.bar.update()

    def _row_edited(self, k, row):
        q = self.bar.points[k]
        q[1] = row.color
        if row.pos is not None:
            q[0] = row.pos.value() / 100
        resort = row.pos is not None and k < len(self.bar.points) and \
            [p for p, _ in self.bar.points] != sorted(p for p, _ in self.bar.points)
        self.bar.update()
        if resort:
            self.bar.points.sort(key=lambda z: z[0])
            self._rebuild()
        self.changed.emit()

    def _remove(self, k):
        if len(self.bar.points) > MIN_COLORS:
            del self.bar.points[k]
            self._rebuild()
            self.changed.emit()


class ComboEditor(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._colors = ["#0C0128", "#13053F", "#5003FF", "#B349DF", "#ECE7FF"]
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        head = QHBoxLayout()
        self.count = tagged(QLabel(""), "muted")
        head.addWidget(self.count)
        head.addStretch(1)
        self.add_btn = QPushButton(t("add_color"))
        self.add_btn.setIcon(icon("plus"))
        self.add_btn.clicked.connect(self.add_color)
        head.addWidget(self.add_btn)
        v.addLayout(head)
        paste = QHBoxLayout()
        self.paste = QLineEdit()
        self.paste.setPlaceholderText(t("paste_hex"))
        self.paste.returnPressed.connect(self.add_from_text)
        go = QPushButton(t("add"))
        go.clicked.connect(self.add_from_text)
        paste.addWidget(self.paste, 1)
        paste.addWidget(go)
        v.addLayout(paste)
        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(4)
        v.addLayout(self.rows_box)
        self._rebuild()

    def colors(self):
        return list(self._colors)

    def set_colors(self, colors):
        self._colors = list(colors)[:MAX_COLORS]
        self._rebuild()
        self.changed.emit()

    def add_color(self):
        if len(self._colors) >= MAX_COLORS:
            notice(self, t("max_colors", n=MAX_COLORS))
            return
        v = pick_color(self, self._colors[-1] if self._colors else "#6B5CE0")
        if v:
            self._colors.append(v)
            self._rebuild()
            self.changed.emit()

    def add_from_text(self):
        found = [normalize_hex(m.group(0)) for m in HEX_RE.finditer(self.paste.text())]
        room = MAX_COLORS - len(self._colors)
        if found and room <= 0:
            notice(self, t("max_colors", n=MAX_COLORS))
        self._colors += [c for c in found if c][:max(0, room)]
        self.paste.clear()
        self._rebuild()
        self.changed.emit()

    def _rebuild(self):
        while self.rows_box.count():
            w = self.rows_box.takeAt(0).widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()
        for i, col in enumerate(self._colors):
            row = ColorRow(col, None, can_delete=len(self._colors) > MIN_COLORS)
            row.edited.connect(lambda r=row, k=i: self._edit(k, r))
            row.removed.connect(lambda k=i: self._remove(k))
            self.rows_box.addWidget(row)
        self.count.setText(t("colors_of", n=len(self._colors), m=MAX_COLORS))
        self.add_btn.setEnabled(len(self._colors) < MAX_COLORS)

    def _edit(self, k, row):
        self._colors[k] = row.color
        self.changed.emit()

    def _remove(self, k):
        if len(self._colors) > MIN_COLORS:
            del self._colors[k]
            self._rebuild()
            self.changed.emit()
