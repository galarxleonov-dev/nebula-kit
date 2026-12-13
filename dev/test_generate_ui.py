"""The Generate button on the real page, driving the real Engine (against dev/stubs). Run:
QT_QPA_PLATFORM=offscreen python dev/test_generate_ui.py"""
import sys, json, tempfile, pathlib, time
sys.path.insert(0, "dev/stubs"); sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp()); core.Settings.FILE = TMP / "settings.json"
from PySide6.QtWidgets import QApplication
app = QApplication([])
from PIL import Image
import ai.registry as R, ai.performance as P
from ai.performance import Hardware
import ui.tools as T
P.hardware_now = lambda: Hardware(ram_gb=32, vram_gb=4)
R.CHECKPOINTS = TMP / "ck"; R.CHECKPOINTS.mkdir()
(R.CHECKPOINTS / "epicrealism.safetensors").write_bytes(b"x" * 1000)
R.installed_checkpoints = lambda: sorted(R.CHECKPOINTS.glob("*.safetensors"))
msgs, saved = [], {}
T.notice = lambda p, text, *a, **k: msgs.append(text)
T.warn = lambda p, text, *a, **k: msgs.append(text)
T.save_image = lambda parent, im, suggested="x.png", parameters=None: saved.update(im=im, parameters=parameters)

def wait(page):
    t0 = time.time()
    while time.time() - t0 < 60 and page.thread and page.thread.isRunning():
        app.processEvents(); time.sleep(0.02)
    for _ in range(30): app.processEvents()

page = T.SDPage(False)
page.prompt.setPlainText("a red fox in a forest, (detailed:1.2)")
page.steps.setValue(6); page.batch_count.setValue(2)
page.run_btn.click(); wait(page)
assert len(page.results) == 2 and all(isinstance(r, Image.Image) for r in page.results), (page.results, msgs)
assert page.result is page.results[0] and not page.pick.isHidden() and page.save_btn.isEnabled()
assert page.status.styleSheet() == "" , page.status.text()
page.save_current()
assert "Steps: 6" in saved["parameters"] and "Seed:" in saved["parameters"]
print("Generate button -> 2 images shown, picker visible, Save enabled, A1111 text ready: OK")

# an error reaches the user as a plain message, and the button works again
import diffusers
orig = diffusers.StableDiffusionPipeline.__call__
def bad(self, *a, **k): raise RuntimeError("CUDA out of memory")
diffusers.StableDiffusionPipeline.__call__ = bad
msgs.clear(); T.ENGINE._cache.clear()
page.run_btn.click(); wait(page)
diffusers.StableDiffusionPipeline.__call__ = orig
assert msgs and "Not enough GPU memory" in msgs[-1], msgs
assert page.run_btn.isEnabled()
print("out of memory: the user sees a plain message and can try again:", msgs[-1][:60], "…")

i2i = T.SDPage(True)
i2i.src = Image.new("RGB", (120, 90), (10, 80, 120)); i2i.prompt.setPlainText("oil painting"); i2i.steps.setValue(8)
i2i.run_btn.click(); wait(i2i)
assert i2i.results and i2i.results[0].size == (120 // 8 * 8, 88), i2i.results[0].size
print("Image to image through the button: result", i2i.results[0].size, ": OK")
print("generate ui checks passed")
