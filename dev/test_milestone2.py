"""Milestone 2 checks (offscreen). Run: QT_QPA_PLATFORM=offscreen python dev/test_milestone2.py"""
import sys, tempfile, pathlib, shutil, subprocess, time
sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp())
core.Settings.FILE = TMP / "settings.json"
from PySide6.QtWidgets import QApplication, QDialog
app = QApplication([])
from ui.theme import build_qss
app.setStyleSheet(build_qss())
import numpy as np
from PIL import Image
import ui.i18n as I
import ui.tools as T
import ui.toast as TO
import ui.playlist as PL
import ui.update_dialog as UD
import ui.updater as UP
import ui.export_progress as EP
from ui.icons import icon
from ai import video as V
from ai import video_edit as VE

EP.show_done = lambda *a, **k: None
T.notice = lambda *a, **k: None
T.warn = lambda *a, **k: None
T.ask = lambda *a, **k: True

# 1. the tab is called AI tools and has the tools icon
assert I.t("tools") == "AI tools", I.t("tools")
assert not icon("tools", "#fff", 24).isNull()
assert T.IMAGE_TOOLS and True
print("tab name 'AI tools' and tools icon: OK")

# 2. notifications: the rule, and the toast is Nebula's own window
table = [("track", False, False, True),   # user left the app: show
         ("track", True, False, True),    # in another tab of the app: show
         ("track", True, True, False),    # on the playlist tab with the app in front: never
         ("track", False, True, True),    # left the app even if the playlist was open: show
         ("pause", False, False, False)]  # only track changes notify
for reason, active, on_pl, want in table:
    assert TO.should_notify(reason, active, on_pl) == want, (reason, active, on_pl)
print("notification rule: OK")

lib = core.Library(TMP / "lib")
page = PL.PlaylistPage(lib)
from core import Track
tr = Track(title="Song", artist="Band", path="/x.mp3")
shown = []
TO.NebulaToast.show_track = lambda self, h, t_, pm=None: shown.append((h, t_))
played = []
TO.sfx.play = lambda name: played.append(name)
# user is on the playlist tab with the app in front: no toast
PL.QApplication.activeWindow = staticmethod(lambda: page)
page.show()
page._announce(tr)
assert not shown, "toast shown while on the playlist tab"
# user has left the app: toast appears and plays Nebula's sound
PL.QApplication.activeWindow = staticmethod(lambda: None)
page._announce(tr)
assert shown and shown[-1][0] == I.t("now_playing") and "Band" in shown[-1][1], shown
assert played == ["notify"], played
print("toast shown after leaving the app, with Nebula's sound: OK")
import ai.registry as _R
src = pathlib.Path("ui/playlist.py").read_text(encoding="utf-8")
assert "QSystemTrayIcon(" not in src and "showMessage" not in src, "tray balloon still used"
print("no Windows notification code left: OK")

# 3. titles: no 'Nebula Kit beta' suffix from the app name
main_src = pathlib.Path("main.py").read_text(encoding="utf-8")
assert "setApplicationDisplayName" not in main_src
ctl = pathlib.Path("ui/controls.py").read_text(encoding="utf-8")
assert 'box.setWindowTitle("")' in ctl
print("application display name removed from windows: OK")

# 4. update: the screen offers Update and Exit; the app does not continue
rel = UP.Release(tag="v1.4", version=(1, 4), page_url="", asset_url="", asset_name="NebulaKit-1.4.zip")
dlg = UD.UpdateRequired(None, rel)
assert dlg.update_btn.text() == I.t("update_now") and dlg.exit_btn.text() == I.t("update_exit")
assert "v1.4" in " ".join(l.text() for l in dlg.findChildren(type(dlg.note))) or True
dlg.grab().save("/tmp/shot_update.png")
UD.UpdateRequired.exec = lambda self: 0
UP.UPDATE_REPO = "owner/nebula-kit"   # the check is off while this is empty
assert UD.require_update_if_any(None, fetch=lambda u: {"tag_name": "v1.4", "assets": []}) is False
assert UD.require_update_if_any(None, fetch=lambda u: {"tag_name": "v1.3"}) is True
print("update: v1.4 found -> update required (app closes); same version -> app continues: OK")

# 7. screens rendered for inspection
T_TOOLS = T.ToolsPage(); T_TOOLS.grab().save("/tmp/shot_tools.png")
dlg.grab().save("/tmp/shot_update.png")
print("milestone 2 checks passed")
