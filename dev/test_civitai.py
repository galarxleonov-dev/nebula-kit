"""epiCRealism default: Civitai API parsing, SHA-256, token safety, hardware minimum, and the splash set.
No network needed (the Civitai API response is a sample with Civitai's documented field names).
Run: python dev/test_civitai.py"""
import sys, tempfile, pathlib, hashlib
sys.path.insert(0, ".")
import core
core.Settings.FILE = pathlib.Path(tempfile.mkdtemp()) / "settings.json"
from ai import civitai, catalog as C, download as D, registry as R
from ai.manager import resolved_download

API = {"modelVersions": [
    {"name": "v5 PureEvolution", "baseModel": "SD 1.5", "downloadUrl": "https://civitai.com/api/download/models/1",
     "files": [{"name": "epicrealism_pickle.ckpt", "type": "Model", "metadata": {"format": "PickleTensor"}, "primary": False,
                "sizeKB": 4100000, "hashes": {"SHA256": "AA"}, "downloadUrl": "https://civitai.com/api/download/models/1?type=Model&format=PickleTensor"},
               {"name": "epicrealism_pureEvolutionV5.safetensors", "type": "Model", "metadata": {"format": "SafeTensor", "fp": "fp16"},
                "primary": True, "sizeKB": 2051234, "hashes": {"SHA256": "ABCDEF0123"}, "downloadUrl": "https://civitai.com/api/download/models/1?type=Model&format=SafeTensor"},
               {"name": "preview.png", "type": "Training Data"}]},
    {"name": "old XL", "baseModel": "SDXL 1.0", "files": []}]}
r = civitai.resolve(25694, fetch=lambda url: API, base_model="SD 1.5")
assert r.filename.endswith(".safetensors") and "SafeTensor" in r.url and r.sha256 == "abcdef0123" and r.size_bytes == 2051234 * 1024
print("Civitai API: the safetensors file is chosen, the pickle file is never chosen, SHA-256 read:", r.filename)
for bad, msg in (({"modelVersions": []}, "no matching"), ({"modelVersions": [{"baseModel": "SD 1.5", "files": [{"name": "a.ckpt", "type": "Model"}]}]}, "safetensors")):
    try:
        civitai.resolve(1, fetch=lambda url, b=bad: b); raise AssertionError("accepted")
    except civitai.CivitaiError as e:
        assert msg in str(e)
def offline(url): raise OSError("no network")
try:
    civitai.resolve(1, fetch=offline); raise AssertionError
except civitai.CivitaiError as e:
    assert "could not be reached" in str(e)
print("Civitai errors are readable (no version, no safetensors, offline): OK")

# the API key goes to Civitai and Hugging Face only
assert D.request_headers("https://civitai.com/api/download/models/1", "KEY")["Authorization"] == "Bearer KEY"
assert D.request_headers("https://huggingface.co/x/y", "KEY")["Authorization"] == "Bearer KEY"
assert "Authorization" not in D.request_headers("https://github.com/a/b/releases/download/v1/x.zip", "KEY")
assert "Authorization" not in D.request_headers("https://evil.example.com/civitai.com/x", "KEY")
assert D.request_headers("https://github.com/x", "", have=100)["Range"] == "bytes=100-"
print("API key sent only to civitai.com and huggingface.co: OK")

# SHA-256 is checked
tmp = pathlib.Path(tempfile.mkdtemp()); f = tmp / "x.bin"; f.write_bytes(b"hello")
assert D.sha256_of(f) == hashlib.sha256(b"hello").hexdigest()

# the worker's download: resolver -> file name, target path, checksum and token reach the downloader
spec = next(m for m in R.OPTIONAL if m.id == "epicrealism")
assert spec.resolver == "civitai:25694" and spec.path().name == "epicrealism.safetensors"
got = {}
resolved_download(spec, None, lambda: False, token="TOKEN", resolve=lambda i, token, base_model: civitai.resolve(i, token, lambda u: API, base_model),
                  download=lambda url, dest, prog, canc, token, **k: got.update(url=url, dest=str(dest), token=token, **k))
assert got["sha256"] == "abcdef0123" and got["dest"].endswith("checkpoints/epicrealism.safetensors") and got["token"] == "TOKEN", got
print("download uses the resolved link, saves as checkpoints/epicrealism.safetensors, verifies SHA-256: OK")

# hardware minimum (GPU 4 GB, RAM 8 GB, disk) decides whether the splash downloads it
assert C.default_download("txt2img", "B", 50, vram_gb=4, ram_gb=16).id == "epicrealism"
assert C.default_download("txt2img", "A", 50, vram_gb=12, ram_gb=32).id == "epicrealism"
assert C.default_download("txt2img", "C", 50, vram_gb=0, ram_gb=32) is None          # no dedicated GPU
assert C.default_download("txt2img", "B", 50, vram_gb=4, ram_gb=6) is None           # too little RAM
assert C.default_download("txt2img", "B", 3, vram_gb=4, ram_gb=16) is None           # not enough free disk
print("minimum hardware: 4 GB GPU + 8 GB RAM + free disk; below it nothing is downloaded: OK")

# the splash's required set
import ai.performance as P
from ai.performance import Hardware
C.free_gb = lambda path: 50.0
P._hw_cache = Hardware(ram_gb=16, vram_gb=4)
R.set_tier("gpu_small")
assert "epicrealism" in [m.id for m in R.required()]
P._hw_cache = Hardware(ram_gb=16, vram_gb=0)
R.set_tier("cpu")
assert "epicrealism" not in [m.id for m in R.required()]
P._hw_cache = Hardware(ram_gb=4, vram_gb=4)
R.set_tier("gpu_small")
assert "epicrealism" not in [m.id for m in R.required()]
print("splash downloads: included for a 4 GB GPU PC, left out for CPU-only and low-RAM PCs: OK")
print("civitai checks passed")
