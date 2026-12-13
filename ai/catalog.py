"""Catalog of AI models for Nebula Kit: what each one does, what hardware it needs, and how it ranks.

Ranks come from the GPU's dedicated memory (ai/performance.py uses the same numbers):
  A  high   dedicated GPU with 8 GB or more
  B  mid    dedicated GPU with 4 to under 8 GB
  C  low    no dedicated GPU, or under 4 GB (CPU and RAM)

A choice is a default for a task only when its `ranks` include the machine's rank and it is verified
(downloadable with a checked hash) and licensed for commercial use. The user can always pick any choice
in Settings → AI & models.

Sizes marked approx. are estimates. `verified` means the download link and MD5 were checked; the others
were not tested in this build (see HANDOFF.md).
"""
from dataclasses import dataclass, field

RESERVE_GB = 2.0          # keep this much disk free after a download


@dataclass(frozen=True)
class Choice:
    id: str
    task: str                 # bg_remove | upscale | heal | fill | txt2img | img2img | model3d
    name: str
    size_mb: int
    ranks: tuple              # hardware ranks this model suits, as defaults or as a choice
    quality: int              # 1-5
    speed: int                # 1-5 on the machine it suits best (5 = fastest)
    license: str
    commercial: bool = True   # False: not offered as a default
    verified: bool = False    # download link and MD5 checked
    url: str = ""
    md5: str = ""
    target: str = ""          # path under the models folder
    needs: str = ""           # short requirement text shown to the user
    note: str = ""
    status: str = "available" # available | planned (not built yet)
    resolver: str = ""        # "civitai:<id>": the link and checksum come from the site when the download starts
    approx: bool = False      # size is an estimate
    homepage: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def size_gb(self):
        return self.size_mb / 1024


CHOICES = [
    # ---- background removal (U2-Net family, ONNX, runs with onnxruntime)
    Choice("u2netp", "bg_remove", "U2-Net Light", 5, ("C",), quality=2, speed=5, license="Apache-2.0",
           verified=True, url="https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx",
           md5="8e83ca70e441ab06c318d82300c84806", target="bg/u2netp.onnx",
           needs="Any PC, about 0.5 GB RAM", note="Fastest and smallest. Rough edges on fine hair.",
           homepage="https://github.com/xuebinqin/U-2-Net"),
    Choice("u2net", "bg_remove", "U2-Net", 176, ("C", "B"), quality=3, speed=3, license="Apache-2.0",
           verified=True, url="https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx",
           md5="60024c5c889badc19c04ad937298a77b", target="bg/u2net.onnx",
           needs="Any PC, about 1 GB RAM", note="Good general choice on CPU.",
           homepage="https://github.com/xuebinqin/U-2-Net"),
    Choice("isnet-general-use", "bg_remove", "ISNet general use", 179, ("B", "A"), quality=4, speed=4,
           license="Apache-2.0", verified=True,
           url="https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
           md5="fc16ebd8b0c10d971d3513d564d01e29", target="bg/isnet-general-use.onnx",
           needs="GPU with 4 GB VRAM recommended (slow on CPU)", note="Best edges of the background models.",
           homepage="https://github.com/xuebinqin/DIS"),

    # ---- upscale (Real-ESRGAN and Real-CUGAN are downloaded by the registry; listed here for the table)
    Choice("realesrgan_x4plus", "upscale", "Real-ESRGAN x4plus", 64, ("C", "B", "A"), quality=4, speed=3,
           license="BSD-3-Clause", verified=True, needs="Any PC with PyTorch; GPU makes it fast",
           note="Photos and general images, 4x.", homepage="https://github.com/xinntao/Real-ESRGAN"),
    Choice("realcugan", "upscale", "Real-CUGAN", 54, ("B", "A"), quality=4, speed=4, license="MIT",
           verified=True, needs="GPU with 4 GB VRAM", note="Anime and illustration, 4x.",
           homepage="https://github.com/bilibili/ailab"),

    # ---- healing brush and object removal (LaMa, torch)
    Choice("lama", "heal", "LaMa", 206, ("C", "B", "A"), quality=4, speed=3, license="Apache-2.0",
           verified=True, url="https://github.com/Sanster/models/releases/download/add_big_lama/big-lama.pt",
           md5="e3aa4aaa15225a33ec84f9f4bc47e500", target="torch/hub/checkpoints/big-lama.pt",
           needs="Any PC with PyTorch; GPU makes it fast", note="Removes objects and blemishes; also used to fill extended canvas.",
           homepage="https://github.com/advimman/lama"),

    # ---- autopainting / generative fill
    Choice("sd15_inpaint", "fill", "Stable Diffusion 1.5 inpainting", 2300, ("B", "A"), quality=4, speed=2,
           license="CreativeML OpenRAIL-M", needs="GPU with 4 GB VRAM", approx=True,
           note="Paints new content from a prompt. Not tested in this build.", status="available"),

    # ---- text to image and image to image (checkpoints; Stable Diffusion family)
    Choice("epicrealism", "txt2img", "epiCRealism", 2100, ("B", "A"), quality=4, speed=3,
           license="see the model page on Civitai", resolver="civitai:25694", target="checkpoints/epicrealism.safetensors",
           needs="Dedicated GPU with 4 GB VRAM, 8 GB RAM", approx=True, homepage="https://civitai.com/models/25694/epicrealism",
           note="Default image model. Realistic photos from Stable Diffusion 1.5. Downloaded from Civitai when this PC qualifies."),
    Choice("sd15", "txt2img", "Stable Diffusion 1.5", 2100, ("B", "A"), quality=3, speed=3,
           license="CreativeML OpenRAIL-M", needs="GPU with 4 GB VRAM (SD 1.5 runs at 512 px)", approx=True,
           note="Should run on a 4 GB GPU at 512 px. Not tested with real weights in this build."),
    Choice("sdxl_base", "txt2img", "SDXL 1.0 base", 6900, ("A",), quality=5, speed=2,
           license="OpenRAIL++-M", needs="GPU with 8 GB VRAM", approx=True,
           note="Best quality here. Does not fit a 4 GB GPU; the planner falls back to CPU and RAM."),
    Choice("sd_turbo", "txt2img", "SD Turbo", 2500, ("B", "A"), quality=3, speed=5, license="SD-Turbo research licence",
           commercial=False, needs="GPU with 4 GB VRAM", approx=True,
           note="Very fast, few steps. Non-commercial licence, so it is never a default."),

    # ---- 3D (planned; not built in this version)
    Choice("triposr", "model3d", "TripoSR", 1700, ("B", "A"), quality=3, speed=3, license="MIT",
           needs="GPU with 6 GB VRAM", approx=True, status="planned",
           note="Image to 3D model. Not built yet."),
]

TASKS = {
    "bg_remove": "Background removal",
    "upscale": "Upscale",
    "heal": "Healing brush",
    "fill": "Autopainting (fill)",
    "txt2img": "Text to image",
    "img2img": "Image to image",
    "model3d": "3D model",
}


def rank_for_tier(tier):
    """Hardware tier from ai/hardware.py to rank letter."""
    return {"gpu_large": "A", "gpu_mid": "B", "gpu_small": "B"}.get(tier, "C")


def rank_for_vram(vram_gb):
    if vram_gb >= 8:
        return "A"
    if vram_gb >= 4:
        return "B"
    return "C"


def by_id(model_id):
    return next((c for c in CHOICES if c.id == model_id), None)


def for_task(task):
    return [c for c in CHOICES if c.task == task]


def free_gb(path):
    """Free disk space at `path` (or the nearest existing folder above it)."""
    import shutil
    from pathlib import Path
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free / 2**30


# Models that are downloaded on the splash screen, and the least hardware they are offered on: (VRAM GB, RAM GB).
DEFAULT_DOWNLOAD = {"txt2img": "epicrealism"}
MIN_SPECS = {"epicrealism": (4.0, 8.0)}


def meets_minimum(model_id, vram_gb, ram_gb):
    need = MIN_SPECS.get(model_id)
    return need is None or (vram_gb >= need[0] and ram_gb >= need[1])


def default_download(task, rank, free, vram_gb, ram_gb):
    """The model to download on the splash for a task, or None when this PC is below its minimum."""
    model_id = DEFAULT_DOWNLOAD.get(task)
    c = by_id(model_id) if model_id else None
    if c is None or rank not in c.ranks or not meets_minimum(c.id, vram_gb, ram_gb):
        return None
    return c if free >= c.size_gb + RESERVE_GB else None


def default_for(task, rank, free):
    """The default choice for a task on a machine of this rank with this much free disk.
    Score = 2 x quality + speed, ties go to the higher quality. Only verified, commercial choices count
    for downloads; other tasks may use unverified ones."""
    cands = [c for c in for_task(task) if rank in c.ranks and c.status == "available" and c.commercial]
    if not cands:
        return None
    preferred = by_id(DEFAULT_DOWNLOAD.get(task, ""))        # the model chosen as the default for this task
    if preferred is not None and preferred in cands and free >= preferred.size_gb + RESERVE_GB:
        return preferred
    fits = [c for c in cands if free >= c.size_gb + RESERVE_GB]
    pool = fits or [min(cands, key=lambda c: c.size_mb)]
    return max(pool, key=lambda c: (2 * c.quality + c.speed, c.quality))


def selected_id(task, models_setting, rank="C", free=None):
    """The model the user picked for a task, or the default when none is picked."""
    chosen = (models_setting or {}).get(task)
    if chosen and by_id(chosen) and by_id(chosen).task == task:
        return chosen
    if free is None:
        from ai.registry import MODELS_DIR
        free = free_gb(MODELS_DIR)
    c = default_for(task, rank, free)
    return c.id if c else None
