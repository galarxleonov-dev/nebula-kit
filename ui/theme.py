"""Theme. Flat surfaces, 6-8 px corners, no pills, no filled shapes behind icons.
Headings: Century Gothic. Body: the font chosen in Settings. Wordmark: Neuroxa."""

COLORS = {
    "bg": "#16161A", "panel": "#1E1E23", "card": "#25252B", "border": "#32323A", "hover": "#2C2C34",
    "stroke": "#4A4A57",            # 1 px outline for inputs, search, drop areas and buttons (so they read as fields)
    "text": "#EDEDF2", "muted": "#8E8E9A", "accent": "#6B5CE0", "accent_hi": "#8A7DF0",
    "danger": "#E5484D", "ok": "#3DD68C",
    }
HEAD = '"Century Gothic", "Segoe UI", sans-serif'
LOGO = '"Neuroxa", "Century Gothic", sans-serif'
R = 6      # control radius
RP = 8     # panel radius

_QSS = """
QWidget { color: @text; font-family: @body; font-size: @size px; }
QMainWindow, QWidget#root { background: @bg; }
QToolTip { background: @card; color: @text; border: none; padding: 4px 6px; }
QLabel { background: transparent; }
QLabel#title { font-family: @head; font-size: 20px; font-weight: 600; }
QLabel#h2 { font-family: @head; font-size: 14px; font-weight: 600; }
QLabel#section { font-family: @head; font-size: 11px; color: @muted; letter-spacing: 1px; }
QLabel#muted { color: @muted; }
QLabel#ok { color: @ok; }
QLabel#err { color: @danger; }
QLabel#hexBadge { background: rgba(0, 0, 0, 150); color: white; border-radius: 3px; padding: 1px 5px; font-family: Consolas, monospace; font-size: 11px; }

QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox { background: @panel; border: 1px solid @stroke; border-radius: @Rpx; padding: 6px 9px; selection-background-color: @accent; }
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid @accent; }
QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover { border: 1px solid @accent_hi; }
QLineEdit:read-only { color: @muted; }
QComboBox { background: @panel; border: 1px solid @stroke; border-radius: @Rpx; padding: 6px 9px; }
QComboBox::drop-down { border: none; background: transparent; width: 24px; }
QComboBox:focus, QComboBox:on { border: 1px solid @accent; }
QComboBox:hover { border-color: @accent; }
QComboBox QAbstractItemView { background: @card; border: none; selection-background-color: @accent; outline: 0; }

QPushButton, QToolButton { background: @panel; border: 1px solid @stroke; border-radius: @Rpx; padding: 6px 12px; }
QPushButton:hover { border: 1px solid @accent; }
QPushButton:disabled, QToolButton:disabled { color: @muted; border-color: @border; }
QPushButton#primary { background: @accent; border: 1px solid @accent; color: white; font-weight: 600; }
QPushButton#primary:hover { background: @accent_hi; border-color: @accent_hi; }
QPushButton#primary:disabled { background: @card; border-color: @border; color: @muted; }
QPushButton#danger { color: @danger; }
QPushButton#danger:hover { border-color: @danger; }
QPushButton#linkBtn { background: transparent; border: none; color: @accent_hi; padding: 6px 8px; }
QPushButton#linkBtn:hover { color: white; }
QPushButton#navBtn { background: transparent; border: none; border-radius: @Rpx; text-align: left; padding: 8px 10px; }
QPushButton#navBtn:hover { background: @hover; }
QPushButton#choice { background: @panel; border: 1px solid @stroke; border-radius: @Rpx; padding: 10px; text-align: left; }
QPushButton#choice:checked { border: none; background: @card; }
QToolButton#iconBtn { background: transparent; border: none; padding: 0px; }
QToolButton#ratioTile { background: @panel; border: 1px solid @stroke; border-radius: @Rpx; padding: 6px 4px; font-size: @size px; }
QToolButton#ratioTile:hover { border: 1px solid @accent_hi; }
QToolButton#ratioTile:checked { border: 1px solid @accent; background: #2A2750; }
QToolButton#placeTile { background: @panel; border: 1px solid @stroke; border-radius: @Rpx; padding: 2px; font-size: 14px; }
QToolButton#placeTile:hover { border: 1px solid @accent_hi; }
QToolButton#placeTile:checked { border: 1px solid @accent; background: #2A2750; }
QToolButton#logoBtn { background: transparent; border: none; padding: 2px; }

QFrame#panel { background: @panel; border: none; border-radius: @RPpx; }
QFrame#dock { background: @panel; border: none; border-radius: 0px; }
QFrame#sidebar { background: #121215; border: none; border: none; border-radius: 0px; }
QFrame#card { background: @card; border: none; border-radius: @RPpx; }
QFrame#card[selected="true"] { background: #2A2750; }
QFrame#tile { background: @card; border: none; border-radius: @RPpx; }
QFrame#tile[selected="true"] { background: #2A2750; }
QFrame#row { background: @card; border: none; border-radius: @Rpx; }
QFrame#selBar { background: @panel; border: none; border-radius: @RPpx; }
QFrame#caption { background: rgba(10, 6, 30, 190); border-radius: @Rpx; }
QFrame#drop { border: 1px dashed @stroke; border-radius: @RPpx; background: @bg; }
QFrame#drop:hover { border-color: @accent; }
QFrame#searchField { background: @panel; border: 1px solid @stroke; border-radius: @Rpx; }
QFrame#searchField:focus-within { border: 1px solid @accent; }
QLineEdit#searchInput { background: transparent; border: none; padding: 8px 6px; font-size: @size_big px; }
QLabel#searchIcon { background: transparent; }

QListWidget { background: @panel; border: none; border-radius: @RPpx; padding: 4px; outline: 0; }
QListWidget::item { padding: 8px 10px; border-radius: @Rpx; }
QListWidget::item:hover { background: @hover; }
QListWidget::item:selected { background: #2A2750; color: @text; }
QListWidget#toolList::item { padding: 10px 10px; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid @stroke; border-radius: 4px; background: @panel; }
QCheckBox::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked { background: @accent; border-color: @accent; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; border: none; }
QSlider::groove:horizontal { height: 4px; background: @border; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }
QSlider::handle:horizontal { background: @text; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
QProgressBar { background: @border; border: none; border-radius: 2px; max-height: 4px; }
QProgressBar::chunk { background: @accent; border-radius: 2px; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: @border; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @muted; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; }
QScrollBar::handle:horizontal { background: @border; border-radius: 4px; min-width: 30px; }
QMessageBox, QDialog { background: @panel; }

QFrame#dock { background: #0C0C10; border: none; border-radius: 28px; }
QToolButton#dockBtn { background: transparent; border: none; border-radius: 20px; padding: 8px 12px; color: #EDEDF2; }
QToolButton#dockBtn:hover { background: rgba(255, 255, 255, 14); }
QToolButton#dockBtn:checked { background: #2B2B36; color: #FFFFFF; font-weight: 600; padding: 8px 18px; }
"""


def build_qss(body_family="Helvetica", size=13):
    """Full stylesheet for the chosen body font and size. Apply again to change appearance live."""
    qss = _QSS.replace("@size_big", str(size + 2)).replace("@size", str(size))
    qss = qss.replace("@RPpx", f"{RP}px").replace("@Rpx", f"{R}px")
    qss = qss.replace("@body", f'"{body_family}", "Segoe UI", sans-serif')
    qss = qss.replace("@head", HEAD).replace("@logo", LOGO)
    for name in sorted(COLORS, key=len, reverse=True):
        qss = qss.replace("@" + name, COLORS[name])
    return qss


APP_QSS = build_qss()
