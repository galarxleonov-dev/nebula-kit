"""Base controls. Tabs, chips and segmented controls are painted by hand (QPainter), so corners are rounded
identically on every platform style. The dock buttons draw an icon and an underline, no filled shape."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QInputDialog, QMessageBox, QPushButton,
                               QToolButton, QWidget)

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from core import APP_NAME, HELP_URL, log
from ui import sfx
from ui.i18n import t
from ui.icons import icon, pixmap
from ui.theme import COLORS, R

C = {k: QColor(v) for k, v in COLORS.items() if v.startswith("#")}


def tagged(widget, name):
    widget.setObjectName(name)
    return widget


def make_root(widget):
    widget.setObjectName("root")
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    return widget


def icon_btn(name, tip, size=34, color="#EDEDF2"):
    """Flat icon-only button. Hover changes the icon colour; nothing is drawn behind it."""
    b = QToolButton()
    b.setObjectName("iconBtn")
    b.setIcon(icon(name, color))
    b.setIconSize(QSize(20, 20))
    b.setToolTip(tip)
    b.setFixedSize(size, size)
    b.setAutoRaise(True)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


class RoundedButton(QPushButton):
    """kind: chip (outlined, accent when checked) | tab (flat, raised when checked) | seg (inside a segmented frame)."""
    PAD = {"chip": (14, 7), "tab": (14, 8), "seg": (14, 6)}

    def __init__(self, text="", kind="chip"):
        super().__init__(text)
        self.kind = kind
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False

    def sizeHint(self):
        px, py = self.PAD[self.kind]
        fm = QFontMetrics(self.font())
        return QSize(fm.horizontalAdvance(self.text()) + 2 * px, fm.height() + 2 * py)

    def minimumSizeHint(self):
        return self.sizeHint()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on, hov, dis = self.isChecked(), self._hover, not self.isEnabled()
        fill, line, fg = QColor(0, 0, 0, 0), QColor(0, 0, 0, 0), C["muted"]
        if self.kind == "chip":
            fill, line = (C["accent"], C["accent"]) if on else (C["panel"], C["accent"] if hov else C["border"])
            fg = QColor("white") if on else (C["text"] if hov else C["muted"])
        elif self.kind == "tab":
            fill = C["card"] if on else (C["hover"] if hov else QColor(0, 0, 0, 0))
            fg = C["text"] if on or hov else C["muted"]
        else:
            fill, line = (C["card"], C["border"]) if on else (QColor(0, 0, 0, 0), QColor(0, 0, 0, 0))
            fg = C["text"] if on or hov else C["muted"]
        if dis:
            fg = QColor(C["muted"]); fg.setAlpha(120)
        p.setBrush(fill)
        p.setPen(QPen(line, 1) if line.alpha() else Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, R + 2, R + 2)
        p.setPen(fg)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        if self.kind == "tab" and on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(C["accent"])
            p.drawRoundedRect(QRectF(self.width() * 0.25, self.height() - 3, self.width() * 0.5, 2), 1, 1)
        p.end()


def seg_group(labels, default=0):
    """Segmented control: a rounded frame holding exclusive RoundedButtons. Returns (frame, QButtonGroup)."""
    frame = tagged(QFrame(), "row")
    lay = QHBoxLayout(frame)
    lay.setContentsMargins(3, 3, 3, 3)
    lay.setSpacing(2)
    group = QButtonGroup(frame)
    group.setExclusive(True)
    for i, text in enumerate(labels):
        btn = RoundedButton(text, "seg")
        group.addButton(btn, i)
        lay.addWidget(btn)
    group.button(default).setChecked(True)
    return frame, group


class DockButton(QToolButton):
    """Bottom navigation button: icon only; the active one is accent coloured with an underline."""

    def __init__(self, name, tip):
        super().__init__()
        self.setCheckable(True)
        self.setToolTip(tip)
        self.setFixedSize(64, 48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False
        self._pm = {k: pixmap(name, col, 22) for k, col in (("n", "#8E8E9A"), ("h", "#EDEDF2"), ("a", "#8A7DF0"))}

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        pm = self._pm["a" if self.isChecked() else ("h" if self._hover else "n")]
        p.drawPixmap((self.width() - 22) // 2, (self.height() - 22) // 2 - 2, pm)
        if self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(C["accent"])
            p.drawRect(14, self.height() - 3, self.width() - 28, 3)
        p.end()


# ------------------------------------------------------------------ dialogs with translated buttons
def _box(parent, kind, text):
    box = QMessageBox(parent.window() if parent is not None else None)
    box.setIcon(kind)
    box.setWindowTitle(APP_NAME)
    box.setText(text)
    return box


def notice(parent, text):
    box = _box(parent, QMessageBox.Icon.Information, text)
    box.addButton(t("ok"), QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def open_help(_=None):
    """Help center: opens the Telegram channel. Used by the Help button and every Learn more link."""
    log.info("Help center opened: %s", HELP_URL)
    QDesktopServices.openUrl(QUrl(HELP_URL))


def not_available(parent, text=None):
    """The "Not available in this version!" popup, with its sound and a Learn more button (opens the help channel)."""
    sfx.play("unavailable")
    log.info("Not available popup: %s", text or t("not_available"))
    box = _box(parent, QMessageBox.Icon.Information, text or t("not_available"))
    learn = box.addButton(t("learn_more"), QMessageBox.ButtonRole.ActionRole)
    box.addButton(t("ok"), QMessageBox.ButtonRole.AcceptRole)
    box.exec()
    if box.clickedButton() is learn:
        open_help()


def warn(parent, text):
    box = _box(parent, QMessageBox.Icon.Warning, text)
    box.addButton(t("ok"), QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def ask(parent, text, destructive=False):
    box = _box(parent, QMessageBox.Icon.Question, text)
    yes = box.addButton(t("delete") if destructive else t("yes"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(t("cancel"), QMessageBox.ButtonRole.RejectRole)
    box.exec()
    return box.clickedButton() is yes


def ask_text(parent, title, label, value=""):
    dlg = QInputDialog(parent.window() if parent is not None else None)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setTextValue(value)
    dlg.setOkButtonText(t("ok"))
    dlg.setCancelButtonText(t("cancel"))
    if dlg.exec():
        text = dlg.textValue().strip()
        return text or None
    return None


def spacer(w=0, h=0):
    s = QWidget()
    s.setFixedSize(w, h)
    return s
