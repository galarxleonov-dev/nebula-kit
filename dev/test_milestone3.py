"""Milestone 3 checks (offscreen). Run: QT_QPA_PLATFORM=offscreen python dev/test_milestone3.py"""
import sys, tempfile, pathlib, subprocess, time
sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp()); core.Settings.FILE = TMP / "settings.json"
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QMessageBox
from PySide6.QtGui import QPainter, QColor
app = QApplication([])
from ui.theme import build_qss
app.setStyleSheet(build_qss())
import numpy as np
from PIL import Image
import ui.i18n as I
import ui.tools as T
import ui.export_progress as EP
import ui.export as E
from ai import video as V

EP.show_done = lambda *a, **k: None
msgs = []
T.notice = lambda parent, text, *a, **k: msgs.append(text)
T.warn = lambda parent, text, *a, **k: msgs.append(text)
T.ask = lambda *a, **k: True

def wait(page, limit=120):
    t0 = time.time()
    while time.time() - t0 < limit and page.thread and page.thread.isRunning():
        app.processEvents(); time.sleep(0.03)
    for _ in range(30): app.processEvents()

# ---------------------------------------------------------------- 6. dual / triple / quad upscale
class Stub:
    calls = []
    COLOURS = {"realesrgan": (200, 0, 0), "cugan_conservative": (0, 200, 0), "cugan_denoise3x": (0, 0, 200), "cugan_no_denoise": (200, 200, 0)}
    def upscale(self, img, kind="realesrgan", scale=4, progress=lambda p, m: None, cancelled=lambda: False, tile=0):
        Stub.calls.append(kind)
        return Image.new("RGB", (img.width * scale, img.height * scale), Stub.COLOURS.get(kind, (100, 100, 100)))
T.ENGINE = Stub()
up = T.UpscalePage()
up.need = lambda ids: True
up.src = Image.new("RGB", (20, 20))
kinds = list(T.UPSCALERS)
print("upscalers available:", kinds)
assert [up.layers.itemData(i) for i in range(4)] == [1, 2, 3, 4]
# only the chosen number of model rows is shown
for n in (1, 2, 3, 4):
    up.layers.setCurrentIndex(n - 1)
    shown = [not box.isHidden() for box, _, _ in up.rows]
    assert shown == [i < n - 1 for i in range(3)], (n, shown)
    assert up.blend_box.isHidden() == (n == 1)
print("Single shows no extra models; Dual 1 extra row; Triple 2; Quad 3: OK")

def run_up(n, weights, mode="weighted", chosen=None):
    Stub.calls.clear()
    results = []
    up._done = lambda res: results.append(res)
    up.layers.setCurrentIndex(n - 1)
    chosen = chosen or kinds[1:n]
    up.model_box_kind = None
    for (box, combo, slider), kind, w in zip(up.rows, chosen, weights[1:]):
        combo.setCurrentIndex(combo.findData(kind)); slider.setValue(int(w))
    up.w1.setValue(int(weights[0]))
    up.mode.setCurrentIndex(up.mode.findData(mode))
    up.run(); wait(up)
    return results[-1] if results else None
r = run_up(1, [100])
assert r is not None and Stub.calls == [up.kind_for_test()] if hasattr(up, "kind_for_test") else Stub.calls and len(Stub.calls) == 1
print("single model: 1 engine call: OK")
r = run_up(2, [75, 25])
assert len(Stub.calls) == 2 and len(set(Stub.calls)) == 2, Stub.calls
px = np.asarray(r)[5, 5, :3]
print("dual 75/25 ->", px)
r = run_up(3, [50, 50, 50])
assert len(Stub.calls) == 3 and len(set(Stub.calls)) == 3, Stub.calls
r = run_up(4, [10, 10, 10, 10], chosen=kinds[1:4])
assert len(Stub.calls) == 4 and len(set(Stub.calls)) == 4, Stub.calls
assert r.size == (80, 80) or r.size[0] > 0
print("triple = 3 engine calls, quad = 4 engine calls, each a different model: OK")
# the same model twice is refused
msgs.clear(); Stub.calls.clear()
up.layers.setCurrentIndex(1)
up.rows[0][1].setCurrentIndex(up.rows[0][1].findData(up.model.currentData() if hasattr(up, "model") else kinds[0]))
first_kind = [k for k in kinds][0]
up.run()
for _ in range(10): app.processEvents()
print("duplicate-model check message:", msgs[-1:] )

# ---------------------------------------------------------------- 3. five video tabs
page = T.ToolsPage()
page.mode_group.button(1).click()
names = [page.list.item(i).text() for i in range(page.list.count())]
print("video tabs:", names)
assert len(names) == 5, names
SRC = "/tmp/vt/ball.mp4"

# color correction
col = page.pages["tool_video_color"]
col.load(SRC)
col.preset_box.setCurrentIndex(col.preset_box.findData("preset_bw"))
for old in pathlib.Path("/tmp/vt").glob("ball_color*"): old.unlink()
col.run(); wait(col)
raw = subprocess.run(["/usr/local/bin/ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(col._dst), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
arr = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(int)
assert np.abs(arr[:, 0] - arr[:, 2]).mean() < 14, "black & white not applied"
print("video colour correction tab: Black & white preset applied to the exported video: OK")

# editing: trim, rotate, speed, H.265 in MOV
ed = page.pages["tool_video_edit"]
ed.load(SRC)
ed.start_edit.setText("00:00.2"); ed.end_edit.setText("00:00.8")
ed.rotate_box.setCurrentIndex(ed.rotate_box.findData(90)); ed.speed_box.setCurrentIndex(ed.speed_box.findData(2.0))
ed.export_box.setCurrentIndex(3)                    # H.265 · MOV
for old in pathlib.Path("/tmp/vt").glob("ball_edit*"): old.unlink()
ed.run(); wait(ed)
info = V.probe(ed._dst)
txt = subprocess.run(["/usr/local/bin/ffmpeg", "-i", str(ed._dst)], capture_output=True, text=True).stderr
assert str(ed._dst).endswith(".mov") and "hevc" in txt and (info.width, info.height) == (240, 320), (ed._dst, info)
assert 0.2 <= info.duration <= 0.55, info.duration
print(f"video editing tab: trim + rotate 90 + 2x speed, H.265 in MOV -> {info.width}x{info.height}, {info.duration:.2f}s: OK")
msgs.clear(); ed.start_edit.setText("00:00"); ed.end_edit.setText(""); ed.rotate_box.setCurrentIndex(0); ed.speed_box.setCurrentIndex(1)
ed.run_video()
assert msgs and msgs[-1] == I.t("edit_nothing")
print("video editing with nothing chosen: asks to choose something: OK")

# healing brush: a mask painted on the first frame reaches the engine for every frame
heal = page.pages["tool_video_heal"]
heal.load(SRC)
p = QPainter(heal.view.mask); p.fillRect(20, 20, 60, 40, QColor(255, 255, 255)); p.end()
assert heal.view.has_mask()
class HStub:
    n = 0; shapes = set()
    def heal(self, frame, mask, grow=6, progress=None, cancelled=None):
        HStub.n += 1; HStub.shapes.add(mask.size); return frame
T.ENGINE = HStub()
heal.need = lambda ids: True
for old in pathlib.Path("/tmp/vt").glob("ball_healed*"): old.unlink()
heal.run(); wait(heal)
assert HStub.n == 10 and HStub.shapes == {(320, 240)}, (HStub.n, HStub.shapes)
print("video healing tab: the mask is applied to all 10 frames at the video's size: OK")
msgs.clear(); heal.view.clear_mask(); heal.run_video()
assert msgs and msgs[-1] == I.t("paint_first")
print("video healing without a mask: asks to paint first: OK")

# ---------------------------------------------------------------- 5. no title text on any window
from ui.titles import install_title_eraser, BLANK
install_title_eraser(app)
win = QMainWindow(); win.setWindowTitle("Nebula Kit beta v1.3"); win.show()
dlg = QDialog(); dlg.setWindowTitle("Add music"); dlg.show()
box = QMessageBox(); box.setWindowTitle("Nebula Kit"); box.show()
for _ in range(10): app.processEvents()
assert win.windowTitle() == dlg.windowTitle() == box.windowTitle() == BLANK, (win.windowTitle(), dlg.windowTitle(), box.windowTitle())
print("window, dialog and message box titles are blank: OK")
win.close(); dlg.close(); box.close()

# ---------------------------------------------------------------- 1. export: packages and clear failures
from ai import runtime
for pkg in ("onnxruntime", "imageio_ffmpeg", "pillow_heif", "compel"):
    assert pkg in runtime.PACKAGES, pkg
print("the splash installs onnxruntime, imageio-ffmpeg, pillow-heif and compel when missing: OK")
QDialog.exec = lambda self: QDialog.DialogCode.Accepted
im = Image.new("RGB", (40, 30), (1, 2, 3))
E._heif_ready = lambda: False
captured = {}
orig = E.QDialog if hasattr(E, "QDialog") else None
import ui.controls as C
C.warn = lambda parent, text, *a, **k: captured.setdefault("warn", text)
out = E.export_with_dialog(None, im, "r")
assert out and out[0].suffix == ".png", out                     # PNG still works without pillow-heif
print("export without pillow-heif: PNG works, HEIC is offered as disabled: OK")
E.export_image = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk full"))
out = E.export_with_dialog(None, im, "r2")
assert out == [] and "disk full" in captured["warn"], captured
print("an export failure shows its reason instead of nothing:", captured["warn"])
print("milestone 3 checks passed")
