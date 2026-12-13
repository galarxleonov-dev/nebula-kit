"""Video/image switch and the video tools, on the real Qt pages (offscreen).
Background removal runs with real U2-Net Light weights. Video upscaling needs Real-ESRGAN (PyTorch), so here it
only checks that it refuses cleanly when the model is not installed.
Run: QT_QPA_PLATFORM=offscreen python dev/test_video_tools.py"""
import sys, time, tempfile, pathlib, subprocess, shutil
sys.path.insert(0, ".")
import core
core.Settings.FILE = pathlib.Path(tempfile.mkdtemp()) / "settings.json"
from PySide6.QtWidgets import QApplication
app = QApplication([])
import numpy as np
import ai.registry as R
import ai.bgremove as BG
import ui.tools as T
import ui.export_progress as _EP
_EP.show_done = lambda *a, **k: None   # the finished screen is modal; the test checks the file instead
# modal dialogs would block the test forever; record them instead
WARNINGS = []
T.warn = lambda parent, text, *a, **k: WARNINGS.append(text)
T.notice = lambda parent, text, *a, **k: None
T.ask = lambda parent, text, *a, **k: True
from ai import video as V

# the real background model (u2netp) is installed in the models folder
BG.model_file("u2netp").parent.mkdir(parents=True, exist_ok=True)
shutil.copy("/tmp/models/u2netp.onnx", BG.model_file("u2netp"))
core.Settings().set("models", {"bg_remove": "u2netp"})

page = T.ToolsPage()
page.mode_group.button(0).click()
image_names = [page.list.item(i).text() for i in range(page.list.count())]
page.mode_group.button(1).click()
video_names = [page.list.item(i).text() for i in range(page.list.count())]
print("image tools:", image_names)
print("video tools:", video_names)
assert len(video_names) == 5 and len(image_names) == len(T.IMAGE_TOOLS)
assert not page.mode_group.button(1).isHidden()

# background removal on video, real weights
vbg = page.pages["tool_video_bg"]
vbg.load("/tmp/vt/ball.mp4")
assert vbg.info.has_audio and vbg.info.width == 320
vbg.model_box.setCurrentIndex(vbg.model_box.findData("u2netp"))
vbg.run()
deadline = time.time() + 180
while time.time() < deadline and vbg.thread and vbg.thread.isRunning():
    app.processEvents(); time.sleep(0.05)
for _ in range(20):
    app.processEvents(); time.sleep(0.02)
out = pathlib.Path("/tmp/vt/ball_nobg.webm")
assert out.exists() or pathlib.Path("/tmp/vt/ball_nobg-1.webm").exists(), "no output written"
out = out if out.exists() else pathlib.Path("/tmp/vt/ball_nobg-1.webm")
info = V.probe(out)
raw = subprocess.run(["/usr/local/bin/ffmpeg", "-hide_banner", "-loglevel", "error", "-c:v", "libvpx-vp9", "-i", str(out),
                      "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout
alpha = np.frombuffer(raw, np.uint8).reshape(info.height, info.width, 4)[..., 3]
assert alpha[:30, :30].mean() < 20 and alpha[100:140, 100:120].mean() > 150
print("video background removal through the page: output", out.name, "alpha OK, audio", info.has_audio)

# video upscale without its model: refuses cleanly, writes nothing
vup = page.pages["tool_video_upscale"]
vup.load("/tmp/vt/ball.mp4")
before = set(pathlib.Path("/tmp/vt").glob("*_x4*"))
vup.run_video()
assert WARNINGS, "expected a missing-model warning"
assert set(pathlib.Path("/tmp/vt").glob("*_x4*")) == before, "upscale wrote a file without its model"
print("video upscale refuses without its model: OK")

# the image tools still open on image mode
page.mode_group.button(0).click()
page.list.setCurrentRow(0)
assert page.stack.currentWidget() is page.pages[T.IMAGE_TOOLS[0][1]]
print("image mode still works: OK")
print("video tool checks passed")
