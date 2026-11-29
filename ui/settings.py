"""Settings: General, Appearance, Libraries, AI & models, Shortcuts, Scripting, Logs, About."""
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QProgressBar, QPushButton, QScrollArea, QSlider,
                               QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

from ai import registry as R
from ai.manager import size_text, speed_text
from core import APP_VERSION, DATA_DIR, FONTS, LOG_FILE, SHELL_ITEMS, log, read_log
from ui.brand import brand_row
from ui import shell
from ui.controls import ask, icon_btn, make_root, notice, open_help, tagged, warn
from ui.i18n import LANG_CODES, LANGUAGE_NAMES, model_note, set_language, t
from ui.icons import icon
from ui.manage import ManageTaxonomyDialog
from ui import sfx
from ui.tools import TaskThread

MODEL_FILTER = "Model files (*.safetensors *.ckpt *.pth *.pt *.onnx *.bin)"
SCRIPTS_DIR = DATA_DIR / "scripts"
TEXT_SUFFIXES = {".rhai", ".py", ".js", ".txt", ".json", ".md", ".xml", ".csv", ".cfg", ".ini"}
SECTIONS = [("general", "home"), ("appearance", "palette"), ("libraries_storage", "disk"), ("ai_models", "cpu"),
            ("shortcuts", "key"), ("scripting", "code"), ("logs", "terminal"), ("about", "info")]


def row(title, sub, control):
    f = tagged(QFrame(), "row")
    rl = QHBoxLayout(f)
    rl.setContentsMargins(14, 10, 14, 10)
    text = QVBoxLayout()
    text.setSpacing(2)
    text.addWidget(tagged(QLabel(title), "h2"))
    if sub:
        s = tagged(QLabel(sub), "muted")
        s.setWordWrap(True)
        text.addWidget(s)
    rl.addLayout(text, 1)
    rl.addWidget(control)
    return f


class ModelRow(QFrame):
    def __init__(self, spec, manager):
        super().__init__()
        self.setObjectName("row")
        self.spec, self.m = spec, manager
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(4)
        top = QHBoxLayout()
        self.title = tagged(QLabel(f"{spec.name}"), "h2")
        top.addWidget(self.title, 1)
        self.status = tagged(QLabel(""), "muted")
        top.addWidget(self.status)
        self.btn = QPushButton()
        self.btn.clicked.connect(self._act)
        top.addWidget(self.btn)
        self.cancel = icon_btn("close", t("cancel"), 28)
        self.cancel.clicked.connect(lambda: manager.cancel(spec.id))
        top.addWidget(self.cancel)
        self.delete = icon_btn("trash", t("delete"), 28)
        self.delete.clicked.connect(self._delete)
        top.addWidget(self.delete)
        v.addLayout(top)
        info = tagged(QLabel(f"{model_note(spec.id, spec.note)}  ·  ≈{size_text(spec.size_mb * 1e6)}  ·  {spec.license}"), "muted")
        info.setWordWrap(True)
        v.addWidget(info)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        v.addWidget(self.bar)
        self.err = tagged(QLabel(""), "err")
        self.err.setWordWrap(True)
        v.addWidget(self.err)
        self.update_state()

    def _act(self):
        self.m.retry(self.spec.id) if self.m.state[self.spec.id]["status"] != "installed" else None

    def _delete(self):
        if ask(self, t("delete_model", name=self.spec.name), destructive=True):
            self.m.delete(self.spec.id)

    def update_state(self):
        st = self.m.state[self.spec.id]
        s = st["status"]
        busy = s in ("downloading", "installing", "queued")
        text = {"installed": t("installed"), "missing": t("not_installed"), "queued": t("queued"),
                "installing": t("installing"), "failed": t("failed"), "cancelled": t("cancelled"),
                "downloading": t("downloading")}[s]
        if s == "downloading":
            pct = f" {st['done'] * 100 // st['total']}%" if st["total"] else ""
            text += f"{pct} · {speed_text(st['bps'])}"
        self.status.setText(text)
        self.status.setObjectName("ok" if s == "installed" else "muted")
        self.status.setStyleSheet("color: #3DD68C;" if s == "installed" else "")
        self.btn.setVisible(s in ("missing", "failed", "cancelled"))
        self.btn.setText(t("retry") if s in ("failed", "cancelled") else t("download"))
        self.cancel.setVisible(busy)
        self.delete.setVisible(s == "installed")
        self.bar.setVisible(s in ("downloading", "installing"))
        self.bar.setValue(int(1000 * st["done"] / st["total"]) if st["total"] else 0)
        self.err.setText(st["error"] if s == "failed" else "")
        self.err.setVisible(bool(st["error"]) and s == "failed")


class SettingsPage(QWidget):
    def __init__(self, settings, library, manager, on_appearance, on_language=lambda: None):
        super().__init__()
        make_root(self)
        self.settings, self.library, self.manager = settings, library, manager
        self.on_appearance, self.on_language = on_appearance, on_language
        self.models_dir = Path(settings["models_folder"])
        self.models_dir.mkdir(parents=True, exist_ok=True)
        SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        h = QHBoxLayout(self)
        h.setContentsMargins(20, 8, 20, 12)
        h.setSpacing(14)
        self.nav = tagged(QListWidget(), "toolList")
        self.nav.setFixedWidth(230)
        for key, ic in SECTIONS:
            self.nav.addItem(QListWidgetItem(icon(ic), t(key)))
        self.pages = QStackedWidget()
        for build in (self._general, self._appearance, self._libraries, self._models, self._shortcuts,
                      self._scripting, self._logs, self._about):
            self.pages.addWidget(build())
        h.addWidget(self.nav)
        h.addWidget(self.pages, 1)
        self.nav.currentRowChanged.connect(self._show)
        self.nav.setCurrentRow(0)
        manager.changed.connect(self._models_changed)

    def show_section(self, key):
        for i, (k, _) in enumerate(SECTIONS):
            if k == key:
                self.nav.setCurrentRow(i)

    def _show(self, i):
        self.pages.setCurrentIndex(i)
        if SECTIONS[i][0] == "logs":
            self.log_text.setPlainText(read_log())

    def _page(self, title):
        f = tagged(QFrame(), "panel")
        v = QVBoxLayout(f)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(10)
        v.addWidget(tagged(QLabel(title), "title"))
        return f, v

    # ---------------------------------------------------------------- General
    def _general(self):
        f, v = self._page(t("general"))
        lang = QComboBox()
        lang.addItems(LANGUAGE_NAMES)
        lang.setCurrentText(self.settings["language"])
        lang.currentTextChanged.connect(self._set_language)
        v.addWidget(row(t("language"), t("language_note"), lang))
        splash = QCheckBox()
        splash.setChecked(bool(self.settings["splash"]))
        splash.toggled.connect(lambda on: self.settings.set("splash", on))
        v.addWidget(row(t("launch_splash"), t("launch_splash_sub"), splash))
        sounds = QCheckBox()
        sounds.setChecked(bool(self.settings["sounds"]))
        sounds.toggled.connect(lambda on: (self.settings.set("sounds", on), sfx.set_enabled(on)))
        v.addWidget(row(t("sound_effects"), t("sound_effects_sub"), sounds))
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        folder = QLineEdit(str(DATA_DIR))
        folder.setReadOnly(True)
        folder.setMinimumWidth(280)
        copy = icon_btn("copy", t("copy"))
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(str(DATA_DIR)))
        hl.addWidget(folder)
        hl.addWidget(copy)
        v.addWidget(row(t("nebula_folder"), t("nebula_folder_sub"), holder))
        v.addStretch(1)
        return f

    def _set_language(self, name):
        if name in LANG_CODES:
            self.settings.set("language", name)
            set_language(LANG_CODES[name])
            self.on_language()

    # ---------------------------------------------------------------- Appearance
    def _appearance(self):
        f, v = self._page(t("appearance"))
        self.font_box = QComboBox()
        self.font_box.addItems(FONTS)
        self.font_box.setCurrentText(self.settings["font"])
        self.font_box.currentIndexChanged.connect(lambda _=0: self._apply_appearance())
        v.addWidget(row(t("font"), t("font_sub"), self.font_box))
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(11, 18)
        self.size_slider.setValue(int(self.settings["font_size"]))
        self.size_slider.setFixedWidth(200)
        self.size_label = tagged(QLabel(f"{self.settings['font_size']} px"), "muted")
        self.size_slider.valueChanged.connect(lambda val: (self.size_label.setText(f"{val} px"), self._apply_appearance()))
        hl.addWidget(self.size_slider)
        hl.addWidget(self.size_label)
        v.addWidget(row(t("text_size"), t("text_size_sub"), holder))
        v.addStretch(1)
        return f

    def _apply_appearance(self):
        self.settings.set("font", self.font_box.currentText())
        self.settings.set("font_size", self.size_slider.value())
        self.on_appearance()

    # ---------------------------------------------------------------- Libraries
    def _libraries(self):
        f, v = self._page(t("libraries_storage"))
        b = QPushButton(t("manage_tabs"))
        b.clicked.connect(lambda: ManageTaxonomyDialog(self.library, self.window()).exec())
        v.addWidget(row(t("tabs_categories"), t("tabs_categories_sub"), b))
        v.addWidget(tagged(QLabel(f"{t('models_folder')}: {self.models_dir}"), "muted"))
        v.addStretch(1)
        return f

    # ---------------------------------------------------------------- AI & models
    def _models(self):
        f, v = self._page(t("ai_models"))
        self.runtime = tagged(QLabel(self.settings.data.get("hardware_summary") or t("runtime_unknown")), "muted")
        chk = QPushButton(t("check_runtime"))
        chk.setIcon(icon("refresh"))
        chk.clicked.connect(self._check_runtime)
        top = QHBoxLayout()
        top.addWidget(self.runtime, 1)
        top.addWidget(chk)
        v.addLayout(top)
        from ai.hardware import TIER_TITLES
        tier = (self.settings.data.get("hardware") or {}).get("tier", "cpu")
        v.addWidget(tagged(QLabel(f"{t('recommended_for_pc')}: {TIER_TITLES.get(tier, '')}"), "h2"))
        v.addWidget(tagged(QLabel(t("manual_models_note")), "muted"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        iv = QVBoxLayout(inner)
        iv.setContentsMargins(0, 0, 6, 0)
        iv.setSpacing(8)
        iv.addWidget(tagged(QLabel(t("required_models").upper()), "section"))
        self.rows = {}
        for spec in R.required():
            self.rows[spec.id] = ModelRow(spec, self.manager)
            iv.addWidget(self.rows[spec.id])
        iv.addWidget(tagged(QLabel(t("optional_models").upper()), "section"))
        for spec in R.OPTIONAL:
            self.rows[spec.id] = ModelRow(spec, self.manager)
            iv.addWidget(self.rows[spec.id])
        self.custom_box = QVBoxLayout()
        iv.addLayout(self.custom_box)
        iv.addWidget(tagged(QLabel(t("add_model").upper()), "section"))
        note = tagged(QLabel(t("add_model_note")), "muted")
        note.setWordWrap(True)
        iv.addWidget(note)
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://huggingface.co/.../model.safetensors  ·  https://civitai.com/api/download/models/...")
        self.token = QLineEdit(self.settings["civitai_token"])
        self.token.setPlaceholderText(t("token_optional"))
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        iv.addWidget(self.url)
        iv.addWidget(self.token)
        btns = QHBoxLayout()
        dl = QPushButton(t("download_from_link"))
        dl.setIcon(icon("link"))
        dl.clicked.connect(self._download_link)
        up = QPushButton(t("upload_model"))
        up.setIcon(icon("upload"))
        up.clicked.connect(self._upload_model)
        btns.addWidget(dl)
        btns.addWidget(up)
        btns.addStretch(1)
        iv.addLayout(btns)
        iv.addStretch(1)
        scroll.setWidget(inner)
        v.addWidget(scroll, 1)
        return f

    def _models_changed(self):
        for mid, r in self.rows.items():
            r.update_state()
        for mid, spec in self.manager.specs.items():
            if mid.startswith("custom_") and mid not in self.rows:
                self.rows[mid] = ModelRow(spec, self.manager)
                self.custom_box.addWidget(self.rows[mid])

    def _check_runtime(self):
        from ai.engine import runtime_status
        self.runtime.setText(t("checking"))
        self._rt = TaskThread(lambda p, c: runtime_status())
        self._rt.done.connect(lambda r: self.runtime.setText(("✓ " if r[0] else "✗ ") + r[1]))
        self._rt.failed.connect(lambda m: self.runtime.setText(m))
        self._rt.start()

    def _download_link(self):
        url = self.url.text().strip()
        if not url.lower().startswith(("http://", "https://")):
            return warn(self, t("bad_link"))
        name = Path(unquote(urlparse(url).path)).name
        if not name or "." not in name:
            name = "model-" + str(abs(hash(url)) % 10 ** 6) + ".safetensors"
        self.settings.set("civitai_token", self.token.text().strip())
        self.manager._custom_token = self.token.text().strip()
        self.manager.add_custom(url, name, self.token.text().strip())
        self.url.clear()

    def _upload_model(self):
        path, _ = QFileDialog.getOpenFileName(self, t("upload_model"), "", MODEL_FILTER)
        if path:
            shutil.copy2(path, R.CHECKPOINTS / Path(path).name)
            log.info("Uploaded model %s", Path(path).name)
            notice(self, t("model_uploaded", name=Path(path).name))

    # ---------------------------------------------------------------- Shortcuts
    def _shortcuts(self):
        f, v = self._page(t("shortcuts"))
        v.addWidget(tagged(QLabel(t("shell_note")), "muted"))
        self.shell_boxes = {}
        for name in SHELL_ITEMS:
            cb = QCheckBox()
            cb.setChecked(bool(self.settings["shell"].get(name, True)))
            cb.toggled.connect(lambda on, n=name: self._set_shell(n, on))
            self.shell_boxes[name] = cb
            label = {"Move to Hangar": "shell_hangar", "Upscale img": "shell_upscale", "Img resize": "shell_resize"}[name]
            v.addWidget(row(t(label), t("shell_sub"), cb))
        btns = QHBoxLayout()
        inst = tagged(QPushButton(t("install_menu")), "primary")
        inst.clicked.connect(self._install_shell)
        rem = QPushButton(t("remove_menu"))
        rem.clicked.connect(self._remove_shell)
        for b in (inst, rem):
            b.setEnabled(shell.supported())
            btns.addWidget(b)
        btns.addStretch(1)
        v.addLayout(btns)
        if not shell.supported():
            v.addWidget(tagged(QLabel(t("windows_only")), "muted"))
        v.addWidget(tagged(QLabel(t("keyboard_note")), "muted"))
        v.addStretch(1)
        return f

    def _set_shell(self, name, on):
        d = dict(self.settings["shell"])
        d[name] = on
        self.settings.set("shell", d)
        if self.settings["shell_installed"]:
            shell.install(d)

    def _install_shell(self):
        n = shell.install(self.settings["shell"])
        self.settings.set("shell_installed", True)
        notice(self, t("menu_installed", n=n))

    def _remove_shell(self):
        shell.uninstall()
        self.settings.set("shell_installed", False)
        notice(self, t("menu_removed"))

    # ---------------------------------------------------------------- Scripting
    def _scripting(self):
        f, v = self._page(t("scripting"))
        n = tagged(QLabel(t("scripting_note")), "muted")
        n.setWordWrap(True)
        v.addWidget(n)
        self.script_list = QListWidget()
        v.addWidget(self.script_list, 1)
        self.script_preview = QTextEdit()
        self.script_preview.setReadOnly(True)
        self.script_preview.setFixedHeight(120)
        v.addWidget(self.script_preview)
        btns = QHBoxLayout()
        up = tagged(QPushButton(t("upload_script")), "primary")
        up.clicked.connect(self.upload_script)
        tog = QPushButton(t("turn_on_off"))
        tog.clicked.connect(self.toggle_script)
        de = QPushButton(t("delete"))
        de.clicked.connect(self.delete_script)
        for b in (up, tog, de):
            btns.addWidget(b)
        btns.addStretch(1)
        v.addLayout(btns)
        self.script_list.currentRowChanged.connect(self._preview_script)
        self.reload_scripts()
        return f

    def reload_scripts(self):
        self.script_list.clear()
        for s in self.settings["scripts"]:
            self.script_list.addItem(f"{s['name']}  ·  {t('on') if s['enabled'] else t('off')}")

    def _preview_script(self, r):
        scripts = self.settings["scripts"]
        if not 0 <= r < len(scripts):
            return self.script_preview.clear()
        p = SCRIPTS_DIR / scripts[r]["name"]
        if p.suffix.lower() in TEXT_SUFFIXES and p.exists():
            self.script_preview.setPlainText(p.read_text(encoding="utf-8", errors="replace")[:4000])
        else:
            self.script_preview.setPlainText(f"{p.name} · {p.stat().st_size if p.exists() else 0} bytes")

    def upload_script(self):
        path, _ = QFileDialog.getOpenFileName(self, t("upload_script"), "", "All files (*)")
        if path:
            name = Path(path).name
            shutil.copy2(path, SCRIPTS_DIR / name)
            self.settings.set("scripts", [s for s in self.settings["scripts"] if s["name"] != name] + [{"name": name, "enabled": True}])
            self.reload_scripts()

    def toggle_script(self):
        r, scripts = self.script_list.currentRow(), list(self.settings["scripts"])
        if 0 <= r < len(scripts):
            scripts[r]["enabled"] = not scripts[r]["enabled"]
            self.settings.set("scripts", scripts)
            self.reload_scripts()
            self.script_list.setCurrentRow(r)

    def delete_script(self):
        r, scripts = self.script_list.currentRow(), list(self.settings["scripts"])
        if 0 <= r < len(scripts):
            (SCRIPTS_DIR / scripts[r]["name"]).unlink(missing_ok=True)
            del scripts[r]
            self.settings.set("scripts", scripts)
            self.reload_scripts()

    # ---------------------------------------------------------------- Logs / About
    def _logs(self):
        f, v = self._page(t("logs"))
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        v.addWidget(self.log_text, 1)
        btns = QHBoxLayout()
        rf = QPushButton(t("refresh"))
        rf.clicked.connect(lambda: self.log_text.setPlainText(read_log()))
        ex = tagged(QPushButton(t("export_logs")), "primary")
        ex.clicked.connect(self.export_logs)
        btns.addWidget(rf)
        btns.addStretch(1)
        btns.addWidget(ex)
        v.addLayout(btns)
        return f

    def export_logs(self):
        path, _ = QFileDialog.getSaveFileName(self, t("export_logs"), "nebula-kit-logs.log", "Log files (*.log *.txt)")
        if path:
            shutil.copy2(LOG_FILE, path) if LOG_FILE.exists() else Path(path).write_text("No log entries yet.", encoding="utf-8")
            notice(self, t("saved_to", path=path))

    def _about(self):
        from PySide6.QtWidgets import QApplication, QPushButton
        f, v = self._page(t("about"))
        v.addWidget(brand_row(APP_VERSION, 30))

        def para(html):
            from PySide6.QtGui import QColor, QPalette
            lab = QLabel(html)
            lab.setWordWrap(True)
            lab.setOpenExternalLinks(True)
            pal = lab.palette()
            pal.setColor(QPalette.ColorRole.Link, QColor("#8A7DF0"))     # readable link colour on dark
            lab.setPalette(pal)
            return lab

        v.addWidget(para(
            "<p>Nebula Kit is a free, open-source toolkit for freelancers who work with design materials: "
            "colors, gradients, combos, brushes and templates, plus local AI tools for upscaling, healing "
            "and extending images. It runs on your own computer.</p>"))
        v.addWidget(para(
            "<p><b>Created by</b> Galarx Leonov, under the brand <b>Galarx Design</b>.<br>"
            "<b>Started</b> November 2026 (first wireframes). <b>First beta</b> 29 November 2026.<br>"
            "<b>License</b> GNU General Public License v3 (free software).</p>"))

        v.addWidget(tagged(QLabel("VERSIONS"), "section"))
        v.addWidget(para(
            "<p><b>v1.2 beta</b> (current): new launch screen, centred search, sidebar overlay, aspect-ratio "
            "canvas with picture placement and size, crash logging, Windows installer, model download fixes.<br>"
            "<b>v1.1 beta</b>: wordmark, icon set, upscale, healing brush, zoom and before/after comparison.<br>"
            "<b>v0.1.0</b>: first build.</p>"))
        v.addWidget(tagged(QLabel("UPCOMING"), "section"))
        v.addWidget(para(
            "<p>Manual model upload for healing and autopainting. Upscale models grouped by PC requirements. "
            "Text-to-image and image-to-image. Google Drive and server connections. Music upload redesign. "
            "Uzbek, Japanese and Chinese translations.</p>"))

        v.addWidget(tagged(QLabel("LINKS"), "section"))
        v.addWidget(para(
            "<p>GitHub (creator): <a href='https://github.com/galarxleonov-dev'>github.com/galarxleonov-dev</a><br>"
            "Project: <a href='https://github.com/galarxleonov-dev/nebula-kit'>github.com/galarxleonov-dev/nebula-kit</a><br>"
            "Telegram channel: <a href='https://t.me/Galarx'>@Galarx</a><br>"
            "Telegram: <a href='https://t.me/galarx_design'>@galarx_design</a><br>"
            "Instagram: <a href='https://instagram.com/galarx_dzn'>@galarx_dzn</a></p>"))

        row = QHBoxLayout()
        help_btn = tagged(QPushButton(t("help_center")), "primary")
        help_btn.setIcon(icon("info"))
        help_btn.clicked.connect(open_help)
        uninstall_btn = QPushButton(t("uninstall_app"))
        uninstall_btn.setIcon(icon("trash"))
        uninstall_btn.setObjectName("danger")
        uninstall_btn.clicked.connect(self._uninstall)
        row.addWidget(help_btn)
        row.addStretch(1)
        row.addWidget(uninstall_btn)
        v.addLayout(row)

        v.addWidget(tagged(QLabel(t("model_licenses").upper()), "section"))
        for m in R.required() + R.OPTIONAL:
            v.addWidget(tagged(QLabel(f"{m.name}: {m.license}   {m.homepage}"), "muted"))
        v.addStretch(1)
        return f

    def _uninstall(self):
        """Starts the Windows uninstaller that the setup program placed next to the app, then closes Nebula Kit."""
        from PySide6.QtWidgets import QApplication
        if not ask(self, t("uninstall_confirm")):
            return
        unins = Path(sys.executable).parent / "unins000.exe" if getattr(sys, "frozen", False) else None
        if unins is None or not unins.exists():
            return notice(self, t("uninstall_missing"))
        log.info("Uninstall started: %s", unins)
        subprocess.Popen([str(unins)])
        QApplication.instance().quit()
