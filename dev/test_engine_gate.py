"""Checks that the engine refuses jobs the saved performance mode cannot run, before loading anything.
Run: python dev/test_engine_gate.py   (no torch or GPU needed)"""
import json, sys, tempfile, pathlib
sys.path.insert(0, ".")
import core
from ai import performance
from ai.performance import Hardware
from ai.engine import Engine, AIUnavailable

tmp = pathlib.Path(tempfile.mkdtemp())
core.Settings.FILE = tmp / "settings.json"          # keep the real settings untouched
pc_4gb = Hardware(ram_gb=32, vram_gb=4, has_igpu=True)
performance.hardware_now = lambda: pc_4gb             # fake the developer's PC

def set_mode(mode):
    core.Settings.FILE.write_text(json.dumps({"performance": {"mode": mode}}))

def expect_refusal(fn, must_contain):
    try:
        fn()
    except AIUnavailable as e:
        assert must_contain in str(e), str(e)
        return str(e)
    raise AssertionError("expected AIUnavailable")

e = Engine()
set_mode("ultra_gpu")
msg = expect_refusal(lambda: e._gate("sdxl", "txt2img"), "VRAM")
print("SDXL on Ultra GPU ->", msg)
e._gate("sd15", "txt2img")                            # SD 1.5 fits: gate passes

set_mode("auto")
plan = e._gate("sdxl", "txt2img")                      # automatic: falls back to a CPU-side mode
assert plan.ok and "gpu" not in plan.devices, plan.devices
print("SDXL on Automatic ->", plan.mode, plan.devices)

set_mode("mid")
expect_refusal(lambda: e._gate("sdxl", "txt2img"), "VRAM")
print("gate checks passed")
