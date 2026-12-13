"""Checks and installs a model file the user uploads (Settings → AI & models → Add model).

Only .safetensors files are accepted. .ckpt and .pt files are Python pickles and can run code when loaded,
so they are refused. The header of a .safetensors file is read (no tensors are loaded), so a bad or cut-off file
is caught before it is copied. The kind of model is found from its tensor names:
  sd15          Stable Diffusion 1.5 (4 input channels)
  sd15_inpaint  Stable Diffusion 1.5 inpainting (9 input channels)
  sdxl          SDXL base or refiner
  lora          LoRA adapter (goes to the loras folder)
"""
import json
import os
import re
import shutil
import struct
from dataclasses import dataclass
from pathlib import Path

MAX_HEADER = 100 * 1024 * 1024
DEST_FOLDER = {"sd15": "checkpoints", "sd15_inpaint": "checkpoints", "sdxl": "checkpoints", "lora": "loras"}
KIND_TEXT = {"sd15": "Stable Diffusion 1.5", "sd15_inpaint": "Stable Diffusion 1.5 inpainting",
             "sdxl": "SDXL", "lora": "LoRA"}


class CheckpointError(Exception):
    pass


@dataclass
class Inspection:
    kind: str
    dtypes: str
    tensors: int
    size_gb: float


def read_header(path):
    size = os.path.getsize(path)
    if size < 16:
        raise CheckpointError("The file is too small to be a model.")
    with open(path, "rb") as f:
        raw_len = f.read(8)
        (n,) = struct.unpack("<Q", raw_len)
        if n <= 0 or n > MAX_HEADER or 8 + n > size:
            raise CheckpointError("The file header is damaged, or the file is not a safetensors model.")
        try:
            header = json.loads(f.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise CheckpointError("The file header is not valid.")
    for name, info in header.items():
        if name == "__metadata__":
            continue
        try:
            _, end = info["data_offsets"]
        except (KeyError, TypeError, ValueError):
            raise CheckpointError(f"Tensor '{name}' has no data location.")
        if 8 + n + end > size:
            raise CheckpointError("The file is cut short: tensor data is missing.")
    return header


def inspect(path):
    path = Path(path)
    if path.suffix.lower() == ".ckpt":
        raise CheckpointError(".ckpt files can run code when loaded. Convert the model to .safetensors first.")
    if path.suffix.lower() != ".safetensors":
        raise CheckpointError("Only .safetensors models can be uploaded.")
    header = read_header(path)
    keys = [k for k in header if k != "__metadata__"]
    if not keys:
        raise CheckpointError("The file has no model weights.")
    if any(k.startswith("conditioner.embedders.1.") for k in keys):
        kind = "sdxl"
    elif any(re.search(r"lora_(down|up|A|B)\b|lora_unet", k) for k in keys):
        kind = "lora"
    elif "model.diffusion_model.input_blocks.0.0.weight" in header:
        channels = header["model.diffusion_model.input_blocks.0.0.weight"]["shape"][1]
        kind = "sd15_inpaint" if channels == 9 else "sd15"
    else:
        raise CheckpointError("This is not a Stable Diffusion checkpoint or LoRA that Nebula Kit knows.")
    dtypes = ",".join(sorted({header[k]["dtype"] for k in keys}))
    return Inspection(kind, dtypes, len(keys), path.stat().st_size / 1e9)


def _safe_name(name):
    stem, suffix = os.path.splitext(name)
    stem = re.sub(r"[^\w .\-]+", "_", stem).strip(" .") or "model"
    return stem + suffix.lower()


def _unique(path):
    if not path.exists():
        return path
    n = 1
    while True:
        cand = path.with_name(f"{path.stem}-{n}{path.suffix}")
        if not cand.exists():
            return cand
        n += 1


PICKLE_EXTS = (".pth", ".pt", ".bin")


def convert_pickle(src, out_dir):
    """Loads a .pth / .pt / .bin state dict with torch.load(weights_only=True) (which refuses any code in the file)
    and writes it as .safetensors into out_dir. Needs PyTorch. Returns the new path.
    Not tested in this build: PyTorch could not be installed in the build sandbox."""
    try:
        import torch
        from safetensors.torch import save_file
    except ImportError:
        raise CheckpointError("This model is a pickle file (.pth / .pt / .bin). Checking it safely needs PyTorch. "
                              "Install PyTorch, or convert the model to .safetensors first.")
    try:
        state = torch.load(str(src), map_location="cpu", weights_only=True)
    except Exception:
        raise CheckpointError("This file contains more than model weights, so it was refused for safety.")
    for key in ("params_ema", "params", "state_dict"):
        if isinstance(state, dict) and isinstance(state.get(key), dict):
            state = state[key]
    tensors = {k: v.contiguous() for k, v in state.items() if torch.is_tensor(v)} if isinstance(state, dict) else {}
    if not tensors:
        raise CheckpointError("No model weights were found in this file.")
    out = Path(out_dir) / (Path(src).stem + ".safetensors")
    save_file(tensors, str(out))
    return out


def install(src, models_dir):
    """Checks the file and copies it to the right folder. Returns (path, Inspection). Raises CheckpointError."""
    src = Path(src)
    if src.suffix.lower() in PICKLE_EXTS:
        import tempfile
        tmp_dir = Path(tempfile.mkdtemp(prefix="nk_convert_"))
        try:
            converted = convert_pickle(src, tmp_dir)
            return install(converted, models_dir)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    info = inspect(src)
    dest_dir = Path(models_dir) / DEST_FOLDER[info.kind]
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = _unique(dest_dir / _safe_name(src.name))
    part = target.with_name(target.name + ".part")
    try:
        shutil.copyfile(src, part)
        if part.stat().st_size != src.stat().st_size:
            raise CheckpointError("The copy did not finish. Try again.")
        part.replace(target)
    finally:
        if part.exists():
            part.unlink()
    return target, info
