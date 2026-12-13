"""Nebula Kit's own pop-up for 'now playing': a small frameless window drawn by the app, with the app's own sound.
It never uses the operating system's notification centre or its sounds.

When it appears (see should_notify):
  - the user has left Nebula Kit (another app is in front, or the window is minimised), and a new track starts;
  - the user is in another tab of Nebula Kit, and a new track starts;
  - never while the user is on the Playlist tab with Nebula Kit in front."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

import ui.sfx as sfx
from ui.i18n import t

SHOW_MS = 4500
WIDTH = 340


def should_notify(reason, app_active, on_playlist):
    """The rule in one place. reason 'track' is a new track starting. Everything else never notifies."""
    if reason != "track":
        return False
    if app_active and on_playlist:
        return False
    return True


class NebulaToast(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(WIDTH)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(12)
        self.cover = QLabel()
        self.cover.setFixedSize(44, 44)
        self.cover.setObjectName("toastCover")
        row.addWidget(self.cover)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.heading = QLabel()
        self.heading.setObjectName("toastHeading")
        self.title = QLabel()
        self.title.setObjectName("toastTitle")
        self.title.setWordWrap(True)
        col.addWidget(self.heading)
        col.addWidget(self.title)
        row.addLayout(col, 1)
        self.setStyleSheet(
            "QLabel#toastHeading { color: #B9ADFF; font-size: 11px; font-weight: 600; letter-spacing: 1px; }"
            "QLabel#toastTitle { color: #F2F0FF; font-size: 13px; }"
        )
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#17102E"))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 12, 12)

    def show_track(self, heading, title, pixmap=None):
        self.heading.setText(heading)
        self.title.setText(title)
        if pixmap is not None:
            self.cover.setPixmap(pixmap.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                               Qt.TransformationMode.SmoothTransformation))
        self.adjustSize()
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 20, screen.bottom() - self.height() - 20)
        self.show()
        self._timer.start(SHOW_MS)


_toast = None


def notify_track(track, cover_pixmap, app_active, on_playlist):
    """Shows the toast for a new track if the rule allows it, and plays Nebula's sound with it."""
    global _toast
    if not should_notify("track", app_active, on_playlist):
        return False
    if _toast is None:
        _toast = NebulaToast()
    _toast.show_track(t("now_playing"), f"{track.title} · {track.artist}" if track.artist else track.title, cover_pixmap)
    sfx.play("notify")
    return True
