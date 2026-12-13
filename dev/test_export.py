"""Image export (several formats at once) and video export (H.264 / H.265 in MP4 or MOV, transparent WebM / ProRes).
Run: python dev/test_export.py  (needs ffmpeg; HEIC needs pillow-heif)"""
import sys, tempfile, pathlib, subprocess, re
sys.path.insert(0, ".")
from PIL import Image
from ui import export as E
from ai import video as V

tmp = pathlib.Path(tempfile.mkdtemp())
im = Image.new("RGBA", (64, 40), (200, 80, 30, 255))
paths = E.export_image(im, tmp, "result", ["jpeg", "png", "webp", "heic", "tiff", "bmp"])
for p in paths:
    back = Image.open(p)
    assert back.size == (64, 40), (p, back.size)
    print(f"wrote {p.name:12s} {back.format}")
assert {p.suffix for p in paths} == {".jpg", ".png", ".webp", ".heic", ".tif", ".bmp"}

# JPEG has no transparency: transparent pixels become white, not black
alpha = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
j = E.export_image(alpha, tmp, "clear", ["jpeg"])[0]
assert Image.open(j).convert("RGB").getpixel((4, 4)) == (255, 255, 255)
print("transparent to white for JPEG: OK")

# a second export does not overwrite the first
again = E.export_image(im, tmp, "result", ["png"])[0]
assert again.name == "result-1.png", again.name
print("names do not overwrite: OK")

try:
    E.export_image(im, tmp, "x", [])
    raise AssertionError("empty format list accepted")
except E.ExportError:
    print("refuses an empty format list: OK")

# ---- video: every export choice writes a file with the right codec and container
src = "/tmp/vt/ball.mp4"
for label, (container, codec) in V.VIDEO_EXPORTS.items():
    out = tmp / f"clip_{codec}.{container}"
    V.process(src, out, frame_fn=lambda f: f, container=container, codec=codec)
    text = subprocess.run(["/usr/local/bin/ffmpeg", "-i", str(out)], capture_output=True, text=True).stderr
    want = {"h264": "h264", "h265": "hevc"}[codec]
    assert re.search(rf"Video: {want}", text), (label, text[-400:])
    print(f"{label:14s} -> {out.name}: {want}, audio {'Audio:' in text}")

for label, (container, codec) in V.ALPHA_EXPORTS.items():
    out = tmp / f"alpha_{codec}.{container}"
    V.process(src, out, frame_fn=lambda f: Image.new("RGBA", f.size, (0, 0, 0, 0)), rgba=True,
              container=container, codec=codec)
    assert out.exists() and out.stat().st_size > 0, label
    print(f"{label:32s} -> {out.name}: written")

try:
    V.codec_args("mp4", "vp9", rgba=True)
    raise AssertionError("MP4 accepted transparency")
except V.VideoError:
    print("MP4 with transparency refused: OK")
print("export checks passed")
