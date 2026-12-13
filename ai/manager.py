"""Downloads and installs models in a background thread, one at a time. Reports progress, speed and errors."""
import time

from PySide6.QtCore import QObject, QThread, Signal

from ai import registry as R
from ai.download import Cancelled, DownloadError, extract_zip, hf_snapshot, http_download
from core import log


def resolved_download(spec, prog, cancelled, token="", resolve=None, download=http_download):
    """Downloads a model whose link is asked from the site (spec.resolver 'civitai:<id>') and checks its SHA-256."""
    kind, _, ident = spec.resolver.partition(":")
    if kind != "civitai":
        raise DownloadError(f"Unknown download source: {spec.resolver}")
    from ai import civitai
    from core import Settings
    token = token or Settings().data.get("civitai_token", "")
    try:
        found = (resolve or civitai.resolve)(ident, token=token, base_model="SD 1.5")
    except civitai.CivitaiError as exc:
        raise DownloadError(str(exc))
    log.info("Civitai file for %s: %s (%s)", spec.name, found.filename, found.version)
    return download(found.url, spec.path(), prog, cancelled, token, retries=4, sha256=found.sha256)


class _Worker(QThread):
    progress = Signal(str, int, int, float)      # id, done, total, bytes/s
    status = Signal(str, str, str)               # id, status, message

    def __init__(self, queue, token, cancelled_ids):
        super().__init__()
        self.queue, self.token, self.cancelled_ids = queue, token, cancelled_ids

    def run(self):
        for spec in self.queue:
            if spec.id in self.cancelled_ids:
                self.status.emit(spec.id, "cancelled", "")
                continue
            self.status.emit(spec.id, "downloading", "")
            cancelled = lambda s=spec: s.id in self.cancelled_ids          # noqa: E731
            prog = lambda d, t, b, s=spec: self.progress.emit(s.id, d, t, b)  # noqa: E731
            try:
                if spec.kind == "hf":
                    hf_snapshot(spec.source, prog, cancelled, self.token)
                elif spec.kind == "zip":
                    zp = R.MODELS_DIR / "_downloads" / (spec.id + ".zip")
                    http_download(spec.source, zp, prog, cancelled, self.token)
                    self.status.emit(spec.id, "installing", "")
                    extract_zip(zp, spec.path(), spec.keep, cancelled)
                    zp.unlink(missing_ok=True)
                elif spec.resolver:
                    resolved_download(spec, prog, cancelled, self.token)
                else:
                    http_download(spec.source, spec.path(), prog, cancelled, self.token, spec.md5)
                if not spec.installed():
                    raise DownloadError("files are missing after the download")
                log.info("Installed %s", spec.name)
                self.status.emit(spec.id, "installed", "")
            except Cancelled:
                log.info("Cancelled %s", spec.name)
                self.status.emit(spec.id, "cancelled", "")
            except Exception as exc:                                      # network, disk, missing library
                log.error("Failed %s: %s", spec.name, exc)
                self.status.emit(spec.id, "failed", str(exc))


class ModelManager(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.specs = {m.id: m for m in R.required() + R.OPTIONAL}
        self.state = {}
        self.cancelled_ids = set()
        self.worker = None
        self._t = {}
        for m in self.specs.values():
            self.refresh(m.id)

    # ---- state
    def refresh(self, model_id):
        spec = self.specs[model_id]
        cur = self.state.get(model_id, {})
        status = "installed" if spec.installed() else (cur.get("status") if cur.get("status") in
                                                       ("downloading", "installing", "queued", "failed") else "missing")
        self.state[model_id] = {"status": status, "done": cur.get("done", 0), "total": cur.get("total", 0),
                                "bps": 0.0, "error": cur.get("error", "")}

    def required_ready(self):
        return all(m.installed() for m in R.required())

    def busy(self):
        return self.worker is not None and self.worker.isRunning()

    def required_fraction(self):
        """0..1 over all required models, weighted by size."""
        done = total = 0
        for m in R.required():
            size = m.size_mb * 1e6
            total += size
            st = self.state[m.id]
            if st["status"] == "installed":
                done += size
            elif st["total"]:
                done += min(size, size * st["done"] / st["total"])
        return done / total if total else 1.0

    def current(self):
        for m in R.required() + R.OPTIONAL:
            if self.state[m.id]["status"] in ("downloading", "installing"):
                return m
        return None

    def failed(self):
        return [(m, self.state[m.id]["error"]) for m in R.required() + R.OPTIONAL if self.state[m.id]["status"] == "failed"]

    # ---- actions
    def start_required(self):
        self.install([m for m in R.required() if not m.installed()])

    def install(self, specs):
        specs = [s for s in specs if not s.installed()]
        if not specs:
            self.changed.emit()
            return
        if self.busy():
            for s in specs:
                if s.id not in {q.id for q in self.worker.queue}:
                    self.worker.queue.append(s)
                    self.cancelled_ids.discard(s.id)
                    self.state[s.id].update(status="queued", error="")
            self.changed.emit()
            return
        for s in specs:
            self.cancelled_ids.discard(s.id)
            self.state[s.id].update(status="queued", error="", done=0, total=0)
        token = self._token()
        self.worker = _Worker(list(specs), token, self.cancelled_ids)
        self.worker.progress.connect(self._on_progress)
        self.worker.status.connect(self._on_status)
        self.worker.finished.connect(self.changed.emit)
        self.worker.start()
        self.changed.emit()

    def add_custom(self, url, filename, token=""):
        """Download any checkpoint link (GitHub, Hugging Face, Civitai) into the checkpoints folder."""
        spec = R.ModelSpec(id="custom_" + filename, name=filename, group="image", kind="file", source=url,
                           target="checkpoints/" + filename, size_mb=2000, required=False)
        self.specs[spec.id] = spec
        self.state[spec.id] = {"status": "missing", "done": 0, "total": 0, "bps": 0.0, "error": ""}
        self._custom_token = token
        self.install([spec])
        return spec

    def retry(self, model_id):
        self.install([self.specs[model_id]])

    def cancel(self, model_id):
        self.cancelled_ids.add(model_id)
        if self.state[model_id]["status"] == "queued":
            self.state[model_id]["status"] = "cancelled"
            self.changed.emit()

    def cancel_all(self):
        for mid in self.specs:
            if self.state[mid]["status"] in ("queued", "downloading", "installing"):
                self.cancel(mid)

    def delete(self, model_id):
        import shutil
        spec = self.specs[model_id]
        if spec.kind == "hf":
            shutil.rmtree(R.HF_HOME / "hub" / ("models--" + spec.source.replace("/", "--")), ignore_errors=True)
        elif spec.kind == "zip":
            shutil.rmtree(spec.path(), ignore_errors=True)
        else:
            spec.path().unlink(missing_ok=True)
        self.state[model_id] = {"status": "missing", "done": 0, "total": 0, "bps": 0.0, "error": ""}
        self.changed.emit()

    # ---- worker callbacks
    def _token(self):
        return getattr(self, "_custom_token", "")

    def _on_progress(self, model_id, done, total, bps):
        st = self.state[model_id]
        st.update(done=done, total=total, bps=bps, status="downloading")
        self.changed.emit()

    def _on_status(self, model_id, status, message):
        st = self.state[model_id]
        st["status"], st["error"] = status, message
        if status in ("installed", "failed", "cancelled"):
            st["bps"] = 0.0
        self.changed.emit()


def speed_text(bps):
    if bps >= 1_048_576:
        return f"{bps / 1_048_576:.1f} MB/s"
    if bps >= 1024:
        return f"{bps / 1024:.0f} KB/s"
    return f"{bps:.0f} B/s"


def size_text(n):
    return f"{n / 2 ** 30:.2f} GB" if n >= 2 ** 30 else f"{n / 2 ** 20:.0f} MB"


def _unused():
    return time
