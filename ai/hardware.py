"""Hardware detection and model tiers.

Tiers (chosen from the best GPU's VRAM):
  cpu        no usable GPU, or under 4 GB VRAM  -> CPU+RAM models (they still use a GPU if one exists)
  gpu_small  4 to under 6 GB VRAM               -> GPU models, light set
  gpu_mid    6 to under 8 GB VRAM               -> GPU models, full set
  gpu_large  8 GB VRAM and more                 -> GPU models, full set plus heavier manual models

GPU detection: Windows reads the display adapter class in the registry (correct VRAM above 4 GB, which
WMI's AdapterRAM cannot report). NVIDIA is confirmed with nvidia-smi when it is installed. Linux uses lspci
and nvidia-smi / rocm-smi. Every probe has a short timeout and failures simply mean "not found".
"""
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field

from core import log

TIERS = ("cpu", "gpu_small", "gpu_mid", "gpu_large")
TIER_TITLES = {
    "cpu": "CPU and RAM models",
    "gpu_small": "GPU models, light set (4–6 GB VRAM)",
    "gpu_mid": "GPU models, full set (6–8 GB VRAM)",
    "gpu_large": "GPU models, full set (8 GB+ VRAM)",
}


@dataclass
class Gpu:
    vendor: str            # NVIDIA | AMD | Intel | Unknown
    name: str
    vram_gb: float
    integrated: bool = False   # shares system memory (Intel UHD/Iris, AMD Radeon Graphics APUs)


@dataclass
class Hardware:
    cpu: str = "Unknown CPU"
    cores: int = 0
    ram_gb: float = 0.0
    gpus: list = field(default_factory=list)
    tier: str = "cpu"
    accelerator: str = "CPU"       # CPU | CUDA (NVIDIA) | DirectML (AMD/Intel on Windows, needs torch-directml)
    npu: str = ""                  # name of the NPU if one is found, else ""

    def best_gpu(self):
        """The dedicated GPU with the most VRAM. Integrated graphics are only used when there is no dedicated GPU."""
        dedicated = [g for g in self.gpus if not g.integrated]
        return max(dedicated, key=lambda g: g.vram_gb, default=None)

    def igpu(self):
        return next((g for g in self.gpus if g.integrated), None)

    def has_igpu(self):
        return self.igpu() is not None

    def has_npu(self):
        return bool(self.npu)

    def summary(self):
        g = self.best_gpu()
        gpu_text = f"{g.name} · {g.vram_gb:.0f} GB VRAM" if g else "no dedicated GPU"
        return f"{self.cpu} · {self.cores} cores · {self.ram_gb:.0f} GB RAM · {gpu_text}"

    def to_dict(self):
        return asdict(self)


def _run(cmd, timeout=4):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW)
        return out.stdout if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0     # CREATE_NO_WINDOW: no console flashes on Windows


def tier_for_vram(vram_gb):
    if vram_gb >= 8:
        return "gpu_large"
    if vram_gb >= 6:
        return "gpu_mid"
    if vram_gb >= 4:
        return "gpu_small"
    return "cpu"


_DEDICATED_HINTS = ("rtx", "gtx", "geforce", "quadro", "arc ", " arc", "rx ", "radeon rx", "radeon pro", "firepro")
_INTEGRATED_HINTS = ("uhd", "iris", "hd graphics", "radeon graphics", "radeon(tm) graphics", "vega", "radeon 780m",
                     "radeon 890m", "radeon 680m", "radeon 760m", "radeon 610m", "radeon 740m")
NPU_HINTS = ("npu", "ai boost", "ryzen ai", "hexagon", "neural processing", "ai engine", "compute accelerator")


def is_integrated(name):
    """True for integrated graphics by name. Dedicated cards are checked first, so 'Radeon RX' is never integrated."""
    n = name.lower()
    if any(h in n for h in _DEDICATED_HINTS):
        return False
    return any(h in n for h in _INTEGRATED_HINTS)


def find_npu(device_names):
    """The first device name that looks like an NPU (Intel AI Boost, AMD Ryzen AI, Qualcomm Hexagon)."""
    for name in device_names:
        if any(h in name.lower() for h in NPU_HINTS):
            return name.strip()
    return ""


def _npu_names():
    """Device names from the OS: Windows compute accelerators (NPUs show up here), Linux accel class devices."""
    if sys.platform == "win32":
        out = _run(["powershell", "-NoProfile", "-Command",
                    "Get-PnpDevice -Class ComputeAccelerator -Status OK -ErrorAction SilentlyContinue "
                    "| Select-Object -ExpandProperty FriendlyName"], timeout=6)
        return [line for line in out.splitlines() if line.strip()]
    try:
        return [f"accel{d}" for d in sorted(os.listdir("/sys/class/accel"))]
    except OSError:
        return []


def vendor_of(name):
    n = name.lower()
    if "nvidia" in n or "geforce" in n or "quadro" in n or "rtx" in n or "gtx" in n:
        return "NVIDIA"
    if "amd" in n or "radeon" in n or "advanced micro" in n:
        return "AMD"
    if "intel" in n:
        return "Intel"
    return "Unknown"


def _windows_gpus():
    """Display adapters from the registry. HardwareInformation.qwMemorySize holds the true VRAM."""
    try:
        import winreg
    except ImportError:
        return []
    gpus = []
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return []
    i = 0
    while True:
        try:
            sub = winreg.EnumKey(root, i)
        except OSError:
            break
        i += 1
        try:
            key = winreg.OpenKey(root, sub)
        except OSError:
            continue
        try:
            name, _ = winreg.QueryValueEx(key, "DriverDesc")
        except OSError:
            name = ""
        vram = 0
        for value in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
            try:
                raw, _ = winreg.QueryValueEx(key, value)
                if isinstance(raw, bytes):
                    raw = int.from_bytes(raw[:8], "little")
                vram = int(raw)
                break
            except OSError:
                continue
        if name and "microsoft basic" not in name.lower() and "remote" not in name.lower():
            gpus.append(Gpu(vendor_of(name), name.strip(), vram / 2**30, is_integrated(name)))
    return gpus


def _nvidia_smi_gpus():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    out = _run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    gpus = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 2 and parts[1].isdigit():
            gpus.append(Gpu("NVIDIA", parts[0], int(parts[1]) / 1024))
    return gpus


def _linux_gpus():
    gpus = []
    if shutil.which("lspci"):
        for line in _run(["lspci"]).splitlines():
            if re.search(r"VGA|3D|Display", line):
                name = line.split(":", 2)[-1].strip()
                gpus.append(Gpu(vendor_of(name), name, 0.0, is_integrated(name)))
    smi = _nvidia_smi_gpus()
    if smi:
        return smi
    if shutil.which("rocm-smi"):
        out = _run(["rocm-smi", "--showmeminfo", "vram", "--csv"])
        m = re.search(r",(\d+),", out)
        if m and gpus:
            for g in gpus:
                if g.vendor == "AMD":
                    g.vram_gb = int(m.group(1)) / 2**30
    return gpus


def _ram_gb():
    if sys.platform == "win32":
        import ctypes

        class MEM(ctypes.Structure):
            _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("avail", ctypes.c_ulonglong), ("ptotal", ctypes.c_ulonglong), ("pavail", ctypes.c_ulonglong),
                        ("vtotal", ctypes.c_ulonglong), ("vavail", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
        st = MEM()
        st.n = ctypes.sizeof(MEM)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return st.total / 2**30
        return 0.0
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 2**20
    except OSError:
        pass
    return 0.0


def _cpu_name():
    if sys.platform == "win32":
        out = _run(["wmic", "cpu", "get", "name"])
        lines = [l.strip() for l in out.splitlines() if l.strip() and l.strip().lower() != "name"]
        if lines:
            return lines[0]
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return os.environ.get("PROCESSOR_IDENTIFIER", "Unknown CPU")


def detect(gpus=None):
    """Probe the machine. Pass `gpus` to test the tier logic with fake hardware."""
    fake = gpus is not None
    if gpus is None:
        gpus = _windows_gpus() if sys.platform == "win32" else _linux_gpus()
        smi = _nvidia_smi_gpus()
        if smi and not any(g.vendor == "NVIDIA" for g in gpus):
            gpus = gpus + smi
    hw = Hardware(cpu=_cpu_name(), cores=os.cpu_count() or 0, ram_gb=_ram_gb(), gpus=list(gpus))
    hw.npu = find_npu(_npu_names()) if not fake else ""
    best = hw.best_gpu()
    hw.tier = tier_for_vram(best.vram_gb) if best else "cpu"
    if best and best.vendor == "NVIDIA":
        hw.accelerator = "CUDA"
    elif best and best.vendor in ("AMD", "Intel") and sys.platform == "win32":
        hw.accelerator = "DirectML"
    else:
        hw.accelerator = "CPU"
    log.info("Hardware: %s · tier %s · accelerator %s", hw.summary(), hw.tier, hw.accelerator)
    return hw
