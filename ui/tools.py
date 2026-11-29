"""Tools. Each tool runs the real model through ai.engine on a worker thread, with progress and Cancel."""
import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, QSizeF, Qt, QThread, Signal, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QProgressBar, QPushButton, QSlider,
                               QSpinBox, QStackedWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from ai import registry as R
from ai.download import Cancelled
from ai.engine import AUTOPAINT_MODELS, UPSCALERS, Engine, extend_layout
from core import log
from ui.controls import icon_btn, make_root, notice, seg_group, tagged, warn
from ui.i18n import model_note, t
from ui.icons import icon, pixmap

ENGINE = Engine()
IMG_FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
MODEL_IDS = {"realesrgan": ["realesrgan_x4plus"], "cugan_conservative": ["realcugan"], "cugan_denoise3x": ["realcugan"],
             "cugan_none": ["realcugan"], "mat": ["mat"], "powerpaint": ["powerpaint"]}


# ---------------------------------------------------------------- helpers
def pil_to_pixmap(im):
    if im.mode == "RGBA":
        data = im.tobytes("raw", "RGBA")
        q = QImage(data, im.width, im.height, im.width * 4, QImage.Format.Format_RGBA8888).copy()
    else:
        im = im.convert("RGB")
        q = QImage(im.tobytes("raw", "RGB"), im.width, im.height, im.width * 3, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(q)


def open_image(path, max_side=4096):
    im = Image.open(path)
    im.load()
    im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") and "transparency" in im.info or im.mode == "RGBA" else im.convert("RGB")
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.LANCZOS)
    return im


def save_image(parent, im, suggested="result.png"):
    path, _ = QFileDialog.getSaveFileName(parent, t("save_as"), suggested, "PNG (*.png);;JPG (*.jpg);;WEBP (*.webp)")
    if path:
        (im.convert("RGB") if path.lower().endswith((".jpg", ".jpeg")) else im).save(path)
        notice(parent, t("saved_to", path=path))


class TaskThread(QThread):
    progress = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)
    stopped = Signal()

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self.done.emit(self.fn(lambda f, m="": self.progress.emit(float(f), m), lambda: self._cancel))
        except Cancelled:
            self.stopped.emit()
        except Exception as exc:
            log.exception("Tool failed")
            self.failed.emit(str(exc))


class ImageView(QWidget):
    """Shows one image fitted to the widget, with zoom and pan.
    Zoom: the +/- buttons, or Ctrl+wheel (around the cursor). Pan: Shift+wheel sideways, wheel up/down once zoomed in,
    middle-button drag, or left-button drag where the left button is not used for something else.
    Empty: an attachment icon and a hint; click or drop to choose a file. The X button removes the image."""
    chosen = Signal(str)
    removed = Signal()
    MIN_ZOOM, MAX_ZOOM, STEP = 0.25, 16.0, 1.25

    def __init__(self, hint=None):
        super().__init__()
        self.pm = None
        self.hint = hint or t("choose_image")
        self.click_to_open = True            # empty view: a click opens the file dialog
        self.zoom = 1.0                      # 1.0 = fitted to the widget
        self.pan = QPointF(0, 0)             # offset of the image centre from the widget centre, in screen pixels
        self._drag = None
        self._idle_cursor = None
        self.setAcceptDrops(True)
        self.setMinimumSize(360, 260)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._build_overlay()

    # ---- overlay: zoom bar (bottom right) and the X button (top right)
    def _overlay(self, *widgets):
        frame = QFrame(self)
        frame.setObjectName("viewBar")
        frame.setStyleSheet("QFrame#viewBar { background: rgba(14, 14, 18, 210); border-radius: 8px; }")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(0)
        for w in widgets:
            lay.addWidget(w)
        frame.hide()
        return frame

    def _build_overlay(self):
        zoom_out = icon_btn("zoomout", t("zoom_out"), 30)
        zoom_in = icon_btn("zoomin", t("zoom_in"), 30)
        self.zoom_btn = tagged(QPushButton("100%"), "linkBtn")
        self.zoom_btn.setToolTip(t("zoom_fit"))
        self.zoom_btn.setFixedSize(58, 30)
        self.zoom_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        zoom_out.clicked.connect(lambda: self.zoom_at(1 / self.STEP))
        zoom_in.clicked.connect(lambda: self.zoom_at(self.STEP))
        self.zoom_btn.clicked.connect(lambda: self.reset_view())
        self.zoom_bar = self._overlay(zoom_out, self.zoom_btn, zoom_in)
        remove = icon_btn("close", t("remove_image"), 30)
        remove.clicked.connect(lambda: self.removed.emit())
        self.remove_bar = self._overlay(remove)

    def _place_overlay(self):
        for bar in (self.zoom_bar, self.remove_bar):
            bar.adjustSize()
        self.zoom_bar.move(self.width() - self.zoom_bar.width() - 10, self.height() - self.zoom_bar.height() - 10)
        self.remove_bar.move(self.width() - self.remove_bar.width() - 10, 10)

    def _sync(self):
        """Show or hide the overlay and refresh the zoom percentage."""
        has = self.pm is not None
        self.zoom_bar.setVisible(has)
        self.remove_bar.setVisible(has)
        if has:
            self.zoom_btn.setText(f"{round(self.percent())}%")
            self._place_overlay()
            self.zoom_bar.raise_()
            self.remove_bar.raise_()

    # ---- geometry
    def shown(self):
        """The pixmap drawn right now."""
        return self.pm

    def content_w(self):
        """Width of the content in image pixels (used for the zoom percentage)."""
        return self.shown().width()

    def fit_size(self):
        """Size of the content when fitted to the widget (zoom 1.0)."""
        s = self.pm.size().scaled(self.size() - QSize(8, 8), Qt.AspectRatioMode.KeepAspectRatio)
        return QSizeF(max(1, s.width()), max(1, s.height()))

    def percent(self):
        return 100.0 * self.fit_size().width() * self.zoom / max(1, self.content_w())

    def target(self):
        f = self.fit_size()
        w, h = f.width() * self.zoom, f.height() * self.zoom
        cx, cy = self.width() / 2 + self.pan.x(), self.height() / 2 + self.pan.y()
        return QRect(round(cx - w / 2), round(cy - h / 2), max(1, round(w)), max(1, round(h)))

    def _clamp(self):
        if self.pm is None:
            self.pan = QPointF(0, 0)
            return
        f = self.fit_size()
        mx = max(0.0, (f.width() * self.zoom - self.width()) / 2)
        my = max(0.0, (f.height() * self.zoom - self.height()) / 2)
        self.pan = QPointF(min(mx, max(-mx, self.pan.x())), min(my, max(-my, self.pan.y())))

    def reset_view(self, repaint=True):
        self.zoom = 1.0
        self.pan = QPointF(0, 0)
        if repaint:
            self._sync()
            self.update()

    def zoom_at(self, factor, anchor=None):
        """Zoom by a factor, keeping the point under `anchor` (widget coordinates; default the centre) in place."""
        if self.pm is None:
            return
        new = min(self.MAX_ZOOM, max(self.MIN_ZOOM, self.zoom * factor))
        if new == self.zoom:
            return
        k = new / self.zoom
        c = QPointF(self.width() / 2, self.height() / 2)
        a = anchor if anchor is not None else c
        self.pan = (a - c) - ((a - c) - self.pan) * k
        self.zoom = new
        self._clamp()
        self._sync()
        self.update()

    def pan_by(self, dx, dy):
        if self.pm is None:
            return
        self.pan = QPointF(self.pan.x() + dx, self.pan.y() + dy)
        self._clamp()
        self.update()

    def _can_pan(self):
        f = self.fit_size()
        return f.width() * self.zoom > self.width() or f.height() * self.zoom > self.height()

    # ---- content
    def set_image(self, im):
        old = self.pm.size() if self.pm is not None else None
        self.pm = pil_to_pixmap(im) if im is not None else None
        if self.pm is None or old != self.pm.size():
            self.reset_view(False)           # a new picture starts fitted; the same size keeps the current zoom
        self._clamp()
        self._sync()
        self.update()

    def draw_src(self, p, r, src):
        """Draw a QPixmap or QImage into rectangle r (which may be far larger than the widget), touching only the
        visible part, so deep zoom on a big image stays fast. Pixels are shown sharp once enlarged more than 2x."""
        vis = r.intersected(self.rect())
        if vis.isEmpty() or r.width() < 1 or r.height() < 1:
            return
        sx, sy = src.width() / r.width(), src.height() / r.height()
        part = QRectF((vis.x() - r.x()) * sx, (vis.y() - r.y()) * sy, vis.width() * sx, vis.height() * sy)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, sx > 0.5)
        if isinstance(src, QImage):
            p.drawImage(QRectF(vis), src, part)
        else:
            p.drawPixmap(QRectF(vis), src, part)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.pm is not None:
            self._clamp()
        self._place_overlay()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#16161A"))
        if self.pm is None:
            p.drawPixmap(self.width() // 2 - 28, self.height() // 2 - 46, pixmap("attachment", "#8E8E9A", 56))
            p.setPen(QColor("#8E8E9A"))
            p.drawText(self.rect().adjusted(20, 50, -20, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.hint)
        else:
            self.draw_src(p, self.target(), self.shown())
        p.end()

    # ---- mouse and wheel
    def wheelEvent(self, e):
        if self.pm is None:
            return e.ignore()
        dy = e.angleDelta().y() or e.angleDelta().x()      # some platforms turn Shift+wheel into a sideways delta
        mods = e.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            self.zoom_at(1.15 ** (dy / 120.0), e.position())
        elif mods & Qt.KeyboardModifier.ShiftModifier:
            self.pan_by(dy * 0.8, 0)                       # Shift+wheel: side to side
        elif self.zoom > 1.0 and self._can_pan():
            self.pan_by(0, dy * 0.8)                       # wheel: up and down while zoomed in
        else:
            return e.ignore()
        e.accept()

    def left_pans(self):
        """Whether a left-button drag pans the picture. Tools that use the left button override this."""
        return True

    def _begin_pan(self, e):
        if self.pm is None or self._drag is not None or not self._can_pan():
            return False
        b = e.button()
        if b == Qt.MouseButton.MiddleButton or (b == Qt.MouseButton.LeftButton and self.left_pans()):
            self._drag = e.position()
            self._idle_cursor = self.cursor()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return True
        return False

    def _do_pan(self, e):
        if self._drag is None:
            return False
        d = e.position() - self._drag
        self._drag = e.position()
        self.pan_by(d.x(), d.y())
        return True

    def _end_pan(self):
        if self._drag is None:
            return False
        self._drag = None
        if self._idle_cursor is not None:
            self.setCursor(self._idle_cursor)
        return True

    def mousePressEvent(self, e):
        if self._begin_pan(e):
            return
        if self.pm is None and self.click_to_open and e.button() == Qt.MouseButton.LeftButton:
            path, _ = QFileDialog.getOpenFileName(self, t("choose_image"), "", IMG_FILTER)
            if path:
                self.chosen.emit(path)

    def mouseMoveEvent(self, e):
        self._do_pan(e)

    def mouseReleaseEvent(self, e):
        self._end_pan()

    def dragEnterEvent(self, e):
        e.acceptProposedAction() if e.mimeData().hasUrls() else e.ignore()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls:
            self.chosen.emit(urls[0].toLocalFile())


class CompareView(ImageView):
    """Original and result. Before / Compare / After buttons choose what is shown; Compare is a split view
    with a draggable divider. In Before and After the left button pans, as in the other tools."""
    MODES = ("before", "compare", "after")

    def __init__(self):
        super().__init__()
        self.after = None
        self.split = 0.5
        self.mode = "compare"
        self.mode_bar, self.mode_group = seg_group([t("before"), t("compare"), t("after")], default=1)
        self.mode_bar.setParent(self)
        self.mode_bar.hide()
        self.mode_group.idClicked.connect(self._set_mode)

    def _set_mode(self, i):
        self.mode = self.MODES[i]
        self.update()

    def _reset_mode(self):
        self.mode = "compare"
        self.mode_group.button(1).setChecked(True)

    def set_pair(self, before, after):
        old = self.pm.size() if self.pm is not None else None
        had_after = self.after is not None
        self.pm = pil_to_pixmap(before) if before is not None else None
        self.after = pil_to_pixmap(after) if after is not None else None
        if self.pm is None or old != self.pm.size():
            self.reset_view(False)
        if self.after is None or not had_after:
            self._reset_mode()               # a fresh result opens in Compare
        self._clamp()
        self._sync()
        self.update()

    def set_image(self, im):
        self.set_pair(im, None)

    def shown(self):
        return self.after if self.mode == "after" and self.after is not None else self.pm

    def left_pans(self):
        return self.mode != "compare" or self.after is None

    def _sync(self):
        super()._sync()
        self.mode_bar.setVisible(self.pm is not None and self.after is not None)
        if self.mode_bar.isVisible():
            self._place_overlay()
            self.mode_bar.raise_()

    def _place_overlay(self):
        super()._place_overlay()
        bar = getattr(self, "mode_bar", None)
        if bar is not None:
            bar.adjustSize()
            bar.move((self.width() - bar.width()) // 2, 10)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.pm is None or self.after is None or self.mode != "compare":
            return
        p = QPainter(self)
        r = self.target()
        x = r.x() + int(r.width() * self.split)
        p.setClipRect(QRect(x, r.y(), r.right() - x + 1, r.height()))
        self.draw_src(p, r, self.after)
        p.setClipping(False)
        p.setPen(QPen(QColor("white"), 2))
        p.drawLine(x, r.top(), x, r.bottom())
        p.setPen(QColor("white"))
        p.drawText(max(r.x(), 0) + 8, max(r.y(), 0) + 18, t("before"))
        p.drawText(min(r.right(), self.width()) - 70, max(r.y(), 0) + 18, t("after"))
        p.end()

    def _move_split(self, e):
        r = self.target()
        self.split = min(1.0, max(0.0, (e.position().x() - r.x()) / max(1, r.width())))
        self.update()

    def mousePressEvent(self, e):
        if self._begin_pan(e):
            return
        super().mousePressEvent(e)
        if self.after is not None and self.mode == "compare" and e.button() == Qt.MouseButton.LeftButton:
            self._move_split(e)

    def mouseMoveEvent(self, e):
        if self._do_pan(e):
            return
        if self.after is not None and self.mode == "compare" and e.buttons() & Qt.MouseButton.LeftButton:
            self._move_split(e)


class BrushCanvas(ImageView):
    """Paint over what should be removed. The mask lives in image pixels, so it is exact at any zoom.
    The left button paints; zoom with Ctrl+wheel, pan with Shift+wheel or the middle button."""

    def __init__(self):
        super().__init__(t("heal_hint"))
        self.brush = 40
        self.im = None
        self.mask = self.overlay = None
        self.last = None
        self.setMouseTracking(True)
        self.hover = None
        self.setCursor(Qt.CursorShape.CrossCursor)

    def left_pans(self):
        return False

    def set_image(self, im):
        self.im = im
        super().set_image(im)
        if im is not None:
            self.clear_mask()
        else:
            self.mask = self.overlay = None
            self.update()

    def clear_mask(self):
        if self.im is None:
            return
        self.mask = QImage(self.im.width, self.im.height, QImage.Format.Format_Grayscale8)
        self.mask.fill(0)
        self.overlay = QImage(self.im.width, self.im.height, QImage.Format.Format_ARGB32)
        self.overlay.fill(Qt.GlobalColor.transparent)
        self.update()

    def mask_pil(self):
        if self.mask is None:
            return None
        m = self.mask
        return Image.frombuffer("L", (m.width(), m.height()), bytes(m.constBits()), "raw", "L", m.bytesPerLine(), 1)

    def has_mask(self):
        return self.mask is not None and self.mask_pil().getbbox() is not None

    def _to_img(self, pos):
        r = self.target()
        s = self.im.width / max(1, r.width())
        return (pos.x() - r.x()) * s, (pos.y() - r.y()) * s, s

    def _stroke(self, a, b):
        for img, color in ((self.mask, QColor(255, 255, 255)), (self.overlay, QColor(225, 85, 156, 150))):
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            pen = QPen(color, self.brush * (self.im.width / max(1, self.target().width())),
                       Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(a[0], a[1], b[0], b[1])
            p.end()

    def mousePressEvent(self, e):
        if self._begin_pan(e):
            return
        if self.im is None:
            return super().mousePressEvent(e)
        if e.button() != Qt.MouseButton.LeftButton:
            return
        x, y, _ = self._to_img(e.position())
        self.last = (x, y)
        self._stroke(self.last, self.last)
        self.update()

    def mouseMoveEvent(self, e):
        self.hover = e.position()
        if self._do_pan(e):
            self.update()
            return
        if self.im is not None and e.buttons() & Qt.MouseButton.LeftButton and self.last:
            x, y, _ = self._to_img(e.position())
            self._stroke(self.last, (x, y))
            self.last = (x, y)
        self.update()

    def mouseReleaseEvent(self, e):
        if self._end_pan():
            return
        self.last = None

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.im is None or self.overlay is None:
            return
        p = QPainter(self)
        self.draw_src(p, self.target(), self.overlay)
        if self.hover is not None:
            p.setPen(QPen(QColor("white"), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(self.hover, self.brush / 2, self.brush / 2)
        p.end()


class ExtendView(ImageView):
    """The picture on the new canvas. The dashed frame is the new size; the picture sits where it will be placed,
    at the chosen size, so the preview matches the result exactly."""

    def __init__(self):
        super().__init__()
        self.ext = (0, 0, 0, 0)
        self.inner = None            # (w, h) the picture gets on the canvas (picture size applied)
        self.src = None

    def _inner(self):
        if self.inner:
            return self.inner
        return (self.pm.width(), self.pm.height()) if self.pm is not None else (1, 1)

    def _canvas(self):
        l, tp, r, b = self.ext
        iw, ih = self._inner()
        return iw + l + r, ih + tp + b

    def set_extent(self, ext, inner=None):
        self.ext = ext
        self.inner = inner
        if self.pm is not None:
            self._clamp()
            self._sync()
        self.update()

    def fit_size(self):
        if self.pm is None:
            return QSizeF(1, 1)
        W, H = self._canvas()
        s = min((self.width() - 30) / W, (self.height() - 30) / H)
        return QSizeF(max(1.0, W * s), max(1.0, H * s))

    def content_w(self):
        return self._canvas()[0]

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#16161A"))
        if self.pm is None:
            p.end()
            return super().paintEvent(e)
        l, tp, _, _ = self.ext
        W, H = self._canvas()
        iw, ih = self._inner()
        s = self.fit_size().width() / W * self.zoom
        ox = self.width() / 2 + self.pan.x() - W * s / 2
        oy = self.height() / 2 + self.pan.y() - H * s / 2
        p.setPen(QPen(QColor("#6B5CE0"), 1, Qt.PenStyle.DashLine))
        p.setBrush(QColor(107, 92, 224, 28))
        p.drawRect(int(ox), int(oy), int(W * s), int(H * s))
        self.draw_src(p, QRect(int(ox + l * s), int(oy + tp * s), max(1, int(iw * s)), max(1, int(ih * s))), self.pm)
        p.end()


# ---------------------------------------------------------------- base page
class ToolPage(QWidget):
    open_models = Signal()
    handoff = Signal(object)          # send an image to another tool: (tool name, PIL image)

    def __init__(self, title):
        super().__init__()
        make_root(self)
        self.title = title
        self.thread = None
        self.src = self.result = None
        self._token = 0                  # bumped when the image is removed, so a result that is still being computed is dropped
        self._views = []
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        left = tagged(QFrame(), "panel")
        self.lv = QVBoxLayout(left)
        self.lv.setContentsMargins(14, 12, 14, 12)
        self.lv.setSpacing(8)
        self.lv.addWidget(tagged(QLabel(title), "h2"))
        self.stage_box = QVBoxLayout()
        self.lv.addLayout(self.stage_box, 1)
        foot = QHBoxLayout()
        self.status = tagged(QLabel(""), "muted")
        self.status.setWordWrap(True)
        foot.addWidget(self.status, 1)
        self.cancel_btn = QPushButton(t("cancel"))
        self.cancel_btn.hide()
        self.cancel_btn.clicked.connect(lambda: self.thread and self.thread.cancel())
        foot.addWidget(self.cancel_btn)
        self.lv.addLayout(foot)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.lv.addWidget(self.bar)
        h.addWidget(left, 1)
        right = tagged(QFrame(), "panel")
        right.setFixedWidth(330)
        self.rv = QVBoxLayout(right)
        self.rv.setContentsMargins(16, 14, 16, 14)
        self.rv.setSpacing(8)
        self.rv.addWidget(tagged(QLabel(title), "h2"))
        h.addWidget(right)
        self.model_note = tagged(QLabel(""), "muted")
        self.model_note.setWordWrap(True)

    def field(self, label, widget):
        self.rv.addWidget(tagged(QLabel(label), "muted"))
        self.rv.addWidget(widget)
        return widget

    def finish_settings(self, run_text, run_fn, save_fn=None):
        self.rv.addStretch(1)
        self.rv.addWidget(self.model_note)
        self.run_btn = tagged(QPushButton(run_text), "primary")
        self.run_btn.clicked.connect(run_fn)
        self.save_btn = QPushButton(t("save_image"))
        self.save_btn.setIcon(icon("download"))
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(save_fn or (lambda: self.result is not None and save_image(self, self.result)))
        self.rv.addWidget(self.save_btn)
        self.rv.addWidget(self.run_btn)

    def need(self, ids):
        missing = [R.by_id(i).name for i in ids if R.by_id(i) and not R.by_id(i).installed()]
        if missing:
            self.model_note.setText(t("model_missing", names=", ".join(missing)))
            warn(self, t("model_missing", names=", ".join(missing)))
            self.open_models.emit()
            return False
        return True

    def run_task(self, fn, on_done):
        if self.thread and self.thread.isRunning():
            return
        self.status.setObjectName("muted")
        self.status.setStyleSheet("")
        self.run_btn.setEnabled(False)
        self.cancel_btn.show()
        self.bar.show()
        self.bar.setValue(0)
        self.status.setText(t("starting"))
        self.thread = TaskThread(fn)
        self.thread.progress.connect(lambda f, m: (self.bar.setValue(int(f * 1000)), self.status.setText(m or t("working"))))
        token = self._token
        self.thread.done.connect(lambda r: (self._end(), on_done(r) if token == self._token else None))
        self.thread.failed.connect(self._fail)
        self.thread.stopped.connect(lambda: (self._end(), self.status.setText(t("cancelled"))))
        self.thread.start()

    def _end(self):
        self.run_btn.setEnabled(True)
        self.cancel_btn.hide()
        self.bar.hide()
        self.status.setText(t("done"))

    def _fail(self, msg):
        self._end()
        self.status.setStyleSheet("color: #E5484D;")
        self.status.setText(msg)
        warn(self, msg)

    def load(self, path):
        try:
            im = open_image(path)
        except Exception as exc:
            warn(self, f"{t('cannot_open')}: {exc}")
            return
        self.set_source(im)

    def bind_view(self, view):
        """Wire an image view: a picked or dropped file loads it, the X button removes it."""
        view.chosen.connect(self.load)
        view.removed.connect(self.clear_source)
        self._views.append(view)
        return view

    def set_source(self, im):
        self.src, self.result = im, None
        self.save_btn.setEnabled(False)
        for v in self._views:
            v.reset_view(False)          # every new picture starts fitted to the window
        self.on_source(im)

    def clear_source(self):
        """The X button: forget the uploaded image (and any result), and stop work that is still running on it."""
        self._token += 1
        if self.thread and self.thread.isRunning():
            self.thread.cancel()
        self.src = self.result = None
        self.save_btn.setEnabled(False)
        self.status.setText("")
        for v in self._views:
            v.reset_view(False)
        self.on_clear()

    def on_source(self, im):
        pass

    def on_clear(self):
        pass

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, t("choose_image"), "", IMG_FILTER)
        if path:
            self.load(path)

    def open_button(self):
        b = QPushButton(t("choose_image"))
        b.setIcon(icon("attachment"))
        b.clicked.connect(self.open_dialog)
        self.rv.addWidget(b)
        return b


# ---------------------------------------------------------------- tools
class UpscalePage(ToolPage):
    def __init__(self):
        super().__init__(t("tool_upscale"))
        self.view = CompareView()
        self.bind_view(self.view)
        self.stage_box.addWidget(self.view)
        self.open_button()
        self.model = self.field(t("model"), QComboBox())
        for k, (name, _) in UPSCALERS.items():
            self.model.addItem(name, k)
        self.desc = tagged(QLabel(""), "muted")
        self.desc.setWordWrap(True)
        self.rv.addWidget(self.desc)
        self.model.currentIndexChanged.connect(lambda _: self.desc.setText(model_note(MODEL_IDS[self.model.currentData()][0], UPSCALERS[self.model.currentData()][1])))
        self.desc.setText(model_note("realesrgan", UPSCALERS["realesrgan"][1]))
        self.rv.addWidget(tagged(QLabel(t("output_scale")), "muted"))
        frame, self.scale = seg_group(["2x", "3x", "4x"], default=2)
        self.rv.addWidget(frame, 0, Qt.AlignmentFlag.AlignLeft)
        self.finish_settings(t("tool_upscale"), self.run)

    def on_source(self, im):
        self.view.set_pair(im, None)

    def on_clear(self):
        self.view.set_pair(None, None)

    def run(self):
        if self.src is None:
            return notice(self, t("choose_image_first"))
        kind = self.model.currentData()
        if not self.need(MODEL_IDS[kind]):
            return
        scale = (2, 3, 4)[self.scale.checkedId()]
        src = self.src
        self.run_task(lambda prog, canc: ENGINE.upscale(src, kind, scale, prog, canc), self._done)

    def _done(self, res):
        self.result = res
        self.view.set_pair(self.src, res)
        self.save_btn.setEnabled(True)
        self.status.setText(f"{self.src.width}×{self.src.height}  →  {res.width}×{res.height}")


class HealPage(ToolPage):
    def __init__(self):
        super().__init__(t("tool_heal"))
        self.canvas = BrushCanvas()
        self.bind_view(self.canvas)
        self.stage_box.addWidget(self.canvas)
        self.history = []
        self.open_button()
        self.size = QSlider(Qt.Orientation.Horizontal)
        self.size.setRange(8, 200)
        self.size.setValue(40)
        self.size.valueChanged.connect(lambda v: (setattr(self.canvas, "brush", v), self.size_lab.setText(f"{v} px")))
        self.size_lab = tagged(QLabel("40 px"), "muted")
        row = QHBoxLayout()
        row.addWidget(tagged(QLabel(t("brush_size")), "muted"), 1)
        row.addWidget(self.size_lab)
        self.rv.addLayout(row)
        self.rv.addWidget(self.size)
        self.grow = QSpinBox()
        self.grow.setRange(0, 24)
        self.grow.setValue(6)
        self.grow.setSuffix(" px")
        self.field(t("mask_grow"), self.grow)
        btns = QHBoxLayout()
        clear = QPushButton(t("clear_mask"))
        clear.clicked.connect(self.canvas.clear_mask)
        self.undo = QPushButton(t("undo"))
        self.undo.setIcon(icon("swap"))
        self.undo.setEnabled(False)
        self.undo.clicked.connect(self.undo_last)
        btns.addWidget(clear)
        btns.addWidget(self.undo)
        self.rv.addLayout(btns)
        self.finish_settings(t("remove_selected"), self.run)

    def on_source(self, im):
        self.history = []
        self.undo.setEnabled(False)
        self.canvas.set_image(im)

    def on_clear(self):
        self.history = []
        self.undo.setEnabled(False)
        self.canvas.set_image(None)

    def run(self):
        if self.src is None:
            return notice(self, t("choose_image_first"))
        if not self.canvas.has_mask():
            return notice(self, t("paint_first"))
        if not self.need(["lama"]):
            return
        img, mask, grow = self.src, self.canvas.mask_pil(), self.grow.value()
        self.run_task(lambda prog, canc: ENGINE.heal(img, mask, grow, prog, canc), self._done)

    def _done(self, res):
        self.history.append(self.src)
        self.src = self.result = res
        self.canvas.set_image(res)
        self.undo.setEnabled(True)
        self.save_btn.setEnabled(True)

    def undo_last(self):
        if self.history:
            self.src = self.result = self.history.pop()
            self.canvas.set_image(self.src)
            self.undo.setEnabled(bool(self.history))


class AutopaintPage(ToolPage):
    RATIOS = [("1:1", 1, 1), ("16:9", 16, 9), ("9:16", 9, 16), ("4:3", 4, 3)]

    def __init__(self):
        super().__init__(t("tool_autopaint"))
        self.view = ExtendView()
        self.bind_view(self.view)
        self.stage_box.addWidget(self.view)
        self.open_button()
        self.rv.addWidget(tagged(QLabel(t("canvas_ratio")), "muted"))
        frame, self.ratio = seg_group([r[0] for r in self.RATIOS] + [t("custom")], default=4)
        self.rv.addWidget(frame)
        self.ratio.idClicked.connect(self._ratio)
        grid = QGridLayout()
        self.spins = {}
        for n, name in enumerate(("left", "top", "right", "bottom")):
            sp = QSpinBox()
            sp.setRange(0, 2048)
            sp.setSingleStep(16)
            sp.setPrefix(t(name) + " ")
            sp.valueChanged.connect(self._extent)
            self.spins[name] = sp
            grid.addWidget(sp, n // 2, n % 2)
        self.rv.addLayout(grid)
        self.model = self.field(t("model"), QComboBox())
        for k, name in AUTOPAINT_MODELS.items():
            self.model.addItem(name, k)
        self.prompt = self.field(t("prompt_optional"), QLineEdit())
        self.prompt.setPlaceholderText(t("prompt_outpaint"))
        self.model.currentIndexChanged.connect(lambda _: self.prompt.setEnabled(self.model.currentData() == "powerpaint"))
        self.prompt.setEnabled(False)
        self.finish_settings(t("generate"), self.run)

    def on_source(self, im):
        self.view.set_image(im)
        self._extent()

    def on_clear(self):
        self.view.set_image(None)
        self._extent()

    def _extent(self):
        self.view.set_extent(tuple(self.spins[n].value() for n in ("left", "top", "right", "bottom")))

    def _ratio(self, i):
        if self.src is None or i >= len(self.RATIOS):
            return
        _, rw, rh = self.RATIOS[i]
        w, h = self.src.size
        target = rw / rh
        for sp in self.spins.values():
            sp.blockSignals(True)
            sp.setValue(0)
        if w / h < target:
            extra = round(h * target - w)
            self.spins["left"].setValue(extra // 2)
            self.spins["right"].setValue(extra - extra // 2)
        else:
            extra = round(w / target - h)
            self.spins["top"].setValue(extra // 2)
            self.spins["bottom"].setValue(extra - extra // 2)
        for sp in self.spins.values():
            sp.blockSignals(False)
        self._extent()

    def run(self):
        if self.src is None:
            return notice(self, t("choose_image_first"))
        model = self.model.currentData()
        if not self.need(MODEL_IDS[model]):
            return
        ext = tuple(self.spins[n].value() for n in ("left", "top", "right", "bottom"))
        if not any(ext):
            return notice(self, t("set_extent"))
        src, prompt = self.src, self.prompt.text()
        self.run_task(lambda prog, canc: ENGINE.outpaint(src, ext, model, prompt, prog, canc), self._done)

    def _done(self, res):
        self.result = res
        self.save_btn.setEnabled(True)
        self.view.set_extent((0, 0, 0, 0))
        self.view.set_image(res)
        self.status.setText(f"{res.width}×{res.height}")


def ratio_icon(rw, rh, size=36):
    """A small icon of the canvas shape: the rectangle has the ratio, so 1:1 is a square, 9:16 is tall."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    box = size - 10
    if rw >= rh:
        w, h = box, box * rh / rw
    else:
        h, w = box, box * rw / rh
    p.setPen(QPen(QColor("#EDEDF2"), 1.5))
    p.setBrush(QColor(237, 237, 242, 40))
    p.drawRoundedRect(QRectF((size - w) / 2, (size - h) / 2, w, h), 2, 2)
    p.end()
    return QIcon(pm)


class ResizePage(ToolPage):
    """Change the aspect ratio without cutting the picture: the canvas grows and the new area is filled by LaMa.
    Ratio tiles with canvas icons, vertical or horizontal, a custom ratio, picture position (3 x 3), picture size,
    and a live preview of the new canvas."""
    PRESETS = [(1, 1), (3, 4), (4, 5), (16, 9), (1, 2)]
    PLACES = [(0, 0), (0.5, 0), (1, 0), (0, 0.5), (0.5, 0.5), (1, 0.5), (0, 1), (0.5, 1), (1, 1)]
    ARROWS = ["↖", "↑", "↗", "←", "•", "→", "↙", "↓", "↘"]

    def __init__(self):
        super().__init__(t("tool_resize"))
        self.view = ExtendView()
        self.bind_view(self.view)
        self.stage_box.addWidget(self.view)
        self.open_button()
        self.result = None

        self.rv.addWidget(tagged(QLabel(t("aspect_ratio")), "muted"))
        frame, self.orient = seg_group([t("orient_vertical"), t("orient_horizontal")], default=0)
        self.rv.addWidget(frame)
        self.orient.idClicked.connect(lambda _: self._update_tiles())

        self.tiles = QButtonGroup(self)
        self.tiles.setExclusive(True)
        grid = QGridLayout()
        grid.setSpacing(6)
        for i in range(len(self.PRESETS) + 1):
            b = tagged(QToolButton(), "ratioTile")
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(36, 36))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.tiles.addButton(b, i)
            grid.addWidget(b, i // 3, i % 3)
        self.tiles.button(0).setChecked(True)
        self.rv.addLayout(grid)
        self.tiles.idClicked.connect(self._refresh)

        self.cw, self.ch = QSpinBox(), QSpinBox()
        for sp, v in ((self.cw, 16), (self.ch, 9)):
            sp.setRange(1, 99)
            sp.setValue(v)
            sp.valueChanged.connect(self._refresh)
        self.custom_label = tagged(QLabel(t("custom_ratio")), "muted")
        self.rv.addWidget(self.custom_label)
        custom_row = QHBoxLayout()
        custom_row.addWidget(self.cw)
        self.colon = tagged(QLabel(":"), "muted")
        custom_row.addWidget(self.colon)
        custom_row.addWidget(self.ch)
        self.rv.addLayout(custom_row)

        self.rv.addWidget(tagged(QLabel(t("place_picture")), "muted"))
        place_grid = QGridLayout()
        place_grid.setSpacing(4)
        self.place = QButtonGroup(self)
        self.place.setExclusive(True)
        for i, arrow in enumerate(self.ARROWS):
            b = tagged(QToolButton(), "placeTile")
            b.setCheckable(True)
            b.setText(arrow)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedSize(46, 30)
            self.place.addButton(b, i)
            place_grid.addWidget(b, i // 3, i % 3)
        self.place.button(4).setChecked(True)
        self.place.idClicked.connect(self._refresh)
        self.rv.addLayout(place_grid)

        self.rv.addWidget(tagged(QLabel(t("picture_size")), "muted"))
        self.scale = QSlider(Qt.Orientation.Horizontal)
        self.scale.setRange(20, 100)
        self.scale.setValue(100)
        self.scale.valueChanged.connect(self._refresh)
        self.rv.addWidget(self.scale)

        self.size_label = tagged(QLabel(""), "muted")
        self.size_label.setWordWrap(True)
        self.rv.addWidget(self.size_label)
        hint = tagged(QLabel(t("extend_hint")), "muted")
        hint.setWordWrap(True)
        self.rv.addWidget(hint)
        self.finish_settings(t("extend_run"), self.run, self.save_result)
        self._update_tiles()
        self._refresh()

    def _vertical(self):
        return self.orient.checkedId() == 0

    def _preset(self, i):
        """Preset ratio for the chosen orientation (1:1 has no orientation)."""
        rw, rh = self.PRESETS[i]
        if rw == rh:
            return rw, rh
        if self._vertical() and rw > rh:
            return rh, rw
        if not self._vertical() and rw < rh:
            return rh, rw
        return rw, rh

    def _target(self):
        i = self.tiles.checkedId()
        if i < len(self.PRESETS):
            return self._preset(i)
        return self.cw.value(), self.ch.value()

    def _update_tiles(self):
        for i in range(len(self.PRESETS)):
            rw, rh = self._preset(i)
            b = self.tiles.button(i)
            b.setText(f"{rw}:{rh}")
            b.setIcon(ratio_icon(rw, rh))
        custom = self.tiles.button(len(self.PRESETS))
        custom.setText(t("custom"))
        custom.setIcon(ratio_icon(self.cw.value(), self.ch.value()))
        self._refresh()

    def _refresh(self, *_):
        custom = self.tiles.checkedId() == len(self.PRESETS)
        for w in (self.custom_label, self.cw, self.colon, self.ch):
            w.setVisible(custom)
        if custom:
            self.tiles.button(len(self.PRESETS)).setIcon(ratio_icon(self.cw.value(), self.ch.value()))
        self.save_btn.setEnabled(False)
        self.result = None
        if self.src is None:
            self.size_label.setText("")
            self.view.set_extent((0, 0, 0, 0), None)
            return
        rw, rh = self._target()
        ax, ay = self.PLACES[self.place.checkedId()]
        w, h = self.src.size
        CW, CH, iw, ih, ox, oy = extend_layout(w, h, rw, rh, ax, ay, self.scale.value() / 100)
        self.view.set_extent((ox, oy, CW - iw - ox, CH - ih - oy), (iw, ih))
        self.size_label.setText(f"{w} × {h}  →  {CW} × {CH}   ({rw}:{rh})")

    def on_source(self, im):
        self.view.set_image(im)
        self.result = None
        self._refresh()

    def on_clear(self):
        self.view.set_image(None)
        self.size_label.setText("")
        self.view.set_extent((0, 0, 0, 0), None)

    def run(self):
        if self.src is None:
            return notice(self, t("choose_image_first"))
        if not self.need(["lama"]):
            return
        rw, rh = self._target()
        ax, ay = self.PLACES[self.place.checkedId()]
        scale = self.scale.value() / 100
        src = self.src
        self.run_task(lambda prog, canc: ENGINE.extend_canvas(src, rw, rh, ax, ay, scale, prog, canc), self._done)

    def _done(self, res):
        self.result = res
        self.view.set_extent((0, 0, 0, 0), None)
        self.view.set_image(res)
        self.save_btn.setEnabled(True)
        self.size_label.setText(f"{res.width} × {res.height}")

    def save_result(self):
        if self.result is not None:
            save_image(self, self.result, "extended.png")


class SDPage(ToolPage):
    """Text to image and image to image with a Stable Diffusion checkpoint."""

    def __init__(self, image_input):
        super().__init__(t("tool_img2img") if image_input else t("tool_txt2img"))
        self.i2i = image_input
        self.view = ImageView(t("choose_image") if image_input else t("txt2img_hint"))
        self.bind_view(self.view)
        if not image_input:
            self.view.setCursor(Qt.CursorShape.ArrowCursor)
            self.view.click_to_open = False
        self.stage_box.addWidget(self.view)
        if image_input:
            self.open_button()
        self.ckpt = self.field(t("model"), QComboBox())
        self.prompt = self.field(t("prompt"), QTextEdit())
        self.prompt.setFixedHeight(70)
        self.negative = self.field(t("negative_prompt"), QLineEdit())
        self.steps = QSpinBox()
        self.steps.setRange(5, 80)
        self.steps.setValue(20)
        self.guidance = QDoubleSpinBox()
        self.guidance.setRange(1, 20)
        self.guidance.setValue(7.0)
        self.seed = QSpinBox()
        self.seed.setRange(-1, 2_147_483_647)
        self.seed.setValue(-1)
        self.seed.setSpecialValueText(t("random"))
        row = QGridLayout()
        for n, (label, w) in enumerate(((t("steps"), self.steps), (t("guidance"), self.guidance), (t("seed"), self.seed))):
            row.addWidget(tagged(QLabel(label), "muted"), 0, n)
            row.addWidget(w, 1, n)
        self.rv.addLayout(row)
        if image_input:
            self.strength = QDoubleSpinBox()
            self.strength.setRange(0.05, 1.0)
            self.strength.setSingleStep(0.05)
            self.strength.setValue(0.6)
            self.field(t("strength"), self.strength)
        else:
            self.size = self.field(t("image_size"), QComboBox())
            for s in ("512×512", "512×768", "768×512", "768×768"):
                self.size.addItem(s)
        self.finish_settings(t("generate"), self.run)
        self.reload_models()

    def reload_models(self):
        cur = self.ckpt.currentData()
        self.ckpt.clear()
        for p in R.installed_checkpoints():
            self.ckpt.addItem(p.stem, str(p))
        if self.ckpt.count() == 0:
            self.model_note.setText(t("no_checkpoint"))
        else:
            self.model_note.setText(t("gpu_hint"))
            i = self.ckpt.findData(cur)
            self.ckpt.setCurrentIndex(max(0, i))

    def on_source(self, im):
        self.view.set_image(im)

    def on_clear(self):
        self.view.set_image(None)

    def run(self):
        self.reload_models()
        if self.ckpt.count() == 0:
            warn(self, t("no_checkpoint"))
            self.open_models.emit()
            return
        if not self.prompt.toPlainText().strip():
            return notice(self, t("enter_prompt"))
        ck, prompt, neg = self.ckpt.currentData(), self.prompt.toPlainText().strip(), self.negative.text()
        steps, g, seed = self.steps.value(), self.guidance.value(), self.seed.value()
        if self.i2i:
            if self.src is None:
                return notice(self, t("choose_image_first"))
            src, st = self.src, self.strength.value()
            self.run_task(lambda prog, canc: ENGINE.img2img(ck, src, prompt, neg, st, steps, g, seed, prog, canc), self._done)
        else:
            w, h = (int(x) for x in self.size.currentText().split("×"))
            self.run_task(lambda prog, canc: ENGINE.txt2img(ck, prompt, neg, steps, g, w, h, seed, prog, canc), self._done)

    def _done(self, res):
        self.result = res
        self.view.set_image(res)
        self.save_btn.setEnabled(True)


def adjust_array(img, p):
    """Colour correction on float pixels. p: exposure (EV), contrast, highlights, shadows, temperature (K), tint, vibrance, saturation."""
    x = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    x = x * (2.0 ** p["exposure"])
    tt = (p["temperature"] - 5600) / 4000.0
    x[..., 0] *= 1 + 0.2 * tt
    x[..., 2] *= 1 - 0.2 * tt
    x[..., 1] *= 1 + p["tint"] / 400.0
    x = np.clip(x, 0, 1)
    x = (x - 0.5) * (1 + p["contrast"] / 100.0) + 0.5
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    hi, sh = np.clip((lum - 0.5) * 2, 0, 1), np.clip((0.5 - lum) * 2, 0, 1)
    x = np.clip(x + (p["highlights"] / 100.0) * 0.3 * hi + (p["shadows"] / 100.0) * 0.3 * sh, 0, 1)
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    sat = x.max(-1, keepdims=True) - x.min(-1, keepdims=True)
    x = lum + (x - lum) * (1 + (p["vibrance"] / 100.0) * (1 - sat))
    x = np.clip(lum + (x - lum) * (1 + p["saturation"] / 100.0), 0, 1)
    return Image.fromarray(np.round(x * 255).astype(np.uint8))


class ColorPage(ToolPage):
    SLIDERS = [("exposure", -200, 200, 0), ("contrast", -100, 100, 0), ("highlights", -100, 100, 0),
               ("shadows", -100, 100, 0), ("temperature", 2000, 10000, 5600), ("tint", -100, 100, 0),
               ("vibrance", -100, 100, 0), ("saturation", -100, 100, 0)]

    def __init__(self):
        super().__init__(t("tool_correct"))
        self.view = ImageView()
        self.bind_view(self.view)
        self.stage_box.addWidget(self.view)
        self.open_button()
        self.sl = {}
        for key, lo, hi, d in self.SLIDERS:
            row = QHBoxLayout()
            row.addWidget(tagged(QLabel(t(key)), "muted"), 1)
            val = tagged(QLabel(""), "muted")
            row.addWidget(val)
            self.rv.addLayout(row)
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(lo, hi)
            s.setValue(d)
            s.valueChanged.connect(self.render)
            self.rv.addWidget(s)
            self.sl[key] = (s, val, d)
        reset = QPushButton(t("reset"))
        reset.clicked.connect(self.reset)
        self.rv.addWidget(reset)
        self.finish_settings(t("save_image"), self.save_now)
        self.save_btn.hide()
        # the preview is redrawn at most every 30 ms while a slider moves; labels update at once
        self._redraw = QTimer(self)
        self._redraw.setSingleShot(True)
        self._redraw.timeout.connect(self._draw)
        self.render()

    def params(self):
        v = {k: s.value() for k, (s, _, _) in self.sl.items()}
        v["exposure"] /= 100
        return v

    def on_source(self, im):
        self.small = im.convert("RGB")
        self.small.thumbnail((800, 800))          # preview size: edits are fast; the saved file is full size
        self.render()

    def on_clear(self):
        self.__dict__.pop("small", None)
        self.view.set_image(None)

    def render(self, *_):
        for k, (s, lab, _) in self.sl.items():
            lab.setText(f"{s.value() / 100:+.2f} EV" if k == "exposure" else (f"{s.value()} K" if k == "temperature" else f"{s.value():+d}"))
        if self.src is not None and hasattr(self, "small"):
            self._redraw.start(30)

    def _draw(self):
        if self.src is not None and hasattr(self, "small"):
            self.view.set_image(adjust_array(self.small, self.params()))

    def reset(self):
        for s, _, d in self.sl.values():
            s.blockSignals(True)
            s.setValue(d)
            s.blockSignals(False)
        self.render()

    def save_now(self):
        if self.src is None:
            return notice(self, t("choose_image_first"))
        save_image(self, adjust_array(self.src, self.params()), "adjusted.png")


class VideoPage(QWidget):
    def __init__(self):
        super().__init__()
        make_root(self)
        v = QVBoxLayout(self)
        f = tagged(QFrame(), "panel")
        fv = QVBoxLayout(f)
        lab = tagged(QLabel(t("video_na")), "muted")
        lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lab.setWordWrap(True)
        fv.addWidget(lab)
        v.addWidget(f)


# Only tools backed by the downloaded models (upscale, healing brush) plus the local tools.
# Autopainting and generation are kept in the code but hidden until their models ship.
IMAGE_TOOLS = [("upscale", "tool_upscale", UpscalePage), ("heal", "tool_heal", HealPage),
               ("resize", "tool_resize", ResizePage), ("correct", "tool_correct", ColorPage)]
VIDEO_TOOLS = [("video", "tool_txt2vid", None), ("video", "tool_img2vid", None), ("video", "tool_vidup", None)]


class ToolsPage(QWidget):
    open_models = Signal()

    def __init__(self):
        super().__init__()
        make_root(self)
        self.mode = "image"
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 8, 20, 12)
        v.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(tagged(QLabel(t("tools")), "title"))
        top.addStretch(1)
        frame, self.mode_group = seg_group([t("mode_image"), t("mode_video")])
        top.addWidget(frame)
        v.addLayout(top)
        body = QHBoxLayout()
        body.setSpacing(14)
        self.list = tagged(QListWidget(), "toolList")
        self.list.setFixedWidth(220)
        self.list.setIconSize(QSize(20, 20))
        self.stack = QStackedWidget()
        self.pages = {}
        for ic, key, cls in IMAGE_TOOLS:
            page = cls()
            if hasattr(page, "open_models"):
                page.open_models.connect(self.open_models.emit)
            self.pages[key] = page
            self.stack.addWidget(page)
        self.video = VideoPage()
        self.stack.addWidget(self.video)
        body.addWidget(self.list)
        body.addWidget(self.stack, 1)
        v.addLayout(body, 1)
        self.mode_group.idClicked.connect(self._mode)
        # Video tools have no models in this version; the mode switch is hidden until they ship.
        self.mode_group.button(1).hide()
        self.list.currentRowChanged.connect(self._show)
        self._mode(0)

    def _mode(self, i):
        self.mode = "image" if i == 0 else "video"
        tools = IMAGE_TOOLS if i == 0 else VIDEO_TOOLS
        self.list.blockSignals(True)
        self.list.clear()
        for ic, key, _ in tools:
            self.list.addItem(QListWidgetItem(icon(ic), t(key)))
        self.list.blockSignals(False)
        self.list.setCurrentRow(0)
        self._show(0)

    def _show(self, row):
        if row < 0:
            return
        if self.mode == "video":
            self.stack.setCurrentWidget(self.video)
        else:
            self.stack.setCurrentWidget(self.pages[IMAGE_TOOLS[row][1]])

    def open_with(self, tool_key, path):
        """Used by the right-click menu: open Tools on a given tool with a file loaded."""
        self.mode_group.button(0).click()
        for i, (_, key, _) in enumerate(IMAGE_TOOLS):
            if key == tool_key:
                self.list.setCurrentRow(i)
                self.pages[key].load(path)

    def reload_models(self):
        for key in ("tool_txt2img", "tool_img2img"):
            self.pages[key].reload_models()


def _unused():
    return (icon_btn,)
