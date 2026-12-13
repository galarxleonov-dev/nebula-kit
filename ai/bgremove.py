"""Background removal (ONNX, onnxruntime; no torch). The model is the one selected in Settings → AI & models.

Each model reads its own input size and normalisation (see MODEL_NORMS). Output is the input image with
the background made transparent. Models: see ai/catalog.py (bg_remove).
"""
import pathlib
import time

import numpy as np
from PIL import Image

from ai.registry import MODELS_DIR

IMAGENET = (np.array([0.485, 0.456, 0.406], dtype=np.float32), np.array([0.229, 0.224, 0.225], dtype=np.float32))
HALF = (np.array([0.5, 0.5, 0.5], dtype=np.float32), np.array([1.0, 1.0, 1.0], dtype=np.float32))
# Normalisation per model file name (as used by the published models).
MODEL_NORMS = {"u2net": IMAGENET, "u2netp": IMAGENET, "isnet-general-use": HALF}

_sessions = {}


def model_file(model_id):
    return MODELS_DIR / "bg" / f"{model_id}.onnx"


def _session(path):
    key = str(path)
    if key not in _sessions:
        _sessions.clear()                       # one model in memory at a time
        import onnxruntime as ort
        available = ort.get_available_providers()
        providers = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider") if p in available]
        _sessions[key] = ort.InferenceSession(key, providers=providers + ["CPUExecutionProvider"])
    return _sessions[key]


def alpha_mask(img, session, norm):
    """Grey alpha mask (0-255) at the image's original size."""
    mean, std = norm
    size = session.get_inputs()[0].shape[2]
    rgb = img.convert("RGB").resize((size, size), Image.BILINEAR)
    x = (np.asarray(rgb, dtype=np.float32) / 255.0 - mean) / std
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    pred = session.run(None, {session.get_inputs()[0].name: x})[0][0, 0]
    lo, hi = float(pred.min()), float(pred.max())
    pred = (pred - lo) / (hi - lo + 1e-8)
    return Image.fromarray((pred * 255).astype(np.uint8), "L").resize(img.size, Image.BILINEAR)


def remove_background(img, model_id="u2netp", model_path=None, progress=lambda p, m: None,
                      cancelled=lambda: False):
    """Input: PIL image. Output: RGBA image with the background transparent (None if cancelled)."""
    path = pathlib.Path(model_path) if model_path else model_file(model_id)
    if not path.exists():
        raise FileNotFoundError(f"The background model '{model_id}' is not downloaded yet.")
    norm = MODEL_NORMS.get(model_id, IMAGENET)
    progress(0.1, "Loading model")
    session = _session(path)
    if cancelled():
        return None
    progress(0.5, "Finding the subject")
    mask = alpha_mask(img, session, norm)
    progress(0.9, "Applying mask")
    out = img.convert("RGBA")
    out.putalpha(mask)
    progress(1.0, "Done")
    return out


def benchmark(img, model_id, repeats=1):
    """Seconds per image for a model (used by the dev checks)."""
    remove_background(img, model_id)              # first run loads the model
    t0 = time.time()
    for _ in range(repeats):
        remove_background(img, model_id)
    return (time.time() - t0) / repeats
