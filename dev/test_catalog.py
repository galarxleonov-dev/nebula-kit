"""Checks for ai/catalog.py and the registry wiring. Run: python dev/test_catalog.py (no GPU needed)."""
import sys, tempfile, pathlib, json
sys.path.insert(0, ".")
import core
core.Settings.FILE = pathlib.Path(tempfile.mkdtemp()) / "settings.json"
from ai import catalog as C
import ai.registry as R
C.free_gb = lambda path: 50.0      # fixed free disk: the test does not depend on this machine

# Defaults follow the hardware rank and the free disk.
assert C.default_for("bg_remove", "C", free=1).id == "u2netp"      # too little disk: lightest
assert C.default_for("bg_remove", "C", free=20).id == "u2net"      # CPU, room for the mid model
assert C.default_for("bg_remove", "B", free=20).id == "isnet-general-use"
assert C.default_for("bg_remove", "A", free=20).id == "isnet-general-use"
assert C.default_for("txt2img", "C", free=20) is None              # SD does not suit CPU-only PCs
assert C.default_for("txt2img", "A", free=20).id == "epicrealism"      # the chosen default wins over SDXL
assert C.default_for("txt2img", "B", free=20).id == "epicrealism"   # SD Turbo is non-commercial: never default

# Every default is verified and commercial, for every task and rank.
for task in C.TASKS:
    for rank in "CBA":
        d = C.default_for(task, rank, free=50)
        if d is not None:
            assert d.commercial and d.status == "available", (task, rank, d.id)
            if task == "bg_remove":
                assert d.verified, d.id

# The user's choice wins over the default, and must match the task.
assert C.selected_id("bg_remove", {"bg_remove": "u2netp"}, "A", free=20) == "u2netp"
assert C.selected_id("bg_remove", {"bg_remove": "sdxl_base"}, "A", free=20) != "sdxl_base"   # wrong task: ignored
assert C.selected_id("bg_remove", {}, "A", free=20) == "isnet-general-use"

# Background choices are downloaded from the catalog itself: each has a link, a hash and a target file.
# (Upscale, healing and the other registry models keep their links in ai/registry.py.)
for c in C.for_task("bg_remove"):
    assert c.verified and c.url and len(c.md5) == 32 and c.target, c.id

# Registry: every verified bg choice is downloadable, and the first-launch set includes the default bg model.
bg_ids = {m.id for m in R.OPTIONAL}
assert {"u2netp", "u2net", "isnet-general-use"} <= bg_ids
R.set_tier("cpu")
assert "u2net" in [m.id for m in R.required()] or "u2netp" in [m.id for m in R.required()]
R.set_tier("gpu_mid")
assert "isnet-general-use" in [m.id for m in R.required()]

# Ranks from VRAM.
assert C.rank_for_vram(0) == "C" and C.rank_for_vram(4) == "B" and C.rank_for_vram(8) == "A"
print("catalog checks passed")
