"""Engine.generate end to end against strict stand-ins for torch, diffusers and compel (dev/stubs).
This checks Nebula Kit's own code paths: argument names, loading by performance mode, samplers, batches, clip skip,
prompt weights, image to image, hires fix, LoRA, cancel and error messages. It does NOT run a real model.
Run: python dev/test_engine_generate.py"""
import sys, json, tempfile, pathlib
sys.path.insert(0, "dev/stubs"); sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp()); core.Settings.FILE = TMP / "settings.json"
from PIL import Image
import diffusers, torch
from ai import engine as EN, performance as P, a1111
from ai.performance import Hardware
from ai.download import Cancelled

hw = Hardware(ram_gb=32, vram_gb=4)
P.hardware_now = lambda: hw
def mode(m): core.Settings.FILE.write_text(json.dumps({"performance": {"mode": m}}))
ck = TMP / "epicrealism.safetensors"; ck.write_bytes(b"x" * 1000)

def fresh():
    diffusers._Pipe.LOADS.clear()
    e = EN.Engine(); return e
def last(): return diffusers._Pipe.LOADS[-1]

# 1. defaults on a 4 GB GPU: loaded on the GPU in fp16 with memory saving, one 512x512 image
mode("auto"); e = fresh()
imgs = e.generate(a1111.GenParams(prompt="a fox", steps=4), ck)
pipe = last()
assert len(imgs) == 1 and imgs[0].size == (512, 512), imgs
assert pipe.dtype == "float16" and pipe.config_repo == "stable-diffusion-v1-5/stable-diffusion-v1-5" and pipe.path == str(ck)
assert ("to", "cuda") in pipe.log and ("attention_slicing",) in pipe.log and ("vae_slicing",) in pipe.log, pipe.log
print("default generation on a 4 GB GPU: fp16 on the GPU, attention and VAE slicing, 512x512 image: OK")

# 2. every A1111 sampler, both schedule types
for name in a1111.SAMPLERS:
    for sched in a1111.SCHEDULES:
        e = fresh(); e.generate(a1111.GenParams(prompt="x", steps=2, sampler=name, schedule=sched), ck)
        cls_name, opts = a1111.SAMPLERS[name]
        sch = last().scheduler
        assert type(sch).__name__ == cls_name, (name, type(sch).__name__)
        for k, v in opts.items():
            assert sch.opts.get(k) == v, (name, k)
print("all 14 samplers x 2 schedule types set the right scheduler: OK")

# 3. batches and seeds
e = fresh(); imgs = e.generate(a1111.GenParams(prompt="x", steps=2, seed=500, batch_count=3, batch_size=2), ck)
assert len(imgs) == 6 and [im.info["nk_seed"] for im in imgs] == [500, 500, 501, 501, 502, 502]
assert [c["seed"] for c in last().calls] == [500, 501, 502] and all(c["n"] == 2 for c in last().calls)
print("batch count 3 x batch size 2 = 6 images, seeds 500..502: OK")

# 4. clip skip (A1111 2 -> diffusers 1), CFG, negative prompt, size
e = fresh(); e.generate(a1111.GenParams(prompt="x", negative="blurry", cfg=9.5, clip_skip=2, width=640, height=384, steps=2), ck)
c = last().calls[0]
assert c["clip_skip"] == 1 and c["cfg"] == 9.5 and c["negative"] == "blurry" and c["size"] == (640, 384), c
e = fresh(); e.generate(a1111.GenParams(prompt="x", clip_skip=1, steps=2), ck)
assert last().calls[0]["clip_skip"] is None
print("clip skip, CFG scale, negative prompt, custom size reach the pipeline: OK")

# 5. prompt weights: compel when installed, removed when not
e = fresh(); e.generate(a1111.GenParams(prompt="a (red:1.3) fox", steps=2), ck)
c = last().calls[0]
assert c["prompt"] is None and c["embeds"] is not None and "(red)1.3" in c["embeds"][1], c
orig = EN.package_ok
EN.package_ok = lambda name: False if name == "compel" else orig(name)
e = fresh(); e.generate(a1111.GenParams(prompt="a (red:1.3) fox", steps=2), ck)
c = last().calls[0]
assert c["embeds"] is None and c["prompt"] == "a red fox", c
EN.package_ok = orig
print("prompt weights: sent through compel when installed, plain text otherwise: OK")

# 6. image to image
e = fresh(); src = Image.new("RGB", (300, 200))
imgs = e.generate(a1111.GenParams(prompt="paint", steps=10, denoise=0.5), ck, image=src)
c = last().calls[0]
assert c["kind"] == "img2img" and c["strength"] == 0.5 and imgs[0].size[0] % 8 == 0 and imgs[0].size[1] % 8 == 0, (c, imgs[0].size)
print("image to image: source size kept (multiples of 8), strength passed: OK")

# 7. hires fix
e = fresh(); imgs = e.generate(a1111.GenParams(prompt="x", steps=4, hires=True, hires_scale=1.5, hires_denoise=0.4, width=512, height=512), ck)
assert imgs[0].size == (768, 768), imgs[0].size
print("hires fix enlarges 512 -> 768 and re-runs image to image: OK")

# 8. LoRA
lora = TMP / "detail.safetensors"; lora.write_bytes(b"x")
e = fresh(); e.generate(a1111.GenParams(prompt="x", steps=2), ck, loras=[(str(lora), 0.7)])
assert last().loras == [(str(TMP), "detail.safetensors", "lora0")] and last().adapters == (["lora0"], [0.7]), last().loras
print("LoRA loaded by folder and file name with its weight: OK")

# 9. cancel
e = fresh()
try:
    e.generate(a1111.GenParams(prompt="x", steps=5), ck, cancelled=lambda: True); raise AssertionError("not cancelled")
except Cancelled:
    print("cancel stops generation: OK")

# 10. performance modes decide how the pipeline is loaded
mode("low"); e = fresh(); e.generate(a1111.GenParams(prompt="x", steps=2), ck)
p = last()
assert p.dtype == "float32" and ("to", "cpu") in p.log and ("to", "cuda") not in p.log, p.log
print("mode Low: fp32 on the CPU: OK")
hw = Hardware(ram_gb=32, vram_gb=16); P.hardware_now = lambda: hw
mode("mid"); e = fresh()
e.generate(a1111.GenParams(prompt="x", steps=2), ck); p = last()
assert ("model_offload",) in p.log and not any(x[0] == "to" for x in p.log), p.log
mode("ultra_gpu"); e = fresh(); e.generate(a1111.GenParams(prompt="x", steps=2), ck); p = last()
assert ("to", "cuda") in p.log and ("attention_slicing",) not in p.log, p.log                  # 16 GB: no slicing needed
print("mode Mid: model offload; Ultra GPU on 16 GB: straight to the GPU without slicing: OK")
hw = Hardware(ram_gb=32, vram_gb=4); P.hardware_now = lambda: hw
mode("ultra_gpu"); e = fresh()
big = TMP / "sdxl_base.safetensors"; big.write_bytes(b"x")
try:
    e.generate(a1111.GenParams(prompt="x", steps=2), big); raise AssertionError("SDXL accepted on 4 GB Ultra GPU")
except EN.AIUnavailable as exc:
    assert "VRAM" in str(exc)
    print("SDXL on 4 GB with Ultra GPU is refused with the reason: OK")

# 11. errors are readable
mode("auto")
def boom(exc):
    e = fresh(); orig_call = diffusers.StableDiffusionPipeline.__call__
    def bad(self, *a, **k): raise exc
    diffusers.StableDiffusionPipeline.__call__ = bad
    try:
        e.generate(a1111.GenParams(prompt="x", steps=2), ck)
    except EN.AIUnavailable as err:
        return str(err)
    finally:
        diffusers.StableDiffusionPipeline.__call__ = orig_call
    raise AssertionError("no error")
assert "Not enough GPU memory" in boom(torch.OutOfMemoryError("CUDA out of memory. Tried to allocate 2.00 GiB"))
assert "pip install" in boom(ImportError("cannot import name 'cached_download' from 'huggingface_hub'"))
assert "configuration could not be downloaded" in boom(OSError("We couldn't connect to 'https://huggingface.co'"))
assert "does not match" in boom(RuntimeError("Error(s) in loading state_dict: size mismatch for conv_in.weight"))
print("out of memory, mismatched packages, no internet and wrong model type give plain messages: OK")
print("engine generate checks passed")
