"""'Check image generation': what is installed, what the GPU can do, and what to run when something is wrong.
Each line is (level, text) with level 'ok', 'warn' or 'fail'. The text report can be copied and sent for support."""
import importlib.metadata
import importlib.util
import sys

PINS = {                       # package -> (rule, pip requirement that fixes it)
    "diffusers": ("== 0.27.2", "diffusers==0.27.2"),
    "huggingface_hub": ("< 0.26", "huggingface_hub<0.26"),
    "transformers": ("< 4.50", "transformers<4.50"),
    "peft": ("== 0.7.1", "peft==0.7.1"),
}


def _version(name):
    try:
        return importlib.metadata.version(name)
    except Exception:
        return None


def _tuple(v):
    out = []
    for part in (v or "").split("."):
        digits = "".join(c for c in part if c.isdigit())
        if not digits:
            break
        out.append(int(digits))
    return tuple(out)


def _allowed(version, rule):
    op, _, wanted = rule.partition(" ")
    have, want = _tuple(version), _tuple(wanted)
    if not have:
        return None
    return have == want if op == "==" else have < want


def check():
    from ai import registry as R
    from ai.performance import hardware_now, resolve
    from core import Settings
    lines = [("ok", f"Python {sys.version.split()[0]}")]

    # PyTorch and the GPU
    if importlib.util.find_spec("torch") is None:
        lines.append(("fail", "PyTorch is not installed. Run: pip install torch"))
    else:
        try:
            import torch
            ver = _version("torch") or "version unknown"
            if torch.cuda.is_available():
                lines.append(("ok", f"PyTorch {ver}, GPU: {torch.cuda.get_device_name(0)}"))
            else:
                from ai import runtime
                gpu = runtime.nvidia_gpu_name()
                if gpu and "+cpu" in ver:
                    lines.append(("fail", f"PyTorch {ver} is the CPU-only build, but this PC has an NVIDIA GPU ({gpu}), so images "
                                          f"are made on the processor and are slow. Close Nebula Kit and double-click "
                                          f"install_gpu_torch.bat in the app folder."))
                elif gpu:
                    lines.append(("fail", f"PyTorch {ver} cannot use the NVIDIA GPU ({gpu}). Update the NVIDIA driver, "
                                          f"close Nebula Kit and double-click install_gpu_torch.bat in the app folder."))
                else:
                    lines.append(("warn", f"PyTorch {ver} found no NVIDIA GPU (CUDA). Generation will run on the CPU, which is slow."))
        except Exception as exc:
            lines.append(("fail", f"PyTorch is installed but cannot start: {exc}"))

    # the packages that must match each other
    for name, (rule, fix) in PINS.items():
        if importlib.util.find_spec(name) is None:
            level = "warn" if name == "peft" else "fail"
            lines.append((level, f"{name} is missing. Run: pip install \"{fix}\"" + (" (needed for LoRA)" if name == "peft" else "")))
            continue
        ver = _version(name)
        ok = _allowed(ver, rule)
        if ok is None:
            lines.append(("warn", f"{name}: version could not be read"))
        elif ok:
            lines.append(("ok", f"{name} {ver}"))
        else:
            lines.append(("fail" if name in ("diffusers", "huggingface_hub") else "warn",
                          f"{name} {ver} does not match what Nebula Kit was built with ({rule}). Run: pip install \"{fix}\""))
    for name in ("accelerate", "safetensors"):
        lines.append(("ok", f"{name} {_version(name) or ''}".strip()) if importlib.util.find_spec(name)
                     else ("fail", f"{name} is missing. Run: pip install {name}"))
    lines.append(("ok", f"compel {_version('compel') or ''}".strip()) if importlib.util.find_spec("compel")
                 else ("warn", "compel is missing, so prompt weights like (word:1.3) are ignored. Run: pip install compel"))

    # checkpoints and LoRA
    cks = R.installed_checkpoints()
    if cks:
        lines.append(("ok", "Checkpoints: " + ", ".join(f"{p.stem} ({p.stat().st_size / 1e9:.1f} GB)" for p in cks)))
    else:
        lines.append(("fail", "No checkpoint is installed. Download epiCRealism (Settings > AI & models, needs a Civitai API key "
                              "for some files) or upload a .safetensors checkpoint."))
    n_lora = len(list(R.LORAS.glob("*.safetensors"))) if R.LORAS.is_dir() else 0
    lines.append(("ok", f"LoRA files: {n_lora}"))

    # does the saved performance mode allow the job on this PC?
    try:
        hw = hardware_now()
        lines.append(("ok", f"This PC: {hw.vram_gb:.1f} GB GPU memory, {hw.ram_gb:.1f} GB RAM"))
        perf = Settings().data.get("performance")
        plan = resolve(perf, "sd15", "txt2img")
        if plan.ok:
            lines.append(("ok", f"Performance mode '{plan.mode}' can run Stable Diffusion 1.5 (offload: {plan.offload}, "
                                f"about {plan.est_vram_gb} GB GPU memory)"))
        else:
            lines.append(("fail", f"The performance mode blocks Stable Diffusion 1.5: {plan.error}"))
    except Exception as exc:
        lines.append(("warn", f"Performance check skipped: {exc}"))
    return lines


def report_text(lines=None):
    mark = {"ok": "[ OK ]", "warn": "[ !  ]", "fail": "[FAIL]"}
    lines = lines if lines is not None else check()
    bad = sum(1 for lv, _ in lines if lv == "fail")
    head = "Image generation check: " + ("everything needed is in place." if not bad else f"{bad} problem(s) found.")
    return head + "\n" + "\n".join(f"{mark[lv]} {text}" for lv, text in lines)
