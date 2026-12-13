"""Blending the results of two (or more) upscale models into one image.

Weighted: a weighted average of the results, pixel by pixel. Weights are relative (3 and 1 mean 75% / 25%).
Detail:   the smooth colours are the weighted average; the fine detail (edges, texture) comes from the result of the
          model with the largest weight. Use it when one model draws detail better and the other keeps colours better.
All results are resized to the size of the first one before blending. Works on any PIL images.
"""
import numpy as np
from PIL import Image, ImageFilter

MODES = ("weighted", "detail")


def _normalised(weights, n):
    w = np.asarray(weights if weights else [1.0] * n, dtype=np.float32)
    if w.shape != (n,) or w.sum() <= 0:
        raise ValueError("Blend weights must be one positive number per result.")
    return w / w.sum()


def blend(images, weights=None, mode="weighted"):
    if not images:
        raise ValueError("Nothing to blend.")
    if mode not in MODES:
        raise ValueError(f"Unknown blend mode: {mode}")
    size = images[0].size
    arrays = [np.asarray(im.convert("RGBA").resize(size, Image.LANCZOS), dtype=np.float32) for im in images]
    w = _normalised(weights, len(arrays))
    if mode == "weighted" or len(arrays) == 1:
        out = sum(a * wi for a, wi in zip(arrays, w))
    else:
        # smooth part: the weighted average of every result with its fine detail removed
        blurred = [np.asarray(im.convert("RGBA").resize(size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(radius=2)),
                              dtype=np.float32) for im in images]
        smooth = sum(b * wi for b, wi in zip(blurred, w))
        # fine detail: taken from the result with the largest weight
        strongest = int(np.argmax(w))
        detail = arrays[strongest] - blurred[strongest]
        out = smooth + detail
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
