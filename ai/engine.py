"""Inference engine. Heavy libraries (torch, diffusers, iopaint) are imported lazily so the app starts fast
and the Tools pages can explain clearly when something is not installed.

Every long operation takes progress(fraction, message) and cancelled() and raises Cancelled when asked."""
import importlib.util
import math
import threading
from pathlib import Path

import importlib.metadata
import numpy as np
from PIL import Image, ImageFilter

from ai.download import Cancelled
from ai.registry import by_id
from core import log

MAX_OUTPUT_MP = 120
TILE_PAD = {"realesrgan": 32, "realcugan": 32}     # context pixels around each tile; chosen by measuring seams


UPSCALERS = {      # key -> (name, description); keys are what the Tools screen stores
    "realesrgan": ("Real-ESRGAN x4plus", "Photos, textures and general images (4x native)"),
    "cugan_conservative": ("Real-CUGAN · conservative", "Anime, illustration, vector-style art. Keeps the original detail (4x native)"),
    "cugan_denoise3x": ("Real-CUGAN · strong denoise", "Anime and illustration. Removes noise and JPEG artifacts (4x native)"),
    "cugan_none": ("Real-CUGAN · no denoise", "Anime and illustration. Sharpest result, keeps existing noise (4x native)"),
}
CUGAN_FILES = {"cugan_conservative": "conservative", "cugan_denoise3x": "denoise3x", "cugan_none": "no-denoise"}
AUTOPAINT_MODELS = {
    "mat": "MAT · large-area completion",
    "powerpaint": "PowerPaint V1 · prompt-guided expansion",
}


def peft_fix_text():
    """The pip command that makes LoRA work with the diffusers that is installed here. New diffusers (0.30 and later)
    wants a new peft ('peft>=0.17.0'); the old pinned diffusers 0.27.2 wants peft 0.7.1."""
    try:
        have = tuple(int(x) for x in importlib.metadata.version("diffusers").split(".")[:2])
    except Exception:
        have = (0, 0)
    return 'pip install -U "peft>=0.17.0"' if have >= (0, 30) else 'pip install "peft==0.7.1"'


def friendly_error(exc):
    """Plain-language message for the failures people actually hit when generating."""
    text = f"{type(exc).__name__}: {exc}"
    low = text.lower()
    if "out of memory" in low or "outofmemory" in low:
        return ("Not enough GPU memory. Use a smaller size (512 px), set Settings > AI & models > Performance mode to a lower "
                "mode (it moves parts of the model to RAM), or close other programs that use the GPU.")
    if "peft backend" in low:
        return ("LoRA support (the 'peft' package) does not match the installed diffusers, so this step failed. "
                f"Run: {peft_fix_text()} then start Nebula Kit again.")
    if "cannot import name" in low or "no module named 'huggingface_hub" in low or "unexpected keyword argument" in low and "huggingface" in low:
        return ("The AI packages do not match each other. Run: pip install \"diffusers==0.27.2\" \"huggingface_hub<0.26\" "
                "\"transformers<4.50\" \"accelerate\" \"peft==0.7.1\"")
    if isinstance(exc, (OSError, ConnectionError)) or "connection" in low or "couldn't connect" in low or "offline" in low:
        return ("The model's configuration could not be downloaded. Check the internet connection once; it is stored afterwards "
                "and generating works offline.")
    if "safetensors" in low and ("header" in low or "metadata" in low or "deserializ" in low):
        return "This checkpoint file is damaged or incomplete. Download it again."
    if "size mismatch" in low or "missing key" in low or "unexpected key" in low:
        return "This checkpoint does not match the model type (SD 1.5 or SDXL) it was detected as. Try a different checkpoint."
    return text


def _is_sdxl(path):
    """The gate and the loader both use this. A .safetensors header tells SDXL from SD 1.x exactly (no tensors are
    read). Otherwise SDXL checkpoints are over 5.5 GB or carry 'xl' in the name."""
    if Path(path).suffix.lower() == ".safetensors":
        try:
            from ai.checkpoints import read_header
            keys = read_header(path)
            if any(k.startswith("conditioner.embedders.1.") for k in keys):
                return True
            if any(k.startswith("cond_stage_model.") for k in keys):
                return False
        except Exception:
            pass                                  # not a readable header: fall back to the size and name rule
    return Path(path).stat().st_size / 1e9 > 5.5 or "xl" in Path(path).name.lower()


def _sd_model_id(path):
    return "sdxl" if _is_sdxl(path) else "sd15"


class AIUnavailable(Exception):
    """A needed package or model is missing. The message is meant to be shown to the user."""


def package_ok(name):
    return importlib.util.find_spec(name) is not None


def runtime_status():
    """-> dict(torch, diffusers, iopaint, device)"""
    info = {"torch": package_ok("torch"), "diffusers": package_ok("diffusers"),
            "iopaint": package_ok("iopaint"), "device": "CPU"}
    if info["torch"]:
        import torch
        if torch.cuda.is_available():
            info["device"] = f"GPU · {torch.cuda.get_device_name(0)}"
    return info


def _noop(*_):
    pass


def _flatten(image):
    """RGB copy; transparent areas are put on white."""
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        return Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")
    return image.convert("RGB")


def _fit(image, max_side):
    """Limits the long side and makes both sides multiples of 8."""
    ratio = min(1.0, max_side / max(image.size))
    w, h = (max(64, int(side * ratio) // 8 * 8) for side in image.size)
    return image.resize((w, h), Image.LANCZOS)


def _detail_box(box, size):
    """A roughly square area around the mask, with some surroundings (used by inpaint)."""
    left, top, right, bottom = box
    longest = max(right - left, bottom - top)
    side = longest + 2 * max(32, longest // 4)
    w, h = min(side, size[0]), min(side, size[1])
    x = min(max((left + right - w) // 2, 0), size[0] - w)
    y = min(max((top + bottom - h) // 2, 0), size[1] - h)
    return (x, y, x + w, y + h)


def _is_oom(exc):
    return isinstance(exc, RuntimeError) and "out of memory" in str(exc).lower()


class Engine:
    def __init__(self):
        self._lock = threading.Lock()
        self._cache = {}            # one heavy model at a time keeps memory use sane on small machines

    # ------------------------------------------------------------ plumbing
    def _torch(self):
        if not package_ok("torch"):
            raise AIUnavailable("PyTorch is not installed. Run: pip install torch")
        import torch
        return torch

    def device(self):
        """NVIDIA through CUDA; AMD and Intel on Windows through DirectML (needs torch-directml); else CPU."""
        torch = self._torch()
        if torch.cuda.is_available():
            return torch.device("cuda")
        try:
            import torch_directml
            return torch_directml.device()
        except Exception:
            return torch.device("cpu")

    def default_tile(self):
        return 192 if self.device().type == "cpu" else 512

    def _remember(self, key, loader):
        if key not in self._cache:
            self._cache.clear()
            self._cache[key] = loader()
        return self._cache[key]

    def release(self):
        self._cache.clear()
        self.__dict__.pop("_lora_pipes", None)
        if package_ok("torch"):
            import gc
            import torch
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def _gate(self, model_id, task):
        """Checks the saved performance mode before any model loads. Raises AIUnavailable with the reason."""
        from ai.performance import resolve
        from core import Settings
        plan = resolve(Settings().data.get("performance"), model_id, task)
        if not plan.ok:
            raise AIUnavailable(plan.error)
        for w in plan.warnings:
            log.info("%s: %s", task, w)
        return plan

    def _need(self, model_id):
        spec = by_id(model_id)
        if spec is None or not spec.installed():
            raise AIUnavailable(f"{spec.name if spec else model_id} is not installed yet. "
                                "Open Settings > AI & models and download it.")
        return spec

    # ------------------------------------------------------------ upscale
    def _load_esrgan(self):
        torch = self._torch()
        from ai.archs import RRDBNet
        spec = self._need("realesrgan_x4plus")
        net = RRDBNet()
        sd = torch.load(spec.path(), map_location="cpu", weights_only=True)
        net.load_state_dict(sd.get("params_ema", sd), strict=True)
        return net.eval().to(self.device())

    def _load_cugan(self, variant):
        torch = self._torch()
        from ai.archs import UpCunet4x
        spec = self._need("realcugan")
        file = spec.path() / f"up4x-latest-{variant}.pth"
        if not file.exists():
            raise AIUnavailable(f"Real-CUGAN weights '{variant}' were not found. Re-download the model in Settings.")
        net = UpCunet4x()
        net.load_state_dict(torch.load(file, map_location="cpu", weights_only=True), strict=True)
        return net.eval().to(self.device())

    def _free_memory(self):
        if package_ok("torch"):
            import gc
            import torch
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def _with_smaller_tiles(self, run, tile):
        """run(tile). When the GPU runs out of memory the tile size is halved (down to 64 px) and the job is repeated."""
        while True:
            try:
                return run(tile)
            except RuntimeError as exc:
                current = tile or self.default_tile()
                if not _is_oom(exc) or current <= 64:
                    raise
                tile = current // 2
                log.info("Out of memory; retrying with tile size %s", tile)
                self._free_memory()

    def upscale(self, img, kind="realesrgan", scale=4, progress=_noop, cancelled=lambda: False, tile=0):
        """kind: a key of UPSCALERS. scale: 2, 3 or 4 (the networks are 4x; other scales resize that result).
        If the GPU runs out of memory the tile size is halved and the job repeated."""
        return self._with_smaller_tiles(lambda t: self._upscale(img, kind, scale, progress, cancelled, t), tile)

    def _upscale(self, img, kind, scale, progress, cancelled, tile):
        self._gate("realesrgan", "upscale")
        torch = self._torch()
        model = "realcugan" if kind in CUGAN_FILES else "realesrgan"
        variant = CUGAN_FILES.get(kind, "")
        img = img.copy()
        alpha = img.getchannel("A") if img.mode in ("RGBA", "LA") else None
        rgb = img.convert("RGB")
        w, h = rgb.size
        if w * h * 16 > MAX_OUTPUT_MP * 1_000_000:
            raise AIUnavailable(f"The result would be larger than {MAX_OUTPUT_MP} megapixels. Crop or resize the image first.")
        progress(0.02, "Loading model")
        if model == "realcugan":
            net = self._remember(("cugan", variant), lambda: self._load_cugan(variant))
            pad = TILE_PAD["realcugan"]
        else:
            net = self._remember(("esrgan",), self._load_esrgan)
            pad = TILE_PAD["realesrgan"]
        tile = tile or self.default_tile()
        dev = self.device()
        arr = np.asarray(rgb, dtype=np.float32) / 255.0
        out = np.zeros((h * 4, w * 4, 3), dtype=np.uint8)
        nx, ny = math.ceil(w / tile), math.ceil(h / tile)
        done = 0
        with torch.no_grad():
            for ty in range(ny):
                for tx in range(nx):
                    if cancelled():
                        raise Cancelled()
                    x0, y0 = tx * tile, ty * tile
                    x1, y1 = min(x0 + tile, w), min(y0 + tile, h)
                    px0, py0, px1, py1 = max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, w), min(y1 + pad, h)
                    patch = torch.from_numpy(arr[py0:py1, px0:px1]).permute(2, 0, 1)[None].to(dev)
                    res = net(patch)[0].clamp_(0, 1).permute(1, 2, 0).cpu().numpy()
                    ox, oy = (x0 - px0) * 4, (y0 - py0) * 4
                    out[y0 * 4:y1 * 4, x0 * 4:x1 * 4] = (res[oy:oy + (y1 - y0) * 4, ox:ox + (x1 - x0) * 4] * 255 + 0.5).astype(np.uint8)
                    done += 1
                    progress(0.05 + 0.93 * done / (nx * ny), f"Upscaling tile {done} of {nx * ny}")
        result = Image.fromarray(out)
        if scale != 4:
            result = result.resize((w * scale, h * scale), Image.LANCZOS)
        if alpha is not None:
            result.putalpha(alpha.resize(result.size, Image.LANCZOS))
        return result

    # ------------------------------------------------------------ healing brush (LaMa)
    def _load_lama(self):
        torch = self._torch()
        spec = self._need("lama")
        return torch.jit.load(str(spec.path()), map_location="cpu").eval().to(self.device())

    def heal(self, img, mask, grow=8, progress=_noop, cancelled=lambda: False):
        self._gate("lama", "heal")
        """img: RGB. mask: 'L', 255 where content must be removed. Only masked pixels change."""
        torch = self._torch()
        rgb = img.convert("RGB")
        m = mask.convert("L").point(lambda v: 255 if v > 0 else 0)
        if m.getbbox() is None:
            raise AIUnavailable("Paint over what you want to remove first.")
        if grow:
            m = m.filter(ImageFilter.MaxFilter(2 * grow + 1))
        progress(0.05, "Loading LaMa")
        net = self._remember(("lama",), self._load_lama)
        W, H = rgb.size
        l, t, r, b = m.getbbox()
        margin = max(128, (r - l) // 2, (b - t) // 2)
        cl, ct, cr, cb = max(l - margin, 0), max(t - margin, 0), min(r + margin, W), min(b + margin, H)
        crop_img, crop_mask = rgb.crop((cl, ct, cr, cb)), m.crop((cl, ct, cr, cb))
        cw, ch = crop_img.size
        pw, ph = (cw + 7) // 8 * 8, (ch + 7) // 8 * 8
        a = np.asarray(crop_img, dtype=np.float32) / 255.0
        k = (np.asarray(crop_mask) > 0).astype(np.float32)
        a = np.pad(a, ((0, ph - ch), (0, pw - cw), (0, 0)), mode="symmetric")
        k = np.pad(k, ((0, ph - ch), (0, pw - cw)), mode="symmetric")
        if cancelled():
            raise Cancelled()
        progress(0.3, "Removing")
        dev = self.device()
        with torch.no_grad():
            out = net(torch.from_numpy(a).permute(2, 0, 1)[None].to(dev), torch.from_numpy(k)[None, None].to(dev))
        out = (out[0].permute(1, 2, 0).clamp(0, 1).cpu().numpy()[:ch, :cw] * 255 + 0.5).astype(np.uint8)
        patch = Image.fromarray(out)
        blend = crop_mask.filter(ImageFilter.GaussianBlur(2))            # soft seam, original pixels stay untouched elsewhere
        merged = Image.composite(patch, crop_img, blend)
        result = rgb.copy()
        result.paste(merged, (cl, ct))
        progress(1.0, "Done")
        return result

    # ------------------------------------------------------------ autopainting (outpainting)
    def outpaint(self, img, ext, model="mat", prompt="", progress=_noop, cancelled=lambda: False):
        """Extend the canvas by ext = (left, top, right, bottom) pixels and fill the new area."""
        self._torch()
        left, top, right, bottom = (max(0, int(v)) for v in ext)
        if not package_ok("iopaint"):
            raise AIUnavailable("Autopainting needs the 'iopaint' package. Run: pip install iopaint")
        spec = self._need("mat" if model == "mat" else "powerpaint")
        rgb = img.convert("RGB")
        W, H = rgb.size
        nw, nh = W + left + right, H + top + bottom
        if nw * nh > 4096 * 4096:
            raise AIUnavailable("The expanded canvas is too large (limit 16 megapixels).")
        canvas = Image.new("RGB", (nw, nh))
        canvas.paste(rgb, (left, top))
        mask = Image.new("L", (nw, nh), 255)
        mask.paste(Image.new("L", (W, H), 0), (left, top))
        # a thin overlap on the source edge lets the model blend instead of leaving a visible seam
        inner = Image.new("L", (W, H), 0)
        mask.paste(inner, (left, top))
        progress(0.05, f"Loading {spec.name}")
        from iopaint.model_manager import ModelManager
        from iopaint.schema import HDStrategy, InpaintRequest
        name = "mat" if model == "mat" else "Sanster/PowerPaint-V1-stable-diffusion-inpainting"
        mm = self._remember(("iopaint", name), lambda: ModelManager(
            name=name, device=self.device(), local_files_only=True))
        cfg = InpaintRequest(hd_strategy=HDStrategy.CROP, prompt=prompt or "", negative_prompt="",
                             sd_steps=30, sd_guidance_scale=7.5)
        if model != "mat":
            cfg.powerpaint_task = "outpainting" if not prompt else "text-guided"
        if cancelled():
            raise Cancelled()
        progress(0.3, "Generating new area")
        result = mm(np.asarray(canvas), np.asarray(mask), cfg)
        out = Image.fromarray(np.asarray(result).astype(np.uint8)[:, :, ::-1])      # IOPaint returns BGR
        progress(1.0, "Done")
        return out

    def extend_to_ratio(self, img, rw, rh, progress=_noop, cancelled=lambda: False):
        """Change the aspect ratio without cutting the picture: the canvas grows on the short side and the
        new area is filled by LaMa from the surroundings. The original pixels are kept unchanged."""
        rgb = img.convert("RGB")
        w, h = rgb.size
        nw, nh = extend_size(w, h, rw, rh)
        if (nw, nh) == (w, h):
            return rgb
        if nw * nh > 4096 * 4096:
            raise AIUnavailable("The new size is too large (limit 16 megapixels).")
        ox, oy = (nw - w) // 2, (nh - h) // 2
        canvas = Image.new("RGB", (nw, nh), (0, 0, 0))
        canvas.paste(rgb, (ox, oy))
        mask = Image.new("L", (nw, nh), 255)
        mask.paste(Image.new("L", (w, h), 0), (ox, oy))
        return self.heal(canvas, mask, grow=0, progress=progress, cancelled=cancelled)

    def extend_canvas(self, img, rw, rh, ax=0.5, ay=0.5, scale=1.0, progress=_noop, cancelled=lambda: False):
        """Resize the canvas to ratio rw:rh and place the picture in it.
        ax, ay: 0 = left/top, 0.5 = centre, 1 = right/bottom. scale: picture size inside the canvas (0.2-1.0).
        The picture is only ever reduced or kept, never cut. The new area is filled by the healing model."""
        rgb = img.convert("RGB")
        CW, CH, iw, ih, ox, oy = extend_layout(rgb.width, rgb.height, rw, rh, ax, ay, scale)
        if CW * CH > 4096 * 4096:
            raise AIUnavailable("The new size is too large (limit 16 megapixels).")
        inner = rgb if (iw, ih) == rgb.size else rgb.resize((iw, ih), Image.LANCZOS)
        if (CW, CH) == (iw, ih):
            return inner
        canvas = Image.new("RGB", (CW, CH), (0, 0, 0))
        canvas.paste(inner, (ox, oy))
        mask = Image.new("L", (CW, CH), 255)
        mask.paste(Image.new("L", (iw, ih), 0), (ox, oy))
        return self.heal(canvas, mask, grow=0, progress=progress, cancelled=cancelled)

    # ------------------------------------------------------------ text to image / image to image
    def _load_sd(self, path, img2img, plan=None):
        """Loads a Stable Diffusion checkpoint. `plan` (ai/performance.py) decides GPU, CPU and offload."""
        torch = self._torch()
        if not package_ok("diffusers"):
            raise AIUnavailable("Text to image needs the 'diffusers' package. Run: pip install diffusers transformers accelerate safetensors")
        import diffusers
        xl = _is_sdxl(path)
        cls = {(False, False): diffusers.StableDiffusionPipeline, (False, True): diffusers.StableDiffusionImg2ImgPipeline,
               (True, False): diffusers.StableDiffusionXLPipeline, (True, True): diffusers.StableDiffusionXLImg2ImgPipeline}[(xl, img2img)]
        cuda = torch.cuda.is_available()
        use_gpu = cuda and (plan is None or "gpu" in plan.devices)
        offload = plan.offload if (plan is not None and use_gpu) else "none"
        dtype = torch.float16 if use_gpu else torch.float32
        kwargs = {"torch_dtype": dtype}
        if not xl:
            kwargs.update(safety_checker=None, requires_safety_checker=False,
                          config="stable-diffusion-v1-5/stable-diffusion-v1-5")
        try:                                    # configs were cached when the model was downloaded
            pipe = cls.from_single_file(str(path), local_files_only=True, **kwargs)
        except Exception as exc:
            log.info("Offline load failed (%s); trying online", exc)
            pipe = cls.from_single_file(str(path), **kwargs)
        if offload == "model":
            pipe.enable_model_cpu_offload()      # parts move to the GPU only while they run
        elif offload == "sequential":
            pipe.enable_sequential_cpu_offload()
        elif use_gpu:
            pipe = pipe.to(self.device())
        else:
            pipe = pipe.to("cpu")
        pipe.set_progress_bar_config(disable=True)
        try:
            from ai.performance import hardware_now
            small_gpu = use_gpu and hardware_now().vram_gb <= 6.5
        except Exception:
            small_gpu = False
        if small_gpu or not use_gpu:             # slower but much lighter on memory
            pipe.enable_attention_slicing()
        if hasattr(pipe, "enable_vae_slicing"):
            pipe.enable_vae_slicing()
        return pipe

    def _run_sd(self, pipe, steps, progress, cancelled, **kw):
        def on_step(p, step, timestep, cb_kwargs):
            if cancelled():
                raise Cancelled()
            progress(0.1 + 0.88 * (step + 1) / steps, f"Step {step + 1} of {steps}")
            return cb_kwargs
        return pipe(num_inference_steps=steps, callback_on_step_end=on_step, **kw).images[0]

    @staticmethod
    def _peft_ready():
        """True when diffusers can use LoRA: 'peft' is installed and its version suits this diffusers.
        diffusers decides this itself (USE_PEFT_BACKEND); asking it is safer than guessing from version numbers."""
        if not package_ok("peft"):
            return False
        try:
            from diffusers.utils import USE_PEFT_BACKEND
            return bool(USE_PEFT_BACKEND)
        except Exception:
            return False

    def _apply_loras(self, pipe, loras):
        """loras: list of (file path, weight). Untested with real LoRA files in this build (see HANDOFF).

        With no LoRA selected this does NOTHING unless this very pipeline had a LoRA loaded earlier. It used to call
        pipe.unload_lora_weights() on every generation; diffusers answers that with "ValueError: PEFT backend is
        required for this method." whenever 'peft' is missing or does not suit the installed diffusers, which
        stopped plain text to image even though no LoRA was used."""
        loaded = self.__dict__.setdefault("_lora_pipes", set())       # ids of pipelines that currently hold a LoRA
        if not loras:
            if id(pipe) in loaded:                                    # remove the LoRA used by the previous run
                try:
                    pipe.unload_lora_weights()
                except Exception as exc:                              # never let clean-up stop a generation
                    log.info("Could not unload the previous LoRA: %s", exc)
                loaded.discard(id(pipe))
            return
        if not self._peft_ready():
            raise AIUnavailable("LoRA needs a working 'peft' package that matches diffusers. "
                                f"Run: {peft_fix_text()}   (or remove the LoRA to generate without it)")
        if id(pipe) in loaded and hasattr(pipe, "unload_lora_weights"):
            try:
                pipe.unload_lora_weights()
            except Exception as exc:
                log.info("Could not unload the previous LoRA: %s", exc)
            loaded.discard(id(pipe))
        names, weights = [], []
        for i, (path, weight) in enumerate(loras):
            name = f"lora{i}"
            try:
                pipe.load_lora_weights(str(Path(path).parent), weight_name=Path(path).name, adapter_name=name)
            except Exception as exc:
                raise AIUnavailable(f"This LoRA does not match the checkpoint ({Path(path).name}): {exc}")
            names.append(name)
            weights.append(float(weight))
            loaded.add(id(pipe))
        pipe.set_adapters(names, adapter_weights=weights)

    def txt2img(self, checkpoint, prompt, negative="", steps=25, guidance=7.5, width=512, height=512,
                seed=-1, progress=_noop, cancelled=lambda: False, loras=()):
        self._gate(_sd_model_id(checkpoint), "txt2img")
        torch = self._torch()
        progress(0.02, "Loading checkpoint")
        pipe = self._remember(("sd", str(checkpoint), False), lambda: self._load_sd(checkpoint, False))
        self._apply_loras(pipe, loras)
        gen = torch.Generator(self.device().type).manual_seed(seed if seed >= 0 else int(np.random.randint(0, 2**31 - 1)))
        return self._run_sd(pipe, steps, progress, cancelled, prompt=prompt, negative_prompt=negative or None,
                            width=width, height=height, guidance_scale=guidance, generator=gen)

    def img2img(self, checkpoint, image, prompt, negative="", strength=0.6, steps=25, guidance=7.5,
                seed=-1, progress=_noop, cancelled=lambda: False, loras=()):
        self._gate(_sd_model_id(checkpoint), "img2img")
        torch = self._torch()
        progress(0.02, "Loading checkpoint")
        pipe = self._remember(("sd", str(checkpoint), True), lambda: self._load_sd(checkpoint, True))
        self._apply_loras(pipe, loras)
        gen = torch.Generator(self.device().type).manual_seed(seed if seed >= 0 else int(np.random.randint(0, 2**31 - 1)))
        w, h = image.size
        scale = min(1.0, 1024 / max(w, h))
        init = image.convert("RGB").resize((max(64, int(w * scale) // 8 * 8), max(64, int(h * scale) // 8 * 8)), Image.LANCZOS)
        return self._run_sd_i2i(pipe, steps, strength, progress, cancelled, prompt, negative, init, guidance, gen)

    def _run_sd_i2i(self, pipe, steps, strength, progress, cancelled, prompt, negative, init, guidance, gen):
        total = max(1, int(steps * strength))

        def on_step(p, step, timestep, cb_kwargs):
            if cancelled():
                raise Cancelled()
            progress(0.1 + 0.88 * (step + 1) / total, f"Step {step + 1} of {total}")
            return cb_kwargs
        return pipe(prompt=prompt, negative_prompt=negative or None, image=init, strength=strength,
                    num_inference_steps=steps, guidance_scale=guidance, generator=gen,
                    callback_on_step_end=on_step).images[0]

    # ------------------------------------------------------------------ A1111-style generation
    def _weighted_embeds(self, pipe, prompt, negative, clip_skip):
        """Prompt weights such as (word:1.3) through the 'compel' package. None when it is not installed or the
        model is SDXL (weights are then removed from the prompt instead)."""
        if not package_ok("compel"):
            return None
        from compel import Compel
        from ai import a1111
        compel = Compel(tokenizer=pipe.tokenizer, text_encoder=pipe.text_encoder, truncate_long_prompts=False,
                        hidden_states_type="penultimate" if clip_skip > 1 else "last")
        cond = compel(a1111.to_compel(prompt))
        neg = compel(a1111.to_compel(negative or ""))
        cond, neg = compel.pad_conditioning_tensors_to_same_length([cond, neg])
        return {"prompt_embeds": cond, "negative_prompt_embeds": neg}

    def _generator(self, torch, seed):
        """A seeded random generator on the compute device; falls back to the CPU where the device has none."""
        try:
            return torch.Generator(self.device().type).manual_seed(seed)
        except Exception:
            return torch.Generator("cpu").manual_seed(seed)

    def generate(self, params, checkpoint, image=None, loras=(), progress=_noop, cancelled=lambda: False):
        """Text to image (image=None) or image to image with A1111 settings. Errors are turned into plain messages."""
        try:
            return self._generate(params, checkpoint, image, loras, progress, cancelled)
        except (Cancelled, AIUnavailable):
            raise
        except Exception as exc:
            log.error("Generation failed | %s", self.diagnostics())
            raise AIUnavailable(friendly_error(exc)) from exc

    def diagnostics(self):
        """One line of facts for the log: versions, device and memory."""
        info = {}
        for mod in ("torch", "diffusers", "transformers", "huggingface_hub", "accelerate", "safetensors", "compel", "peft"):
            try:
                info[mod] = importlib.metadata.version(mod) if package_ok(mod) else "missing"
            except Exception:
                info[mod] = "?"
        try:
            import torch
            info["cuda"] = torch.cuda.is_available()
            info["device"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
        except Exception:
            pass
        return info

    def _generate(self, params, checkpoint, image=None, loras=(), progress=_noop, cancelled=lambda: False):
        """Text to image (image=None) or image to image, with A1111 settings (ai/a1111.py GenParams).
        Returns a list of PIL images: batch_count x batch_size. Not tested with real weights in this build."""
        from ai import a1111
        p = params.validate()
        img2img = image is not None
        plan = self._gate(_sd_model_id(checkpoint), "img2img" if img2img else "txt2img")
        torch = self._torch()
        xl = _is_sdxl(checkpoint)
        progress(0.02, "Loading checkpoint")
        pipe = self._remember(("sd", str(checkpoint), img2img, plan.offload, plan.devices),
                              lambda: self._load_sd(checkpoint, img2img, plan))
        self._apply_loras(pipe, loras)
        a1111.apply_sampler(pipe, p.sampler, p.schedule)

        prompt, negative = p.prompt, p.negative
        kw = {}
        if a1111.has_weights(prompt) or a1111.has_weights(negative):
            embeds = None if xl else self._weighted_embeds(pipe, prompt, negative, p.clip_skip)
            if embeds:
                kw.update(embeds)
                prompt = negative = None
            else:
                log.info("Prompt weights removed: the 'compel' package is not installed or the model is SDXL")
                prompt, negative = a1111.strip_weights(prompt), a1111.strip_weights(negative)
        if prompt is not None:
            kw["prompt"] = prompt
            kw["negative_prompt"] = negative or None
        if p.clip_skip > 1 and "prompt_embeds" not in kw:
            kw["clip_skip"] = p.clip_skip - 1            # A1111 counts from 1, diffusers from 0

        if img2img:
            w, h = image.size
            scale = min(1.0, 1024 / max(w, h))
            kw["image"] = image.convert("RGB").resize((max(64, int(w * scale) // 8 * 8), max(64, int(h * scale) // 8 * 8)),
                                                      Image.LANCZOS)
            kw["strength"] = p.denoise
            steps_run = max(1, int(p.steps * p.denoise))
        else:
            kw["width"], kw["height"] = p.width, p.height
            steps_run = p.steps

        base_seed = p.seed if p.seed >= 0 else int(np.random.randint(0, 2**31 - 1 - p.batch_count))
        results = []
        for n in range(p.batch_count):
            def on_step(pipe_, step, timestep, cb_kwargs, n=n):
                if cancelled():
                    raise Cancelled()
                done = (n + (step + 1) / steps_run) / p.batch_count
                progress(0.1 + 0.85 * done, f"Image {n + 1} of {p.batch_count} · step {step + 1} of {steps_run}")
                return cb_kwargs
            gen = self._generator(torch, base_seed + n)
            out = pipe(num_inference_steps=p.steps, guidance_scale=p.cfg, generator=gen,
                       num_images_per_prompt=p.batch_size, callback_on_step_end=on_step, **kw)
            for im in out.images:
                im.info["nk_seed"] = base_seed + n
            results.extend(out.images)
        if p.hires and not img2img:
            results = [self._hires(pipe, checkpoint, img, p, kw, torch, base_seed, progress, cancelled) for img in results]
        return results

    def _hires(self, pipe, checkpoint, img, p, kw, torch, seed, progress, cancelled):
        """Hires fix: enlarge the image, then run image to image over it at a low denoising strength."""
        import diffusers
        xl = _is_sdxl(checkpoint)
        cls = diffusers.StableDiffusionXLImg2ImgPipeline if xl else diffusers.StableDiffusionImg2ImgPipeline
        i2i = cls(**pipe.components)               # shares the loaded model; nothing is copied or reloaded
        big = img.resize((int(img.width * p.hires_scale) // 8 * 8, int(img.height * p.hires_scale) // 8 * 8), Image.LANCZOS)
        extra = {k: v for k, v in kw.items() if k in ("prompt", "negative_prompt", "prompt_embeds", "negative_prompt_embeds", "clip_skip")}
        steps = p.hires_steps or p.steps
        total = max(1, int(steps * p.hires_denoise))

        def on_step(pipe_, step, timestep, cb_kwargs):
            if cancelled():
                raise Cancelled()
            progress(0.95 + 0.04 * (step + 1) / total, "Hires fix")
            return cb_kwargs
        gen = self._generator(torch, seed)
        return i2i(image=big, strength=p.hires_denoise, num_inference_steps=steps, guidance_scale=p.cfg, generator=gen,
                   callback_on_step_end=on_step, **extra).images[0]

    # ------------------------------------------------------------ merged from Image Studio
    # Inpainting with a Stable Diffusion checkpoint, selecting an area by words (CLIPSeg) and upscaling with any
    # ESRGAN-family model file. Not tested with real weights in this build (see HANDOFF).
    def _load_inpaint(self, checkpoint, plan):
        """An inpainting pipeline built from the same checkpoint (components are shared, nothing is copied)."""
        import diffusers
        base = self._load_sd(checkpoint, False, plan)
        pipe = diffusers.AutoPipelineForInpainting.from_pipe(base, torch_dtype=base.dtype)
        if plan is not None and plan.offload == "model" and "gpu" in plan.devices:
            pipe.enable_model_cpu_offload()      # the derived pipeline needs its own offload hooks
        return pipe

    def inpaint(self, checkpoint, image, mask, prompt, negative="", strength=0.9, steps=30, guidance=7.0, seed=-1,
                only_masked=True, sampler=None, schedule="Automatic", progress=_noop, cancelled=lambda: False,
                loras=()):
        """Repaints the white area of mask (grayscale, white = change) with a normal SD 1.x or SDXL checkpoint.
        only_masked=True redraws just the painted area at the model's full resolution (good for small things such
        as faces); False redraws the whole picture at up to 768 px (SD) or 1024 px (SDXL) and scales it back.
        Pixels well outside the mask stay untouched. Returns an RGB image."""
        try:
            return self._inpaint(checkpoint, image, mask, prompt, negative, strength, steps, guidance, seed,
                                 only_masked, sampler, schedule, progress, cancelled, loras)
        except (Cancelled, AIUnavailable):
            raise
        except Exception as exc:
            log.error("Inpaint failed | %s", self.diagnostics())
            raise AIUnavailable(friendly_error(exc)) from exc

    def _inpaint(self, checkpoint, image, mask, prompt, negative, strength, steps, guidance, seed, only_masked,
                 sampler, schedule, progress, cancelled, loras):
        from ai import a1111
        if int(steps * strength) < 1:
            raise AIUnavailable("Raise the steps or the strength (steps x strength must be at least 1).")
        rgb = _flatten(image)
        m = mask.convert("L").resize(rgb.size)
        if m.getbbox() is None:
            raise AIUnavailable("The mask is empty: paint over the area first.")
        try:                                     # 9-channel inpainting checkpoints need a different pipeline
            from ai.checkpoints import inspect
            if inspect(checkpoint).kind == "sd15_inpaint":
                raise AIUnavailable("This is a dedicated inpainting checkpoint. Choose a normal SD 1.5 or SDXL "
                                    "checkpoint; it is used for inpainting as well.")
        except AIUnavailable:
            raise
        except Exception:
            pass                                 # not a readable safetensors file: the loader reports it
        plan = self._gate(_sd_model_id(checkpoint), "img2img")      # same weights and memory as image to image
        torch = self._torch()
        xl = _is_sdxl(checkpoint)
        progress(0.02, "Loading checkpoint")
        pipe = self._remember(("sd-inpaint", str(checkpoint), plan.offload, plan.devices),
                              lambda: self._load_inpaint(checkpoint, plan))
        self._apply_loras(pipe, loras)
        a1111.apply_sampler(pipe, sampler or a1111.DEFAULT_SAMPLER, schedule)

        if only_masked:
            area = _detail_box(m.getbbox(), rgb.size)
        else:
            area = (0, 0, *rgb.size)
        crop, crop_mask = rgb.crop(area), m.crop(area)
        if only_masked:
            ratio = (1024 if xl else 512) / max(crop.size)          # small areas are enlarged to the model's size
            work = crop.resize(tuple(max(64, round(side * ratio / 8) * 8) for side in crop.size), Image.LANCZOS)
        else:
            work = _fit(crop, 1024 if xl else 768)
        used = seed if seed >= 0 else int(np.random.randint(0, 2**31 - 1))
        total = max(1, int(steps * strength))

        def on_step(pipe_, step, timestep, cb_kwargs):
            if cancelled():
                raise Cancelled()
            progress(0.1 + 0.88 * (step + 1) / total, f"Step {step + 1} of {total}")
            return cb_kwargs
        result = pipe(prompt=prompt, negative_prompt=negative or None, image=work,
                      mask_image=crop_mask.resize(work.size), width=work.width, height=work.height,
                      strength=strength, num_inference_steps=steps, guidance_scale=guidance,
                      generator=self._generator(torch, used), callback_on_step_end=on_step).images[0]
        soft = crop_mask.filter(ImageFilter.GaussianBlur(3))        # soft edge; the rest of the picture is untouched
        patch = Image.composite(result.resize(crop.size, Image.LANCZOS), crop, soft)
        out = rgb.copy()
        out.paste(patch, area[:2])
        out.info["nk_seed"] = used
        progress(1.0, "Done")
        return out

    def _load_clipseg(self):
        from transformers import CLIPSegForImageSegmentation, CLIPSegProcessor
        name = "CIDAS/clipseg-rd64-refined"
        try:                                     # stored in the model cache after the first download
            processor = CLIPSegProcessor.from_pretrained(name, local_files_only=True)
            model = CLIPSegForImageSegmentation.from_pretrained(name, local_files_only=True)
        except Exception as exc:
            log.info("Offline load of the selection model failed (%s); trying online", exc)
            processor = CLIPSegProcessor.from_pretrained(name)
            model = CLIPSegForImageSegmentation.from_pretrained(name)
        torch = self._torch()
        return processor, model.to("cuda" if torch.cuda.is_available() else "cpu").eval()

    def auto_mask(self, img, target, threshold=0.4, grow=15, progress=_noop, cancelled=lambda: False):
        """Selects `target` (for example 'shirt') by words with CLIPSeg and returns a mask: 'L', 255 on the match.
        The model (about 600 MB) is downloaded on first use. grow widens the mask (pixels, made odd)."""
        target = (target or "").strip()
        if not target:
            raise AIUnavailable("Type what to select, for example: shirt")
        torch = self._torch()
        if not package_ok("transformers"):
            raise AIUnavailable("Selecting by words needs the 'transformers' package. Run: pip install \"transformers<4.50\"")
        try:
            progress(0.05, "Loading selection model")
            processor, model = self._remember(("clipseg",), self._load_clipseg)
            if cancelled():
                raise Cancelled()
            progress(0.5, "Finding the area")
            device = next(model.parameters()).device
            inputs = processor(text=[target], images=[_flatten(img)], return_tensors="pt", padding=True).to(device)
            with torch.inference_mode():
                scores = torch.sigmoid(model(**inputs).logits).squeeze().float().cpu().numpy()
        except (Cancelled, AIUnavailable):
            raise
        except Exception as exc:
            log.error("Selection failed | %s", self.diagnostics())
            raise AIUnavailable(friendly_error(exc)) from exc
        mask = Image.fromarray((scores > threshold).astype(np.uint8) * 255).resize(img.size, Image.NEAREST)
        if mask.getbbox() is None:
            raise AIUnavailable(f"Could not find '{target}'. Try other words or a lower threshold.")
        if grow and grow > 1:
            mask = mask.filter(ImageFilter.MaxFilter(int(grow) | 1))        # MaxFilter needs an odd size
        progress(1.0, "Done")
        return mask

    def _load_custom_upscaler(self, path):
        try:
            from spandrel import ImageModelDescriptor, ModelLoader
        except ImportError:
            raise AIUnavailable("Using your own upscale model needs the 'spandrel' package. Run: pip install spandrel")
        if Path(path).suffix.lower() == ".ckpt":
            raise AIUnavailable(".ckpt files can run code when loaded. Convert the model to .safetensors or .pth first.")
        model = ModelLoader().load_from_file(str(path))          # spandrel reads .pth with a restricted unpickler
        if not isinstance(model, ImageModelDescriptor):
            raise AIUnavailable("This file is not an image upscale or restoration model.")
        if model.input_channels != 3 or model.output_channels != 3:
            raise AIUnavailable("Only models that take and return colour (RGB) images are supported.")
        return model.to(self.device()).eval()

    def upscale_custom(self, img, path, scale=0, progress=_noop, cancelled=lambda: False, tile=0):
        """Upscales with any ESRGAN-family model file (.pth, .pt, .safetensors) that spandrel can read.
        scale=0 keeps the model's own factor; another value resizes the result. Keeps transparency.
        The performance planner has no profile for custom models; it checks the memory as for Real-ESRGAN."""
        return self._with_smaller_tiles(
            lambda t: self._upscale_custom(img, path, scale, progress, cancelled, t), tile)

    def _upscale_custom(self, img, path, scale, progress, cancelled, tile):
        self._gate("realesrgan", "upscale")
        torch = self._torch()
        progress(0.02, "Loading model")
        net = self._remember(("custom-upscale", str(path)), lambda: self._load_custom_upscaler(path))
        s = int(net.scale)
        alpha = img.getchannel("A") if img.mode in ("RGBA", "LA") else None
        rgb = img.convert("RGB")
        w, h = rgb.size
        if w * h * s * s > MAX_OUTPUT_MP * 1_000_000:
            raise AIUnavailable(f"The result would be larger than {MAX_OUTPUT_MP} megapixels. Crop or resize the image first.")
        tile, pad = tile or self.default_tile(), TILE_PAD["realesrgan"]
        dev = self.device()
        arr = np.asarray(rgb, dtype=np.float32) / 255.0
        out = np.zeros((h * s, w * s, 3), dtype=np.uint8)
        nx, ny = math.ceil(w / tile), math.ceil(h / tile)
        done = 0
        with torch.no_grad():
            for ty in range(ny):
                for tx in range(nx):
                    if cancelled():
                        raise Cancelled()
                    x0, y0 = tx * tile, ty * tile
                    x1, y1 = min(x0 + tile, w), min(y0 + tile, h)
                    px0, py0, px1, py1 = max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, w), min(y1 + pad, h)
                    patch = torch.from_numpy(arr[py0:py1, px0:px1]).permute(2, 0, 1)[None].to(dev)
                    res = net(patch)[0].clamp_(0, 1).permute(1, 2, 0).cpu().numpy()
                    ox, oy = (x0 - px0) * s, (y0 - py0) * s
                    out[y0 * s:y1 * s, x0 * s:x1 * s] = (res[oy:oy + (y1 - y0) * s, ox:ox + (x1 - x0) * s] * 255 + 0.5).astype(np.uint8)
                    done += 1
                    progress(0.05 + 0.93 * done / (nx * ny), f"Upscaling tile {done} of {nx * ny}")
        result = Image.fromarray(out)
        if scale and scale != s:
            result = result.resize((w * scale, h * scale), Image.LANCZOS)
        if alpha is not None:
            result.putalpha(alpha.resize(result.size, Image.LANCZOS))
        return result


def extend_size(w, h, rw, rh):
    """Smallest canvas with ratio rw:rh that contains the whole image (nothing is cropped)."""
    target = rw / rh
    if w / h < target:
        nw, nh = round(h * target), h          # too narrow: add width
    else:
        nw, nh = w, round(w / target)          # too wide or too tall: add height
    return max(nw, w), max(nh, h)


def extend_layout(w, h, rw, rh, ax=0.5, ay=0.5, scale=1.0):
    """Shared by the preview and the run, so they always agree.
    Returns (canvas_w, canvas_h, picture_w, picture_h, picture_x, picture_y)."""
    CW, CH = extend_size(w, h, rw, rh)                       # smallest canvas of that ratio that holds the picture
    s = max(0.2, min(1.0, float(scale)))
    iw, ih = max(1, round(w * s)), max(1, round(h * s))
    ox = round((CW - iw) * max(0.0, min(1.0, ax)))
    oy = round((CH - ih) * max(0.0, min(1.0, ay)))
    return CW, CH, iw, ih, ox, oy


def resize_image(img, width, height):
    """Plain high-quality resize (no model)."""
    return img.resize((max(1, int(width)), max(1, int(height))), Image.LANCZOS)


ENGINE = Engine()
