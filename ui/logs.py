"""Report / logs viewer with export. Shared by the launch splash and Settings."""
import shutil
from ui.i18n import t
from pathlib import Path

from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QTextEdit,
                               QVBoxLayout)

from core import LOG_FILE, log, read_log
from ui.widgets import notice, tagged


class LogsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Report · logs")
        self.setMinimumSize(720, 480)
        v = QVBoxLayout(self)
        v.addWidget(tagged(QLabel("Logs from this computer. Export them to send with a report."), "muted"))
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        v.addWidget(self.text, 1)
        row = QHBoxLayout()
        refresh = QPushButton(t("refresh"))
        refresh.clicked.connect(self.reload)
        export = QPushButton(t("export_logs"))
        export.clicked.connect(self.export)
        close = QPushButton(t("close"))
        close.clicked.connect(self.accept)
        row.addWidget(refresh)
        row.addStretch(1)
        row.addWidget(export)
        row.addWidget(close)
        v.addLayout(row)
        self.reload()

    def reload(self):
        self.text.setPlainText(read_log())

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export logs", "nebula-kit-logs.log", "Log files (*.log *.txt)")
        if not path:
            return
        if LOG_FILE.exists():
            shutil.copy2(LOG_FILE, Path(path))
        else:
            Path(path).write_text("No log entries yet.", encoding="utf-8")
        log.info("Logs exported to %s", path)
        notice(self, f"Logs saved to {path}")
