"""Finds the current download of a Civitai model through Civitai's API, so no download link is hard-coded.

resolve(25694) asks https://civitai.com/api/v1/models/25694 and returns the newest version's main .safetensors file
with its size and SHA-256. Pickle files (.ckpt, .pt) are never chosen. Civitai may ask for an API key before it
sends a file; the key is added in Settings → AI & models (Civitai token).
"""
import json
import urllib.request
from dataclasses import dataclass

API = "https://civitai.com/api/v1/models/{id}"
USER_AGENT = "NebulaKit/1.3 (+https://github.com/galarxleonov-dev/nebula-kit)"


class CivitaiError(Exception):
    pass


@dataclass
class ResolvedFile:
    url: str
    filename: str
    size_bytes: int
    sha256: str
    version: str
    base_model: str


def _get_json(url, token=""):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resolve(model_id, token="", fetch=None, base_model=""):
    """The newest version's main safetensors file. `base_model` (for example 'SD 1.5') filters versions when given."""
    fetch = fetch or (lambda url: _get_json(url, token))
    try:
        data = fetch(API.format(id=model_id))
    except Exception as exc:
        raise CivitaiError(f"Civitai could not be reached: {exc}")
    versions = data.get("modelVersions") or []
    if base_model:
        versions = [v for v in versions if (v.get("baseModel") or "").startswith(base_model)]
    if not versions:
        raise CivitaiError("This model has no matching version on Civitai.")
    version = versions[0]                                   # Civitai lists the newest version first
    files = [f for f in version.get("files", []) if f.get("type", "Model") == "Model"]
    safe = [f for f in files if (f.get("metadata") or {}).get("format") == "SafeTensor" or f.get("name", "").lower().endswith(".safetensors")]
    if not safe:
        raise CivitaiError("This version has no .safetensors file (pickle files are not downloaded).")
    chosen = next((f for f in safe if f.get("primary")), safe[0])
    sha = ((chosen.get("hashes") or {}).get("SHA256") or "").lower()
    url = chosen.get("downloadUrl") or version.get("downloadUrl") or ""
    if not url:
        raise CivitaiError("Civitai gave no download link for this file.")
    return ResolvedFile(url=url, filename=chosen.get("name", "model.safetensors"),
                        size_bytes=int(float(chosen.get("sizeKB") or 0) * 1024), sha256=sha,
                        version=version.get("name", ""), base_model=version.get("baseModel", ""))
