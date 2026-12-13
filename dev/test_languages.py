"""Every language in the picker is complete, and the screens show no English leftovers.
Run: QT_QPA_PLATFORM=offscreen python dev/test_languages.py"""
import sys, re, pathlib, tempfile
sys.path.insert(0, ".")
import core
core.Settings.FILE = pathlib.Path(tempfile.mkdtemp()) / "settings.json"
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QCheckBox, QRadioButton, QLineEdit, QTextEdit, QGroupBox, QComboBox
app = QApplication([])
from ui.theme import build_qss
app.setStyleSheet(build_qss())
import ui.i18n as I

LANGS = dict(I.LANG_CODES)            # the picker: name -> code
CODES = sorted(set(LANGS.values()))

# 1. every key used in the code has text in every picker language
used = set()
for f in list(pathlib.Path("ui").glob("*.py")) + [pathlib.Path("main.py")]:
    used |= set(re.findall(r'\bt\(\s*"([a-z_0-9]+)"', f.read_text(encoding="utf-8")))
gaps = {}
for code in CODES:
    gap = [k for k in sorted(used) if not I.STRINGS.get(k, {}).get(code)]
    if gap:
        gaps[code] = gap
print("keys used in code:", len(used))
print("gaps per language:", {c: len(g) for c, g in gaps.items()} or "none")
assert not gaps, gaps

# 2. the screens: no English text left in a language other than English
ALLOW = {"OK", "%", "Ctrl K", "Drive", "Server", "Hangar", "GPU", "PSD", "XML", "Python", "Telegram", "Explorer",
         "Century Gothic", "GNU GPL v3", "Nebula Kit", "Stable Diffusion", "SDXL", "LoRA", "VRAM", "Mbps", "MB", "GB",
         "F11", "Esc", "Delete", "Shift", "Ctrl", "beta", "v1.3", "pip install -r requirements.txt", "Galarx Leonov",
         "Galarx", "Leonov", "NKP", ".nkp", "NKT", "ICON", "Lossless", "Backspace", "Enter", "Tab", "Pro"}
EN_TEXT = {I.STRINGS[k]["en"] for k in I.STRINGS if I.STRINGS[k].get("en")}

def _translated_here(english, code):
    """True when the English text has a translation in this language that is the same word (e.g. Video in Uzbek)."""
    for key, langs in I.STRINGS.items():
        if langs.get("en") == english and langs.get(code) == english:
            return True
    return False

def visible_texts(root):
    out = []
    for w in root.findChildren(QWidget_types()):
        if not w.isVisibleTo(root):
            continue
        for attr in ("text", "placeholderText", "toolTip"):
            fn = getattr(w, attr, None)
            if fn is None:
                continue
            try:
                txt = fn()
            except TypeError:
                continue
            if txt and isinstance(txt, str):
                out.append(txt.strip())
    return out

def QWidget_types():
    from PySide6.QtWidgets import QWidget
    return QWidget

from ui.main_window import TopBar, Sidebar
from ui.playlist import PlaylistPage
from ui.tools import ToolsPage
from ui.settings import SettingsPage

from core import Library
from PySide6.QtCore import QObject, Signal

class FakeManager(QObject):
    changed = Signal()
    def __init__(self):
        super().__init__()
        import ai.registry as R
        self.state = {s.id: {"status": "missing", "done": 0, "total": 0, "bps": 0, "error": ""}
                      for s in R.REQUIRED + R.OPTIONAL}
    def __getattr__(self, n): return lambda *a, **k: None

problems = {}
for name, code in LANGS.items():
    I.set_language(code)
    lib = Library(pathlib.Path(tempfile.mkdtemp()) / "lib")
    screens = {
        "top bar": TopBar(),
        "sidebar": Sidebar(),
        "playlist": PlaylistPage(lib),
        "laboratory": ToolsPage(),
        "settings": SettingsPage(core.Settings(), None, FakeManager(), lambda: None),
        "upscale": __import__("ui.tools", fromlist=["x"]).UpscalePage(),
        "text to image": __import__("ui.tools", fromlist=["x"]).SDPage(False),
        "video editing": __import__("ui.tools", fromlist=["x"]).VideoEditPage(),
        "video colour": __import__("ui.tools", fromlist=["x"]).VideoColorPage(),
    }
    leftovers = []
    for sname, screen in screens.items():
        screen.show() if False else None
        for txt in visible_texts(screen):
            if code == "en" or txt in ALLOW or len(txt) < 2:
                continue
            if txt in EN_TEXT and not _translated_here(txt, code):
                leftovers.append(f"{sname}: “{txt}”")
    if leftovers:
        problems[code] = leftovers
    from ui.formats import image_filter, video_filter, audio_filter, model_filter
    for fn, label in ((image_filter, "filter_images"), (video_filter, "filter_videos"), (audio_filter, "filter_audio"), (model_filter, "filter_models")):
        assert fn().startswith(I.STRINGS[label].get(code) or "?"), (code, fn())
    print(f"{code:6s} checked {len(screens)} screens, English leftovers: {len(leftovers)}, file dialogs translated")
assert not problems, {k: v[:10] for k, v in problems.items()}
I.set_language("en")
print("all languages complete and clean")
