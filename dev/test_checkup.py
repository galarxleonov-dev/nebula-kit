"""The 'Check image generation' report. Run: QT_QPA_PLATFORM=offscreen python dev/test_checkup.py"""
import sys, tempfile, pathlib
sys.path.insert(0, ".")
import core
TMP = pathlib.Path(tempfile.mkdtemp()); core.Settings.FILE = TMP / "settings.json"
from ai import checkup as K, registry as R, performance as P
from ai.performance import Hardware

# the version rules
assert K._allowed("0.27.2", "== 0.27.2") and not K._allowed("0.30.1", "== 0.27.2")
assert K._allowed("0.25.2", "< 0.26") and not K._allowed("0.26.0", "< 0.26") and not K._allowed("0.30.1", "< 0.26")
assert K._allowed("4.49.0", "< 4.50") and not K._allowed("4.57.0", "< 4.50")
assert K._allowed("", "< 4.50") is None
print("version rules: OK")

R.CHECKPOINTS = TMP / "ck"; R.CHECKPOINTS.mkdir()
R.LORAS = TMP / "lo"; R.LORAS.mkdir()
R.installed_checkpoints = lambda: sorted(R.CHECKPOINTS.glob("*.safetensors"))
P.hardware_now = lambda: Hardware(ram_gb=16, vram_gb=4)

# a PC with no PyTorch and no checkpoint (this sandbox)
lines = K.check()
levels = {text.split(" ")[0]: lv for lv, text in lines}
text = K.report_text(lines)
assert any(lv == "fail" and "PyTorch is not installed" in t for lv, t in lines), text
assert any(lv == "fail" and "No checkpoint" in t for lv, t in lines), text
assert "pip install" in text and text.startswith("Image generation check: ") and "problem(s) found" in text
print("missing PyTorch and checkpoint are reported with the command to fix them: OK")

# the classic breakage: huggingface_hub too new for diffusers 0.27.2
sys.path.insert(0, "dev/stubs")
fake = {"diffusers": "0.27.2", "huggingface_hub": "0.30.1", "transformers": "4.60.0", "peft": "0.7.1", "torch": "2.3.0",
        "accelerate": "0.30.0", "safetensors": "0.4.3", "compel": "2.0.2"}
K._version = lambda name: fake.get(name)
import importlib.util as iu
orig_find = iu.find_spec
iu.find_spec = lambda name, *a, **k: object() if name in fake else orig_find(name, *a, **k)
(R.CHECKPOINTS / "epicrealism.safetensors").write_bytes(b"x" * 1000)
lines = K.check()
by = {t.split(" ")[0]: (lv, t) for lv, t in lines}
assert by["huggingface_hub"][0] == "fail" and 'pip install "huggingface_hub<0.26"' in by["huggingface_hub"][1], by["huggingface_hub"]
assert by["transformers"][0] == "warn" and by["diffusers"][0] == "ok" and by["peft"][0] == "ok"
assert any(lv == "ok" and "epicrealism" in t for lv, t in lines)
assert any("Performance mode" in t and lv == "ok" for lv, t in lines), lines
print("mismatched huggingface_hub is a failure with the exact fix; a working checkpoint and mode are reported OK: OK")
iu.find_spec = orig_find

# the button in Settings opens the report
from PySide6.QtWidgets import QApplication, QDialog
app = QApplication([])
import ui.settings as S
from PySide6.QtCore import QObject, Signal
class FM(QObject):
    changed = Signal()
    def __init__(self):
        super().__init__(); self.state = {s.id: {"status": "missing", "done": 0, "total": 0, "bps": 0, "error": ""} for s in R.REQUIRED + R.OPTIONAL}
    def __getattr__(self, n): return lambda *a, **k: None
shown = []
QDialog.exec = lambda self: shown.append(self.findChildren(__import__("PySide6.QtWidgets", fromlist=["QPlainTextEdit"]).QPlainTextEdit)[0].toPlainText()) or 0
page = S.SettingsPage(core.Settings(), None, FM(), lambda: None)
page._check_generation()
assert shown and shown[0].startswith("Image generation check")
print("Settings > AI & models > Check image generation opens the report: OK")
print("checkup checks passed")
