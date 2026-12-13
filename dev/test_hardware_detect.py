"""Checks for integrated-GPU and NPU detection. Run: python dev/test_hardware_detect.py"""
import sys
sys.path.insert(0, ".")
from ai.hardware import Gpu, Hardware, detect, find_npu, is_integrated

# Names as Windows reports them.
assert is_integrated("Intel(R) UHD Graphics 770")
assert is_integrated("Intel(R) Iris(R) Xe Graphics")
assert is_integrated("AMD Radeon(TM) Graphics")          # Ryzen APU
assert is_integrated("AMD Radeon 780M Graphics")
assert not is_integrated("NVIDIA GeForce RTX 3050 Laptop GPU")
assert not is_integrated("AMD Radeon RX 6600")
assert not is_integrated("Intel(R) Arc(TM) A770 Graphics")   # Arc is a dedicated card

assert find_npu(["Intel(R) AI Boost"]) == "Intel(R) AI Boost"
assert find_npu(["AMD IPU Device"]) == ""                    # not a known NPU name; left out on purpose
assert find_npu(["Qualcomm Hexagon NPU"]) == "Qualcomm Hexagon NPU"
assert find_npu([]) == ""

# The developer's PC: a Ryzen APU (iGPU) plus an RTX 3050 (4 GB), no NPU.
pc = detect(gpus=[Gpu("AMD", "AMD Radeon(TM) Graphics", 0.5, True),
                  Gpu("NVIDIA", "NVIDIA GeForce RTX 3050 Laptop GPU", 4.0, False)])
assert pc.best_gpu().name.startswith("NVIDIA")
assert pc.has_igpu() and pc.igpu().name.startswith("AMD")
assert pc.tier == "gpu_small", pc.tier                      # tier comes from the dedicated card only

# An APU-only laptop: no dedicated GPU, so the tier is CPU and the iGPU is still usable.
apu = detect(gpus=[Gpu("AMD", "AMD Radeon(TM) Graphics", 0.5, True)])
assert apu.best_gpu() is None and apu.tier == "cpu" and apu.has_igpu()

# A plain PC with nothing extra.
plain = detect(gpus=[])
assert plain.best_gpu() is None and not plain.has_igpu() and not plain.has_npu()

print("hardware detection checks passed")
