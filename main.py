"""Nebula Kit beta v1.3. Run: python main.py

Command line (used by the Explorer right-click menu):
    main.py --action hangar|upscale|resize <file>
"""
import argparse
import sys

from ai import registry
from core import (APP_NAME, ASSETS, DATA_DIR, Library, Settings, install_qt_logging, log, log_session_end,
                  setup_logging)

registry.configure_environment()      # model caches must be configured before torch / diffusers are imported

from PIL import Image                                     # noqa: E402
from PySide6.QtGui import QFontDatabase, QIcon            # noqa: E402
from PySide6.QtWidgets import QApplication                # noqa: E402

from ai.hardware import TIER_TITLES, detect              # noqa: E402
from ai.manager import ModelManager                       # noqa: E402
from ai.registry import set_tier                           # noqa: E402
from ui import ipc, sfx                                   # noqa: E402
from ui.i18n import LANG_CODES, set_language              # noqa: E402
from ui.main_window import MainWindow                     # noqa: E402
from ui.splash import SplashScreen                        # noqa: E402
from ui.theme import build_qss                            # noqa: E402


def set_windows_identity():
    """Without this, Windows groups the window under python.exe and shows Python's taskbar icon."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Galarx.NebulaKit")


def make_app_icon():
    ico = ASSETS / "NebulaKit.ico"
    if not ico.exists():
        Image.open(ASSETS / "ICON.png").convert("RGBA").save(
            ico, sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])
    return QIcon(str(ico))


def load_fonts():
    for name in ("Century Gothic.ttf", "Century Gothic Bold.ttf", "Helvetica.ttf",
                 "Helvetica-Bold.ttf", "neuroxa.otf"):
        QFontDatabase.addApplicationFont(str(ASSETS / "fonts" / name))


def parse_args(argv):
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--action", choices=["hangar", "upscale", "resize"])
    p.add_argument("path", nargs="?")
    ns, _ = p.parse_known_args(argv)
    return {"action": ns.action, "path": ns.path} if ns.action and ns.path else None


def main():
    set_windows_identity()
    setup_logging()
    request = parse_args(sys.argv[1:])
    if request and ipc.send(request):          # Nebula Kit is already running: hand the file over and quit
        return 0

    app = QApplication(sys.argv)
    install_qt_logging()
    app.setApplicationName(APP_NAME)
    from ui.titles import install_title_eraser
    install_title_eraser(app)
    load_fonts()

    settings = Settings()
    sfx.set_enabled(settings["sounds"])
    set_language(LANG_CODES.get(settings["language"], "en"))
    app.setStyleSheet(build_qss(settings["font"], int(settings["font_size"])))
    icon = make_app_icon()
    app.setWindowIcon(icon)

    library = Library()
    hw = detect()                                  # hardware tier decides which models are downloaded
    set_tier(hw.tier)
    settings.set("hardware", hw.to_dict())
    settings.set("hardware_summary", f"{hw.summary()}  ·  {TIER_TITLES[hw.tier]}")
    manager = ModelManager()
    app.aboutToQuit.connect(manager.cancel_all)       # stop downloads cleanly instead of killing a running thread
    app.aboutToQuit.connect(log_session_end)
    window = MainWindow(library, settings, manager, app_icon=icon)
    server = ipc.Server()
    server.message.connect(window.handle_request)

    marker = DATA_DIR / "first_run.done"
    first_run = not marker.exists()

    def open_app():
        if first_run:
            marker.write_text("1", encoding="utf-8")
        log.info("Opening the Nebula Kit window")
        window.show()
        if first_run:
            sfx.play("welcome")                 # the first time someone enters Nebula Kit
        if request:
            window.handle_request(request)

    from ui.update_dialog import require_update_if_any
    if not require_update_if_any():
        return 0
    # The splash is shown whenever required models are missing, even if the user turned it off:
    # it is what downloads and installs them.
    if settings["splash"] or not manager.required_ready():
        splash = SplashScreen(manager, first_run=first_run)
        geo = app.primaryScreen().availableGeometry()
        splash.move(geo.center() - splash.rect().center())
        splash.finished.connect(open_app)
        splash.show()
    else:
        open_app()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
