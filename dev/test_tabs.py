"""Every AI tab shows its model loader, and the video tabs show export formats. Offscreen, no GPU.
Run: QT_QPA_PLATFORM=offscreen python dev/test_tabs.py"""
import sys, tempfile, pathlib
sys.path.insert(0, ".")
import core
core.Settings.FILE = pathlib.Path(tempfile.mkdtemp()) / "settings.json"
from PySide6.QtWidgets import QApplication
app = QApplication([])
import ui.tools as T
from ai import video as V

def loader_for(page):
    return getattr(page, "model_box", None) or getattr(page, "heal_box", None) or getattr(page, "fill_box", None)

tabs = {"Upscale": T.UpscalePage(), "Healing brush": T.HealPage(), "Remove background": T.BgRemovePage(),
        "Autopainting": T.AutopaintPage(), "Text to image": T.SDPage(False), "Image to image": T.SDPage(True),
        "Video: remove background": T.VideoBgPage(), "Video: upscale": T.VideoUpscalePage()}
for name, page in tabs.items():
    if name == "Upscale":
        from PySide6.QtWidgets import QComboBox
        kinds = [b.count() for b in page.findChildren(QComboBox)]
        assert max(kinds) == 4, kinds                      # Real-ESRGAN plus three Real-CUGAN variants
        print(f"{name:26s} loader: {max(kinds)} models")
        continue
    if name.startswith("Text") or name.startswith("Image"):
        assert hasattr(page, "ckpt"), name                 # checkpoint picker
        print(f"{name:26s} loader: checkpoint picker, {page.ckpt.count()} installed")
        continue
    box = loader_for(page)
    assert box is not None and box.count() > 0, name
    print(f"{name:26s} loader: {box.count()} models")

assert tabs["Video: remove background"].export_box.count() == len(V.ALPHA_EXPORTS)
assert tabs["Video: upscale"].export_box.count() == len(V.VIDEO_EXPORTS)
print("video export choices: alpha", list(V.ALPHA_EXPORTS), "| standard", list(V.VIDEO_EXPORTS))
names = [tabs["Video: upscale"].model_box.itemData(i) for i in range(tabs["Video: upscale"].model_box.count())]
assert set(names) == {"realesrgan_x4plus", "realcugan"}, names
print("upscale video loader offers:", names)
print("tab checks passed")
