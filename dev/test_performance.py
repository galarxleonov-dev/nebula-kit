"""Checks for ai/performance.py. Run: python dev/test_performance.py"""
import sys
sys.path.insert(0, ".")
from ai.performance import Hardware, plan, auto_mode

# The developer's PC: 4 GB VRAM, 32 GB RAM, no NPU.
pc = Hardware(ram_gb=32, vram_gb=4, has_igpu=True, has_npu=False)

p = plan("sd15", "txt2img", pc, "ultra_gpu")
assert p.ok, p.error
assert p.offload == "none" and p.devices == ("gpu",)

p = plan("sdxl", "txt2img", pc, "ultra_gpu")
assert not p.ok and "VRAM" in p.error, p

p = plan("sdxl", "txt2img", pc, "mid")          # model offload needs 4.1 GB; mid allows 3.2 GB
assert not p.ok, p

p = plan("sdxl", "txt2img", pc, "mid_high")     # sequential offload still needs ~4.1 GB of VRAM; 4 GB PC allows 3.4
assert not p.ok and "VRAM" in p.error, p

p = plan("sdxl", "txt2img", pc, "low")          # CPU+RAM: 32 GB RAM is enough
assert p.ok and p.devices == ("cpu", "ram") and p.warnings

p = plan("sd15", "txt2img", pc, "high")        # NPU not present: device dropped, plan still runs
assert p.ok and "npu" not in p.devices and p.warnings

p = plan("realesrgan", "upscale", pc, "low")
assert p.ok

assert not plan("realesrgan", "txt2img", pc, "low").ok    # task not supported by model

nogpu = Hardware(ram_gb=8, vram_gb=0)
assert not plan("sd15", "txt2img", nogpu, "ultra_gpu").ok
assert plan("sd15", "txt2img", nogpu, "low").ok

a = auto_mode("sd15", "txt2img", pc)
assert a.ok and a.mode == "ultra_gpu", (a.mode, a.warnings)
a = auto_mode("sdxl", "txt2img", pc)
assert a.ok and a.mode == "low_end" and a.warnings, (a.mode, a.warnings)   # honest: SDXL falls back to iGPU/CPU+RAM here
a = auto_mode("sd15", "txt2img", nogpu)
assert a.ok and a.devices and "gpu" not in a.devices

c = plan("sd15", "txt2img", pc, "custom", {"devices": ["cpu", "ram", "gpu"], "ram_pct": 60, "vram_gb": 3.5})
assert c.ok, c.error

print("all performance checks passed")
for name in ("sd15", "sdxl"):
    a = auto_mode(name, "txt2img", pc)
    print(name, "->", a.mode, "| offload", a.offload, "| VRAM", a.est_vram_gb, "GB | RAM", a.est_ram_gb, "GB")
