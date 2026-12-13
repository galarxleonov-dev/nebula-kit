"""Update check against your GitHub releases. Runs before the splash screen.

Set UPDATE_REPO to 'owner/repo' of the public GitHub project. While it is empty, no check is made.
When a newer release exists (for example v1.4 while the app is v1.3), the app shows an 'Update required' screen
with two buttons: Update (downloads the release file and opens it) and Exit (closes Nebula Kit).
Offline or any error: the check is skipped and the app opens normally.
"""
import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from core import APP_VERSION, DATA_DIR, log

UPDATE_REPO = ""     # GitHub project; empty = no check
TIMEOUT = 6


@dataclass
class Release:
    tag: str
    version: tuple
    page_url: str
    asset_url: str
    asset_name: str


def parse_version(text):
    """'v1.4', 'Nebula Kit 1.3.2', '1.10' -> tuple of numbers. Empty tuple if there is none."""
    m = re.search(r"(\d+(?:\.\d+)*)", text or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(latest, current):
    n = max(len(latest), len(current))
    return latest + (0,) * (n - len(latest)) > current + (0,) * (n - len(current))


def _get_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "NebulaKit-updater"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check(current=APP_VERSION, repo=None, fetch=None):
    """Returns the newer Release, or None (up to date, no repo set, offline, or any error)."""
    repo = UPDATE_REPO if repo is None else repo
    if not repo:
        return None
    fetch = fetch or _get_json
    try:
        data = fetch(f"https://api.github.com/repos/{repo}/releases?per_page=30")
    except Exception as exc:
        log.info("Update check skipped: %s", exc)
        return None
    if isinstance(data, dict):                 # a single release object
        data = [data]
    # drafts never count; pre-releases do (the betas are pre-releases); the highest version wins
    releases = [r for r in data if isinstance(r, dict) and not r.get("draft")]
    if not releases:
        return None
    data = max(releases, key=lambda r: parse_version(r.get("tag_name") or r.get("name") or ""))
    tag = data.get("tag_name") or data.get("name") or ""
    latest = parse_version(tag)
    current_v = parse_version(current)
    if not latest or not current_v or not is_newer(latest, current_v):
        return None
    asset = next((a for a in data.get("assets", []) if a.get("name", "").lower().endswith((".exe", ".zip", ".msi"))), None)
    return Release(tag=tag, version=latest, page_url=data.get("html_url", ""),
                   asset_url=(asset or {}).get("browser_download_url", ""), asset_name=(asset or {}).get("name", ""))


def download(release, progress=lambda done, total: None):
    """Downloads the release file into the Nebula Kit folder and returns its path."""
    if not release.asset_url:
        raise RuntimeError("This release has no downloadable file.")
    target_dir = Path(DATA_DIR) / "updates"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / (release.asset_name or "NebulaKit-update")
    req = urllib.request.Request(release.asset_url, headers={"User-Agent": "NebulaKit-updater"})
    with urllib.request.urlopen(req, timeout=30) as resp, open(target, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            progress(done, total)
    return target
