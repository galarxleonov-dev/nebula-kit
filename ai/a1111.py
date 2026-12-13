"""AUTOMATIC1111-compatible generation settings for Stable Diffusion.

What is supported (and where):
  prompt and negative prompt, sampler (Euler a, Euler, LMS, Heun, DPM2, DPM2 a, DPM++ 2S a, DPM++ 2M, DPM++ SDE,
  DPM++ 2M Karras, DPM++ SDE Karras, DDIM, PLMS, UniPC), schedule type (Automatic, Karras), steps, CFG scale, seed,
  width and height (multiples of 8), batch count and batch size, clip skip, denoising strength (image to image),
  hires fix (scale, steps, denoising), prompt weights such as (word:1.3) ((word)) [word], <lora:name:weight> tags,
  and the A1111 'parameters' text (written into PNG files and read back).
Not supported: restore faces, seamless tiling, ControlNet, scripts and extensions (these are A1111 features that
need extra models or code that Nebula Kit does not include).
The functions here need no PyTorch, so they can be tested anywhere. apply_sampler imports diffusers when called.
"""
import re
from dataclasses import dataclass, field, fields
from pathlib import Path

# A1111 sampler name -> (diffusers scheduler class, scheduler options)
SAMPLERS = {
    "Euler a": ("EulerAncestralDiscreteScheduler", {}),
    "Euler": ("EulerDiscreteScheduler", {}),
    "LMS": ("LMSDiscreteScheduler", {}),
    "Heun": ("HeunDiscreteScheduler", {}),
    "DPM2": ("KDPM2DiscreteScheduler", {}),
    "DPM2 a": ("KDPM2AncestralDiscreteScheduler", {}),
    "DPM++ 2S a": ("DPMSolverSinglestepScheduler", {}),
    "DPM++ 2M": ("DPMSolverMultistepScheduler", {"algorithm_type": "dpmsolver++"}),
    "DPM++ SDE": ("DPMSolverMultistepScheduler", {"algorithm_type": "sde-dpmsolver++"}),
    "DPM++ 2M Karras": ("DPMSolverMultistepScheduler", {"algorithm_type": "dpmsolver++", "use_karras_sigmas": True}),
    "DPM++ SDE Karras": ("DPMSolverMultistepScheduler", {"algorithm_type": "sde-dpmsolver++", "use_karras_sigmas": True}),
    "DDIM": ("DDIMScheduler", {}),
    "PLMS": ("PNDMScheduler", {}),
    "UniPC": ("UniPCMultistepScheduler", {}),
}
SCHEDULES = ("Automatic", "Karras")
DEFAULT_SAMPLER = "DPM++ 2M Karras"


@dataclass
class GenParams:
    prompt: str = ""
    negative: str = ""
    sampler: str = DEFAULT_SAMPLER
    schedule: str = "Automatic"
    steps: int = 20
    cfg: float = 7.0
    seed: int = -1                 # -1 = random
    width: int = 512
    height: int = 512
    batch_count: int = 1           # images made one after another (seed + 1 each)
    batch_size: int = 1            # images made at once (needs more memory)
    clip_skip: int = 1             # A1111 numbering: 1 = last layer, 2 = second to last
    denoise: float = 0.6           # image to image only
    hires: bool = False
    hires_scale: float = 2.0
    hires_steps: int = 0           # 0 = same as steps
    hires_denoise: float = 0.5

    def validate(self):
        """Returns a corrected copy; raises ValueError with a readable message for impossible values."""
        p = GenParams(**{f.name: getattr(self, f.name) for f in fields(self)})
        if p.sampler not in SAMPLERS:
            raise ValueError(f"Unknown sampler: {p.sampler}")
        if p.schedule not in SCHEDULES:
            raise ValueError(f"Unknown schedule type: {p.schedule}")
        p.steps = _clamp_int(p.steps, 1, 150, "Steps")
        p.cfg = _clamp(p.cfg, 1.0, 30.0)
        p.seed = int(p.seed) if int(p.seed) >= -1 else -1
        p.width = _round8(_clamp_int(p.width, 64, 2048, "Width"))
        p.height = _round8(_clamp_int(p.height, 64, 2048, "Height"))
        p.batch_count = _clamp_int(p.batch_count, 1, 16, "Batch count")
        p.batch_size = _clamp_int(p.batch_size, 1, 8, "Batch size")
        p.clip_skip = _clamp_int(p.clip_skip, 1, 12, "Clip skip")
        p.denoise = _clamp(p.denoise, 0.05, 1.0)
        p.hires_scale = _clamp(p.hires_scale, 1.0, 4.0)
        p.hires_steps = _clamp_int(p.hires_steps, 0, 150, "Hires steps")
        p.hires_denoise = _clamp(p.hires_denoise, 0.05, 1.0)
        return p


def _clamp(v, lo, hi):
    return max(lo, min(hi, float(v)))


def _clamp_int(v, lo, hi, name):
    try:
        return int(max(lo, min(hi, int(v))))
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a whole number.")


def _round8(v):
    return max(64, (int(v) // 8) * 8)


def apply_sampler(pipe, sampler, schedule="Automatic"):
    """Sets the pipeline's scheduler to the A1111 sampler. 'Karras' schedule turns on Karras sigmas where supported."""
    import diffusers
    class_name, options = SAMPLERS[sampler]
    options = dict(options)
    if schedule == "Karras" and class_name in ("EulerDiscreteScheduler", "LMSDiscreteScheduler", "HeunDiscreteScheduler",
                                               "KDPM2DiscreteScheduler", "KDPM2AncestralDiscreteScheduler",
                                               "DPMSolverMultistepScheduler", "DPMSolverSinglestepScheduler"):
        options["use_karras_sigmas"] = True
    cls = getattr(diffusers, class_name)
    pipe.scheduler = cls.from_config(pipe.scheduler.config, **options)
    return pipe


# ---------------------------------------------------------------- prompt weights (the A1111 syntax)
_ATTENTION = re.compile(r"""\\\(|\\\)|\\\[|\\\]|\\\\|\\|\(|\[|:([+-]?[.\d]+)\)|\)|\]|[^\\()\[\]:]+|:""", re.X)
_BREAK = re.compile(r"\s*\bBREAK\b\s*", re.S)


def parse_weights(text):
    """'a (red:1.3) cat, [blurry]' -> [['a ', 1.0], ['red', 1.3], [' cat, ', 1.0], ['blurry', 0.909]]"""
    res, round_open, square_open = [], [], []

    def multiply(start, factor):
        for i in range(start, len(res)):
            res[i][1] *= factor
    for m in _ATTENTION.finditer(text):
        piece, weight = m.group(0), m.group(1)
        if piece.startswith("\\") and len(piece) > 1:
            res.append([piece[1:], 1.0])
        elif piece == "(":
            round_open.append(len(res))
        elif piece == "[":
            square_open.append(len(res))
        elif weight is not None and round_open:
            multiply(round_open.pop(), float(weight))
        elif piece == ")" and round_open:
            multiply(round_open.pop(), 1.1)
        elif piece == "]" and square_open:
            multiply(square_open.pop(), 1 / 1.1)
        else:
            for part in _BREAK.split(piece):
                if part:
                    res.append([part, 1.0])
    for pos in round_open:
        multiply(pos, 1.1)
    for pos in square_open:
        multiply(pos, 1 / 1.1)
    if not res:
        return [["", 1.0]]
    merged = [res[0]]
    for seg in res[1:]:
        if abs(seg[1] - merged[-1][1]) < 1e-9:
            merged[-1][0] += seg[0]
        else:
            merged.append(seg)
    return [[t, round(w, 4)] for t, w in merged]


def has_weights(text):
    return any(abs(w - 1.0) > 1e-6 for _, w in parse_weights(text))


def strip_weights(text):
    """The prompt with the weight syntax removed (used when no weighting engine is installed)."""
    return "".join(t for t, _ in parse_weights(text)).strip()


def to_compel(text):
    """A1111 weights -> compel syntax: 'a (red:1.3) cat' -> 'a (red)1.3 cat'."""
    out = []
    for seg, w in parse_weights(text):
        out.append(seg if abs(w - 1.0) < 1e-6 else f"({seg.strip()}){w:g} ")
    return re.sub(r" {2,}", " ", "".join(out)).strip()


# ---------------------------------------------------------------- <lora:name:weight> tags
_LORA_TAG = re.compile(r"<lora:([^:<>]+):(-?[\d.]+)>", re.I)


def extract_loras(prompt, lora_dir):
    """Returns (prompt without the tags, [(file path, weight)], [names that were not found])."""
    available = {p.stem.lower(): p for p in Path(lora_dir).glob("*.safetensors")} if Path(lora_dir).is_dir() else {}
    found, missing = [], []
    for name, weight in _LORA_TAG.findall(prompt):
        path = available.get(name.strip().lower())
        if path is None:
            missing.append(name)
        else:
            found.append((path, float(weight)))
    pieces = [x.strip() for x in _LORA_TAG.sub("", prompt).split(",")]
    clean = ", ".join(x for x in pieces if x)
    return clean, found, missing


def lora_tag(name, weight):
    return f"<lora:{name}:{weight:g}>"


# ---------------------------------------------------------------- the A1111 'parameters' text
def infotext(p, model_name="", extra=None):
    """The text A1111 writes into PNG files, so images made here can be opened in A1111 and the other way round."""
    lines = [p.prompt.strip()]
    if p.negative.strip():
        lines.append(f"Negative prompt: {p.negative.strip()}")
    parts = [f"Steps: {p.steps}", f"Sampler: {p.sampler}", f"Schedule type: {p.schedule}", f"CFG scale: {p.cfg:g}",
             f"Seed: {p.seed}", f"Size: {p.width}x{p.height}"]
    if model_name:
        parts.append(f"Model: {model_name}")
    if p.clip_skip > 1:
        parts.append(f"Clip skip: {p.clip_skip}")
    if p.denoise < 1.0 and (extra or {}).get("img2img"):
        parts.append(f"Denoising strength: {p.denoise:g}")
    if p.hires:
        parts += [f"Denoising strength: {p.hires_denoise:g}", f"Hires upscale: {p.hires_scale:g}",
                  f"Hires steps: {p.hires_steps or p.steps}"]
    lines.append(", ".join(parts))
    return "\n".join(lines)


_FIELD = re.compile(r'\s*([\w ]+):\s*("(?:\\.|[^\\"])+"|[^,]*)(?:,|$)')


def parse_infotext(text):
    """Reads A1111 'parameters' text into a GenParams (unknown fields are ignored). Returns (params, model_name)."""
    lines = [l for l in text.replace("\r", "").split("\n")]
    settings_idx = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].startswith("Steps:")), None)
    fields_text = lines[settings_idx] if settings_idx is not None else ""
    body = lines[:settings_idx] if settings_idx is not None else lines
    neg_idx = next((i for i, l in enumerate(body) if l.startswith("Negative prompt:")), None)
    prompt = "\n".join(body[:neg_idx] if neg_idx is not None else body).strip()
    negative = ""
    if neg_idx is not None:
        negative = "\n".join([body[neg_idx][len("Negative prompt:"):].strip()] + body[neg_idx + 1:]).strip()
    kv = {k.strip(): v.strip().strip('"') for k, v in _FIELD.findall(fields_text)}
    p = GenParams(prompt=prompt, negative=negative)
    if "Steps" in kv:
        p.steps = int(float(kv["Steps"]))
    if kv.get("Sampler") in SAMPLERS:
        p.sampler = kv["Sampler"]
    if kv.get("Schedule type") in SCHEDULES:
        p.schedule = kv["Schedule type"]
    if "CFG scale" in kv:
        p.cfg = float(kv["CFG scale"])
    if "Seed" in kv:
        p.seed = int(float(kv["Seed"]))
    if "Size" in kv and "x" in kv["Size"]:
        w, h = kv["Size"].lower().split("x", 1)
        p.width, p.height = int(w), int(h)
    if "Clip skip" in kv:
        p.clip_skip = int(float(kv["Clip skip"]))
    if "Denoising strength" in kv:
        p.denoise = float(kv["Denoising strength"])
    if "Hires upscale" in kv:
        p.hires, p.hires_scale = True, float(kv["Hires upscale"])
        p.hires_steps = int(float(kv.get("Hires steps", 0)))
        p.hires_denoise = float(kv.get("Denoising strength", p.hires_denoise))
    return p, kv.get("Model", "")
