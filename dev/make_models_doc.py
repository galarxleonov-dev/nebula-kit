"""Writes MODELS.md from ai/catalog.py, so the list in the docs always matches the app. Run: python dev/make_models_doc.py"""
import sys, pathlib
sys.path.insert(0, ".")
from ai import catalog as C

RANK_TEXT = {"A": "A · high (GPU 8 GB+)", "B": "B · mid (GPU 4–8 GB)", "C": "C · low (CPU, or GPU under 4 GB)"}
lines = ["# Nebula Kit AI models", "",
         "Generated from `ai/catalog.py` by `dev/make_models_doc.py`. Edit the catalog, then run the script again.", "",
         "## Ranks", ""]
for k, v in RANK_TEXT.items():
    lines.append(f"- **{v}**")
lines += ["", "A model is listed under every rank it runs on. The default for a task is chosen from the rank of "
          "your PC and the free disk space (see `ai/catalog.py`). You can change any choice in Settings → AI & models.", ""]
for task, title in C.TASKS.items():
    items = C.for_task(task)
    if not items:
        continue
    lines += [f"## {title}", "", "| Model | Rank | Size | Quality | Speed | Licence | Requirements | Status | Note |",
              "|---|---|---|---|---|---|---|---|---|"]
    for c in items:
        size = f"{'≈' if c.approx else ''}{c.size_mb} MB"
        status = "planned (not built)" if c.status == "planned" else ("verified" if c.verified else "not tested here")
        if not c.commercial:
            status += ", non-commercial"
        lines.append(f"| {c.name} | {', '.join(c.ranks)} | {size} | {c.quality}/5 | {c.speed}/5 | {c.license} | "
                     f"{c.needs} | {status} | {c.note} |")
    lines.append("")
pathlib.Path("MODELS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("MODELS.md written")
