"""Text to image / image to image page with A1111 settings, LoRA and results (stub engine, offscreen).
Run: QT_QPA_PLATFORM=offscreen python dev/test_sd_page.py"""
import sys, tempfile, pathlib, time
sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp()); core.Settings.FILE = TMP / "s.json"
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QGuiApplication
app = QApplication([])
from PIL import Image
import ai.registry as R
import ui.tools as T
from ai.a1111 import parse_infotext

# a checkpoint and a LoRA in temporary model folders
R.CHECKPOINTS = TMP / "checkpoints"; R.CHECKPOINTS.mkdir()
R.LORAS = TMP / "loras"; R.LORAS.mkdir()
(R.CHECKPOINTS / "epicrealism.safetensors").write_bytes(b"x" * 64)
(R.LORAS / "detail-tweaker.safetensors").write_bytes(b"x" * 64)
(R.LORAS / "film-grain.safetensors").write_bytes(b"x" * 64)
R.installed_checkpoints = lambda: sorted(R.CHECKPOINTS.glob("*.safetensors"))

class Stub:
    seen = {}
    def generate(self, params, checkpoint, image=None, loras=(), progress=lambda p, m: None, cancelled=lambda: False):
        Stub.seen = {"params": params, "checkpoint": str(checkpoint), "image": image, "loras": [(pathlib.Path(p).stem, w) for p, w in loras]}
        out = []
        for n in range(params.batch_count):
            im = Image.new("RGB", (64, 64), (n * 40, 90, 160)); im.info["nk_seed"] = 1000 + n; out.append(im)
        return out
T.ENGINE = Stub()
notes = []
T.notice = lambda parent, text, *a, **k: notes.append(text)
T.warn = lambda parent, text, *a, **k: notes.append(text)
saved = {}
T.save_image = lambda parent, im, suggested="x.png", parameters=None: saved.update(im=im, parameters=parameters)

def wait(page):
    t0 = time.time()
    while time.time() - t0 < 60 and page.thread and page.thread.isRunning():
        app.processEvents(); time.sleep(0.02)
    for _ in range(20): app.processEvents()

page = T.SDPage(False)
assert page.ckpt.count() == 1 and page.ckpt.itemText(0) == "epicrealism"
# every A1111 control exists and starts at A1111-like defaults
assert page.steps.value() == 20 and page.cfg.value() == 7.0 and page.seed.value() == -1
assert page.sampler.count() == 14 and page.schedule.count() == 2
assert not page.adv.is_open(), "Advanced starts collapsed"
page.adv._flip(); assert page.adv.is_open()
print("controls: prompt, negative, steps, CFG, seed, size, sampler(14), schedule, clip skip, batch, hires, LoRA: OK")

page.prompt.setPlainText("a red fox, (detailed:1.2) <lora:detail-tweaker:0.7>")
page.negative.setPlainText("blurry, low quality")
page.sampler.setCurrentText("Euler a"); page.schedule.setCurrentText("Karras")
page.steps.setValue(28); page.cfg.setValue(6.5); page.seed.setValue(1234)
page.clip_skip.setValue(2); page.batch_count.setValue(2); page.batch_size.setValue(1)
page.width_sp.setValue(512); page.height_sp.setValue(768)
page.hires.setChecked(True); page.hires_scale.setValue(1.5)
page._add_lora_row("film-grain", 0.4)
page.run(); wait(page)
p = Stub.seen["params"]
assert (p.sampler, p.schedule, p.steps, p.cfg, p.seed, p.width, p.height, p.clip_skip, p.batch_count, p.hires, p.hires_scale) == \
       ("Euler a", "Karras", 28, 6.5, 1234, 512, 768, 2, 2, True, 1.5), p
assert p.negative == "blurry, low quality"
assert "<lora" not in p.prompt and "(detailed:1.2)" in p.prompt, p.prompt          # tag removed, weights kept for the engine
assert sorted(Stub.seen["loras"]) == [("detail-tweaker", 0.7), ("film-grain", 0.4)], Stub.seen["loras"]
assert Stub.seen["image"] is None and Stub.seen["checkpoint"].endswith("epicrealism.safetensors")
print("the engine receives the A1111 settings; LoRA row and <lora:> tag both arrive; the tag is removed from the prompt: OK")

assert len(page.results) == 2 and not page.pick.isHidden() and page.pick.count() == 2
page.pick.setCurrentIndex(1)
assert page.result is page.results[1]
page.save_current()
text = saved["parameters"]
back, model = parse_infotext(text)
assert back.seed == 1001 and back.sampler == "Euler a" and back.steps == 28 and model == "epicrealism"
assert "<lora:detail-tweaker:0.7>" in back.prompt, back.prompt                      # A1111 keeps the tags in the prompt text
print("batch of 2 shown with a picker; the saved image carries the A1111 text with its own seed (1001): OK")

# paste A1111 settings from the clipboard
QGuiApplication.clipboard().setText("a castle\nNegative prompt: lowres\nSteps: 33, Sampler: DDIM, CFG scale: 9, Seed: 77, Size: 640x384, Model: epicrealism, Clip skip: 2")
page.paste_settings()
assert (page.steps.value(), page.sampler.currentText(), page.cfg.value(), page.seed.value(), page.width_sp.value(), page.height_sp.value()) == (33, "DDIM", 9.0, 77, 640, 384)
assert page.prompt.toPlainText() == "a castle" and page.negative.toPlainText() == "lowres"
QGuiApplication.clipboard().setText("nothing here"); notes.clear(); page.paste_settings()
assert notes and "A1111" in notes[-1]
print("Paste A1111 settings fills the controls; clipboard without settings gives a message: OK")

# image to image
i2i = T.SDPage(True)
i2i.src = Image.new("RGB", (64, 64)); i2i.prompt.setPlainText("watercolor"); i2i.denoise.setValue(0.45)
i2i.run(); wait(i2i)
assert Stub.seen["image"] is not None and abs(Stub.seen["params"].denoise - 0.45) < 1e-6
print("image to image: source image and denoising strength reach the engine: OK")
print("sd page checks passed")
