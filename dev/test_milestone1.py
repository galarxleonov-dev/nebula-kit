"""Milestone 1 checks on the real screens (offscreen). Run: QT_QPA_PLATFORM=offscreen python dev/test_milestone1.py"""
import sys, tempfile, pathlib, shutil, subprocess
sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp())
core.Settings.FILE = TMP / "settings.json"
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtGui import QImage
app = QApplication([])
from ui.theme import build_qss
app.setStyleSheet(build_qss())
import numpy as np
from PIL import Image
import ui.main_window as M
import ui.tools as T
import ui.playlist as PL
import ui.export_progress as EP
import ui.export as E
import ui.local_music as LM

SHOWN = []
EP.show_done = lambda parent, paths, preview=None, details="": SHOWN.append((list(map(str, paths)), details))
T.notice = lambda *a, **k: None
T.warn = lambda *a, **k: None
PL_NOTICES = []

# 1. no logo next to the sidebar button
top = M.TopBar()
assert not hasattr(top, "logo"), "logo still present"
assert top.menu_btn is not None
print("logo removed, menu button kept: OK")

# 2. video upscale at 2x, 3x and 4x: output size and the scale passed to the engine
class StubEngine:
    calls = []
    def upscale(self, frame, kind="realesrgan", scale=4, **k):
        StubEngine.calls.append(scale)
        return frame.resize((frame.width * scale, frame.height * scale))
import ai.engine as AE
AE.Engine = StubEngine
vup = T.VideoUpscalePage()
vup.need = lambda ids: True
T.ask = lambda *a, **k: True
vup.load("/tmp/vt/ball.mp4")
for scale, index in ((2, 0), (3, 1), (4, 2)):
    vup.scale_box.setCurrentIndex(index)
    assert vup.scale_box.currentData() == scale
    StubEngine.calls.clear()
    for old in pathlib.Path("/tmp/vt").glob("ball_x4*.mp4"):
        old.unlink()
    vup.run_video()
    import time
    t0 = time.time()
    while time.time() - t0 < 120 and vup.thread and vup.thread.isRunning():
        app.processEvents()
        time.sleep(0.05)
    for _ in range(40):
        app.processEvents()
    out = vup._dst
    from ai import video as V
    info = V.probe(out)
    assert StubEngine.calls and set(StubEngine.calls) == {scale}, StubEngine.calls
    assert (info.width, info.height) == (320 * scale, 240 * scale), (info.width, info.height)
    print(f"upscale {scale}x: engine called with scale {scale}, output {info.width}x{info.height}")
    out.unlink()

# 3. export screens: progress then finished (the finished screen receives the file and details)
assert SHOWN, "no finished screen was shown"
print("finished screen shown after export:", SHOWN[-1][1])

# 4. local music: found by scan, linked (not copied), and deleting keeps the original
lib = core.Library(TMP / "lib")
music = TMP / "Music"; music.mkdir()
for f in pathlib.Path("/tmp/music_src/Downloads").glob("*.mp3"):
    shutil.copy(f, music / f.name)
found = LM.scan([music])
assert len(found) == 2, found
assert len(LM.new_only(found, lib)) == 2
LM.default_roots = lambda: [music]
PL.notice = lambda parent, text, *a, **k: PL_NOTICES.append(text)
page = PL.PlaylistPage(lib)
class AcceptAll(PL.LocalMusicDialog):
    def exec(self): return QDialog.DialogCode.Accepted
PL.LocalMusicDialog = AcceptAll
page.find_local_music()
linked = [t for t in lib.tracks if t.path.startswith(str(music))]
assert len(linked) == 2, [t.path for t in lib.tracks]
assert {t.title for t in linked} == {"First Song", "Second Tune"}, {t.title for t in linked}
assert {t.artist for t in linked} == {"Artist One", "Band Two"}
print("linked tracks:", sorted(f"{t.artist} - {t.title}" for t in linked))
assert LM.new_only(found, lib) == [], "linked files shown again"
assert PL_NOTICES and "2" in PL_NOTICES[-1], PL_NOTICES
lib.delete_track(linked[0])
assert (music / (pathlib.Path(linked[0].path).name)).exists(), "original deleted!"
print("delete keeps the original file: OK")

# 5. screens render (saved as images to inspect)
out = TMP / "shots"; out.mkdir()
dlg = PL.TrackDialog(None)
dlg.grab().save(str(out / "upload_dialog.png"))
prog = EP.ExportProgress(None, "Exporting video")
prog.set_progress(0.42, "Frame 42 / 100")
prog.grab().save(str(out / "export_progress.png"))
done = EP.ExportDone(None, [TMP / "ball_x4.mp4"], preview=Image.new("RGB", (320, 240), (30, 120, 200)),
                     details="640 × 480 · 25.00 fps · MP4")
done.grab().save(str(out / "export_done.png"))
local = PL.LocalMusicDialog(None, found)
local.grab().save(str(out / "local_music.png"))
shutil.copy(out / "upload_dialog.png", "/tmp/shot_upload.png")
shutil.copy(out / "export_progress.png", "/tmp/shot_progress.png")
shutil.copy(out / "export_done.png", "/tmp/shot_done.png")
shutil.copy(out / "local_music.png", "/tmp/shot_local.png")
print("screens rendered")
print("milestone 1 checks passed")
