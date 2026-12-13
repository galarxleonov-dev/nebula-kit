"""Icons. The Nebula Kit icon set lives in assets/icons_nk: the supplied pack (outline versions, white) plus a few
icons drawn in the same style for what the pack lacks. The older pack in assets/icons is only a last resort.
Every icon gets a Normal and an Active (hover) rendering, so hover feedback is a colour change, not a shape."""
import re

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from core import ASSETS

NK = ASSETS / "icons_nk"       # supplied pack + matching icons, all white
PACK = ASSETS / "icons"        # older pack, black strokes (fallback only)
HOVER = "#9A8CF5"

# UI name -> file in assets/icons_nk (without .svg). A name with no entry looks for a file of the same name there.
# "x_1" is the outline version of "x" in the supplied pack.
NK_MAP = {
    "dashboard": "ai-homepage_1", "tools": "tools", "menu": "menu", "account": "enhance-user-ai_1",
    "playlist": "musical-note-ai_1", "music": "musical-note-ai_1", "settings": "setting_1",
    "search": "search", "fullscreen": "maximize-2", "upscale": "maximize", "resize": "crop",
    "heal": "gallery-edit_1", "bgremove": "magicpen", "correct": "setting-5", "sliders": "setting-5", "color": "colors-square",
    "palette": "colors-square", "text": "smallcaps", "image": "ai-landscape", "download": "document-download_1",
    "volume": "volume-low-2", "cpu": "cpu-charge", "home": "ai-housing_1", "library": "smart-bag_1",
    "hangar": "archive_1", "drive": "folder-cloud_1", "server": "ai-antenna_1", "globe": "folder-cloud_1",
    "swap": "arrow-back_1", "undo": "arrow-back_1", "magic": "magicpen", "language": "translate",
    "sound": "sound", "warning": "danger", "theme-dark": "moon_1", "theme-light": "sun_1",
}

# names of the older pack, used only when assets/icons_nk has nothing for a name
NAME_MAP = {
    "dashboard": "grid-01", "tools": "tool-02", "upload": "upload-01", "account": "user-02",
    "playlist": "music-note-plus", "settings": "settings-02", "search": "search-sm",
    "edit": "edit-05", "close": "x", "fullscreen": "expand-05", "copy": "copy-01",
    "download": "download", "trash": "trash-03", "image": "image-03", "file": "file-05",
    "text": "type-01", "color": "colors-1", "folder": "folder", "lock": "lock-01",
    "library": "layers-three-01", "check": "check", "eye": "eye", "sliders": "sliders-01",
    "brush": "brush", "magic": "magic-wand-01", "volume": "volume-max", "headphones": "headphones-02",
    "users": "users-03", "minus": "minus", "attachment": "attachment", "cpu": "cpu-chip-01",
    "disk": "hard-drive", "key": "key-02", "code": "code-02", "terminal": "terminal-browser",
    "info": "i", "link": "link-03", "refresh": "refresh-ccw-02", "home": "home-05", "palette": "colors-1",
    "upscale": "maximize-02", "heal": "brush", "outpaint": "expand-06", "resize": "minimize-02",
    "txt2img": "type-01", "img2img": "image-03", "correct": "sliders-01", "globe": "server-02",
    "cloud": "cloud", "music": "music-note-plus", "grid": "grid-01", "swap": "switch-horizontal-02",
    "zoomin": "zoom-in", "zoomout": "zoom-out", "scan": "scan",
}

FALLBACK = {
    "play": '<path d="M7 5v14l12-7z"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "skip-back": '<path d="M6 5v14M19 5l-9 7 9 7z"/>',
    "skip-forward": '<path d="M18 5v14M5 5l9 7-9 7z"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10l5-3v10l-5-3"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>',
    "chevron-right": '<path d="M9 6l6 6-6 6"/>',
    "chevron-left": '<path d="M15 6l-6 6 6 6"/>',
}


def _render(renderer, px):
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, px, px))
    p.end()
    return pm


def _recolor(svg, color):
    """Pack icons set stroke="#000000" on the root, and some set nothing at all (they render black).
    Replace the black stroke everywhere and give the root element a stroke when it has none."""
    svg = (svg.replace('stroke="#000000"', f'stroke="{color}"')
              .replace('fill="#000000"', f'fill="{color}"')
              .replace('currentColor', color))          # "currentColor" means the text colour, which is black by default
    start = svg.find("<svg")
    end = svg.find(">", start)
    root = svg[start:end]
    if "stroke=" not in root:
        extra = {"stroke": color, "fill": "none", "stroke-width": "2",
                 "stroke-linecap": "round", "stroke-linejoin": "round"}
        extra = {k: v for k, v in extra.items() if f" {k}=" not in root}   # never write an attribute twice
        add = "".join(f' {k}="{v}"' for k, v in extra.items())
        svg = svg[:start] + root + add + svg[end:]
    return svg


def _recolor_white(svg, color):
    """Icons in assets/icons_nk are white (#ffffff, some "white"). Swap that for the requested colour and touch nothing
    else, so filled icons stay filled and outline icons keep their own stroke width."""
    svg = re.sub(r"#(?:fff|ffffff)\b", color, svg, flags=re.I)
    return svg.replace('"white"', f'"{color}"').replace("currentColor", color)


def _svg(name, color):
    nk = NK / f"{NK_MAP.get(name, name)}.svg"
    if nk.exists():
        return _recolor_white(nk.read_text(encoding="utf-8"), color)
    mapped = NAME_MAP.get(name)
    if mapped and (PACK / f"{mapped}.svg").exists():
        return _recolor((PACK / f"{mapped}.svg").read_text(encoding="utf-8"), color)
    if name in FALLBACK:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
                f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{FALLBACK[name]}</svg>')
    raise KeyError(name)


def icon(name, color="#EDEDF2", px=64, hover=True):
    """Rendered at 64 px by default, so it stays sharp at any size the UI draws it."""
    ic = QIcon()
    ic.addPixmap(_render(QSvgRenderer(QByteArray(_svg(name, color).encode())), px), QIcon.Mode.Normal)
    if hover and color.upper() == "#EDEDF2":
        ic.addPixmap(_render(QSvgRenderer(QByteArray(_svg(name, HOVER).encode())), px), QIcon.Mode.Active)
    return ic


def pixmap(name, color="#8B8B96", size=20, px=64):
    return icon(name, color, px, hover=False).pixmap(size, size)


def svg_file_pixmap(path, px):
    return _render(QSvgRenderer(str(path)), px)
