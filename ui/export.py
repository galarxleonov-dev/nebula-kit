"""Export of AI results: choose one or more image formats; every chosen format is written to the same folder.
Formats: JPEG (.jpg), PNG, WEBP, HEIC, TIFF, BMP. JPEG and BMP have no transparency, so the image is flattened on white.
HEIC needs the pillow-heif package (pip install pillow-heif)."""
from pathlib import Path

from PIL import Image

FORMATS = {
    "jpeg": (".jpg", "JPEG", "JPEG (.jpg)"),
    "png": (".png", "PNG", "PNG (.png)"),
    "webp": (".webp", "WEBP", "WebP (.webp)"),
    "heic": (".heic", "HEIF", "HEIC (.heic)"),
    "tiff": (".tif", "TIFF", "TIFF (.tif)"),
    "bmp": (".bmp", "BMP", "BMP (.bmp)"),
}
NO_ALPHA = {"JPEG", "BMP"}


class ExportError(Exception):
    pass


def _heif_ready():
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
        return True
    except ImportError:
        return False


def flatten(im):
    if im.mode in ("RGBA", "LA"):
        base = Image.new("RGB", im.size, (255, 255, 255))
        base.paste(im.convert("RGBA"), mask=im.convert("RGBA").getchannel("A"))
        return base
    return im.convert("RGB")


def unique(path):
    if not path.exists():
        return path
    n = 1
    while True:
        cand = path.with_name(f"{path.stem}-{n}{path.suffix}")
        if not cand.exists():
            return cand
        n += 1


def export_image(im, folder, base, formats, quality=95, parameters=None):
    """Writes `im` in every format in `formats` (keys of FORMATS). Returns the written paths."""
    if not formats:
        raise ExportError("Choose at least one format.")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for key in formats:
        if key not in FORMATS:
            raise ExportError(f"Unknown format: {key}")
        ext, pil_name, _ = FORMATS[key]
        if key == "heic" and not _heif_ready():
            raise ExportError("HEIC needs the pillow-heif package. Run: pip install pillow-heif")
        out = im if pil_name not in NO_ALPHA else flatten(im)
        if pil_name in NO_ALPHA and out.mode != "RGB":
            out = out.convert("RGB")
        target = unique(folder / f"{base}{ext}")
        kwargs = {}
        if pil_name in ("JPEG", "WEBP", "HEIF"):
            kwargs["quality"] = quality
        if pil_name == "WEBP":
            kwargs["lossless"] = quality >= 100
        if pil_name == "PNG" and parameters:
            from PIL.PngImagePlugin import PngInfo
            meta = PngInfo()
            meta.add_text("parameters", parameters)          # the same text A1111 writes
            kwargs["pnginfo"] = meta
        out.save(target, pil_name, **kwargs)
        written.append(target)
    return written


def export_with_dialog(parent, im, suggested="result", parameters=None):
    """Shows the export dialog, then writes the result. Returns the written paths, or [] when cancelled."""
    from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                                   QPushButton, QVBoxLayout)
    from ui.i18n import t
    from ui.controls import notice, warn
    dlg = QDialog(parent)
    dlg.setWindowTitle(t("export_title"))
    v = QVBoxLayout(dlg)
    v.addWidget(QLabel(t("export_formats")))
    boxes = {}
    for key, (_, _, label) in FORMATS.items():
        cb = QCheckBox(label)
        cb.setChecked(key == "png")
        if key == "heic" and not _heif_ready():
            cb.setEnabled(False)
            cb.setText(label + "  ·  " + t("heic_needs_package"))
        boxes[key] = cb
        v.addWidget(cb)
    v.addWidget(QLabel(t("export_folder")))
    folder_row = QHBoxLayout()
    folder = QLineEdit(str(Path.home() / "Pictures" / "NebulaKit"))
    browse = QPushButton(t("browse"))
    browse.clicked.connect(lambda: folder.setText(QFileDialog.getExistingDirectory(dlg, t("browse"), folder.text()) or folder.text()))
    folder_row.addWidget(folder, 1)
    folder_row.addWidget(browse)
    v.addLayout(folder_row)
    v.addWidget(QLabel(t("export_name")))
    name = QLineEdit(suggested)
    v.addWidget(name)
    buttons = QHBoxLayout()
    buttons.addStretch(1)
    cancel = QPushButton(t("cancel"))
    cancel.clicked.connect(dlg.reject)
    ok = QPushButton(t("export_save"))
    ok.clicked.connect(dlg.accept)
    buttons.addWidget(cancel)
    buttons.addWidget(ok)
    v.addLayout(buttons)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return []
    chosen = [k for k, cb in boxes.items() if cb.isChecked()]
    if not chosen:
        warn(parent, t("export_choose_one"))
        return []
    try:
        paths = export_image(im, folder.text().strip(), name.text().strip() or suggested, chosen, parameters=parameters)
    except ExportError as exc:
        warn(parent, str(exc))
        return []
    except Exception as exc:                      # a failed export must always tell the user why
        from core import log
        log.exception("Export failed")
        warn(parent, t("export_failed", error=str(exc)))
        return []
    from ui.export_progress import show_done
    show_done(parent, paths, preview=im, details=f"{im.width} × {im.height} px · {', '.join(chosen).upper()}")
    return paths
