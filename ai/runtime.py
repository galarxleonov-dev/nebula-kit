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
    # background removal, video and HEIC export
    "onnxruntime": "onnxruntime", "compel": "compel", "imageio_ffmpeg": "imageio-ffmpeg", "pillow_heif": "pillow-heif",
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


# ---------------------------------------------------------------- NVIDIA GPU and the right PyTorch build
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_cache = {}


def torch_version():
    """Installed PyTorch version text such as '2.15.0+cpu' or '2.15.0+cu126'. None when it is not installed.
    Reads package metadata only, so it is fast and does not import torch."""
    try:
        import importlib.metadata
        return importlib.metadata.version("torch")
    except Exception:
        return None


def nvidia_gpu_name():
    """Name of the first NVIDIA GPU as reported by the driver (nvidia-smi), or '' when there is none."""
    if "gpu" in _cache:
        return _cache["gpu"]
    name = ""
    try:
        import shutil
        exe = shutil.which("nvidia-smi")
        if exe:
            out = subprocess.run([exe, "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                                 timeout=5, creationflags=_NO_WINDOW)
            if out.returncode == 0 and out.stdout.strip():
                name = out.stdout.strip().splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError):
        name = ""
    _cache["gpu"] = name
    return name


def cpu_torch_with_nvidia():
    """True when this PC has an NVIDIA GPU but the installed PyTorch is the CPU-only build (images then take minutes)."""
    ver = torch_version()
    return bool(ver and "+cpu" in ver and nvidia_gpu_name())


def cuda_index(gpu_name):
    """PyTorch wheel index for this card. RTX 50 (Blackwell) needs CUDA 12.8 or newer; older cards use 12.6."""
    return "cu128" if "RTX 50" in (gpu_name or "").upper() else "cu126"


def _cuda_works():
    """Asks a fresh Python process, so a half-replaced torch in this process cannot give a wrong answer."""
    try:
        r = subprocess.run([sys.executable, "-c", "import sys, torch; sys.exit(0 if torch.cuda.is_available() else 3)"],
                           capture_output=True, text=True, timeout=180, creationflags=_NO_WINDOW)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _pip(args, on_line, live=False):
    """live=True lets pip write straight to the console, so its download progress bar is visible. When its output is
    captured instead (the default, used inside the app), pip prints no progress and a big download looks frozen."""
    cmd = [sys.executable, "-m", "pip", *args]
    log.info("Running: %s", " ".join(cmd))
    if live:
        try:
            return subprocess.run(cmd).returncode == 0
        except OSError as exc:
            on_line(str(exc))
            return False
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=_NO_WINDOW)
        for line in proc.stdout:
            line = line.strip()
            if line:
                log.info("pip: %s", line)
                on_line(line)
        return proc.wait() == 0
    except OSError as exc:
        on_line(str(exc))
        return False


def install_cuda_torch(on_line=print, live=True):
    """Replaces the CPU-only PyTorch with the NVIDIA (CUDA) build. Run it with Nebula Kit CLOSED: Windows locks
    the torch files while the app is using them. The old build is replaced in one step (pip downloads the new one
    before removing the old one), and the CPU build is put back if no CUDA build works. Returns (ok, message)."""
    if not can_install():
        return False, "This build cannot install packages."
    gpu = nvidia_gpu_name()
    if not gpu:
        return False, "No NVIDIA GPU was found (nvidia-smi did not answer). Install the NVIDIA driver first."
    first = cuda_index(gpu)
    order = [first] + [i for i in ("cu128", "cu126", "cu130") if i != first]
    have_torch = torch_version() is not None
    on_line(f"NVIDIA GPU: {gpu}. Installing PyTorch with CUDA, this downloads about 2-3 GB ...")
    for idx in order:
        on_line(f"Trying the {idx} build ...")
        args = ["install", "--disable-pip-version-check", "torch", "--index-url", f"https://download.pytorch.org/whl/{idx}"]
        if have_torch:
            args[1:1] = ["--force-reinstall", "--no-deps"]       # the other packages are already there
        if _pip(args, on_line, live) and _cuda_works():
            return True, f"PyTorch with CUDA is installed ({idx}). Start Nebula Kit again."
        on_line(f"The {idx} build did not work, trying the next one ...")
    on_line("No CUDA build worked. Putting the normal PyTorch back so the app keeps working on the CPU ...")
    _pip(["install", "--disable-pip-version-check", "--force-reinstall", "--no-deps", "torch"], on_line, live)
    return False, ("Could not install PyTorch with CUDA. Check the internet connection and the NVIDIA driver "
                   "(run nvidia-smi), then try again.")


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
