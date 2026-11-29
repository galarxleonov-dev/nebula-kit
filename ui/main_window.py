"""Main window: top bar with search, sidebar (Hangar included), pages, bottom bar."""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QGraphicsOpacityEffect, QApplication, QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from core import APP_NAME, APP_VERSION, ASSETS, log
from ui.brand import Wordmark
from ui.hangar import HangarPage
from ui.controls import open_help
from ui.icons import icon, svg_file_pixmap
from ui.pages import LibrariesPage, LibraryPage, UploadPage
from ui.playlist import PlaylistPage
from ui.settings import SettingsPage
from ui.i18n import t
from ui.theme import build_qss
from ui.tools import ToolsPage
from ui.widgets import icon_btn, make_root, not_available, tagged


PAGE_DASHBOARD, PAGE_TOOLS, PAGE_UPLOAD, PAGE_PLAYLIST, PAGE_SETTINGS, PAGE_LIBRARIES, PAGE_HANGAR = range(7)
SIDE_W = 230                       # sidebar width (overlay)
BRAND_PX = 28                      # wordmark title size in the top bar (the "beta" badge is a quarter of it)
SEARCH_ASSETS = "Search colors, files, text"
SEARCH_MUSIC = "Search music by title, author, album, producer"


class SearchBox(QLineEdit):
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.clear()
            self.clearFocus()
        else:
            super().keyPressEvent(e)


class SearchField(QFrame):
    """Pill-shaped search bar: a magnifier icon at the left, text input, and the Ctrl K hint at the right."""

    def __init__(self):
        super().__init__()
        self.setObjectName("searchField")
        self.setFixedSize(460, 40)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 14, 0)
        h.setSpacing(8)
        glyph = QLabel()
        glyph.setObjectName("searchIcon")
        glyph.setPixmap(icon("search", "#8B8B96", 40).pixmap(20, 20))
        glyph.setFixedWidth(44)
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.addWidget(glyph)
        self.input = SearchBox()
        self.input.setObjectName("searchInput")
        h.addWidget(self.input, 1)
        self.hint = tagged(QLabel("Ctrl K"), "muted")
        h.addWidget(self.hint)


class TopBar(QWidget):
    """Logo and wordmark on the left, the search bar exactly at the centre, Help and Settings on the right.
    The two side columns have equal stretch, so the search bar stays centred whatever the window width."""
    logo_clicked = Signal()
    settings_clicked = Signal()

    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(20, 14, 20, 8)
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 0)
        grid.setColumnStretch(2, 1)

        left = QWidget()
        lh = QHBoxLayout(left)
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(12)
        self.logo_btn = QToolButton()
        self.logo_btn.setObjectName("logoBtn")
        self.logo_btn.setIcon(QIcon(svg_file_pixmap(ASSETS / "logo.svg", 26)))
        self.logo_btn.setIconSize(QSize(26, 26))
        self.logo_btn.setToolTip(t("sidebar_tip"))
        self.logo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logo_btn.clicked.connect(lambda: self.logo_clicked.emit())
        lh.addWidget(self.logo_btn)
        lh.addWidget(Wordmark(BRAND_PX))
        lh.addStretch(1)
        grid.addWidget(left, 0, 0)

        self.search_field = SearchField()
        self.search = self.search_field.input
        self.search.setPlaceholderText(SEARCH_ASSETS)
        grid.addWidget(self.search_field, 0, 1, Qt.AlignmentFlag.AlignCenter)

        right = QWidget()
        rh = QHBoxLayout(right)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(6)
        rh.addStretch(1)
        self.help = icon_btn("info", t("help_center_tip"))
        self.help.clicked.connect(open_help)
        rh.addWidget(self.help)
        self.settings = icon_btn("settings", t("settings"))
        self.settings.clicked.connect(lambda: self.settings_clicked.emit())
        rh.addWidget(self.settings)
        grid.addWidget(right, 0, 2)


class _Body(QWidget):
    """Holds the pages and the sidebar overlay. Resizing calls back so the overlay keeps its geometry."""

    def __init__(self, on_resize):
        super().__init__()
        self._on_resize = on_resize

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._on_resize()


class Sidebar(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(230)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 16, 14, 16)
        v.setSpacing(6)
        self.my_library = self._nav("folder", "My Library")
        self.libraries = self._nav("library", "Libraries")
        self.hangar = self._nav("hangar", "Hangar")
        for b in (self.my_library, self.libraries, self.hangar):
            v.addWidget(b)
        v.addSpacing(18)
        v.addWidget(tagged(QLabel("CONNECTIONS"), "section"))
        local = QLabel("●  Local  ·  Connected")
        local.setObjectName("ok")
        v.addWidget(local)
        self.drive = self._nav("drive", "Drive  ·  Connect")
        self.server = self._nav("server", "Server  ·  Connect")
        v.addWidget(self.drive)
        v.addWidget(self.server)
        v.addStretch(1)
        v.addWidget(tagged(QLabel(APP_VERSION), "muted"))

    def _nav(self, icon_name, text):
        b = tagged(QPushButton(text), "navBtn")
        b.setIcon(icon(icon_name, "#EDEDF2", 40))
        b.setIconSize(QSize(20, 20))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b


class MainWindow(QMainWindow):
    def __init__(self, library, settings, manager, app_icon=None):
        super().__init__()
        self.library = library
        self.settings = settings
        self.manager = manager
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        if app_icon is not None:
            self.setWindowIcon(app_icon)
        self.resize(1280, 820)
        self.setMinimumSize(1100, 720)

        root = make_root(QWidget())
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.top = TopBar()
        v.addWidget(self.top)

        # The sidebar is an overlay above the pages: opening it never changes the size of the content.
        self.body = _Body(self._layout_body)
        v.addWidget(self.body, 1)
        self.stack = QStackedWidget(self.body)
        self._fade = QGraphicsOpacityEffect(self.stack)
        self._fade.setOpacity(1.0)
        self.stack.setGraphicsEffect(self._fade)
        self._page_anim = QPropertyAnimation(self._fade, b"opacity", self)
        self._page_anim.setDuration(200)
        self._page_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.dashboard = LibraryPage(library)
        self.tools = ToolsPage()
        self.upload = UploadPage(library)
        self.playlist = PlaylistPage(library, app_icon)
        self.settings_page = SettingsPage(settings, library, manager, self.apply_appearance, self.retranslate)
        self.libraries = LibrariesPage(library)
        self.hangar = HangarPage(library)
        self.library_page_hangar = self.hangar
        for page in (self.dashboard, self.tools, self.upload, self.playlist,
                     self.settings_page, self.libraries, self.hangar):
            self.stack.addWidget(page)
        self.sidebar = Sidebar()
        self.sidebar.setParent(self.body)
        self.sidebar.move(-SIDE_W, 0)
        self.sidebar.hide()
        self._side_open = False
        self._side_anim = QPropertyAnimation(self.sidebar, b"pos", self)
        self._side_anim.setDuration(240)
        self._side_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._side_anim.finished.connect(self._side_done)

        v.addWidget(self._build_bar(), 0, Qt.AlignmentFlag.AlignHCenter)
        v.addSpacing(10)
        self.setCentralWidget(root)
        QApplication.instance().installEventFilter(self)     # clicks anywhere else close the sidebar

        self.top.logo_clicked.connect(self._toggle_sidebar)
        self.top.settings_clicked.connect(lambda: self.go(PAGE_SETTINGS))
        self.top.search.textChanged.connect(self._on_search)
        self.retranslate()
        self.sidebar.my_library.clicked.connect(lambda: (self.dashboard.set_tab_index(0), self.go(PAGE_DASHBOARD)))
        self.sidebar.libraries.clicked.connect(lambda: self.go(PAGE_LIBRARIES))
        self.sidebar.hangar.clicked.connect(lambda: self.go(PAGE_HANGAR))
        self.sidebar.drive.clicked.connect(lambda: not_available(self))
        self.sidebar.server.clicked.connect(lambda: not_available(self))
        for nav in (self.sidebar.my_library, self.sidebar.libraries, self.sidebar.hangar,
                    self.sidebar.drive, self.sidebar.server):
            nav.clicked.connect(self._close_sidebar)                 # choosing an item closes the menu
        self.dashboard.upload_requested.connect(lambda: self.go(PAGE_UPLOAD))
        self.dashboard.libraries_requested.connect(lambda: self.go(PAGE_LIBRARIES))
        self.dashboard.fullscreen_requested.connect(self.toggle_fullscreen)
        self.upload.uploaded.connect(self._on_uploaded)
        self.upload.cancelled.connect(lambda: self.go(PAGE_DASHBOARD))

        self._ready = True
        QShortcut(QKeySequence("Ctrl+K"), self, self.top.search.setFocus)
        QShortcut(QKeySequence("F11"), self, self.toggle_fullscreen)
        self.go(PAGE_DASHBOARD)

    def _build_page(self, index):
        """Create the page for a stack index with the current language."""
        if index == PAGE_DASHBOARD:
            return LibraryPage(self.library)
        if index == PAGE_TOOLS:
            page = ToolsPage()
            page.open_models.connect(lambda: self.go(PAGE_SETTINGS))
            return page
        if index == PAGE_UPLOAD:
            page = UploadPage(self.library)
            page.uploaded.connect(self._on_uploaded)
            page.cancelled.connect(lambda: self.go(PAGE_DASHBOARD))
            return page
        if index == PAGE_PLAYLIST:
            return PlaylistPage(self.library, self.windowIcon())
        if index == PAGE_SETTINGS:
            return SettingsPage(self.settings, self.library, self.manager, self.apply_appearance, self.retranslate)
        if index == PAGE_LIBRARIES:
            return LibrariesPage(self.library)
        return HangarPage(self.library)

    def _rebuild_pages(self):
        """Pages translate their text when built, so a language change rebuilds them, keeping the current page."""
        current = self.stack.currentIndex()
        for i in range(self.stack.count()):
            old = self.stack.widget(i)
            new = self._build_page(i)
            self.stack.insertWidget(i, new)
            self.stack.removeWidget(old)
            old.deleteLater()
        self.dashboard = self.stack.widget(PAGE_DASHBOARD)
        self.tools = self.stack.widget(PAGE_TOOLS)
        self.upload = self.stack.widget(PAGE_UPLOAD)
        self.playlist = self.stack.widget(PAGE_PLAYLIST)
        self.settings_page = self.stack.widget(PAGE_SETTINGS)
        self.libraries = self.stack.widget(PAGE_LIBRARIES)
        self.hangar = self.stack.widget(PAGE_HANGAR)
        self.stack.setCurrentIndex(current)

    def retranslate(self):
        """Translate the main frame and rebuild every page so all visible text changes language."""
        if getattr(self, "_ready", False):
            self._rebuild_pages()
        self.sidebar.my_library.setText(t("my_library"))
        self.sidebar.libraries.setText(t("libraries"))
        self.sidebar.hangar.setText(t("hangar"))
        self.sidebar.drive.setText(f"Drive  ·  {t('connect')}")
        self.sidebar.server.setText(f"Server  ·  {t('connect')}")
        self.top.search.setPlaceholderText(t("search_assets"))
        for page, key in ((PAGE_DASHBOARD, "dashboard"), (PAGE_TOOLS, "tools"), (PAGE_UPLOAD, "upload"),
                          (PAGE_PLAYLIST, "playlist")):
            self.pill_buttons[page].setToolTip(t(key))
        self.top.settings.setToolTip(t("settings"))
        self.top.help.setToolTip(t("help_center_tip"))
        self.top.logo_btn.setToolTip(t("sidebar_tip"))
        self.dashboard.libs_btn.setText(t("libraries"))
        self.dashboard.refresh()
        self.hangar.refresh()
        self.settings_page.nav.setCurrentRow(max(0, self.settings_page.nav.currentRow()))

    def apply_appearance(self):
        QApplication.instance().setStyleSheet(
            build_qss(self.settings["font"], int(self.settings["font_size"])))

    def _build_bar(self):
        """One dark bar holding every icon. The active item opens into a capsule with its label (as in the reference)."""
        bar = tagged(QFrame(), "dock")
        h = QHBoxLayout(bar)
        h.setContentsMargins(10, 6, 10, 6)
        h.setSpacing(4)
        self.pill_group = QButtonGroup(bar)
        self.pill_group.setExclusive(True)
        self.pill_buttons = {}
        items = [("dashboard", "dashboard", PAGE_DASHBOARD), ("tools", "tools", PAGE_TOOLS),
                 ("upload", "upload", PAGE_UPLOAD)]
        for icon_name, key, page in items:
            btn = self._bar_btn(icon_name, key)
            self.pill_group.addButton(btn, page)
            self.pill_buttons[page] = btn
            h.addWidget(btn)
        account = self._bar_btn("account", "account")
        account.setCheckable(False)
        account.clicked.connect(lambda: not_available(self))
        h.addWidget(account)
        playlist = self._bar_btn("playlist", "playlist")
        self.pill_group.addButton(playlist, PAGE_PLAYLIST)
        self.pill_buttons[PAGE_PLAYLIST] = playlist
        h.addWidget(playlist)
        self.pill_group.idClicked.connect(self.go)
        return bar

    def _bar_btn(self, icon_name, key):
        btn = tagged(QToolButton(), "dockBtn")
        btn.setIcon(icon(icon_name, "#EDEDF2", 48))
        btn.setIconSize(QSize(22, 22))
        btn.setText(t(key))
        btn.setToolTip(t(key))
        btn.setCheckable(True)
        btn.setMinimumHeight(48)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        btn.toggled.connect(lambda on, b=btn: b.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon if on else Qt.ToolButtonStyle.ToolButtonIconOnly))
        return btn

    def _set_bar(self, page):
        self.pill_group.setExclusive(False)
        for p, btn in self.pill_buttons.items():
            btn.setChecked(p == page)
        self.pill_group.setExclusive(True)

    def _layout_body(self):
        """Pages fill the body; the sidebar overlays its left edge at full body height."""
        if not hasattr(self, "sidebar"):
            return
        r = self.body.rect()
        self.stack.setGeometry(r)
        self.sidebar.setGeometry(self.sidebar.x(), 0, SIDE_W, r.height())
        self.sidebar.raise_()

    def _toggle_sidebar(self):
        if self._side_open:
            self._close_sidebar()
        else:
            self._open_sidebar()

    def _open_sidebar(self):
        self._side_open = True
        self._layout_body()
        self.sidebar.show()
        self.sidebar.raise_()
        self._animate_sidebar(0)
        log.info("Sidebar opened")

    def _close_sidebar(self):
        if not self._side_open:
            return
        self._side_open = False
        self._animate_sidebar(-SIDE_W)
        log.info("Sidebar closed")

    def _animate_sidebar(self, x):
        self._side_anim.stop()
        self._side_anim.setStartValue(self.sidebar.pos())
        self._side_anim.setEndValue(QPoint(x, 0))
        self._side_anim.start()

    def _side_done(self):
        if not self._side_open:
            self.sidebar.hide()

    def eventFilter(self, watched, event):
        """Any press outside the sidebar closes it; the press still reaches its target (so a button still works).
        The logo is left to its own toggle. Escape closes the sidebar."""
        if self._side_open:
            if event.type() == QEvent.Type.MouseButtonPress and isinstance(watched, QWidget):
                inside = watched is self.sidebar or self.sidebar.isAncestorOf(watched)
                if not inside and watched is not self.top.logo_btn and watched.window() is self:
                    self._close_sidebar()
            elif event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self._close_sidebar()
        return super().eventFilter(watched, event)

    def go(self, page):
        if self.stack.currentIndex() != page:
            self._page_anim.stop()
            self._fade.setOpacity(0.0)
            self._page_anim.setStartValue(0.0)
            self._page_anim.setEndValue(1.0)
            QTimer.singleShot(0, self._page_anim.start)
        self.stack.setCurrentIndex(page)
        self._set_bar(page)
        self.top.search.setPlaceholderText(SEARCH_MUSIC if page == PAGE_PLAYLIST else SEARCH_ASSETS)
        if page == PAGE_DASHBOARD:
            self.dashboard.refresh()
        elif page == PAGE_LIBRARIES:
            self.libraries.refresh()
        elif page == PAGE_PLAYLIST:
            self.playlist.refresh_tracks()
        elif page == PAGE_HANGAR:
            self.hangar.refresh()

    def _on_search(self, text):
        if self.stack.currentIndex() == PAGE_PLAYLIST:
            self.playlist.set_query(text)
            return
        self.dashboard.set_query(text)
        if text.strip():
            self.go(PAGE_DASHBOARD)

    def _on_uploaded(self, item):
        self.dashboard.add_item(item)
        self.top.search.clear()
        self.go(PAGE_DASHBOARD)

    def handle_request(self, req):
        """Requests from the Explorer right-click menu (or a second launch): {'action': ..., 'path': ...}."""
        action, path = req.get("action"), req.get("path", "")
        if action == "hangar":
            self.library.hangar_import(path)
            self.go(PAGE_HANGAR)
        elif action == "upscale":
            self.go(PAGE_TOOLS)
            self.tools.open_with("tool_upscale", path)
        elif action == "resize":
            self.go(PAGE_TOOLS)
            self.tools.open_with("tool_resize", path)
        self.raise_()
        self.activateWindow()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
