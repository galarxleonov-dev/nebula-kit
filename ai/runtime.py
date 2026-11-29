"""Runtime checks for the splash: hardware summary and the Python packages the AI features need."""
import importlib.util
import os
import subprocess
import sys

from core import log

# import name -> pip requirement
PACKAGES = {
    "numpy": "numpy", "PIL": "Pillow", "torch": "torch", "huggingface_hub": "huggingface_hub<0.26",
    "diffusers": "diffusers==0.27.2", "transformers": "transformers<4.50", "accelerate": "accelerate",
    "safetensors": "safetensors", "cv2": "opencv-python-headless", "omegaconf": "omegaconf", "easydict": "easydict",
    "einops": "einops", "loguru": "loguru", "piexif": "piexif", "peft": "peft==0.7.1", "pydantic": "pydantic",
    "typer": "typer", "rich": "rich", "yacs": "yacs", "scipy": "scipy", "skimage": "scikit-image",
}
IOPAINT = "iopaint"   # installed with --no-deps: its own pins (Pillow 9.5, numpy 1.26) do not build on new Python versions


def missing():
    """Pip requirements whose modules cannot be found."""
    out = [req for mod, req in PACKAGES.items() if importlib.util.find_spec(mod) is None]
    if importlib.util.find_spec("iopaint") is None:
        out.append(IOPAINT)
    return out


def can_install():
    return not getattr(sys, "frozen", False)


def install(requirements, on_line=lambda s: None):
    """pip install the given requirements. iopaint goes last and without dependencies. Returns (ok, message)."""
    if not can_install():
        return False, "This build cannot install packages."
    normal = [r for r in requirements if r != IOPAINT]
    steps = ([normal] if normal else []) + ([[IOPAINT, "--no-deps"]] if IOPAINT in requirements else [])
    for args in steps:
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *args]
        log.info("Running: %s", " ".join(cmd))
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in proc.stdout:
                line = line.strip()
                if line:
                    log.info("pip: %s", line)
                    on_line(line)
            if proc.wait() != 0:
                return False, f"pip exited with code {proc.returncode} for {' '.join(args)}"
        except OSError as exc:
            return False, str(exc)
    return True, "ok"


def ram_gb():
    try:
        if sys.platform == "win32":
            import ctypes

            class S(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
            s = S()
            s.l = ctypes.sizeof(S)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
            return s.total / 2 ** 30
        with open("/proc/meminfo") as f:
            return int(f.readline().split()[1]) / 2 ** 20
    except Exception:
        return 0.0


def hardware_summary():
    """e.g. '8 CPU threads · 16 GB RAM · GPU: NVIDIA ...'. Imports torch, so call it from a worker thread."""
    parts = [f"{os.cpu_count() or '?'} CPU threads"]
    gb = ram_gb()
    if gb:
        parts.append(f"{gb:.0f} GB RAM")
    try:
        import torch
        parts.append(f"GPU: {torch.cuda.get_device_name(0)}" if torch.cuda.is_available() else "no GPU, using CPU")
    except Exception:
        parts.append("PyTorch not available")
    return " · ".join(parts)
