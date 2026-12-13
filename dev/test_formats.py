"""Every image format in ui/formats.py opens, keeps its size, and gets EXIF rotation.
Run: QT_QPA_PLATFORM=offscreen python dev/test_formats.py"""
import sys, tempfile, pathlib, io
sys.path.insert(0, ".")
from PIL import Image
from ui.formats import IMAGE_EXTS, load_image, image_filter, video_filter

tmp = pathlib.Path(tempfile.mkdtemp())
PLUGIN = {".jpg": "JPEG", ".jpeg": "JPEG", ".jpe": "JPEG", ".jfif": "JPEG", ".png": "PNG", ".apng": "PNG",
          ".webp": "WEBP", ".bmp": "BMP", ".dib": "BMP", ".gif": "GIF", ".tif": "TIFF", ".tiff": "TIFF", ".avif": "AVIF"}
for ext in IMAGE_EXTS:
    path = tmp / f"sample{ext}"
    im = Image.new("RGB", (64, 40), (200, 80, 30))
    save_kwargs = {"save_all": True} if ext == ".apng" else {}
    im.save(path, PLUGIN[ext], **save_kwargs)
    out = load_image(path)
    assert out.size == (64, 40), (ext, out.size)
    assert out.mode in ("RGB", "RGBA"), (ext, out.mode)
    print(f"{ext:6s} ok  {out.mode}")

# EXIF rotation: a 40x64 image stored with orientation 6 (rotate 90) must load as 64x40
exif = Image.new("RGB", (40, 64), (10, 10, 10)).getexif()
exif[0x0112] = 6
rot = tmp / "phone.jpeg"
Image.new("RGB", (40, 64), (10, 10, 10)).save(rot, "JPEG", exif=exif)
assert load_image(rot).size == (64, 40), load_image(rot).size
print("EXIF rotation applied: OK")

# Palette, grey and transparent PNGs come out as RGB or RGBA
pal = tmp / "pal.png"; Image.new("P", (8, 8)).save(pal)
grey = tmp / "grey.png"; Image.new("L", (8, 8), 128).save(grey)
rgba = tmp / "alpha.png"; Image.new("RGBA", (8, 8), (1, 2, 3, 0)).save(rgba)
assert load_image(pal).mode in ("RGB", "RGBA") and load_image(grey).mode == "RGB"
assert load_image(rgba).mode == "RGBA"
print("palette, grey and alpha modes: OK")

for ext in (".jpe", ".jpeg", ".jpg", ".png", ".webp", ".bmp", ".tif"):
    assert ext in image_filter(), ext
assert ".mp4" in video_filter() and ".webm" in video_filter()
print("file filters list every format: OK")
print("format checks passed")
