"""Manual model upload: safetensors files are checked and filed; anything else is refused.
Files here are small synthetic files with the real safetensors layout (real SD weights need Hugging Face access).
Run: python dev/test_checkpoints.py"""
import sys, tempfile, pathlib, struct, json
sys.path.insert(0, ".")
import numpy as np
from safetensors.numpy import save_file
from ai import checkpoints as C

tmp = pathlib.Path(tempfile.mkdtemp())
models = tmp / "models"

def make(name, tensors):
    p = tmp / name
    save_file(tensors, str(p))
    return p

sd15 = make("v1-5.safetensors", {
    "model.diffusion_model.input_blocks.0.0.weight": np.zeros((32, 4, 3, 3), np.float16),
    "model.diffusion_model.out.2.weight": np.zeros((4, 32, 3, 3), np.float16)})
inpaint = make("sd15-inpaint.safetensors", {
    "model.diffusion_model.input_blocks.0.0.weight": np.zeros((32, 9, 3, 3), np.float16)})
sdxl = make("sdxl-base.safetensors", {
    "conditioner.embedders.1.model.token_embedding.weight": np.zeros((4, 4), np.float16),
    "model.diffusion_model.input_blocks.0.0.weight": np.zeros((32, 4, 3, 3), np.float16)})
lora = make("style-lora.safetensors", {
    "lora_unet_down_blocks_0_attn.lora_down.weight": np.zeros((4, 32), np.float32),
    "lora_unet_down_blocks_0_attn.lora_up.weight": np.zeros((32, 4), np.float32)})

path, info = C.install(sd15, models); assert info.kind == "sd15" and path.parent.name == "checkpoints", (info, path)
path, info = C.install(inpaint, models); assert info.kind == "sd15_inpaint", info
path, info = C.install(sdxl, models); assert info.kind == "sdxl", info
path, info = C.install(lora, models); assert info.kind == "lora" and path.parent.name == "loras", (info, path)
print("accepted and filed: SD 1.5, SD 1.5 inpainting, SDXL, LoRA")

# the same name again is kept, not overwritten
again, _ = C.install(sd15, models)
assert again.name == "v1-5-1.safetensors", again.name
print("duplicate names get a number: OK")

# refused: pickle checkpoints, other file types, damaged or cut-off files, unknown models
ckpt = tmp / "old.ckpt"; ckpt.write_bytes(b"not really a pickle")
for bad, why in ((ckpt, ".ckpt"), (tmp / "model.pt", "pt")):
    if not bad.exists():
        bad.write_bytes(b"x" * 64)
    try:
        C.install(bad, models); raise AssertionError(f"accepted {why}")
    except C.CheckpointError as e:
        print(f"refused {why}: {e}")

junk = tmp / "junk.safetensors"; junk.write_bytes(b"\xff" * 200)
try:
    C.install(junk, models); raise AssertionError("accepted junk")
except C.CheckpointError as e:
    print("refused damaged header:", e)

cut = tmp / "cut.safetensors"; cut.write_bytes(sd15.read_bytes()[:-500])
try:
    C.install(cut, models); raise AssertionError("accepted a cut-off file")
except C.CheckpointError as e:
    print("refused cut-off file:", e)

unknown = make("unknown.safetensors", {"encoder.weight": np.zeros((2, 2), np.float32)})
try:
    C.install(unknown, models); raise AssertionError("accepted unknown model")
except C.CheckpointError as e:
    print("refused unknown model:", e)

# nothing refused was copied into the models folder
names = sorted(p.name for p in models.rglob("*") if p.is_file())
assert not any(n.startswith(("old", "model", "junk", "cut", "unknown")) for n in names), names
print("installed files:", names)
print("checkpoint checks passed")

# .pth / .pt / .bin: refused with a reason when PyTorch is not installed (conversion is only checked with torch)
try:
    import torch  # noqa: F401
    print("torch present: pickle conversion path not exercised by this test")
except ImportError:
    pth = tmp / "custom.pth"; pth.write_bytes(b"\x80\x02}q\x00.")
    try:
        C.install(pth, models); raise AssertionError("accepted .pth without torch")
    except C.CheckpointError as e:
        print("refused .pth without PyTorch:", e)
