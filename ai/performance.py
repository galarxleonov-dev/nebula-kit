"""Performance modes and the run planner.

The planner answers one question before any model runs: given a model, a task and the user's
mode (or automatic choice), which devices run it, at what precision, with how much offload,
and does it fit the memory the mode allows?

It does no loading and needs no torch, so it can be tested on any PC. The engine (ai/engine.py)
reads the Plan and applies it.

Memory figures are estimates. A plan always reports them so the app can show them.
"""
from dataclasses import dataclass, field

# Share of the machine's memory the mode may use. Even Extreme keeps a reserve for Windows.
RAM_RESERVE_MIN = 0.15

# Modes from lowest to highest. "speed" orders them for automatic choice (higher = faster).
MODES = {
    "low":       {"title": "Low",       "devices": ("cpu", "ram"),                       "ram_pct": 50, "vram_pct": 0,  "precision": "fp32", "offload": "all",        "speed": 1, "experimental": False},
    "low_mid":   {"title": "Low-Mid",   "devices": ("cpu", "ram", "npu"),                "ram_pct": 50, "vram_pct": 0,  "precision": "fp16", "offload": "all",        "speed": 2, "experimental": True},
    "low_end":   {"title": "Low-End",   "devices": ("cpu", "ram", "igpu"),               "ram_pct": 60, "vram_pct": 0,  "precision": "fp16", "offload": "all",        "speed": 3, "experimental": False},
    "mid":       {"title": "Mid",       "devices": ("cpu", "ram", "gpu"),                "ram_pct": 65, "vram_pct": 80, "precision": "fp16", "offload": "model",      "speed": 4, "experimental": False},
    "mid_high":  {"title": "Mid-High",  "devices": ("cpu", "ram", "igpu", "gpu"),        "ram_pct": 70, "vram_pct": 85, "precision": "fp16", "offload": "sequential", "speed": 5, "experimental": False},
    "high":      {"title": "High",      "devices": ("cpu", "ram", "igpu", "gpu", "npu"), "ram_pct": 75, "vram_pct": 90, "precision": "fp16", "offload": "sequential", "speed": 6, "experimental": True},
    "extreme":   {"title": "Extreme",   "devices": ("cpu", "ram", "igpu", "gpu", "npu", "ssd"), "ram_pct": 85, "vram_pct": 95, "precision": "fp16", "offload": "sequential", "speed": 7, "experimental": True},
    "ultra_gpu": {"title": "Ultra GPU", "devices": ("gpu",),                            "ram_pct": 0,  "vram_pct": 95, "precision": "fp16", "offload": "none",       "speed": 8, "experimental": False},
}

# Share of a model's weights that must sit in VRAM at once, by offload style (rough estimates).
RESIDENT_SHARE = {"none": 1.0, "model": 0.6, "sequential": 0.3, "all": 0.0}

# Memory a model needs, in GB, for the fp16 weights and a working set at its default size.
# Estimates from published model sizes; the engine measures real use when a job runs.
MODELS = {
    "sd15":        {"title": "Stable Diffusion 1.5", "tasks": ("txt2img", "img2img"), "weights_gb": 2.0, "work_gb": 1.2, "ram_gb": 6.0},
    "sdxl":        {"title": "SDXL 1.0",             "tasks": ("txt2img", "img2img"), "weights_gb": 6.9, "work_gb": 2.0, "ram_gb": 12.0},
    "realesrgan":  {"title": "Real-ESRGAN x4plus",   "tasks": ("upscale",),           "weights_gb": 0.07, "work_gb": 0.6, "ram_gb": 1.0},
    "lama":        {"title": "LaMa (healing)",       "tasks": ("heal", "autopaint"),  "weights_gb": 0.2,  "work_gb": 0.8, "ram_gb": 2.0},
    "u2net":       {"title": "U2-Net (background)",  "tasks": ("bg_remove",),         "weights_gb": 0.18, "work_gb": 0.5, "ram_gb": 1.0},
    "triposr":     {"title": "TripoSR (3D)",         "tasks": ("model3d",),           "weights_gb": 1.7,  "work_gb": 3.0, "ram_gb": 6.0},
}

TASKS = ("txt2img", "img2img", "upscale", "heal", "autopaint", "bg_remove", "model3d")


@dataclass
class Hardware:
    ram_gb: float
    vram_gb: float = 0.0          # dedicated GPU memory; 0 when there is no usable GPU
    has_igpu: bool = False
    has_npu: bool = False
    ssd_free_gb: float = 0.0


@dataclass
class Plan:
    ok: bool
    mode: str
    devices: tuple = ()
    precision: str = "fp32"
    offload: str = "all"
    est_vram_gb: float = 0.0
    est_ram_gb: float = 0.0
    warnings: list = field(default_factory=list)
    error: str = ""


def _usable_ram(hw, mode):
    if MODES[mode]["ram_pct"] == 0:
        return 0.0
    budget = hw.ram_gb * MODES[mode]["ram_pct"] / 100
    return min(budget, hw.ram_gb * (1 - RAM_RESERVE_MIN))


def _usable_vram(hw, mode):
    return hw.vram_gb * MODES[mode]["vram_pct"] / 100


def plan(model_id, task, hw, mode, custom=None):
    """Plan one job. `mode` is a key of MODES or "custom" (then `custom` holds the user's limits)."""
    model = MODELS.get(model_id)
    if model is None:
        return Plan(False, mode, error=f"Unknown model: {model_id}")
    if task not in model["tasks"]:
        return Plan(False, mode, error=f"{model['title']} cannot do {task}.")

    if mode == "custom":
        custom = custom or {}
        spec = {"devices": tuple(custom.get("devices", ("cpu", "ram"))),
                "ram_pct": custom.get("ram_pct", 60), "vram_pct": 0,
                "precision": "fp16", "offload": "sequential", "experimental": False}
        if "gpu" in spec["devices"]:
            spec["vram_pct"] = 100 * min(custom.get("vram_gb", hw.vram_gb), hw.vram_gb) / hw.vram_gb if hw.vram_gb else 0
    elif mode in MODES:
        spec = MODES[mode]
    else:
        return Plan(False, mode, error=f"Unknown mode: {mode}")

    devices = spec["devices"]
    uses_gpu = "gpu" in devices
    if uses_gpu and hw.vram_gb <= 0:
        return Plan(False, mode, devices, error="This mode needs a dedicated GPU, and this PC has none.")
    if "npu" in devices and not hw.has_npu:
        devices = tuple(d for d in devices if d != "npu")
    if "igpu" in devices and not hw.has_igpu:
        devices = tuple(d for d in devices if d != "igpu")

    offload = spec["offload"] if uses_gpu else "all"
    if mode == "ultra_gpu":
        offload = "none"
    if not uses_gpu:
        offload = "all"

    # Memory the model needs at its size, for the chosen offload style.
    share = RESIDENT_SHARE[offload] if uses_gpu else 0.0
    vram_need = (model["weights_gb"] * share + model["work_gb"]) if uses_gpu else 0.0
    ram_need = model["ram_gb"] if not uses_gpu else (model["weights_gb"] * (1 - share) + 1.0)
    if not uses_gpu:
        ram_need = model["weights_gb"] + model["work_gb"]

    result = Plan(True, mode, devices, spec["precision"], offload,
                  est_vram_gb=round(vram_need, 2), est_ram_gb=round(ram_need, 2))

    if uses_gpu:
        vram_limit = _usable_vram(hw, mode) if mode != "custom" else spec["vram_pct"] * hw.vram_gb / 100
        if vram_need > vram_limit:
            if mode == "ultra_gpu":
                result.ok = False
                result.error = (f"{model['title']} needs about {vram_need:.1f} GB of VRAM; "
                                f"Ultra GPU allows {vram_limit:.1f} GB. Choose a smaller model or another mode.")
                return result
            result.ok = False
            result.error = (f"{model['title']} needs about {vram_need:.1f} GB of VRAM in this mode; "
                            f"the limit is {vram_limit:.1f} GB.")
            return result

    limit_ram = _usable_ram(hw, mode) if mode != "custom" else hw.ram_gb * spec["ram_pct"] / 100
    if not uses_gpu or offload != "none":
        if ram_need > limit_ram:
            result.ok = False
            result.error = (f"{model['title']} needs about {ram_need:.1f} GB of RAM; "
                            f"this mode allows {limit_ram:.1f} GB.")
            return result

    if spec.get("experimental"):
        result.warnings.append(f"{spec.get('title', MODES.get(mode, {}).get('title', 'This mode'))} "
                               "is experimental and has not been tested on this hardware.")
    if not uses_gpu and "igpu" not in devices:
        result.warnings.append("CPU-only runs are slow. A 512 px image can take minutes on this PC.")
    if mode == "extreme":
        result.warnings.append("Extreme uses almost all memory. Close other apps first.")
    return result


def auto_mode(model_id, task, hw):
    """The fastest mode that runs this model at this size without a slow fallback.
    Falls back to the lowest mode that works, with a warning, so the app always has a plan."""
    candidates = sorted(MODES.items(), key=lambda kv: kv[1]["speed"], reverse=True)
    for name, spec in candidates:
        if spec["experimental"]:
            continue          # automatic choice never picks an untested path
        p = plan(model_id, task, hw, name)
        if p.ok:
            p.warnings.insert(0, f"Automatic choice: {spec['title']}.")
            return p
    fallback = plan(model_id, task, hw, "low")
    fallback.warnings.insert(0, "No faster mode fits this model on this PC.")
    return fallback


DEFAULT_PERFORMANCE = {"mode": "auto", "custom": {"devices": ["cpu", "ram", "gpu"], "ram_pct": 60, "vram_gb": 3.5}}


_hw_cache = None


def hardware_now():
    """The real machine, built from ai/hardware.py. Cached: detection runs external probes."""
    global _hw_cache
    if _hw_cache is None:
        from ai.hardware import detect
        from core import log
        hw = detect()
        best = hw.best_gpu()
        _hw_cache = Hardware(ram_gb=hw.ram_gb, vram_gb=best.vram_gb if best else 0.0,
                             has_igpu=hw.has_igpu(), has_npu=hw.has_npu(), ssd_free_gb=0.0)
        log.info("Performance hardware: RAM %.1f GB, VRAM %.1f GB", _hw_cache.ram_gb, _hw_cache.vram_gb)
    return _hw_cache


def resolve(perf, model_id, task, hw=None):
    """Plan for a job from the saved performance settings. `perf` is settings['performance']."""
    hw = hw or hardware_now()
    perf = perf or DEFAULT_PERFORMANCE
    mode = perf.get("mode", "auto")
    if mode == "auto":
        return auto_mode(model_id, task, hw)
    return plan(model_id, task, hw, mode, perf.get("custom"))


# Choices for the Settings page, in order: automatic, then low to high, then custom.
MODE_CHOICES = [("auto", "Automatic (recommended)")] + \
    [(k, v["title"] + (" (experimental)" if v["experimental"] else "")) for k, v in MODES.items()] + \
    [("custom", "Custom")]
