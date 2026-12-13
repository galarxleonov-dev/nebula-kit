"""Splash layout, measured from the design package (Splash_screen_process.zip, 3840 x 1280 artwork).

No Qt in this file. All numbers are in artwork pixels ("canvas units"); the splash window is 1280 x 427, so one logical
pixel is 3 canvas units and a 36-unit font is 12 px on screen. The Qt splash and dev/check_splash_layout.py (a PIL
renderer used to compare against the design images) both call build_scene(), so what is checked is what is drawn.

A scene is a list of draw operations:
    ("rect", x, y, w, h, rgb)
    ("text", font, px, x, baseline, rgb, string)
"""
CANVAS_W, CANVAS_H = 3840, 1280

TEXT = (227, 217, 252)          # #E3D9FC  wordmark, description, copyright, links
ACCENT = (192, 63, 251)         # #C03FFB  status line and percent
BAR_FILL = (86, 0, 255)         # #5600FF
BAR_TRACK = (6, 6, 8)           # #060608

FONT_BODY = "Century Gothic"
FONT_LOGO = "Neuroxa"
BODY_PX = 36
TITLE_PX = 144

# Wordmark "Nebula Kit" + superscript "beta" (from untitled.jpg). Everything is a fraction of the title size,
# so the same wordmark works at any size (splash 144 units, top bar 28 px, ...).
BADGE_RATIO = 0.25              # beta size / title size
BADGE_GAP = 0.05                # gap between the end of "Nebula Kit" and "beta"
BADGE_RISE = 0.664              # beta baseline sits this far above the title baseline
TITLE_X, TITLE_BASE = 132, 266.5

NAV_BASE = 167
NAV_RIGHT = 3701
NAV_GAP = 120

DESC_X, DESC_BASE, DESC_PITCH, PARA_GAP = 98, 427, 44, 23
DESC_MAX_W = 1960               # long lines (other languages) wrap here; the English text has its own line breaks

COPY_X, COPY_BASE = 139, 922
UNDERLINE_DY, UNDERLINE_H = 4, 3

STATUS_X, STATUS_BASE = 137, 1108
RIGHT_X = 3699.5                # right edge of the percent text

BAR_X, BAR_Y, BAR_W, BAR_H = 100, 1155, 3641, 25

DECIMAL_SEP = ","               # the design shows "4,1% done"

# stage -> which description is shown (and whether a closing line follows it)
DESC_BY_STAGE = {
    "check": "main", "checked": "main",
    "updates": "features", "download": "features",
    "install": "ambition", "core": "plan", "ui": "why", "done": "why",
}
DESC_KEYS = {   # description -> (text key, closing-line key or None)
    "main": ("splash_desc", "created_by"),
    "features": ("splash_features", "splash_features_end"),
    "ambition": ("splash_ambition", None),
    "plan": ("splash_plan", None),
    "why": ("splash_why", None),
}


def format_percent(p):
    """0.0-100.0 -> '4,1' / '92' (one decimal, comma, no trailing ,0)."""
    s = f"{round(p, 1):.1f}"
    if s.endswith(".0"):
        s = s[:-2]
    return s.replace(".", DECIMAL_SEP)


def format_speed(bytes_per_s):
    """Bytes/s -> megabits/s, e.g. '3,1'."""
    return f"{bytes_per_s * 8 / 1_000_000:.1f}".replace(".", DECIMAL_SEP)


def wrap(measure, font, px, text, max_w):
    """Split on explicit line breaks, then word-wrap any line wider than max_w."""
    out = []
    for line in text.split("\n"):
        if measure(font, px, line) <= max_w:
            out.append(line)
            continue
        cur = ""
        for word in line.split(" "):
            trial = word if not cur else cur + " " + word
            if cur and measure(font, px, trial) > max_w:
                out.append(cur)
                cur = word
            else:
                cur = trial
        out.append(cur)
    return out


def wordmark_ops(measure, x, baseline, title_px, rgb=TEXT, title="Nebula Kit", badge="beta"):
    """Title and superscript badge. Returns (ops, total_width)."""
    adv = measure(FONT_LOGO, title_px, title)
    bpx = title_px * BADGE_RATIO
    bx = x + adv + title_px * BADGE_GAP
    ops = [("text", FONT_LOGO, title_px, x, baseline, rgb, title),
           ("text", FONT_LOGO, bpx, bx, baseline - title_px * BADGE_RISE, rgb, badge)]
    return ops, (bx - x) + measure(FONT_LOGO, bpx, badge)


def build_scene(measure, *, desc, tail, copy_pre, copy_link, nav, status, right, fill):
    """desc/tail: description text and optional closing line. nav: [(key, label)] left to right.
    status/right: bottom-line texts. fill: 0..1 progress. Returns (ops, links) where links maps a name to a
    clickable rect (x, y, w, h)."""
    ops, links = [], {}
    ops.append(("rect", BAR_X, BAR_Y, BAR_W, BAR_H, BAR_TRACK))
    fw = round(BAR_W * max(0.0, min(1.0, fill)))
    if fw > 0:
        ops.append(("rect", BAR_X, BAR_Y, fw, BAR_H, BAR_FILL))

    w_ops, _ = wordmark_ops(measure, TITLE_X, TITLE_BASE, TITLE_PX)
    ops += w_ops

    end = NAV_RIGHT
    for key, label in reversed(nav):
        adv = measure(FONT_BODY, BODY_PX, label)
        x = end - adv
        ops.append(("text", FONT_BODY, BODY_PX, x, NAV_BASE, TEXT, label))
        links[key] = (x - 20, NAV_BASE - 45, adv + 40, 70)
        end = x - NAV_GAP

    lines = wrap(measure, FONT_BODY, BODY_PX, desc, DESC_MAX_W)
    base = DESC_BASE
    for i, line in enumerate(lines):
        base = DESC_BASE + DESC_PITCH * i
        ops.append(("text", FONT_BODY, BODY_PX, DESC_X, base, TEXT, line))
    if tail:
        ops.append(("text", FONT_BODY, BODY_PX, DESC_X, base + DESC_PITCH + PARA_GAP, TEXT, tail))

    ops.append(("text", FONT_BODY, BODY_PX, COPY_X, COPY_BASE, TEXT, copy_pre))
    lx = COPY_X + measure(FONT_BODY, BODY_PX, copy_pre)
    lw = measure(FONT_BODY, BODY_PX, copy_link)
    ops.append(("text", FONT_BODY, BODY_PX, lx, COPY_BASE, TEXT, copy_link))
    ops.append(("rect", lx, COPY_BASE + UNDERLINE_DY, lw, UNDERLINE_H, TEXT))
    links["license"] = (lx, COPY_BASE - 40, lw, 60)

    ops.append(("text", FONT_BODY, BODY_PX, STATUS_X, STATUS_BASE, ACCENT, status))
    if right:
        ops.append(("text", FONT_BODY, BODY_PX, RIGHT_X - measure(FONT_BODY, BODY_PX, right), STATUS_BASE, ACCENT, right))
    return ops, links
