"""Shared widgets: item cards, detail panel, drop area, edit dialog."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QImageReader, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QTextEdit,
                               QVBoxLayout, QWidget)

from core import cmyk_text, hsl_text, normalize_hex, rgb_text
from ui.controls import (ask, icon_btn, make_root, not_available, notice, seg_group, tagged, warn)  # noqa: F401  (re-exported)
from ui.gradient_editor import ComboEditor, GradientEditor
from ui.i18n import t
from ui.icons import icon
from ui.swatch import CardSwatch, SwatchWidget, css_text, file_icon_pixmap, render_image, svg_text

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
_THUMBS = {}


def thumbnail(path, w, h):
    """Decoded at the target size (fast for big photos) and cached."""
    p = Path(path)
    if not p.exists():
        return None
    key = (str(p), p.stat().st_mtime_ns, w, h)
    if key not in _THUMBS:
        if len(_THUMBS) > 300:
            _THUMBS.clear()
        reader = QImageReader(str(p))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            size.scale(w * 2, h * 2, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            reader.setScaledSize(size)
        img = reader.read()
        _THUMBS[key] = QPixmap.fromImage(img) if not img.isNull() else None
    return _THUMBS[key]


def load_pixmap(path):
    if path and Path(path).exists():
        pm = QPixmap(str(path))
        return pm if not pm.isNull() else None
    return None


def kind_label(item):
    return {"color": t("kind_color"), "gradient": t("kind_gradient"), "combo": t("kind_combo"),
            "file": t("kind_file"), "text": t("kind_text")}.get(item.kind, item.kind)


def file_preview(path, w, h):
    """A picture preview for images, a file-type icon for everything else."""
    lab = QLabel()
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    if Path(path).suffix.lower() in IMAGE_EXT:
        pm = thumbnail(path, w, h)
        if pm:
            lab.setPixmap(pm.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                    Qt.TransformationMode.SmoothTransformation))
            lab.setScaledContents(False)
            return lab
    lab.setPixmap(file_icon_pixmap(path, min(w, h, 112)))
    return lab


def export_item(parent, item, fmt):
    ext = fmt.lower()
    path, _ = QFileDialog.getSaveFileName(parent, t("save_as"), f"{item.name}.{ext}", f"{fmt} (*.{ext})")
    if not path:
        return
    if fmt == "SVG":
        Path(path).write_text(svg_text(item), encoding="utf-8")
    else:
        render_image(item).save(path, fmt)


class ItemCard(QFrame):
    clicked = Signal(object)
    picked = Signal(object)

    def __init__(self, item, pick_mode=False):
        super().__init__()
        self.item = item
        self.pick_mode = pick_mode
        self.is_picked = False
        self.setObjectName("card")
        self.setProperty("selected", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.top = QFrame()
        self.top.setObjectName("cardTop")
        tv = QVBoxLayout(self.top)
        tv.setContentsMargins(0, 0, 0, 0)
        if item.kind in ("color", "gradient", "combo"):
            tv.addWidget(CardSwatch(item))
        else:
            self.top.setStyleSheet("QFrame#cardTop { background: #1B1B20; border-top-left-radius: 7px; border-top-right-radius: 7px; }")
            if item.kind == "text":
                snippet = QLabel(item.text[:140] or t("kind_text"))
                snippet.setWordWrap(True)
                snippet.setAlignment(Qt.AlignmentFlag.AlignTop)
                snippet.setStyleSheet("color: #8E8E9A; padding: 10px;")
                tv.addWidget(snippet)
            else:
                self._file_holder = tv
        v.addWidget(self.top)
        info = QWidget()
        row = QHBoxLayout(info)
        row.setContentsMargins(12, 9, 10, 10)
        text = QVBoxLayout()
        text.setSpacing(1)
        name = tagged(QLabel(item.name), "h2")
        name.setToolTip(item.name)
        text.addWidget(name)
        text.addWidget(tagged(QLabel(f"{kind_label(item)} · {item.category}"), "muted"))
        row.addLayout(text, 1)
        self.mark = QLabel()
        self.mark.setFixedSize(20, 20)
        self.mark.setVisible(pick_mode)
        row.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        v.addWidget(info)
        self._paint_mark()

    def fit(self, width):
        """Set the card size for the given column width; the preview takes ~60 % of the width."""
        top_h = max(80, int(width * 0.6))
        self.setFixedSize(width, top_h + 58)
        self.top.setFixedHeight(top_h)
        if hasattr(self, "_file_holder") and self._file_holder.count() == 0:
            self._file_holder.addWidget(file_preview(self.item.path, width, top_h))

    def _paint_mark(self):
        if self.is_picked:
            self.mark.setPixmap(icon("check", "#FFFFFF").pixmap(14, 14))
            self.mark.setStyleSheet("background: #6B5CE0; border-radius: 4px;")
            self.mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        else:
            self.mark.clear()
            self.mark.setStyleSheet("background: transparent; border: 2px solid #8E8E9A; border-radius: 4px;")

    def set_picked(self, on):
        self.is_picked = on
        self._paint_mark()
        self.set_selected(on)

    def set_selected(self, on):
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event):
        (self.picked if self.pick_mode else self.clicked).emit(self.item)
        super().mousePressEvent(event)


def copy_text(text):
    QGuiApplication.clipboard().setText(text)


class DetailPanel(QFrame):
    closed = Signal()
    edit_requested = Signal(object)
    delete_requested = Signal(object)

    def __init__(self):
        super().__init__()
        self.item = None
        self.setObjectName("panel")
        self.setFixedWidth(340)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        head = QHBoxLayout()
        self.name = tagged(QLabel(), "h2")
        self.name.setWordWrap(True)
        head.addWidget(self.name, 1)
        for ic, tip, sig in (("edit", t("edit"), self.edit_requested), ("trash", t("delete"), self.delete_requested)):
            b = icon_btn(ic, tip)
            b.clicked.connect(lambda _=False, s=sig: s.emit(self.item))
            head.addWidget(b)
        close = icon_btn("close", t("close"))
        close.clicked.connect(self.closed.emit)
        head.addWidget(close)
        v.addLayout(head)
        self.path = tagged(QLabel(), "muted")
        self.path.setWordWrap(True)
        v.addWidget(self.path)
        self.preview_box = QVBoxLayout()
        v.addLayout(self.preview_box)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        self.rows_box = QVBoxLayout(inner)
        self.rows_box.setContentsMargins(0, 0, 0, 0)
        self.rows_box.setSpacing(6)
        self.rows_box.addStretch(1)
        scroll.setWidget(inner)
        v.addWidget(scroll, 1)
        self.export_wrap = QWidget()
        ev = QVBoxLayout(self.export_wrap)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.addWidget(tagged(QLabel(t("download_card")), "muted"))
        er = QHBoxLayout()
        for fmt in ("PNG", "JPG", "SVG"):
            b = QPushButton(fmt)
            b.setIcon(icon("download"))
            b.clicked.connect(lambda _=False, f=fmt: self.item and export_item(self.window(), self.item, f))
            er.addWidget(b)
        ev.addLayout(er)
        v.addWidget(self.export_wrap)

    def _clear(self, box, keep_stretch=False):
        while box.count() > (1 if keep_stretch else 0):
            it = box.takeAt(0)
            w = it.widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()

    def _row(self, key, value, copyable=True):
        row = tagged(QFrame(), "row")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(10, 4, 4, 4)
        k = tagged(QLabel(key), "muted")
        k.setFixedWidth(54)
        val = QLabel(value)
        val.setWordWrap(True)
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rl.addWidget(k)
        rl.addWidget(val, 1)
        if copyable:
            c = icon_btn("copy", t("copy"), 28)
            c.clicked.connect(lambda _=False, x=value: copy_text(x))
            rl.addWidget(c)
        self.rows_box.insertWidget(self.rows_box.count() - 1, row)

    def show_item(self, item):
        self.item = item
        self.name.setText(item.name)
        self.path.setText(f"{item.tab} › {item.category} · {item.created}")
        self._clear(self.preview_box)
        self._clear(self.rows_box, keep_stretch=True)
        visual = item.kind in ("color", "gradient", "combo")
        self.export_wrap.setVisible(visual)
        if visual:
            sw = SwatchWidget(radius=6)
            sw.set_item(item)
            sw.setFixedHeight(150)
            self.preview_box.addWidget(sw)
        if item.kind == "color":
            for k in ("HEX", "RGB", "HSL", "CMYK"):
                self._row(k, {"HEX": item.hex, "RGB": rgb_text(item.hex), "HSL": hsl_text(item.hex),
                              "CMYK": cmyk_text(item.hex)}[k])
        elif visual:
            self._row("CSS", css_text(item))
            for i, col in enumerate(item.colors):
                key = f"{round(item.stops[i] * 100)}%" if item.kind == "gradient" and i < len(item.stops) else f"#{i + 1}"
                self._row(key, col)
        elif item.kind == "file":
            ext = Path(item.path).suffix.lower()
            if ext == ".xml":
                from ui.alight import read_scene, summary_text
                try:
                    body = summary_text(read_scene(item.path))
                except Exception as exc:
                    body = f"{t('xml_unreadable')}: {exc}"
                lab = tagged(QLabel(body), "muted")
                lab.setWordWrap(True)
                self.preview_box.addWidget(lab)
            else:
                self.preview_box.addWidget(file_preview(item.path, 300, 180))
            self._row(t("type"), (ext.lstrip(".") or "file").upper(), copyable=False)
            self._row(t("path"), item.path or "-")
        else:
            lab = QLabel(item.text)
            lab.setWordWrap(True)
            lab.setAlignment(Qt.AlignmentFlag.AlignTop)
            lab.setStyleSheet("background: #1B1B20; border-radius: 6px; padding: 10px;")
            self.preview_box.addWidget(lab)
            btn = QPushButton(t("copy_text"))
            btn.setIcon(icon("copy"))
            btn.clicked.connect(lambda: copy_text(item.text))
            self.rows_box.insertWidget(self.rows_box.count() - 1, btn)


class DropArea(QFrame):
    file_chosen = Signal(str)

    def __init__(self, hint, file_filter="All files (*)"):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.file_filter = file_filter
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        self.label = tagged(QLabel(hint), "muted")
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.label, 1)

    def set_hint(self, text):
        self.label.setPixmap(QPixmap())
        self.label.setText(text)

    def dragEnterEvent(self, e):
        e.acceptProposedAction() if e.mimeData().hasUrls() else e.ignore()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls:
            self.file_chosen.emit(urls[0].toLocalFile())

    def mousePressEvent(self, e):
        path, _ = QFileDialog.getOpenFileName(self, t("choose_file"), "", self.file_filter)
        if path:
            self.file_chosen.emit(path)


class EditDialog(QDialog):
    def __init__(self, item, parent=None, library=None):
        super().__init__(parent)
        self.item, self.library = item, library
        self.setWindowTitle(t("edit"))
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)
        self.name = QLineEdit(item.name)
        self.tab = QComboBox()
        self.tab.addItems(library.tab_names)
        self.tab.setCurrentText(item.tab)
        self.cat = QComboBox()
        self._fill_cats(item.tab)
        self.cat.setCurrentText(item.category)
        self.tab.currentTextChanged.connect(self._fill_cats)
        self.author = QLineEdit(item.author)
        form.addRow(t("name"), self.name)
        form.addRow(t("tab"), self.tab)
        form.addRow(t("category"), self.cat)
        form.addRow(t("author"), self.author)
        self.hex = self.text = self.grad = self.combo = None
        if item.kind == "color":
            self.hex = QLineEdit(item.hex)
            form.addRow(t("hex_code"), self.hex)
        elif item.kind == "gradient":
            self.grad = GradientEditor()
            self.grad.set_points(item.colors, item.stops)
            form.addRow(t("gradient"), self.grad)
        elif item.kind == "combo":
            self.combo = ComboEditor()
            self.combo.set_colors(item.colors)
            form.addRow(t("combo"), self.combo)
        elif item.kind == "text":
            self.text = QTextEdit(item.text)
            self.text.setMinimumHeight(120)
            form.addRow(t("kind_text"), self.text)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText(t("save"))
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(t("cancel"))
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _fill_cats(self, tab):
        self.cat.clear()
        self.cat.addItems(self.library.categories(tab))

    def _save(self):
        if self.hex is not None:
            hv = normalize_hex(self.hex.text())
            if not hv:
                warn(self, t("bad_hex"))
                return
            self.item.hex = hv
        if self.text is not None:
            self.item.text = self.text.toPlainText()
        if self.grad is not None:
            self.item.colors, self.item.stops = self.grad.colors(), self.grad.stops()
            self.item.hex = self.item.colors[0]
        if self.combo is not None:
            self.item.colors = self.combo.colors()
            self.item.hex = self.item.colors[0]
        self.item.name = self.name.text().strip() or self.item.name
        self.item.tab = self.tab.currentText()
        self.item.category = self.cat.currentText()
        self.item.author = self.author.text().strip()
        self.accept()

