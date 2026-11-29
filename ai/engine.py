"""Inference engine. Heavy libraries (torch, diffusers, iopaint) are imported lazily so the app starts fast
and the Tools pages can explain clearly when something is not installed.

Every long operation takes progress(fraction, message) and cancelled() and raises Cancelled when asked."""
import importlib.util
import math
import threading
from pathlib import Path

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
        if package_ok("torch"):
            import gc
            import torch
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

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

    def upscale(self, img, kind="realesrgan", scale=4, progress=_noop, cancelled=lambda: False, tile=0):
        """kind: a key of UPSCALERS. scale: 2, 3 or 4 (the networks are 4x; other scales resize that result)."""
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
    def _load_sd(self, path, img2img):
        torch = self._torch()
        if not package_ok("diffusers"):
            raise AIUnavailable("Text to image needs the 'diffusers' package. Run: pip install diffusers transformers accelerate safetensors")
        import diffusers
        size_gb = Path(path).stat().st_size / 1e9
        xl = size_gb > 5.5 or "xl" in Path(path).name.lower()
        cls = {(False, False): diffusers.StableDiffusionPipeline, (False, True): diffusers.StableDiffusionImg2ImgPipeline,
               (True, False): diffusers.StableDiffusionXLPipeline, (True, True): diffusers.StableDiffusionXLImg2ImgPipeline}[(xl, img2img)]
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        kwargs = {"torch_dtype": dtype}
        if not xl:
            kwargs.update(safety_checker=None, requires_safety_checker=False,
                          config="stable-diffusion-v1-5/stable-diffusion-v1-5")
        try:                                    # configs were cached when the model was downloaded
            pipe = cls.from_single_file(str(path), local_files_only=True, **kwargs)
        except Exception as exc:
            log.info("Offline load failed (%s); trying online", exc)
            pipe = cls.from_single_file(str(path), **kwargs)
        pipe = pipe.to(self.device())
        pipe.set_progress_bar_config(disable=True)
        return pipe

    def _run_sd(self, pipe, steps, progress, cancelled, **kw):
        def on_step(p, step, timestep, cb_kwargs):
            if cancelled():
                raise Cancelled()
            progress(0.1 + 0.88 * (step + 1) / steps, f"Step {step + 1} of {steps}")
            return cb_kwargs
        return pipe(num_inference_steps=steps, callback_on_step_end=on_step, **kw).images[0]

    def txt2img(self, checkpoint, prompt, negative="", steps=25, guidance=7.5, width=512, height=512,
                seed=-1, progress=_noop, cancelled=lambda: False):
        torch = self._torch()
        progress(0.02, "Loading checkpoint")
        pipe = self._remember(("sd", str(checkpoint), False), lambda: self._load_sd(checkpoint, False))
        gen = torch.Generator(self.device().type).manual_seed(seed if seed >= 0 else int(np.random.randint(0, 2**31 - 1)))
        return self._run_sd(pipe, steps, progress, cancelled, prompt=prompt, negative_prompt=negative or None,
                            width=width, height=height, guidance_scale=guidance, generator=gen)

    def img2img(self, checkpoint, image, prompt, negative="", strength=0.6, steps=25, guidance=7.5,
                seed=-1, progress=_noop, cancelled=lambda: False):
        torch = self._torch()
        progress(0.02, "Loading checkpoint")
        pipe = self._remember(("sd", str(checkpoint), True), lambda: self._load_sd(checkpoint, True))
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
