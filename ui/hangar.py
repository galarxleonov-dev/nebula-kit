"""Hangar: a file explorer for files you add or send from the right-click menu.
Square tiles with a preview (images) or a type badge (everything else). Details panel on the right.
Delete removes the selected file; the Delete key does the same."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from core import APP_NAME
from ui.i18n import t
from ui.icons import icon
from ui.widgets import file_preview, icon_btn, make_root, tagged

TILE_W, TILE_H = 150, 150


class HangarTile(QFrame):
    clicked = Signal(object)

    def __init__(self, entry):
        super().__init__()
        self.entry = entry
        self.setObjectName("tile")
        self.setProperty("selected", "false")
        self.setFixedSize(TILE_W + 16, TILE_H + 16)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)
        holder = QFrame()
        holder.setStyleSheet("QFrame { background: #1E1E24; border-radius: 12px; }")
        holder.setFixedSize(TILE_W, TILE_W - 30)
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        preview = file_preview(entry["path"], TILE_W, TILE_W - 30)
        hl.addWidget(preview, 0, Qt.AlignmentFlag.AlignCenter)
        v.addWidget(holder, 0, Qt.AlignmentFlag.AlignHCenter)
        name = QLabel(self._elide(entry["name"]))
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setToolTip(entry["name"])
        v.addWidget(name)

    def _elide(self, text):
        return text if len(text) <= 22 else text[:20] + "…"

    def set_selected(self, on):
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        self.clicked.emit(self.entry)
        super().mousePressEvent(e)


class HangarPage(QWidget):
    def __init__(self, library):
        super().__init__()
        make_root(self)
        self.library = library
        self.selected = None
        self.tiles = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        h = QHBoxLayout(self)
        h.setContentsMargins(20, 8, 20, 12)
        h.setSpacing(14)

        left = tagged(QFrame(), "panel")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(16, 14, 16, 14)
        head = QHBoxLayout()
        head.addWidget(tagged(QLabel(t("hangar")), "title"))
        self.count = tagged(QLabel(""), "muted")
        head.addWidget(self.count)
        head.addStretch(1)
        add = tagged(QPushButton(t("hangar_add")), "primary")
        add.setIcon(icon("plus", "#FFFFFF"))
        add.clicked.connect(self.add_files)
        head.addWidget(add)
        lv.addLayout(head)

        self.empty = tagged(QLabel(t("hangar_empty")), "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.grid = QGridLayout(self.content)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.grid.setSpacing(12)
        self.scroll.setWidget(self.content)
        lv.addWidget(self.scroll, 1)
        lv.addWidget(self.empty)
        h.addWidget(left, 1)

        self.details = tagged(QFrame(), "panel")
        self.details.setFixedWidth(320)
        dv = QVBoxLayout(self.details)
        dv.setContentsMargins(16, 14, 16, 14)
        dv.setSpacing(8)
        top = QHBoxLayout()
        self.name = tagged(QLabel(""), "h2")
        self.name.setWordWrap(True)
        top.addWidget(self.name, 1)
        self.delete_btn = icon_btn("trash", "Delete (Delete key)")
        self.delete_btn.clicked.connect(self.delete_selected)
        top.addWidget(self.delete_btn)
        dv.addLayout(top)
        self.preview_holder = QVBoxLayout()
        dv.addLayout(self.preview_holder)
        self.info = tagged(QLabel(""), "muted")
        self.info.setWordWrap(True)
        dv.addWidget(self.info)
        dv.addStretch(1)
        h.addWidget(self.details)

        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, self.delete_selected)
        self.refresh()

    def refresh(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.tiles = []
        entries = self.library.hangar
        self.count.setText(f"{len(entries)} files" if entries else "")
        self.empty.setVisible(not entries)
        self.scroll.setVisible(bool(entries))
        cols = 5
        for n, entry in enumerate(entries):
            tile = HangarTile(entry)
            tile.clicked.connect(self.select)
            self.grid.addWidget(tile, n // cols, n % cols)
            self.tiles.append(tile)
        if self.selected and self.selected["id"] not in {e["id"] for e in entries}:
            self.selected = None
        self._show_details()

    def select(self, entry):
        self.selected = entry
        for tile in self.tiles:
            tile.set_selected(tile.entry["id"] == entry["id"])
        self.setFocus()
        self._show_details()

    def _show_details(self):
        while self.preview_holder.count():
            w = self.preview_holder.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not self.selected:
            self.name.setText(t("hangar"))
            self.info.setText("")
            self.details.setVisible(bool(self.library.hangar))
            return
        self.details.setVisible(True)
        e = self.selected
        path = Path(e["path"])
        self.name.setText(e["name"])
        holder = QFrame()
        holder.setStyleSheet("QFrame { background: #1E1E24; border-radius: 12px; }")
        holder.setFixedSize(288, 220)
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(file_preview(e["path"], 288, 220), 0, Qt.AlignmentFlag.AlignCenter)
        self.preview_holder.addWidget(holder, 0, Qt.AlignmentFlag.AlignHCenter)
        size = path.stat().st_size / 1_048_576 if path.exists() else 0
        self.info.setText(f"Type: {path.suffix.lstrip('.').upper() or 'file'}\n"
                          f"Size: {size:.2f} MB\nAdded: {e['added']}\nPath: {path}")

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, t("hangar_add"), "", "All files (*)")
        for p in paths:
            self.library.hangar_import(p)
        self.refresh()

    def delete_selected(self):
        if not self.selected:
            return
        ans = QMessageBox.question(self.window(), APP_NAME,
                                   f"Delete “{self.selected['name']}” from Hangar?")
        if ans == QMessageBox.StandardButton.Yes:
            self.library.hangar_remove(self.selected)
            self.selected = None
            self.refresh()
