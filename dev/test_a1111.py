"""A1111 settings, prompt weights, LoRA tags and the 'parameters' text. No PyTorch needed.
Run: python dev/test_a1111.py"""
import sys, tempfile, pathlib
sys.path.insert(0, ".")
from ai.a1111 import (GenParams, SAMPLERS, parse_weights, to_compel, strip_weights, has_weights, extract_loras,
                      infotext, parse_infotext, lora_tag)

# prompt weights: the A1111 syntax
assert parse_weights("a (red:1.3) cat") == [["a ", 1.0], ["red", 1.3], [" cat", 1.0]]
assert parse_weights("(word)") == [["word", 1.1]]
assert parse_weights("((word))") == [["word", 1.21]]
assert parse_weights("[word]") == [["word", 0.9091]]
assert parse_weights(r"a \(literal\) bracket") == [["a (literal) bracket", 1.0]]
assert parse_weights("plain text") == [["plain text", 1.0]]
assert to_compel("a (red:1.3) cat") == "a (red)1.3 cat"
assert strip_weights("a (red:1.3) cat, [blurry]") == "a red cat, blurry"
assert has_weights("(x:1.2)") and not has_weights("x")
assert to_compel("masterpiece, (best quality:1.4)") == "masterpiece, (best quality)1.4"
print("prompt weights: OK")

# samplers: every A1111 name has a diffusers scheduler class
expected = ["Euler a", "Euler", "LMS", "Heun", "DPM2", "DPM2 a", "DPM++ 2S a", "DPM++ 2M", "DPM++ SDE",
            "DPM++ 2M Karras", "DPM++ SDE Karras", "DDIM", "PLMS", "UniPC"]
assert list(SAMPLERS) == expected
assert SAMPLERS["DPM++ 2M Karras"][1]["use_karras_sigmas"] is True
print("samplers:", len(SAMPLERS), "A1111 names mapped: OK")

# validation
p = GenParams(prompt="x", width=517, height=1000, steps=500, cfg=99, clip_skip=0, batch_size=99).validate()
assert (p.width, p.height) == (512, 1000) and p.steps == 150 and p.cfg == 30.0 and p.clip_skip == 1 and p.batch_size == 8, p
for bad in (dict(sampler="Nope"), dict(schedule="Nope")):
    try:
        GenParams(**bad).validate(); raise AssertionError(bad)
    except ValueError:
        pass
print("validation: sizes rounded to multiples of 8, ranges enforced, bad names refused: OK")

# LoRA tags
d = pathlib.Path(tempfile.mkdtemp())
(d / "Detail-Tweaker.safetensors").write_bytes(b"x")
clean, found, missing = extract_loras("a cat <lora:detail-tweaker:0.8>, <lora:ghost:1>, sharp", d)
assert clean == "a cat, sharp", clean
assert [(f[0].name, f[1]) for f in found] == [("Detail-Tweaker.safetensors", 0.8)] and missing == ["ghost"]
assert lora_tag("x", 0.8) == "<lora:x:0.8>"
print("LoRA tags found by file name, missing ones reported: OK")

# the A1111 'parameters' text round trip, and in a real PNG file
orig = GenParams(prompt="a red fox, (detailed:1.2)", negative="blurry, low quality", sampler="Euler a", schedule="Karras",
                 steps=28, cfg=6.5, seed=1234, width=512, height=768, clip_skip=2)
text = infotext(orig, "epicrealism")
assert text.startswith("a red fox") and "Negative prompt: blurry, low quality" in text
assert "Steps: 28, Sampler: Euler a, Schedule type: Karras, CFG scale: 6.5, Seed: 1234, Size: 512x768, Model: epicrealism, Clip skip: 2" in text
back, model = parse_infotext(text)
assert back == orig and model == "epicrealism", (back, model)
from PIL import Image
from PIL.PngImagePlugin import PngInfo
meta = PngInfo(); meta.add_text("parameters", text)
Image.new("RGB", (8, 8)).save(d / "t.png", pnginfo=meta)
assert Image.open(d / "t.png").text["parameters"] == text
real_a1111 = ("masterpiece, cat\nNegative prompt: bad hands\nSteps: 20, Sampler: DPM++ 2M Karras, CFG scale: 7, Seed: 5, "
              "Size: 640x640, Model hash: 1a2b3c, Model: dreamshaper, Clip skip: 2")
q, m = parse_infotext(real_a1111)
assert (q.steps, q.sampler, q.cfg, q.seed, q.width, q.clip_skip, q.negative) == (20, "DPM++ 2M Karras", 7.0, 5, 640, 2, "bad hands") and m == "dreamshaper"
print("A1111 parameters text: written, saved in a PNG, read back; real A1111 text parsed: OK")
print("a1111 checks passed")
