"""Finds music already on this PC, so it can be played in Nebula Kit without uploading (copying) it again.
Found files are linked by path: the original file stays where it is, and deleting the track in Nebula Kit never
deletes it (see Library._remove_file, which only touches files inside the library folder)."""
import os
from pathlib import Path

AUDIO_EXTS = (".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".opus", ".wma", ".aiff", ".aif")
SKIP_DIRS = {"node_modules", "__pycache__", "AppData", "Windows", "Program Files", "Program Files (x86)", "$Recycle.Bin"}


def default_roots():
    """Music, Downloads and Desktop of the current user (only those that exist)."""
    home = Path.home()
    return [p for p in (home / "Music", home / "Downloads", home / "Desktop") if p.is_dir()]


def scan(roots, max_depth=4, limit=3000):
    """Audio files under `roots`, up to `max_depth` folders deep. Hidden and system folders are skipped."""
    found = []
    seen = set()
    for root in roots:
        root = Path(root)
        base_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            depth = len(Path(dirpath).parts) - base_depth
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS] if depth < max_depth else []
            for name in filenames:
                if name.lower().endswith(AUDIO_EXTS):
                    p = Path(dirpath, name)
                    key = str(p).lower()
                    if key not in seen:
                        seen.add(key)
                        found.append(p)
                        if len(found) >= limit:
                            return sorted(found, key=lambda x: x.name.lower())
    return sorted(found, key=lambda x: x.name.lower())


def new_only(paths, library):
    """Drops files that are already a track in the library (by path) or already stored in its files folder."""
    known = {str(Path(t.path)).lower() for t in library.tracks if t.path}
    return [p for p in paths if str(p).lower() not in known]


def title_and_artist(path):
    """'Artist - Title.mp3' gives artist and title. Anything else is the title only."""
    stem = Path(path).stem
    if " - " in stem:
        artist, title = stem.split(" - ", 1)
        return title.strip(), artist.strip()
    return stem.strip(), ""


def size_text(path):
    size = Path(path).stat().st_size
    return f"{size / 1_048_576:.1f} MB" if size >= 1_048_576 else f"{size / 1024:.0f} KB"
