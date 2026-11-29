"""Manage tabs and categories (create, rename, delete). Used by Dashboard and Upload."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QMessageBox, QPushButton, QVBoxLayout)

from ui.widgets import icon_btn, notice, tagged


def ask_text(parent, title, label, value=""):
    text, ok = QInputDialog.getText(parent, title, label, text=value)
    return text.strip() if ok and text.strip() else None


class ManageTaxonomyDialog(QDialog):
    """Left: tabs. Right: categories of the selected tab. Changes apply immediately to the library."""

    def __init__(self, library, parent=None, start_tab=None):
        super().__init__(parent)
        self.library = library
        self.setWindowTitle("Tabs and categories")
        self.setMinimumSize(640, 440)
        v = QVBoxLayout(self)
        cols = QHBoxLayout()

        left = QVBoxLayout()
        left.addWidget(tagged(QLabel("TABS"), "section"))
        self.tabs = QListWidget()
        self.tabs.currentRowChanged.connect(self._refresh_cats)
        left.addWidget(self.tabs, 1)
        row = QHBoxLayout()
        for label, fn in (("Add tab", self.add_tab), ("Rename", self.rename_tab), ("Delete", self.delete_tab)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        left.addLayout(row)

        right = QVBoxLayout()
        right.addWidget(tagged(QLabel("CATEGORIES"), "section"))
        self.cats = QListWidget()
        right.addWidget(self.cats, 1)
        row = QHBoxLayout()
        for label, fn in (("Add category", self.add_cat), ("Rename", self.rename_cat), ("Delete", self.delete_cat)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        right.addLayout(row)

        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        v.addLayout(cols, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        v.addWidget(buttons)
        self._reload_tabs(start_tab)

    def _reload_tabs(self, select=None):
        self.tabs.blockSignals(True)
        self.tabs.clear()
        self.tabs.addItems(self.library.tab_names)
        self.tabs.blockSignals(False)
        names = self.library.tab_names
        self.tabs.setCurrentRow(names.index(select) if select in names else 0)
        self._refresh_cats(self.tabs.currentRow())

    def _current_tab(self):
        r = self.tabs.currentRow()
        return self.library.tab_names[r] if r >= 0 else None

    def _refresh_cats(self, _row=-1):
        self.cats.clear()
        tab = self._current_tab()
        if tab:
            self.cats.addItems(self.library.categories(tab))

    def _cat_name(self):
        it = self.cats.currentItem()
        return it.text() if it else None

    def add_tab(self):
        name = ask_text(self, "New tab", "Tab name")
        if name and not self.library.add_tab(name):
            notice(self, "A tab with this name already exists.")
        elif name:
            self._reload_tabs(name)

    def rename_tab(self):
        tab = self._current_tab()
        if not tab:
            return
        new = ask_text(self, "Rename tab", "New name", tab)
        if new and not self.library.rename_tab(tab, new):
            notice(self, "That name is taken or invalid.")
        elif new:
            self._reload_tabs(new)

    def delete_tab(self):
        tab = self._current_tab()
        if not tab:
            return
        if not self.library.delete_tab(tab):
            notice(self, "This tab still has items. Move or delete them first.")
            return
        self._reload_tabs()

    def add_cat(self):
        tab = self._current_tab()
        if not tab:
            return
        name = ask_text(self, "New category", "Category name")
        if name and not self.library.add_category(tab, name):
            notice(self, "That category already exists in this tab.")
        self._refresh_cats()

    def rename_cat(self):
        tab, cat = self._current_tab(), self._cat_name()
        if not (tab and cat):
            return
        new = ask_text(self, "Rename category", "New name", cat)
        if new and not self.library.rename_category(tab, cat, new):
            notice(self, "That name is taken or invalid.")
        self._refresh_cats()

    def delete_cat(self):
        tab, cat = self._current_tab(), self._cat_name()
        if not (tab and cat):
            return
        if not self.library.delete_category(tab, cat):
            notice(self, "This category still has items. Move or delete them first.")
            return
        self._refresh_cats()
