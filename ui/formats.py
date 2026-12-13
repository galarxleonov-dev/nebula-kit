"""Image and video formats Nebula Kit reads and writes. Each extension here was tested to open with Pillow
(see dev/test_formats.py). Used by every file dialog and by the image loader."""
from PIL import Image, ImageOps

IMAGE_EXTS = (".png", ".apng", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".bmp", ".dib",
              ".gif", ".tif", ".tiff", ".avif")
JPEG_EXTS = (".jpg", ".jpeg", ".jpe", ".jfif")
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpg", ".mpeg", ".wmv", ".flv", ".3gp")


AUDIO_EXTS = (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac")
MODEL_EXTS = (".safetensors", ".pth", ".pt", ".bin")


def _filter(label, exts):
    return f"{label} (" + " ".join("*" + e for e in exts) + ")"


# File dialog filters are read when a dialog opens, so they follow the language chosen in Settings.
def image_filter():
    from ui.i18n import t
    return _filter(t("filter_images"), IMAGE_EXTS)


def video_filter():
    from ui.i18n import t
    return _filter(t("filter_videos"), VIDEO_EXTS)


def audio_filter():
    from ui.i18n import t
    return _filter(t("filter_audio"), AUDIO_EXTS)


def model_filter():
    from ui.i18n import t
    return _filter(t("filter_models"), MODEL_EXTS)


def load_image(path, max_side=None):
    """Opens any supported image. Applies the EXIF rotation (phone photos), keeps transparency,
    and turns every other mode (CMYK, grey, palette, 16-bit) into RGB or RGBA."""
    im = Image.open(path)
    im.seek(0)                                  # first frame of animated GIF or APNG
    im = ImageOps.exif_transpose(im)
    im.load()
    if im.mode == "RGBA" or (im.mode in ("LA", "P") and "transparency" in im.info) or im.mode == "LA":
        im = im.convert("RGBA")
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if max_side and max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.LANCZOS)
    return im


def is_jpeg(path):
    from pathlib import Path
    return Path(path).suffix.lower() in JPEG_EXTS
