"""No window title text anywhere: main window, dialogs and message boxes show an empty title bar.
Qt writes 'title - application name' on Windows, so the title is blanked each time a window is shown.
(The taskbar still shows the application name; the operating system's own file dialogs keep their titles.)"""
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication, QWidget

BLANK = " "      # one space: a truly empty title makes Qt fall back to the application name


class _TitleEraser(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            if obj.windowTitle() != BLANK:
                obj.setWindowTitle(BLANK)
        return False


_eraser = None


def install_title_eraser(app: QApplication):
    global _eraser
    _eraser = _TitleEraser(app)
    app.installEventFilter(_eraser)
    app.setApplicationDisplayName("")
    return _eraser
