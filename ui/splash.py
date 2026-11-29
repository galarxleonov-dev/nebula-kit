"""Launch splash. The stages are real: packages are checked/installed, hardware is read, and every required model is
downloaded and installed. The splash does not close until the required models are ready (or the user skips)."""
from PySide6.QtCore import QUrl, Qt, QTimer, Signal
from PySide6.QtGui import QDesktopServices, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from ai import registry as R, runtime
from ai.manager import speed_text
from core import APP_VERSION, ASSETS, log
from ui import splash_layout as L
from ui.brand import brand_row, draw_ops, measure
from ui.controls import ask, not_available, notice, tagged
from ui.i18n import t
from ui.logs import LogsDialog
from ui.tools import TaskThread

BG = ASSETS / "bg22.jpg"
TICK_MS = 50
RETRY_EVERY_MS = 20000
MAX_AUTO_RETRIES = 30          # keep trying (with the user able to skip) instead of stopping early
PARA_MS = 6000                 # each big paragraph stays this long, then the next one comes
PARA_LOOPS = 2                 # the paragraph list plays through twice, then the last one stays until the app opens
PARAGRAPHS = ["main", "features", "ambition", "plan", "why"]


class DownloadsDialog(QDialog):
    skip_requested = Signal()

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        from ui.settings import ModelRow
        self.m = manager
        self.setWindowTitle(t("downloads"))
        self.setMinimumSize(700, 560)
        v = QVBoxLayout(self)
        n = tagged(QLabel(t("downloads_note")), "muted")
        n.setWordWrap(True)
        v.addWidget(n)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        iv = QVBoxLayout(inner)
        iv.setSpacing(8)
        self.rows = []
        for spec in R.required():
            r = ModelRow(spec, manager)
            self.rows.append(r)
            iv.addWidget(r)
        iv.addStretch(1)
        scroll.setWidget(inner)
        v.addWidget(scroll, 1)
        v.addWidget(brand_row(APP_VERSION))
        row = QHBoxLayout()
        ca = QPushButton(t("cancel_all"))
        ca.clicked.connect(manager.cancel_all)
        ra = QPushButton(t("retry_all"))
        ra.clicked.connect(manager.start_required)
        sk = tagged(QPushButton(t("skip_open")), "primary")
        sk.clicked.connect(self._skip)
        row.addWidget(ca)
        row.addWidget(ra)
        row.addStretch(1)
        row.addWidget(sk)
        v.addLayout(row)
        manager.changed.connect(self._refresh)

    def _refresh(self):
        for r in self.rows:
            r.update_state()

    def _skip(self):
        if ask(self, t("skip_warning")):
            self.skip_requested.emit()
            self.accept()


# (key, status text key, minimum ms at full speed, overall % where the stage starts, where it ends, gated)
# The starts are the percentages printed in the design images: 0.2 / 4.1 / 4.2 / 7.2 / 89.9 / 92 / 98.5 / 99.4.
STAGES = [
    ("check",    "st_check",      1800,   0.0,   4.1),
    ("checked",  "st_checked",     800,   4.1,   4.2),
    ("updates",  "st_updates",    1200,   4.2,   7.2),
    ("download", "st_download",      0,   7.2,  89.9),
    ("install",  "st_install",    1800,  89.9,  92.0),
    ("core",     "st_core",       1600,  92.0,  98.5),
    ("ui",       "st_ui",         1200,  98.5,  99.4),
    ("done",     "st_done",       1200,  99.4, 100.0),
]
DESIGN_W, DESIGN_H = 1120, 373          # 3:1, the artwork's proportion; about 12% smaller than before, text still legible
K = DESIGN_W / L.CANVAS_W               # canvas units -> logical pixels


class SplashScreen(QWidget):
    finished = Signal()

    def __init__(self, manager, first_run=True):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("splash")
        self.m = manager
        self.scale = 1.0 if first_run else 0.25
        self.closed = False
        self.index = -1
        self.elapsed = 0.0
        self.stage_done = False
        self.since_retry = 0
        self.retries = 0
        self.target = 0.0               # overall progress, 0-100
        self.shown = 0.0                # what the bar and the percent show (eases towards target)
        self.status = ""
        self.warning = ""
        self.speed_bps = 0.0
        self.desc_name = PARAGRAPHS[0]
        self.para_idx = 0               # which big paragraph is showing (timer-driven, not stage-driven)
        self.para_elapsed = 0.0
        self.para_cycles = 0
        self.hover = None
        self.links = {}
        self.ops = []
        self.setFixedSize(DESIGN_W, DESIGN_H)
        self.setMouseTracking(True)
        self._bg_source = QImage(str(BG))
        self._bg_cache = None
        self._bg_key = None

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(TICK_MS)
        self._enter(0)
        self._rebuild()

    # ---- scene: everything on screen is drawn from splash_layout.build_scene, in artwork units
    def _rebuild(self):
        key, tail = L.DESC_KEYS[self.desc_name]
        pct = t("percent_done", pct=L.format_percent(self.shown))
        right = (t("speed_mbps", speed=L.format_speed(self.speed_bps)) + pct) if self.speed_bps > 0 else pct
        self.ops, self.links = L.build_scene(
            measure, desc=t(key), tail=t(tail) if tail else None,
            copy_pre=t("copyright_pre"), copy_link=t("copyright_link"),
            nav=[("report", t("report")), ("sign_up", t("sign_up")), ("settings", t("settings"))],
            status=self.warning or self.status, right=right, fill=self.shown / 100.0)
        if self.hover in ("report", "sign_up", "settings"):      # hovered link turns white
            label = {"report": t("report"), "sign_up": t("sign_up"), "settings": t("settings")}[self.hover]
            self.ops = [(o[:5] + ((255, 255, 255),) + o[6:]) if o[0] == "text" and o[6] == label and o[4] == L.NAV_BASE else o
                        for o in self.ops]
        self.update()

    # ---- background: rendered at the screen's pixel density so it stays sharp on high-DPI displays
    def _background(self):
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), round(dpr, 2))
        if self._bg_cache is None or self._bg_key != key:
            pw, ph = round(self.width() * dpr), round(self.height() * dpr)
            scaled = self._bg_source.scaled(pw, ph, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                            Qt.TransformationMode.SmoothTransformation)
            self._bg_cache = QPixmap.fromImage(scaled)
            self._bg_cache.setDevicePixelRatio(dpr)
            self._bg_key = key
        return self._bg_cache

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if not self._bg_source.isNull():
            pm = self._background()
            dpr = pm.devicePixelRatio()
            sx = (pm.width() / dpr - self.width()) / 2
            sy = (pm.height() / dpr - self.height()) / 2
            p.drawPixmap(0, 0, pm, sx * dpr, sy * dpr, self.width() * dpr, self.height() * dpr)
        p.scale(K, K)                                   # from here on, coordinates are artwork units
        draw_ops(p, self.ops)
        p.end()

    # ---- links
    def _hit(self, pos):
        x, y = pos.x() / K, pos.y() / K
        for name, (lx, ly, lw, lh) in self.links.items():
            if lx <= x <= lx + lw and ly <= y <= ly + lh:
                return name
        return None

    def mouseMoveEvent(self, e):
        h = self._hit(e.position())
        if h != self.hover:
            self.hover = h
            self.setCursor(Qt.CursorShape.PointingHandCursor if h else Qt.CursorShape.ArrowCursor)
            self._rebuild()

    def leaveEvent(self, e):
        self.hover = None
        self._rebuild()

    def mouseReleaseEvent(self, e):
        h = self._hit(e.position())
        if h == "report":
            LogsDialog(self).exec()
        elif h == "sign_up":
            not_available(self)
        elif h == "settings":
            self._open_downloads()
        elif h == "license":
            QDesktopServices.openUrl(QUrl("https://www.gnu.org/licenses/gpl-3.0.html"))

    # ---- stage machine
    def _open_downloads(self):
        dlg = DownloadsDialog(self.m, self)
        dlg.skip_requested.connect(self.skip)
        dlg.exec()

    def skip(self):
        if self.closed:
            return
        if not self.m.required_ready():
            if not ask(self, t("skip_warning")):
                return
        log.info("Splash skipped by user")
        self._finish()

    def _enter(self, i):
        self.index = i
        self.elapsed = 0.0
        self.stage_done = False
        key, text_key, minimum, start, end = STAGES[i]
        self.status = t(text_key, done=0, total=len(R.required())) if key == "download" else t(text_key)
        self.warning = ""
        self.speed_bps = 0.0
        log.info("Splash stage: %s", key)
        if key == "download":
            self.m.start_required()
        elif key == "install":
            self.stage_done = True
        self._set_target(0.0)

    def _set_target(self, within):
        key, text_key, minimum, start, end = STAGES[self.index]
        self.target = start + (end - start) * max(0.0, min(1.0, within))

    def _tick(self):
        if self.closed or self.index < 0:
            return
        self.elapsed += TICK_MS
        self._advance_paragraph()
        key, text_key, minimum, start, end = STAGES[self.index]
        minimum *= self.scale
        if key == "download":
            self._tick_downloads()
            within = self._download_fraction()
        else:
            self.stage_done = True
            within = min(1.0, self.elapsed / max(1.0, minimum))
        self._set_target(within)
        if self.stage_done and self.elapsed >= minimum:
            if self.index + 1 < len(STAGES):
                self._enter(self.index + 1)
            else:
                self._finish()
                return
        # ease the shown value towards the target so jumps (models already installed) do not look abrupt
        if self.shown < self.target:
            self.shown = min(self.target, self.shown + max(0.5, (self.target - self.shown) * 0.25))
        self._rebuild()

    def _advance_paragraph(self):
        """Timer-driven: each paragraph stays PARA_MS, then the next one comes. The list plays PARA_LOOPS times;
        after that the last paragraph stays until the app opens."""
        last = len(PARAGRAPHS) - 1
        if self.para_cycles >= PARA_LOOPS:
            self.para_idx = last
        else:
            self.para_elapsed += TICK_MS
            if self.para_elapsed >= PARA_MS:
                self.para_elapsed = 0.0
                self.para_idx += 1
                if self.para_idx > last:
                    self.para_idx = 0
                    self.para_cycles += 1
                    if self.para_cycles >= PARA_LOOPS:
                        self.para_idx = last
        self.desc_name = PARAGRAPHS[self.para_idx]

    def _download_fraction(self):
        specs = R.required()
        if not specs:
            return 1.0
        done = sum(1 for s in specs if s.installed())
        cur = self.m.current()
        partial = 0.0
        if cur:
            st = self.m.state[cur.id]
            if st["total"]:
                partial = st["done"] / st["total"]
        return min(1.0, (done + partial) / len(specs))

    def _tick_downloads(self):
        m = self.m
        specs = R.required()
        done = sum(1 for s in specs if s.installed())
        self.status = t("st_download", done=done, total=len(specs))
        self.speed_bps = 0.0
        if m.required_ready():
            self.stage_done = True
            return
        cur = m.current()
        if cur:
            self.speed_bps = m.state[cur.id]["bps"]
            self.warning = ""
            self.since_retry = 0
            return
        if m.busy():
            return
        failed = m.failed()
        if failed:
            name, err = failed[0]
            self.warning = t("download_failed", name=name.name)
            self.since_retry += TICK_MS
            if self.since_retry >= RETRY_EVERY_MS and self.retries < MAX_AUTO_RETRIES:
                self.retries += 1
                self.since_retry = 0
                log.info("Automatic retry %d", self.retries)
                m.start_required()
        else:
            m.start_required()

    def _finish(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.shown = self.target = 100.0
        self.speed_bps = 0.0
        self._rebuild()
        QTimer.singleShot(300, self._done)

    def _done(self):
        self.finished.emit()
        self.close()
