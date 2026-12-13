"""Data model, local storage, color math, music tracks, playlist groups, and permission cards."""
import colorsys
import json
import logging
import re
import shutil
import sys
import threading
import traceback
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ASSETS = APP_DIR / "assets"
DATA_DIR = Path.home() / "Documents" / "NebulaKit"

SCOPES = ["Local", "Drive", "Server"]
TABS = ["Colors", "Templates", "Brushes"]
CATEGORIES = {
    "Colors": ["Palettes", "Gradients", "Combos"],
    "Templates": [".PSD", ".AI", ".Ipv", ".Af"],
    "Brushes": ["Brushes"],
}
FONTS = ["Helvetica", "Century Gothic", "Segoe UI", "Arial"]
BRAND_TITLE = "Nebula Kit"
BRAND_BADGE = "beta"
APP_NAME = f"{BRAND_TITLE} {BRAND_BADGE}"      # plain text (window titles); on screen it is drawn as the wordmark, ui/brand.py
APP_VERSION = "v1.3"
NOT_AVAILABLE = "Not available in this version!"
MAX_COLORS = 12          # limit for gradient points and combo colors
MIN_COLORS = 2
SHELL_ITEMS = ["Move to Hangar", "Upscale img", "Img resize"]
DEFAULT_TABS = {"Colors": ["Palettes", "Gradients", "Combos"],
                "Templates": [".PSD", ".AI", ".Ipv", ".Af"],
                "Brushes": ["Brushes"]}

LOG_DIR = DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "nebula.log"
log = logging.getLogger("nebula")


HELP_URL = "https://t.me/Galarx"           # Help center, Learn more, and the music upload notice


class _FlushingFileHandler(logging.FileHandler):
    """Writes every record to disk immediately, so the log is complete even if the app crashes."""

    def emit(self, record):
        super().emit(record)
        self.flush()


def setup_logging():
    """Log to Documents/NebulaKit/logs/nebula.log. Records every start, every stage, every error and every
    uncaught exception (Python or Qt), so the Report dialog and the exported file show what happened."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if not log.handlers:
        handler = _FlushingFileHandler(LOG_FILE, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(name)s  %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False
        logging.captureWarnings(True)
        logging.getLogger("py.warnings").addHandler(handler)
    log.info("==== %s %s started (Python %s) ====", APP_NAME, APP_VERSION, sys.version.split()[0])
    install_exception_logging()


CRASH_DIR = LOG_DIR / "crashes"


def write_crash_report(text):
    """Saves one crash report file (no personal data: only versions, OS and the traceback).
    Reports wait in this folder until the server exists; nothing is sent automatically yet."""
    try:
        CRASH_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        header = f"{APP_NAME} {APP_VERSION} | Python {sys.version.split()[0]} | {sys.platform}\n\n"
        (CRASH_DIR / f"crash-{stamp}-{uuid.uuid4().hex[:6]}.txt").write_text(header + text, encoding="utf-8")
    except OSError:
        log.error("Could not write the crash report")


def install_exception_logging():
    """Uncaught exceptions are written to the log and to a crash report file instead of silently closing the app."""
    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        details = "".join(traceback.format_exception(exc_type, exc, tb)).rstrip()
        log.error("Uncaught exception: %s", details)
        write_crash_report(details)
    sys.excepthook = hook

    def thread_hook(args):
        details = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)).rstrip()
        log.error("Uncaught exception in thread %s: %s", getattr(args.thread, "name", "?"), details)
        write_crash_report(details)
    threading.excepthook = thread_hook


def install_qt_logging():
    """Qt warnings (QtWarningMsg, QtCriticalMsg, ...) go to the same log file."""
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler
    levels = {QtMsgType.QtDebugMsg: logging.DEBUG, QtMsgType.QtInfoMsg: logging.INFO,
              QtMsgType.QtWarningMsg: logging.WARNING, QtMsgType.QtCriticalMsg: logging.ERROR,
              QtMsgType.QtFatalMsg: logging.CRITICAL}

    def handler(mode, context, message):
        if "QAudioOutput" in message and "no audio" in message.lower():
            return                              # harmless on machines without a sound device
        log.log(levels.get(mode, logging.INFO), "Qt: %s", message)
    qInstallMessageHandler(handler)


def log_session_end():
    log.info("==== Nebula Kit closed normally ====")


def read_log(max_lines=400):
    if not LOG_FILE.exists():
        return "No log entries yet."
    lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-max_lines:])


class Settings:
    """Stored in Documents/NebulaKit/settings.json."""
    FILE = DATA_DIR / "settings.json"

    def __init__(self):
        self.data = {"language": "English", "font": "Helvetica", "font_size": 13,
                     "splash": True, "sounds": True, "shell": {n: True for n in SHELL_ITEMS},
                     "scripts": [], "models_folder": str(DATA_DIR / "models"), "civitai_token": "", "shell_installed": False,
                     "performance": {"mode": "auto", "custom": {"devices": ["cpu", "ram", "gpu"], "ram_pct": 60, "vram_gb": 3.5}},
                     "models": {}}
        if self.FILE.exists():
            try:
                self.data.update(json.loads(self.FILE.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                log.error("settings.json was unreadable; defaults used")

    def __getitem__(self, k):
        return self.data[k]

    def set(self, k, v):
        self.data[k] = v
        self.FILE.parent.mkdir(parents=True, exist_ok=True)
        self.FILE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")

SEED = [
    ("Nebula Violet", "#6B5CE0", "Palettes"),
    ("Signal Orange", "#FF6B2C", "Palettes"),
    ("Deep Sea", "#0B3C5D", "Palettes"),
    ("Mint Glow", "#5EEAD4", "Palettes"),
    ("Rose Dust", "#E58AA6", "Palettes"),
    ("Obscure Black", "#0D0D0D", "Palettes"),
    ("Sand", "#D9C7A0", "Palettes"),
    ("Ice", "#CFE8FF", "Palettes"),
]
SEED_MULTI = [
    ("Sunset Nebula", "gradient", "Gradients", ["#6B5CE0", "#E1559C", "#FF8A3D"], [0.0, 0.45, 1.0]),
    ("Night Blend", "combo", "Combos", ["#0C0128", "#13053F", "#5003FF", "#B349DF", "#ECE7FF"], []),
]

PUBLIC_LIBRARIES = [
    {"id": "pub-galarx-palettes", "name": "Galarx Starter Palettes", "owner": "Galarx Design", "visibility": "public", "access": "view"},
    {"id": "pub-neon-brushes", "name": "Neon Brushes Pack", "owner": "Nightdrop", "visibility": "public", "access": "view"},
    {"id": "pub-glass-ui", "name": "Glass UI Templates", "owner": "Pixelhaus", "visibility": "public", "access": "view"},
]


@dataclass
class Item:
    name: str
    kind: str                 # color | gradient | combo | file | text
    tab: str = "Colors"
    category: str = "Palettes"
    save_to: str = "Local"
    author: str = ""
    hex: str = ""
    path: str = ""
    text: str = ""
    export: str = ""
    colors: list = field(default_factory=list)   # gradient points / combo colors (hex)
    stops: list = field(default_factory=list)    # gradient positions 0..1, same length as colors
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))

    def search_blob(self):
        parts = [self.name, self.kind, self.tab, self.category, self.hex, self.text, self.author,
                 Path(self.path).name, " ".join(self.colors)]
        return " ".join(parts).lower()


@dataclass
class Track:
    title: str                 # Music name (required)
    artist: str                # Author name (required)
    path: str
    time_code: str = ""        # Main part time code, e.g. 00:12
    year: str = ""
    album: str = ""
    track_no: str = ""
    producers: str = ""
    lyrics: str = ""
    duration_ms: int = 0
    trim_start_ms: int = 0     # playback start (user-editable duration)
    trim_end_ms: int = 0       # playback end, 0 = until the end of the file
    cover: str = ""            # path to a cover image inside the library, or empty
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))

    def play_length(self):
        end = self.trim_end_ms or self.duration_ms
        return max(0, end - self.trim_start_ms)

    def search_blob(self):
        return " ".join([self.title, self.artist, self.album, self.producers, self.year, self.track_no]).lower()


def parse_time(text):
    """'mm:ss' or 'h:mm:ss' or seconds -> milliseconds. Empty -> 0. Invalid -> None."""
    text = text.strip()
    if not text:
        return 0
    try:
        nums = [int(p) for p in text.split(":")]
    except ValueError:
        return None
    if len(nums) == 1:
        secs = nums[0]
    elif len(nums) == 2:
        secs = nums[0] * 60 + nums[1]
    elif len(nums) == 3:
        secs = nums[0] * 3600 + nums[1] * 60 + nums[2]
    else:
        return None
    return secs * 1000


def format_ms(ms):
    s = max(0, int(ms)) // 1000
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


class Library:
    """Local library in the Nebula Kit folder: items, music tracks, playlist groups, followed libraries."""

    def __init__(self, root=DATA_DIR):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.files_dir = self.root / "files"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "library.json"
        self.items, self.tracks, self.following, self.hangar = [], [], [], []
        self.tabs = {k: list(v) for k, v in DEFAULT_TABS.items()}   # tab name -> categories
        if self.db_path.exists():
            data = json.loads(self.db_path.read_text(encoding="utf-8"))
            self.items = [Item(**d) for d in data.get("items", [])]
            self.tracks = [Track(**d) for d in data.get("tracks", [])]
            self.following = data.get("following", [])
            self.hangar = data.get("hangar", [])
            self.tabs = data.get("tabs", self.tabs)
        else:
            self.items = [Item(n, "color", "Colors", c, hex=h) for n, h, c in SEED]
            self.items += [Item(n, k, "Colors", c, colors=cols, stops=st) for n, k, c, cols, st in SEED_MULTI]
            self.save()

    @property
    def tab_names(self):
        return list(self.tabs.keys())

    def categories(self, tab):
        return self.tabs.get(tab, [])

    def add_tab(self, name):
        if name and name not in self.tabs:
            self.tabs[name] = []
            self.save()
            return True
        return False

    def rename_tab(self, old, new):
        if not new or new in self.tabs or old not in self.tabs:
            return False
        self.tabs = {(new if k == old else k): v for k, v in self.tabs.items()}
        for it in self.items:
            if it.tab == old:
                it.tab = new
        self.save()
        return True

    def delete_tab(self, name):
        if any(it.tab == name for it in self.items):
            return False
        self.tabs.pop(name, None)
        self.save()
        return True

    def add_category(self, tab, name):
        if name and name not in self.tabs.get(tab, []):
            self.tabs[tab].append(name)
            self.save()
            return True
        return False

    def rename_category(self, tab, old, new):
        cats = self.tabs.get(tab, [])
        if not new or new in cats or old not in cats:
            return False
        self.tabs[tab] = [new if c == old else c for c in cats]
        for it in self.items:
            if it.tab == tab and it.category == old:
                it.category = new
        self.save()
        return True

    def delete_category(self, tab, name):
        if any(it.tab == tab and it.category == name for it in self.items):
            return False
        self.tabs[tab] = [c for c in self.tabs.get(tab, []) if c != name]
        self.save()
        return True

    # hangar: files kept for preview and reuse
    def hangar_import(self, src):
        src = Path(src)
        hangar_dir = self.root / "hangar"
        hangar_dir.mkdir(parents=True, exist_ok=True)
        dest = hangar_dir / f"{uuid.uuid4().hex[:8]}_{src.name}"
        shutil.copy2(src, dest)
        entry = {"id": uuid.uuid4().hex[:10], "name": src.name, "path": str(dest),
                 "added": datetime.now().strftime("%Y-%m-%d %H:%M")}
        self.hangar.append(entry)
        self.save()
        return entry

    def hangar_remove(self, entry):
        self.hangar = [h for h in self.hangar if h["id"] != entry["id"]]
        p = Path(entry["path"])
        if p.exists():
            p.unlink()
        self.save()

    def save(self):
        data = {
            "items": [asdict(i) for i in self.items],
            "tracks": [asdict(t) for t in self.tracks],
            "following": self.following,
            "hangar": self.hangar,
            "tabs": self.tabs,
        }
        self.db_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    # items
    def add(self, item):
        self.items.append(item)
        self.save()

    def delete(self, item):
        self.items = [i for i in self.items if i.id != item.id]
        self._remove_file(item.path if item.kind == "file" else "")
        self.save()

    # music
    def add_track(self, track):
        self.tracks.append(track)
        self.save()

    def delete_track(self, track):
        self.tracks = [t for t in self.tracks if t.id != track.id]
        self._remove_file(track.path)
        self._remove_file(track.cover)
        self.save()

    def track_by_id(self, tid):
        return next((t for t in self.tracks if t.id == tid), None)

    # files
    def import_file(self, src, move=False):
        src = Path(src)
        dest = self.files_dir / f"{uuid.uuid4().hex[:8]}_{src.name}"
        if move:
            shutil.move(str(src), dest)
        else:
            shutil.copy2(src, dest)
        return str(dest)

    def _remove_file(self, path):
        if not path:
            return
        p = Path(path)
        if self.files_dir in p.parents and p.exists():
            p.unlink()

    # libraries
    def is_following(self, lib_id):
        return any(l["id"] == lib_id for l in self.following)

    def follow(self, lib):
        if not self.is_following(lib["id"]):
            self.following.append(dict(lib))
            self.save()

    def unfollow(self, lib_id):
        self.following = [l for l in self.following if l["id"] != lib_id]
        self.save()


def read_nkp(path):
    """Read a .nkp permission card. Returns a private library dict or raises ValueError."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise ValueError("This permission card could not be read.")
    if data.get("format") != "nkp" or "library" not in data:
        raise ValueError("This file is not a valid Nebula Kit permission card (.nkp).")
    lib = data["library"]
    access = "edit" if data.get("permissions", {}).get("edit") else "view"
    return {"id": lib["id"], "name": lib["name"], "owner": lib.get("owner", ""),
            "visibility": "private", "access": access}


_HEX = re.compile(r"^#?([0-9A-Fa-f]{6})$")


def normalize_hex(text):
    m = _HEX.match(text.strip())
    return f"#{m.group(1).upper()}" if m else None


def hex_to_rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_text(hexstr):
    return ", ".join(str(c) for c in hex_to_rgb(hexstr))


def hsl_text(hexstr):
    r, g, b = (c / 255 for c in hex_to_rgb(hexstr))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return f"{round(h * 360)}°, {round(s * 100)}%, {round(l * 100)}%"


def cmyk_text(hexstr):
    r, g, b = (c / 255 for c in hex_to_rgb(hexstr))
    k = 1 - max(r, g, b)
    if k >= 1:
        return "0, 0, 0, 100"
    c = (1 - r - k) / (1 - k)
    m = (1 - g - k) / (1 - k)
    y = (1 - b - k) / (1 - k)
    return f"{round(c * 100)}, {round(m * 100)}, {round(y * 100)}, {round(k * 100)}"
