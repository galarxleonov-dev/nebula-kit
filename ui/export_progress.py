"""Export screens in the CapCut style: a progress screen while the file is written, then a finished screen with
a preview, the file details and actions (show in folder, copy path, done)."""
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QVBoxLayout, QFrame)

from ui.controls import tagged
from ui.i18n import t
from PySide6.QtGui import QImage


def fit_pixmap(preview, max_w, max_h):
    """A pixmap of a PIL image or a QPixmap, scaled to fit inside max_w x max_h."""
    if isinstance(preview, QPixmap):
        pm = preview
    else:
        rgba = preview.convert("RGBA")
        img = QImage(rgba.tobytes("raw", "RGBA"), rgba.width, rgba.height, rgba.width * 4,
                     QImage.Format.Format_RGBA8888).copy()
        pm = QPixmap.fromImage(img)
    return pm.scaled(max_w, max_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

WIDTH = 440


class ExportProgress(QDialog):
    """Shows the percentage and the current step. `cancel_fn` is called when the user presses Cancel."""

    def __init__(self, parent, title, cancel_fn=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setFixedWidth(WIDTH)
        self.cancelled = False
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 22)
        v.setSpacing(12)
        head = tagged(QLabel(t("exporting")), "h2")
        v.addWidget(head)
        self.percent = QLabel("0%")
        self.percent.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.percent.setStyleSheet("font-size: 40px; font-weight: 600;")
        v.addWidget(self.percent)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        v.addWidget(self.bar)
        self.step = tagged(QLabel(t("starting")), "muted")
        self.step.setWordWrap(True)
        v.addWidget(self.step)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_btn = QPushButton(t("cancel"))
        self.cancel_btn.clicked.connect(self._cancel)
        self._cancel_fn = cancel_fn
        row.addWidget(self.cancel_btn)
        v.addLayout(row)

    def set_progress(self, fraction, message=""):
        fraction = max(0.0, min(1.0, float(fraction)))
        self.percent.setText(f"{int(fraction * 100)}%")
        self.bar.setValue(int(fraction * 1000))
        if message:
            self.step.setText(message)

    def _cancel(self):
        self.cancelled = True
        self.cancel_btn.setEnabled(False)
        self.step.setText(t("cancelling"))
        if self._cancel_fn:
            self._cancel_fn()


class ExportDone(QDialog):
    """Finished screen: preview, file name, resolution and size, and the actions."""

    def __init__(self, parent, paths, preview=None, details=""):
        super().__init__(parent)
        self.setWindowTitle(t("export_done"))
        self.setModal(True)
        self.setFixedWidth(WIDTH)
        paths = [Path(p) for p in paths]
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 22)
        v.setSpacing(12)
        v.addWidget(tagged(QLabel(t("export_done")), "h2"))
        if preview is not None:
            pic = QLabel()
            pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pic.setPixmap(fit_pixmap(preview, WIDTH - 56, 240))
            pic.setObjectName("exportPreview")
            v.addWidget(pic)
        card = tagged(QFrame(), "panel")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(14, 12, 14, 12)
        cv.setSpacing(4)
        for p in paths:
            cv.addWidget(QLabel(p.name))
            where = tagged(QLabel(str(p.parent)), "muted")
            where.setWordWrap(True)
            cv.addWidget(where)
        if details:
            cv.addWidget(tagged(QLabel(details), "muted"))
        v.addWidget(card)
        row = QHBoxLayout()
        show = QPushButton(t("show_in_folder"))
        show.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths[0].parent))))
        copy = QPushButton(t("copy_path"))
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText("\n".join(str(p) for p in paths)))
        done = QPushButton(t("done"))
        done.setObjectName("primary")
        done.clicked.connect(self.accept)
        row.addWidget(show)
        row.addWidget(copy)
        row.addStretch(1)
        row.addWidget(done)
        v.addLayout(row)


def show_done(parent, paths, preview=None, details=""):
    dlg = ExportDone(parent, paths, preview, details)
    dlg.exec()
