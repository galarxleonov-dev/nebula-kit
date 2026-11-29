"""Model registry: what Nebula Kit downloads, from where, and where it ends up.

Sources are the links supplied for the project. Where a link points at source code rather than weights
(MAT), the weights file that the same project ships is used and the code link is kept as `homepage`.
"""
import os
from dataclasses import dataclass, field

from core import DATA_DIR

MODELS_DIR = DATA_DIR / "models"
TORCH_HOME = MODELS_DIR / "torch"          # torch.hub cache: MAT / LaMa weights are looked up here
HF_HOME = MODELS_DIR / "huggingface"       # Hugging Face cache: PowerPaint and Stable Diffusion
CHECKPOINTS = MODELS_DIR / "checkpoints"   # single-file Stable Diffusion checkpoints (.safetensors)


def configure_environment():
    """Must run before torch / diffusers / huggingface_hub are imported."""
    for d in (MODELS_DIR, TORCH_HOME / "hub" / "checkpoints", HF_HOME, CHECKPOINTS, MODELS_DIR / "upscale"):
        d.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TORCH_HOME", str(TORCH_HOME))
    os.environ.setdefault("HF_HOME", str(HF_HOME))
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")          # plain HTTP: predictable progress and cancel
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


@dataclass
class ModelSpec:
    id: str
    name: str
    group: str                      # upscale | heal | autopaint | image
    kind: str                       # file | zip | hf
    source: str                     # URL (file, zip) or "org/repo" (hf)
    target: str                     # path relative to MODELS_DIR (file) or a folder (zip); hf: unused
    size_mb: int
    required: bool = True
    md5: str = ""
    keep: list = field(default_factory=list)   # zip: only extract members whose name starts with one of these
    homepage: str = ""
    license: str = ""
    note: str = ""
    tiers: tuple = ("cpu", "gpu_small", "gpu_mid", "gpu_large")

    def path(self):
        return MODELS_DIR / self.target

    def installed(self):
        if self.kind == "hf":
            folder = HF_HOME / "hub" / ("models--" + self.source.replace("/", "--"))
            return (folder / "snapshots").exists() and (folder / ".nebula_complete").exists()
        if self.kind == "zip":
            p = self.path()
            return p.exists() and any(p.glob("*.pth"))
        return self.path().exists() and self.path().stat().st_size > 1_000_000


# Models the app downloads: upscale (Real-ESRGAN, Real-CUGAN) and healing brush (LaMa).
# Autopainting and text/image generation models are not part of this version.
REQUIRED = [
    ModelSpec("realesrgan_x4plus", "Real-ESRGAN x4plus", "upscale", "file",
              "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
              "upscale/RealESRGAN_x4plus.pth", 64, homepage="https://github.com/xinntao/Real-ESRGAN",
              license="BSD-3-Clause", note="Photos, textures, general images (4x)"),
    ModelSpec("realcugan", "Real-CUGAN", "upscale", "zip",
              "https://github.com/ZHCSOFT/Real-CUGAN/releases/download/Real-CUGAN/weights_v3.zip",
              "upscale/realcugan", 54, keep=["up4x"], homepage="https://github.com/bilibili/ailab",
              license="MIT", note="Anime, illustrations, vector-style graphics (4x)",
              tiers=("gpu_small", "gpu_mid", "gpu_large")),
    ModelSpec("lama", "LaMa (healing brush)", "heal", "file",
              "https://github.com/Sanster/models/releases/download/add_big_lama/big-lama.pt",
              "torch/hub/checkpoints/big-lama.pt", 206, md5="e3aa4aaa15225a33ec84f9f4bc47e500", homepage="https://github.com/advimman/lama",
              license="Apache-2.0", note="Removes objects and blemishes"),
]

OPTIONAL = []      # other models are not downloaded in this version (upscale and healing brush only)


CURRENT_TIER = "cpu"


def set_tier(tier):
    global CURRENT_TIER
    CURRENT_TIER = tier


def required(tier=None):
    """Required models for a hardware tier (defaults to the detected tier)."""
    t = tier or CURRENT_TIER
    return [m for m in REQUIRED if t in m.tiers]


def by_id(model_id):
    return next((m for m in REQUIRED + OPTIONAL if m.id == model_id), None)


def installed_checkpoints():
    return sorted(p for p in CHECKPOINTS.glob("*") if p.suffix.lower() in (".safetensors", ".ckpt"))
