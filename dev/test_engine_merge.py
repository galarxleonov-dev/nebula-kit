"""Checks the engine parts merged from Image Studio: inpaint, selection by words (input checks), OOM retry for upscale,
SDXL detection from the safetensors header. Uses the strict stand-ins in dev/stubs. It does NOT run a real model.
Run: python dev/test_engine_merge.py"""
import sys, json, struct, tempfile, pathlib
sys.path.insert(0, "dev/stubs"); sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp()); core.Settings.FILE = TMP / "settings.json"
from PIL import Image
import diffusers, torch
from ai import engine as EN, performance as P
from ai.performance import Hardware
from ai.download import Cancelled

P.hardware_now = lambda: Hardware(ram_gb=32, vram_gb=8)
core.Settings.FILE.write_text(json.dumps({"performance": {"mode": "auto"}}))
ck = TMP / "model.safetensors"; ck.write_bytes(b"x" * 1000)

class Inpaint(diffusers._Pipe):
    @classmethod
    def from_pipe(cls, base, torch_dtype=None):
        p = cls(); p.dtype = torch_dtype; return p
    def __call__(self, prompt=None, image=None, mask_image=None, width=None, height=None, strength=1.0,
                 num_inference_steps=50, guidance_scale=7.5, negative_prompt=None, generator=None,
                 callback_on_step_end=None):
        assert image.size == mask_image.size == (width, height) and width % 8 == 0 and height % 8 == 0
        steps = max(1, int(num_inference_steps * strength))
        return self._run(steps, width, height, 1, generator, callback_on_step_end, "inpaint", prompt=prompt,
                         negative=negative_prompt, cfg=guidance_scale, strength=strength, image=image)
diffusers.AutoPipelineForInpainting = Inpaint
diffusers._Pipe.dtype = "float16"

def fails(fn, text):
    try: fn()
    except EN.AIUnavailable as e:
        assert text in str(e), str(e); return
    raise AssertionError("expected AIUnavailable: " + text)

e = EN.Engine()
src = Image.new("RGB", (1000, 800), (200, 10, 10))
mask = Image.new("L", src.size, 0); mask.paste(255, (400, 300, 500, 380))

# 1. only-masked inpaint: area enlarged to 512 class, outside pixels untouched, seed kept
out = e.inpaint(ck, src, mask, "a hat", seed=7, steps=10)
assert out.size == src.size and out.info["nk_seed"] == 7
assert out.getpixel((10, 10)) == (200, 10, 10) and out.getpixel((990, 790)) == (200, 10, 10)
assert out.getpixel((450, 340)) != (200, 10, 10)
call = diffusers._Pipe.LOADS[-1]
print("inpaint (painted area only): result same size, outside untouched, painted area changed: OK")

# 2. whole-picture inpaint is limited to 768 px
seen = []
orig = Inpaint.__call__
Inpaint.__call__ = lambda self, **k: (seen.append((k["width"], k["height"])), orig(self, **k))[1]
e.inpaint(ck, src, mask, "x", only_masked=False, steps=4)
assert max(seen[-1]) <= 768 and seen[-1][0] % 8 == 0, seen
Inpaint.__call__ = orig
print("inpaint (whole picture): working size", seen[-1], "<= 768: OK")

# 3. input checks and cancel
fails(lambda: e.inpaint(ck, src, Image.new("L", src.size, 0), "x"), "mask is empty")
fails(lambda: e.inpaint(ck, src, mask, "x", steps=1, strength=0.1), "steps x strength")
try: e.inpaint(ck, src, mask, "x", cancelled=lambda: True); raise AssertionError("not cancelled")
except Cancelled: pass
print("empty mask, too low steps x strength, cancel: OK")

# 4. dedicated 9-channel inpainting checkpoint is refused with a reason
def write_st(path, tensors):
    head = json.dumps(tensors).encode()
    path.write_bytes(struct.pack("<Q", len(head)) + head + b"\0" * 64)
inp = TMP / "sd15-inpainting.safetensors"
write_st(inp, {"model.diffusion_model.input_blocks.0.0.weight": {"dtype": "F16", "shape": [320, 9, 3, 3], "data_offsets": [0, 8]},
               "cond_stage_model.x": {"dtype": "F16", "shape": [1], "data_offsets": [8, 16]}})
fails(lambda: e.inpaint(inp, src, mask, "x"), "dedicated inpainting")
print("9-channel inpainting checkpoint refused: OK")

# 5. SDXL detection from the header, name and size ignored
xl = TMP / "plain.safetensors"
write_st(xl, {"conditioner.embedders.1.model.x": {"dtype": "F16", "shape": [1], "data_offsets": [0, 8]}})
sd = TMP / "my-xl-look.safetensors"
write_st(sd, {"cond_stage_model.x": {"dtype": "F16", "shape": [1], "data_offsets": [0, 8]}})
assert EN._is_sdxl(xl) is True and EN._is_sdxl(sd) is False
assert EN._is_sdxl(TMP / "model.safetensors") is False and EN._is_sdxl(ck) is False
big = TMP / "sdxl_base.safetensors"; big.write_bytes(b"x"); assert EN._is_sdxl(big) is True      # unreadable header: name rule
print("SDXL detected from header; name rule only as fallback: OK")

# 6. select by words: empty text
fails(lambda: e.auto_mask(src, "  "), "what to select")
print("auto_mask input check: OK")

# 7. upscale retries with smaller tiles on out-of-memory
tiles = []
def fake(img, kind, scale, progress, cancelled, tile):
    tiles.append(tile)
    if len(tiles) < 3: raise torch.OutOfMemoryError("CUDA out of memory")
    return "ok"
e._upscale = fake
assert e.upscale(src) == "ok" and tiles == [0, 256, 128], tiles
tiles.clear()
def always(img, kind, scale, progress, cancelled, tile):
    tiles.append(tile); raise torch.OutOfMemoryError("CUDA out of memory")
e._upscale = always
try: e.upscale(src, tile=256); raise AssertionError
except RuntimeError: assert tiles == [256, 128, 64], tiles
e._upscale = lambda *a: (_ for _ in ()).throw(RuntimeError("other"))
try: e.upscale(src); raise AssertionError
except RuntimeError as x: assert str(x) == "other"
print("upscale: tile 512 -> 256 -> 128 on out-of-memory, stops at 64, other errors pass through: OK")
print("engine merge checks passed")
