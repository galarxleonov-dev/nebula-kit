"""Pages: Dashboard (library grid), Libraries (public search and permission cards), Upload (Color, File, Text)."""
import shutil
import uuid
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSlider, QStackedWidget, QTextEdit,
                               QVBoxLayout, QWidget)

from core import (DATA_DIR, MAX_COLORS, NOT_AVAILABLE, PUBLIC_LIBRARIES, SCOPES, Item, cmyk_text, hsl_text,
                  normalize_hex, read_nkp, rgb_text)
from ui.controls import RoundedButton, ask, icon_btn, make_root, not_available, notice, seg_group, tagged
from ui.gradient_editor import ComboEditor, GradientEditor
from ui.i18n import name_t, t
from ui.icons import icon, pixmap
from ui.manage import ManageTaxonomyDialog
from ui.swatch import SwatchWidget
from ui.widgets import DetailPanel, DropArea, EditDialog, ItemCard


def section_label(text):
    return tagged(QLabel(text.upper()), "section")


class _Resize(QObject):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self.fn)
        return False


class CreateTile(QFrame):
    """Quick-create tile shown after the last item so the grid never leaves an empty gap."""
    clicked = Signal()

    def __init__(self, icon_name, title, sub):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(8)
        v.addStretch(1)
        ic = QLabel()
        ic.setPixmap(icon(icon_name, "#8E8E9A", 48).pixmap(36, 36))
        ic.setAlignment(Qt.AlignmentFlag.AlignLeft)
        v.addWidget(ic)
        v.addWidget(tagged(QLabel(title), "h2"))
        v.addWidget(tagged(QLabel(sub), "muted"))
        v.addStretch(1)

    def mousePressEvent(self, e):
        self.clicked.emit()
        super().mousePressEvent(e)


class LibraryPage(QWidget):
    """Dashboard: scope, tabs, categories, a card grid that fills the width, and a detail panel."""
    upload_requested = Signal()
    fullscreen_requested = Signal()
    libraries_requested = Signal()
    SPACING = 12

    def __init__(self, library):
        super().__init__()
        make_root(self)
        self.library = library
        self.tab = library.tab_names[0]
        self.cat = "All"
        self.query = ""
        self.selected = None
        self.cards = []
        self.pick_mode = False
        self.picked = set()
        self.tab_group = self.chip_group = None

        v = QVBoxLayout(self)
        v.setContentsMargins(20, 8, 20, 12)
        v.setSpacing(10)

        header = QHBoxLayout()
        scope, self.scope_group = seg_group([t("local"), "Drive", "Server"])
        self.scope_group.idClicked.connect(self._on_scope)
        header.addWidget(scope)
        header.addStretch(1)
        self.libs_btn = QPushButton(t("libraries"))
        self.libs_btn.setIcon(icon("library"))
        header.addWidget(self.libs_btn)
        header.addWidget(tagged(QLabel(t("size")), "muted"))
        self.size = QSlider(Qt.Orientation.Horizontal)
        self.size.setRange(1, 6)
        self.size.setValue(4)
        self.size.setFixedWidth(110)
        header.addWidget(self.size)
        self.pick_btn = icon_btn("edit", t("select_items"))
        self.full_btn = icon_btn("fullscreen", t("fullscreen"))
        header.addWidget(self.pick_btn)
        header.addWidget(self.full_btn)
        v.addLayout(header)

        self.tabs_row = QHBoxLayout()
        self.tabs_row.setSpacing(4)
        v.addLayout(self.tabs_row)
        self.chips_row = QHBoxLayout()
        self.chips_row.setSpacing(8)
        v.addLayout(self.chips_row)

        body = QHBoxLayout()
        body.setSpacing(14)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(False)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.scroll.setWidget(self.content)
        self._rz = _Resize(self._fit_cards)
        self.scroll.viewport().installEventFilter(self._rz)
        self.detail = DetailPanel()
        self.detail.hide()
        body.addWidget(self.scroll, 1)
        body.addWidget(self.detail)
        v.addLayout(body, 1)

        self.sel_bar = tagged(QFrame(), "selBar")
        sb = QHBoxLayout(self.sel_bar)
        sb.setContentsMargins(16, 8, 8, 8)
        sb.setSpacing(12)
        self.sel_label = tagged(QLabel(""), "h2")
        sb.addWidget(self.sel_label)
        sb.addStretch(1)
        self.sel_cancel = QPushButton(t("cancel"))
        self.sel_cancel.clicked.connect(self.toggle_pick_mode)
        self.sel_delete = tagged(QPushButton(t("delete")), "primary")
        self.sel_delete.setIcon(icon("trash", "#FFFFFF"))
        self.sel_delete.clicked.connect(self.delete_picked)
        sb.addWidget(self.sel_cancel)
        sb.addWidget(self.sel_delete)
        self.sel_bar.hide()
        v.addWidget(self.sel_bar, 0, Qt.AlignmentFlag.AlignHCenter)

        self.size.valueChanged.connect(lambda _=0: self.refresh())
        self.pick_btn.clicked.connect(self.toggle_pick_mode)
        self.full_btn.clicked.connect(lambda: self.fullscreen_requested.emit())
        self.libs_btn.clicked.connect(lambda: self.libraries_requested.emit())
        self.detail.closed.connect(lambda: self.select(None))
        self.detail.edit_requested.connect(self.edit_item)
        self.detail.delete_requested.connect(self.delete_item)
        self._rebuild_tabs()
        self._rebuild_chips()
        self.refresh()

    # ---------------------------------------------------------------- tabs and categories
    @staticmethod
    def _clear(layout):
        while layout.count():
            w = layout.takeAt(0).widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()

    def _rebuild_tabs(self):
        self._clear(self.tabs_row)
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        names = self.library.tab_names
        if self.tab not in names:
            self.tab = names[0] if names else ""
        for i, name in enumerate(names):
            b = RoundedButton(name, "tab")
            self.tab_group.addButton(b, i)
            self.tabs_row.addWidget(b)
            b.setChecked(name == self.tab)
        self.tab_group.idClicked.connect(self._on_tab)
        add = tagged(QPushButton(t("add_tab")), "linkBtn")
        add.clicked.connect(self.manage_tabs)
        self.tabs_row.addWidget(add)
        self.tabs_row.addStretch(1)
        self.result_label = tagged(QLabel(""), "muted")
        self.tabs_row.addWidget(self.result_label)

    def _rebuild_chips(self):
        self._clear(self.chips_row)
        self.chip_group = QButtonGroup(self)
        self.chip_group.setExclusive(True)
        for i, name in enumerate(["All"] + self.library.categories(self.tab)):
            b = RoundedButton(name, "chip")
            self.chip_group.addButton(b, i)
            self.chips_row.addWidget(b)
            b.setChecked(name == self.cat)
        self.chips_row.addStretch(1)
        self.chip_group.idClicked.connect(self._on_chip)

    def manage_tabs(self):
        ManageTaxonomyDialog(self.library, self.window(), start_tab=self.tab).exec()
        self._rebuild_tabs()
        self._rebuild_chips()
        self.refresh()

    def _on_tab(self, i):
        self.tab = self.library.tab_names[i]
        self.cat = "All"
        self.selected = None
        self._rebuild_chips()
        self.refresh()

    def _on_chip(self, i):
        self.cat = (["All"] + self.library.categories(self.tab))[i]
        self.refresh()

    def _on_scope(self, i):
        if i != 0:
            not_available(self)
            self.scope_group.button(0).setChecked(True)

    def set_tab_index(self, i):
        names = self.library.tab_names
        if 0 <= i < len(names):
            self.tab, self.cat = names[i], "All"
            self._rebuild_tabs()
            self._rebuild_chips()
            self.refresh()

    def set_query(self, text):
        self.query = text.strip().lower()
        self.refresh()

    def _visible(self):
        if self.query:
            return [i for i in self.library.items if self.query in i.search_blob()]
        return [i for i in self.library.items if i.tab == self.tab and (self.cat == "All" or i.category == self.cat)]

    # ---------------------------------------------------------------- rendering
    def cols(self):
        return 8 - self.size.value()

    def refresh(self):
        for i, name in enumerate(self.library.tab_names):
            b = self.tab_group.button(i)
            if b:
                b.setText(f"{name_t(name)}  {sum(1 for it in self.library.items if it.tab == name)}")
        for i, name in enumerate(["All"] + self.library.categories(self.tab)):
            b = self.chip_group.button(i) if self.chip_group else None
            if b:
                n = sum(1 for it in self.library.items if it.tab == self.tab and (name == "All" or it.category == name))
                b.setText(f"{name_t(name)}  {n}")
        self.result_label.setText(t("results_for", q=self.query) if self.query else "")
        self._clear_tiles()
        self.cards = []
        visible = self._visible()
        self._update_sel_bar()
        if not visible:
            empty = self._empty_state()
            empty.setParent(self.content)
            empty.show()
            self._tiles = [empty]
            self.select(None)
            self._place_tiles(full_width=True)
            return
        for item in visible:
            card = ItemCard(item, pick_mode=self.pick_mode)
            card.setParent(self.content)
            if self.pick_mode:
                card.picked.connect(self._toggle_pick)
                card.set_picked(item.id in self.picked)
            else:
                card.clicked.connect(self.select)
            card.show()
            self.cards.append(card)
        self._tiles = list(self.cards)
        if not self.pick_mode:
            self._add_create_tiles(len(visible))
        self._fit_cards()
        self.select(None if self.pick_mode else (self.selected if self.selected in visible else None))

    def _clear_tiles(self):
        for w in getattr(self, "_tiles", []):
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self._tiles = []
        self.creates = []

    def _add_create_tiles(self, start):
        self.creates = []
        offers = [("palette", t("tile_color"), t("tile_color_sub")),
                  ("file", t("tile_file"), t("tile_file_sub")),
                  ("text", t("tile_text"), t("tile_text_sub"))]
        for ic, title, sub in offers:
            tile = CreateTile(ic, title, sub)
            tile.setParent(self.content)
            tile.clicked.connect(lambda: self.upload_requested.emit())
            tile.show()
            self.creates.append(tile)
            self._tiles.append(tile)

    def _fit_cards(self):
        if not self.cards:
            return
        cols = self.cols()
        width = self.scroll.viewport().width()
        w = max(120, (width - self.SPACING * (cols - 1) - 2) // cols)
        for c in self.cards:
            c.fit(w)
        self._cell_w = w
        self._cell_h = self.cards[0].height()
        for c in getattr(self, "creates", []):
            c.setFixedSize(w, self._cell_h)
        self._place_tiles()

    def _place_tiles(self, full_width=False):
        """Explicit positions instead of QGridLayout: the layout ignored the fitted card heights."""
        if not self._tiles:
            return
        cols = self.cols()
        width = self.scroll.viewport().width()
        if full_width:
            tile = self._tiles[0]
            tile.setGeometry(0, 0, width, max(200, self.scroll.viewport().height() - 40))
            self.content.setFixedSize(width, tile.height())
            return
        w, h, S = getattr(self, "_cell_w", 300), getattr(self, "_cell_h", 300), self.SPACING
        rows = (len(self._tiles) + cols - 1) // cols
        for i, tile in enumerate(self._tiles):
            r, c = divmod(i, cols)
            tile.setGeometry(c * (w + S), r * (h + S), w, h)
        self.content.setFixedSize(width, rows * (h + S))

    def select(self, item):
        self.selected = item
        for c in self.cards:
            c.set_selected(c.item is item)
        if item is None:
            self.detail.hide()
        else:
            self.detail.show_item(item)
            self.detail.show()
        QTimer.singleShot(0, self._fit_cards)

    def _empty_state(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 70, 0, 70)
        v.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        title, sub = ((t("nothing_found"), t("no_match", q=self.query)) if self.query
                      else (t("library_empty"), t("library_empty_sub")))
        a = tagged(QLabel(title), "title")
        a.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b = tagged(QLabel(sub), "muted")
        b.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(a)
        v.addWidget(b)
        if not self.query:
            btn = tagged(QPushButton(t("upload_first")), "primary")
            btn.setIcon(icon("upload", "#FFFFFF"))
            btn.setFixedWidth(220)
            btn.clicked.connect(lambda: self.upload_requested.emit())
            v.addSpacing(14)
            v.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
        return w

    # ---------------------------------------------------------------- select mode
    def toggle_pick_mode(self):
        self.pick_mode = not self.pick_mode
        self.picked = set()
        self.pick_btn.setToolTip(t("done") if self.pick_mode else t("select_items"))
        self.refresh()

    def _toggle_pick(self, item):
        self.picked ^= {item.id}
        for c in self.cards:
            if c.item.id == item.id:
                c.set_picked(item.id in self.picked)
        self._update_sel_bar()

    def _update_sel_bar(self):
        self.sel_bar.setVisible(self.pick_mode)
        self.sel_label.setText(t("selected_n", n=len(self.picked)))
        self.sel_delete.setEnabled(bool(self.picked))

    def delete_picked(self):
        if self.picked and ask(self, t("delete_n_items", n=len(self.picked)), destructive=True):
            for item in [i for i in self.library.items if i.id in self.picked]:
                self.library.delete(item)
            self.pick_mode, self.picked = False, set()
            self.refresh()

    # ---------------------------------------------------------------- item actions
    def add_item(self, item):
        self.library.add(item)
        self.tab, self.cat, self.query = item.tab, "All", ""
        self._rebuild_tabs()
        self._rebuild_chips()
        self.selected = item
        self.refresh()

    def edit_item(self, item):
        if EditDialog(item, self.window(), self.library).exec():
            self.library.save()
            self._rebuild_tabs()
            self._rebuild_chips()
            self.refresh()
            self.select(item)

    def delete_item(self, item):
        if ask(self, t("delete_item", name=item.name), destructive=True):
            self.library.delete(item)
            self.selected = None
            self.refresh()


class LibrariesPage(QWidget):
    """Search public libraries only. Private libraries are opened with a .nkp permission card."""

    def __init__(self, library):
        super().__init__()
        make_root(self)
        self.library = library
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 16, 24, 16)
        v.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(tagged(QLabel(t("libraries")), "title"))
        head.addStretch(1)
        scope, self.scope_group = seg_group([t("local"), "Drive", "Server"])
        self.scope_group.idClicked.connect(self._on_scope)
        head.addWidget(scope)
        add = tagged(QPushButton(t("add_nkp")), "primary")
        add.setIcon(icon("plus", "#FFFFFF"))
        add.clicked.connect(self.add_from_nkp)
        head.addWidget(add)
        v.addLayout(head)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("search_public"))
        self.search.addAction(icon("search", "#8E8E9A", hover=False), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self._render_public)
        v.addWidget(self.search)
        v.addWidget(section_label(t("public_libraries")))
        self.public_box = QVBoxLayout()
        self.public_box.setSpacing(8)
        v.addLayout(self.public_box)
        v.addWidget(section_label(t("following")))
        self.following_box = QVBoxLayout()
        self.following_box.setSpacing(8)
        v.addLayout(self.following_box)
        v.addStretch(1)
        self.refresh()

    def _on_scope(self, i):
        if i != 0:
            not_available(self)
            self.scope_group.button(0).setChecked(True)

    def _clear(self, layout):
        while layout.count():
            w = layout.takeAt(0).widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()

    def _row(self, title, sub, button, handler, enabled=True):
        row = tagged(QFrame(), "row")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(14, 10, 14, 10)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(tagged(QLabel(title), "h2"))
        text.addWidget(tagged(QLabel(sub), "muted"))
        rl.addLayout(text, 1)
        btn = QPushButton(button)
        btn.setEnabled(enabled)
        btn.clicked.connect(handler)
        rl.addWidget(btn)
        return row

    def refresh(self):
        self._clear(self.following_box)
        if not self.library.following:
            self.following_box.addWidget(tagged(QLabel(t("no_following")), "muted"))
        for lib in self.library.following:
            access = t("can_edit") if lib.get("access") == "edit" else t("view_only")
            kind = t("private") if lib.get("visibility") == "private" else t("public")
            self.following_box.addWidget(self._row(lib["name"], f"{lib.get('owner', '')}  ·  {kind}  ·  {access}",
                                                   t("unfollow"), lambda _=False, i=lib["id"]: self._unfollow(i)))
        self._render_public()

    def _render_public(self, *_):
        self._clear(self.public_box)
        q = self.search.text().strip().lower()
        if not q:
            self.public_box.addWidget(tagged(QLabel(t("type_to_search")), "muted"))
            return
        shown = [x for x in PUBLIC_LIBRARIES if q in (x["name"] + " " + x["owner"]).lower()]
        if not shown:
            self.public_box.addWidget(tagged(QLabel(t("no_public_match")), "muted"))
        for lib in shown:
            followed = self.library.is_following(lib["id"])
            self.public_box.addWidget(self._row(lib["name"], f"{lib['owner']}  ·  {t('public')}",
                                                t("following_btn") if followed else t("follow"),
                                                lambda _=False, x=lib: self._follow(x), enabled=not followed))

    def _follow(self, lib):
        self.library.follow(lib)
        self.refresh()

    def _unfollow(self, lib_id):
        self.library.unfollow(lib_id)
        self.refresh()

    def add_from_nkp(self):
        path, _ = QFileDialog.getOpenFileName(self, t("open_nkp"), "", "Nebula permission card (*.nkp)")
        if not path:
            return
        try:
            lib = read_nkp(path)
        except ValueError as e:
            notice(self, str(e))
            return
        if self.library.is_following(lib["id"]):
            notice(self, t("already_access"))
            return
        self.library.follow(lib)
        self.refresh()


class UploadPage(QWidget):
    """Upload a colour (single, gradient or combo), a file, or text. Everything saves to Local in this version."""
    uploaded = Signal(object)
    cancelled = Signal()

    def __init__(self, library):
        super().__init__()
        make_root(self)
        self.library = library
        self.picked = ""
        h = QHBoxLayout(self)
        h.setContentsMargins(20, 8, 20, 12)
        h.setSpacing(16)

        # ---- left: live preview
        left = tagged(QFrame(), "panel")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(14, 14, 14, 14)
        self.left_stack = QStackedWidget()
        self.swatch = SwatchWidget(radius=6)
        sw = QVBoxLayout(self.swatch)
        sw.setContentsMargins(14, 14, 14, 14)
        sw.addStretch(1)
        cap = tagged(QFrame(), "caption")
        cv = QVBoxLayout(cap)
        cv.setContentsMargins(12, 8, 12, 8)
        cv.setSpacing(0)
        self.cap_name = tagged(QLabel(), "h2")
        self.cap_sub = tagged(QLabel(), "muted")
        cv.addWidget(self.cap_name)
        cv.addWidget(self.cap_sub)
        sw.addWidget(cap, 0, Qt.AlignmentFlag.AlignLeft)
        self.left_stack.addWidget(self.swatch)
        self.file_drop = DropArea(t("drop_file"))
        self.file_drop.file_chosen.connect(self._picked)
        self.left_stack.addWidget(self.file_drop)
        self.text_preview = tagged(QLabel(t("text_appears")), "muted")
        self.text_preview.setWordWrap(True)
        self.text_preview.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.left_stack.addWidget(self.text_preview)
        lv.addWidget(self.left_stack, 1)
        h.addWidget(left, 1)

        # ---- right: form
        right = tagged(QFrame(), "panel")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(20, 16, 20, 16)
        rv.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(tagged(QLabel(t("upload")), "title"))
        mode_frame, self.mode_group = seg_group([t("mode_color"), t("mode_file"), t("mode_text")])
        head.addWidget(mode_frame)
        head.addStretch(1)
        rv.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        iv = QVBoxLayout(inner)
        iv.setContentsMargins(0, 0, 6, 0)
        iv.setSpacing(10)
        self.mode_stack = QStackedWidget()
        self.mode_stack.addWidget(self._color_page())
        self.mode_stack.addWidget(self._file_page())
        self.mode_stack.addWidget(self._text_page())
        iv.addWidget(self.mode_stack)

        iv.addWidget(section_label(t("details")))
        self.name_e = QLineEdit()
        self.name_e.setPlaceholderText(t("name"))
        iv.addWidget(self.name_e)
        save = QHBoxLayout()
        save.addWidget(tagged(QLabel(t("save_to")), "muted"))
        local = tagged(QLabel(t("local")), "row")
        local.setContentsMargins(12, 4, 12, 4)
        save.addWidget(local)
        save.addWidget(tagged(QLabel(t("drive_server_na")), "muted"), 1)
        iv.addLayout(save)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        self.tab_box, self.cat_box = QComboBox(), QComboBox()
        self.author_e = QLineEdit()
        self.author_e.setPlaceholderText(t("author_optional"))
        for col, (label, w, manage) in enumerate(((t("tab"), self.tab_box, True), (t("category"), self.cat_box, True),
                                                   (t("author"), self.author_e, False))):
            top = QHBoxLayout()
            top.addWidget(tagged(QLabel(label), "muted"))
            top.addStretch(1)
            if manage:
                b = icon_btn("edit", t("manage_tabs"), 24)
                b.clicked.connect(self.manage)
                top.addWidget(b)
            grid.addLayout(top, 0, col)
            grid.addWidget(w, 1, col)
        iv.addLayout(grid)
        iv.addStretch(1)
        scroll.setWidget(inner)
        rv.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton(t("cancel"))
        cancel.setFixedWidth(110)
        cancel.clicked.connect(self._cancel)
        self.upload_btn = tagged(QPushButton(t("upload")), "primary")
        self.upload_btn.setFixedWidth(130)
        self.upload_btn.clicked.connect(self.submit)
        buttons.addWidget(cancel)
        buttons.addWidget(self.upload_btn)
        rv.addLayout(buttons)
        h.addWidget(right, 1)

        self.mode_group.idClicked.connect(self._set_mode)
        self.tab_box.currentTextChanged.connect(self._fill_cats)
        self.name_e.textChanged.connect(self._refresh)
        self.text_edit.textChanged.connect(self._refresh)
        self.reload_taxonomy()
        self._set_mode(0)

    # ---------------------------------------------------------------- mode pages
    def _color_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        frame, self.kind_group = seg_group([t("single_color"), t("gradient"), t("combo")])
        v.addWidget(frame, 0, Qt.AlignmentFlag.AlignLeft)
        self.kind_stack = QStackedWidget()
        single = QWidget()
        sv = QVBoxLayout(single)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.addWidget(tagged(QLabel(t("hex_code")), "muted"))
        self.hex_edit = QLineEdit("#6B5CE0")
        self.hex_edit.textChanged.connect(self._refresh)
        sv.addWidget(self.hex_edit)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.detected = {}
        for n, key in enumerate(("HEX", "RGB", "HSL", "CMYK")):
            cell = tagged(QFrame(), "row")
            cl = QHBoxLayout(cell)
            cl.setContentsMargins(12, 6, 12, 6)
            k = tagged(QLabel(key), "muted")
            k.setFixedWidth(46)
            val = QLabel("-")
            cl.addWidget(k)
            cl.addWidget(val, 1)
            self.detected[key] = val
            grid.addWidget(cell, n // 2, n % 2)
        sv.addLayout(grid)
        self.grad = GradientEditor()
        self.grad.changed.connect(self._refresh)
        self.combo = ComboEditor()
        self.combo.changed.connect(self._refresh)
        for page in (single, self.grad, self.combo):
            self.kind_stack.addWidget(page)
        v.addWidget(self.kind_stack)
        self.kind_group.idClicked.connect(self._set_kind)
        return w

    def _file_page(self):
        w = QWidget()
        f = QVBoxLayout(w)
        f.setContentsMargins(0, 0, 0, 0)
        f.setSpacing(8)
        f.addWidget(tagged(QLabel(t("export_form")), "muted"))
        row = QHBoxLayout()
        self.export_group = QButtonGroup(self)
        self.export_group.setExclusive(True)
        for i, (title, sub) in enumerate((("extract", "extract_sub"), ("copy", "copy_sub"), ("link", "link_sub"))):
            b = tagged(QPushButton(f"{t(title)}\n{t(sub)}"), "choice")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.export_group.addButton(b, i)
            row.addWidget(b)
        self.export_group.button(0).setChecked(True)
        f.addLayout(row)
        warn = tagged(QLabel(t("extract_warn")), "muted")
        warn.setWordWrap(True)
        f.addWidget(warn)
        return w

    def _text_page(self):
        w = QWidget()
        f = QVBoxLayout(w)
        f.setContentsMargins(0, 0, 0, 0)
        f.addWidget(tagged(QLabel(t("text_or_link")), "muted"))
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText(t("text_placeholder"))
        self.text_edit.setMinimumHeight(200)
        f.addWidget(self.text_edit, 1)
        return w

    # ---------------------------------------------------------------- behaviour
    def manage(self):
        current = self.tab_box.currentText()
        ManageTaxonomyDialog(self.library, self.window(), start_tab=current).exec()
        self.reload_taxonomy(select=current)

    def reload_taxonomy(self, select=None):
        self.tab_box.blockSignals(True)
        self.tab_box.clear()
        self.tab_box.addItems(self.library.tab_names)
        if select in self.library.tab_names:
            self.tab_box.setCurrentText(select)
        self.tab_box.blockSignals(False)
        self._fill_cats(self.tab_box.currentText())

    def _fill_cats(self, tab):
        self.cat_box.clear()
        self.cat_box.addItems(self.library.categories(tab))
        self._sync_category()

    def _sync_category(self):
        if self.mode_group.checkedId() != 0 or self.tab_box.currentText() != "Colors":
            return
        want = ("Palettes", "Gradients", "Combos")[self.kind_group.checkedId()]
        i = self.cat_box.findText(want)
        if i >= 0:
            self.cat_box.setCurrentIndex(i)

    def _set_kind(self, i):
        self.kind_stack.setCurrentIndex(i)
        self._sync_category()
        self._refresh()

    def _set_mode(self, i):
        self.mode_stack.setCurrentIndex(i)
        self.left_stack.setCurrentIndex(i)
        self._sync_category()
        self._refresh()

    def _picked(self, path):
        self.picked = path
        if not self.name_e.text().strip():
            self.name_e.setText(Path(path).stem)
        size = Path(path).stat().st_size / 1_048_576
        self.file_drop.set_hint(f"{Path(path).name}\n{size:.1f} MB · {t('click_change')}")
        self._refresh()

    def _color_data(self):
        k = self.kind_group.checkedId()
        if k == 0:
            hv = normalize_hex(self.hex_edit.text())
            return "color", hv, [], []
        if k == 1:
            c, s = self.grad.colors(), self.grad.stops()
            return "gradient", c[0], c, s
        c = self.combo.colors()
        return "combo", c[0], c, []

    def _refresh(self, *_):
        mode = self.mode_group.checkedId()
        valid = False
        if mode == 0:
            kind, hv, colors, stops = self._color_data()
            self.swatch.set_data(kind, hv or "#444444", colors, stops)
            fallback = {"color": hv or "-", "gradient": t("gradient"), "combo": t("combo")}[kind]
            self.cap_name.setText(self.name_e.text().strip() or fallback)
            self.cap_sub.setText(hv if kind == "color" and hv else
                                 (t("n_points", n=len(colors)) if kind == "gradient" else t("n_colors", n=len(colors))) if kind != "color" else t("invalid_hex"))
            if kind == "color":
                for k, val in (("HEX", hv), ("RGB", rgb_text(hv) if hv else None), ("HSL", hsl_text(hv) if hv else None),
                               ("CMYK", cmyk_text(hv) if hv else None)):
                    self.detected[k].setText(val or "-")
            valid = hv is not None if kind == "color" else len(colors) >= 2
        elif mode == 1:
            valid = bool(self.picked) and bool(self.name_e.text().strip())
        else:
            self.text_preview.setText(self.text_edit.toPlainText() or t("text_appears"))
            valid = bool(self.text_edit.toPlainText().strip()) and bool(self.name_e.text().strip())
        self.upload_btn.setEnabled(valid)

    def _cancel(self):
        self._reset()
        self.cancelled.emit()

    def _reset(self):
        self.picked = ""
        self.name_e.clear()
        self.author_e.clear()
        self.text_edit.clear()
        self.file_drop.set_hint(t("drop_file"))
        self._refresh()

    def _library_copy(self, move):
        folder = DATA_DIR / "files"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{uuid.uuid4().hex[:8]}_{Path(self.picked).name}"
        (shutil.move if move else shutil.copy2)(self.picked, dest)
        return str(dest)

    def submit(self):
        mode = self.mode_group.checkedId()
        common = dict(tab=self.tab_box.currentText(), category=self.cat_box.currentText(), save_to="Local",
                      author=self.author_e.text().strip())
        name = self.name_e.text().strip()
        if mode == 0:
            kind, hv, colors, stops = self._color_data()
            if kind == "color" and not hv:
                return
            default = {"color": hv, "gradient": t("gradient"), "combo": t("combo")}[kind]
            item = Item(name=name or default, kind=kind, hex=hv, colors=colors, stops=stops, **common)
        elif mode == 1:
            export = ("Extract", "Copy", "Link")[self.export_group.checkedId()]
            path = self.picked if export == "Link" else self._library_copy(move=(export == "Extract"))
            item = Item(name=name, kind="file", path=path, export=export, **common)
        else:
            item = Item(name=name, kind="text", text=self.text_edit.toPlainText(), **common)
        self.uploaded.emit(item)
        self._reset()


def _unused():
    return (MAX_COLORS, t("not_available"), SCOPES, ask, pixmap)
