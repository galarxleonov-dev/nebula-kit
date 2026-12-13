"""Compare the splash layout with the design images (Pillow only, no Qt).

    python dev/check_splash_layout.py "path/to/Splash screen process" [--save out_dir]

For every stage it draws ui/splash_layout.build_scene() with the bundled fonts on top of bg22.jpg and compares the
text pixels with the design image of that stage: the bounding box of each text line must agree within a couple of
canvas units. Qt renders a little differently from Pillow, so this checks positions, sizes and colours, not antialiasing.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ui import splash_layout as L                      # noqa: E402
from ui.i18n_strings import EN                         # noqa: E402

FONTS = {L.FONT_BODY: ROOT / "assets/fonts/Century Gothic.ttf", L.FONT_LOGO: ROOT / "assets/fonts/neuroxa.otf"}
_cache = {}


def font(name, px):
    key = (name, round(px, 2))
    if key not in _cache:
        _cache[key] = ImageFont.truetype(str(FONTS[name]), px)
    return _cache[key]


def measure(name, px, text):
    return font(name, px).getlength(text)


# design file, stage, status text, right text, progress fill fraction (the artwork's bar is only illustrative)
CASES = [
    ("checking for hardware.jpg", "check", EN["st_check"], "0,2% done", 0.0),
    ("Hardware check completed.jpg", "checked", EN["st_checked"], "4,1% done", 0.0),
    ("check for updates.jpg", "updates", EN["st_updates"], "4,2% done", 0.0),
    ("Download models.jpg", "download", EN["st_download"].format(done=2, total=4), "3,1 Mbps/ 7,2% done", 0.0),
    ("installing models.jpg", "install", EN["st_install"], "89,9% done", 0.0),
    ("Loading Nebula Kit core components\u2026.jpg", "core", EN["st_core"], "92% done", 0.0),
    ("Loading interface\u2026.jpg", "ui", EN["st_ui"], "98,5% done", 0.0),
    ("Preparing your library. Thanks for choosing Nebula Kit..jpg", "done", EN["st_done"], "99,4% done", 0.0),
]


def render(bg, stage, status, right, fill, with_badge):
    key, tail = L.DESC_KEYS[L.DESC_BY_STAGE[stage]]
    ops, _ = L.build_scene(measure, desc=EN[key], tail=EN[tail] if tail else None,
                           copy_pre=EN["copyright_pre"], copy_link=EN["copyright_link"],
                           nav=[("report", EN["report"] if "report" in EN else "Report"), ("signup", "Sign up"), ("settings", "Settings")],
                           status=status, right=right, fill=fill)
    img = bg.copy()
    d = ImageDraw.Draw(img)
    for op in ops:
        if op[0] == "rect":
            _, x, y, w, h, rgb = op
            d.rectangle([x, y, x + w - 1, y + h - 1], fill=rgb)
        else:
            _, f, px, x, base, rgb, text = op
            if f == L.FONT_LOGO and text == "beta" and not with_badge:
                continue
            d.text((x, base), text, font=font(f, px), fill=rgb, anchor="ls")
    return img


def bands(mask, x0, x1, y0, y1):
    rows = mask[y0:y1, x0:x1].any(axis=1)
    out, s = [], None
    for i, r in enumerate(rows):
        if r and s is None:
            s = i
        if not r and s is not None:
            out.append((s + y0, i - 1 + y0))
            s = None
    if s is not None:
        out.append((s + y0, y1 - 1))
    return out


def ink_boxes(img, bg):
    a = np.asarray(img.convert("RGB")).astype(int)
    m = np.abs(a - bg).max(axis=2) > 60
    res = []
    for (x0, x1, y0, y1) in ((60, 2250, 330, 860), (60, 2250, 880, 940), (60, 2400, 1060, 1130), (3000, 3830, 1060, 1130),
                             (2900, 3830, 120, 190), (60, 1300, 120, 280)):
        for b in bands(m, x0, x1, y0, y1):
            ys, xs = np.where(m[b[0]:b[1] + 1, x0:x1])
            res.append((xs.min() + x0, b[0], xs.max() + x0, b[1]))
    return res


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    folder = Path(sys.argv[1])
    save = Path(sys.argv[sys.argv.index("--save") + 1]) if "--save" in sys.argv else None
    bg_img = Image.open(folder / "bg22.jpg").convert("RGB")
    bg = np.asarray(bg_img).astype(int)
    worst_all = 0
    for fn, stage, status, right, fill in CASES:
        path = folder / fn
        if not path.exists():                       # some unzip tools write the ellipsis as #U2026
            path = folder / fn.replace("\u2026", "#U2026")
        ref = Image.open(path).convert("RGB")
        mine = render(bg_img, stage, status, right, fill, with_badge=False)
        if save:
            save.mkdir(parents=True, exist_ok=True)
            mine.resize((1600, 533)).save(save / (stage + ".png"))
        # compare text boxes only (the artwork's bar fill is illustrative; the bar is checked separately)
        ra, ma = ink_boxes(ref, bg), ink_boxes(mine, bg)
        worst = 0
        if len(ra) != len(ma):
            print(f"{stage:9s} different number of text lines: design {len(ra)}, mine {len(ma)}")
            worst = 99
        else:
            for r, m in zip(ra, ma):
                worst = max(worst, max(abs(r[i] - m[i]) for i in range(4)))
        worst_all = max(worst_all, worst)
        print(f"{stage:9s} lines {len(ra):2d}  worst bbox error {worst:3d} canvas units ({worst / 3:.1f} px on screen)")
    print("OK" if worst_all <= 6 else "CHECK THE LAYOUT")
    return 0 if worst_all <= 6 else 1


if __name__ == "__main__":
    sys.exit(main())
