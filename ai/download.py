"""Resumable downloads (GitHub releases, Hugging Face, Civitai, any direct link), zip extraction,
and Hugging Face repository snapshots. All of it reports progress and honours cancellation."""
import hashlib
import shutil
import socket
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

CHUNK = 512 * 1024
USER_AGENT = "NebulaKit/1.3 (+https://github.com/galarxleonov-dev/nebula-kit)"
TOKEN_HOSTS = ("civitai.com", "huggingface.co")      # the API key is never sent anywhere else


class Cancelled(Exception):
    pass


class DownloadError(Exception):
    pass


def md5_of(path, block=4 * 1024 * 1024):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(block):
            h.update(chunk)
    return h.hexdigest()


def sha256_of(path, block=4 * 1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(block):
            h.update(chunk)
    return h.hexdigest()


def request_headers(url, token="", have=0):
    """Headers for a download. The API key is added only for Civitai and Hugging Face."""
    from urllib.parse import urlparse
    headers = {"User-Agent": USER_AGENT}
    host = (urlparse(url).hostname or "").lower()
    if token and host.endswith(TOKEN_HOSTS):
        headers["Authorization"] = f"Bearer {token}"
    if have:
        headers["Range"] = f"bytes={have}-"
    return headers


def http_download(url, dest, progress=None, cancelled=lambda: False, token="", md5="", retries=4, sha256=""):
    """Download `url` to `dest`. Resumes from dest.part when the server supports ranges.
    progress(done_bytes, total_bytes, bytes_per_second)."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            have = part.stat().st_size if part.exists() else 0
            req = urllib.request.Request(url, headers=request_headers(url, token, have))
            try:
                resp = urllib.request.urlopen(req, timeout=30)
            except urllib.error.HTTPError as e:
                if e.code == 416 and have:           # already complete
                    break
                if e.code in (401, 403) and "civitai.com" in url:
                    raise DownloadError("Civitai needs your API key for this file. Add it in Settings → AI & models.")
                raise
            with resp:
                status = getattr(resp, "status", 200)
                length = int(resp.headers.get("Content-Length") or 0)
                if status == 206:
                    total = have + length
                else:                                  # server ignored the range: start over
                    have, total = 0, length
                mode = "ab" if status == 206 else "wb"
                done, last_t, last_done = have, time.monotonic(), have
                with open(part, mode) as f:
                    while True:
                        if cancelled():
                            raise Cancelled()
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        now = time.monotonic()
                        if progress and now - last_t >= 0.4:
                            progress(done, total, (done - last_done) / (now - last_t))
                            last_t, last_done = now, done
                if total and done < total:
                    raise DownloadError(f"connection closed early ({done} of {total} bytes)")
            break
        except Cancelled:
            raise
        except (urllib.error.URLError, socket.timeout, ConnectionError, DownloadError, OSError) as e:
            if attempt == retries:
                raise DownloadError(str(e)) from e
            time.sleep(min(2 ** attempt, 8))
    if md5 and md5_of(part) != md5:
        part.unlink(missing_ok=True)
        raise DownloadError("checksum mismatch; the file was removed, try again")
    if sha256 and sha256_of(part) != sha256.lower():
        part.unlink(missing_ok=True)
        raise DownloadError("checksum mismatch; the file was removed, try again")
    part.replace(dest)
    if progress:
        size = dest.stat().st_size
        progress(size, size, 0.0)
    return dest


def extract_zip(zip_path, out_dir, keep_prefixes=(), cancelled=lambda: False):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if cancelled():
                raise Cancelled()
            name = Path(info.filename).name
            if info.is_dir() or not name:
                continue
            if keep_prefixes and not any(name.startswith(p) for p in keep_prefixes):
                continue
            with z.open(info) as src, open(out_dir / name, "wb") as dst:   # flat: ignores any path inside the zip
                shutil.copyfileobj(src, dst)


SKIP_SUFFIXES = (".ckpt", ".onnx", ".msgpack", ".h5", ".png", ".jpg", ".jpeg", ".gif", ".mp4", ".md")


def hf_snapshot(repo_id, progress=None, cancelled=lambda: False, token="", max_file_mb=0, mark_complete=True):
    """Download a Hugging Face model repository into the HF cache (the layout diffusers expects).
    Skips formats diffusers does not need, .bin files that have a .safetensors twin, and full-precision
    weights that have an fp16 twin (IOPaint and Nebula Kit load the fp16 variant). max_file_mb limits the
    download to small files (configs and tokenizers) when only those are needed."""
    from huggingface_hub import HfApi, snapshot_download
    from tqdm.auto import tqdm

    api = HfApi(token=token or None)
    info = api.model_info(repo_id, files_metadata=True)
    files = {s.rfilename: (s.size or 0) for s in info.siblings}
    stems = {Path(f).with_suffix("") for f in files if f.endswith(".safetensors")}
    names = set(files)

    def has_fp16_twin(f):
        return f.endswith(".safetensors") and ".fp16." not in f and f.replace(".safetensors", ".fp16.safetensors") in names

    wanted = [f for f in files
              if not f.lower().endswith(SKIP_SUFFIXES) and not f.startswith(".")
              and not (f.endswith(".bin") and Path(f).with_suffix("") in stems)
              and not has_fp16_twin(f)
              and not (max_file_mb and files[f] > max_file_mb * 1_000_000)]
    total = sum(files[f] for f in wanted)
    state = {"done": 0, "t": time.monotonic(), "last": 0}

    class Bar(tqdm):
        def __init__(self, *a, **kw):
            kw.pop("name", None)
            kw["disable"] = True
            super().__init__(*a, **kw)
            self._is_bytes = kw.get("unit") == "B"

        def update(self, n=1):
            if self._is_bytes:
                if cancelled():
                    raise Cancelled()
                state["done"] += n
                now = time.monotonic()
                if progress and now - state["t"] >= 0.5:
                    progress(state["done"], total, (state["done"] - state["last"]) / (now - state["t"]))
                    state["t"], state["last"] = now, state["done"]
            return super().update(n)

    try:
        snapshot_download(repo_id, allow_patterns=wanted, tqdm_class=Bar, max_workers=2, token=token or None)
    except Cancelled:
        raise
    except Exception as e:
        raise DownloadError(str(e)) from e
    from core import log
    if mark_complete:           # marker so a half-finished snapshot is never mistaken for a finished one
        from ai.registry import HF_HOME
        (HF_HOME / "hub" / ("models--" + repo_id.replace("/", "--")) / ".nebula_complete").write_text("ok", encoding="utf-8")
    if progress:
        progress(total, total, 0.0)
    log.info("Hugging Face snapshot ready: %s (%d files)", repo_id, len(wanted))
