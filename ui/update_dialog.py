"""The 'Update required' screen. Exit closes Nebula Kit; Update downloads the release and opens it."""
import os
import subprocess
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from core import APP_VERSION
from ui import updater
from ui.controls import tagged
from ui.i18n import t


class UpdateRequired(QDialog):
    """Modal. Accepted = the user chose Update and the file was opened. Rejected = Exit (the app closes)."""

    def __init__(self, parent, release):
        super().__init__(parent)
        self.release = release
        self.setWindowTitle(t("update_title"))
        self.setModal(True)
        self.setFixedWidth(440)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 22)
        v.setSpacing(12)
        v.addWidget(tagged(QLabel(t("update_title")), "h2"))
        body = t("update_body", version=release.tag, current=APP_VERSION)
        text = QLabel(body)
        text.setWordWrap(True)
        v.addWidget(text)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.hide()
        v.addWidget(self.bar)
        self.note = tagged(QLabel(""), "muted")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch(1)
        self.exit_btn = QPushButton(t("update_exit"))
        self.exit_btn.clicked.connect(self.reject)
        self.update_btn = QPushButton(t("update_now"))
        self.update_btn.setObjectName("primary")
        self.update_btn.clicked.connect(self._update)
        row.addWidget(self.exit_btn)
        row.addWidget(self.update_btn)
        v.addLayout(row)

    def _update(self):
        self.update_btn.setEnabled(False)
        self.exit_btn.setEnabled(False)
        self.bar.show()
        self.note.setText(t("update_downloading", name=self.release.asset_name or self.release.tag))
        QApplication.processEvents()
        try:
            path = updater.download(self.release, progress=self._progress)
        except Exception:
            self.note.setText(t("update_failed"))
            self.update_btn.setEnabled(True)
            self.exit_btn.setEnabled(True)
            return
        if path.suffix.lower() == ".zip":
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        else:
            try:
                if sys.platform == "win32":
                    os.startfile(str(path))
                else:
                    subprocess.Popen([str(path)])
            except OSError:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        self.accept()

    def _progress(self, done, total):
        if total:
            self.bar.setValue(int(done * 1000 / total))
            self.bar.setRange(0, 1000)
        else:
            self.bar.setRange(0, 0)
        QApplication.processEvents()


def require_update_if_any(parent=None, fetch=None):
    """Called before the splash. True: no update is required, the app continues.
    False: a newer version exists, so the app must close (Update opens the new file, Exit closes)."""
    release = updater.check(fetch=fetch)
    if release is None:
        return True
    UpdateRequired(parent, release).exec()
    return False
