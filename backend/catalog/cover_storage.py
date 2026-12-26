"""Permanent cloud storage for generated bespoke 3-color cover artwork.

Uses a dedicated orphan asset branch (`generated-covers`) in the GitHub repo so:
- Every cover generated on openbookbinder.com saves permanently across Render restarts & redeploys.
- Commits go to `generated-covers` (NOT `main`), so Render NEVER triggers unnecessary rebuilds.
- Reads/syncs work over public `raw.githubusercontent.com` CDN with zero extra accounts or credit cards.
- Writes use `GITHUB_COVERS_TOKEN` (fine-grained PAT with `Contents: Read & Write` on the repo).
"""

from __future__ import annotations

import base64
import os
import threading
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import httpx

from backend.catalog.artwork_fetcher import BESPOKE_ART_DIR
from backend.config import COVERS_DIR

DEFAULT_REPO = "Framkenstein/openbookbinder"
DEFAULT_BRANCH = "generated-covers"
MANIFEST_TTL_SECONDS = 300.0

_MANIFEST_LOCK = threading.Lock()
_REMOTE_COVERS: Dict[str, str] = {}  # book_id -> short blob sha (6 chars)
_LAST_SYNC_TS: float = 0.0
_SYNC_DONE: bool = False


def get_storage_repo() -> str:
    return (os.getenv("GITHUB_COVERS_REPO") or DEFAULT_REPO).strip()


def get_storage_branch() -> str:
    return (os.getenv("GITHUB_COVERS_BRANCH") or DEFAULT_BRANCH).strip()


def _get_token() -> str:
    return (os.getenv("GITHUB_COVERS_TOKEN") or "").strip()


def is_persistent_storage_configured() -> bool:
    return bool(_get_token())


def _github_headers(include_auth: bool = True) -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "OpenBookBinder/1.0 (https://openbookbinder.com)",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    tok = _get_token()
    if include_auth and tok:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


def _clear_rendered_cache(book_id: str) -> None:
    for stale in COVERS_DIR.glob(f"{book_id}_front*"):
        try:
            stale.unlink()
        except OSError:
            pass


def _parse_tree_entries(data: Dict[str, object]) -> Dict[str, str]:
    found: Dict[str, str] = {}
    for item in (data.get("tree") or []):
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if item.get("type") != "blob" or not path.startswith("bespoke_art/"):
            continue
        fname = path.split("/", 1)[1]
        if "." not in fname:
            continue
        book_id, ext = fname.rsplit(".", 1)
        if ext.lower() in ("jpg", "jpeg", "png") and book_id:
            sha = str(item.get("sha") or "")[:6] or "1"
            found[book_id] = sha
    return found


def sync_remote_manifest(force: bool = False, timeout: float = 8.0) -> int:
    """Refresh in-memory index of permanently saved covers from the GitHub asset branch."""
    global _LAST_SYNC_TS, _SYNC_DONE
    now = time.time()
    with _MANIFEST_LOCK:
        if not force and _SYNC_DONE and (now - _LAST_SYNC_TS) < MANIFEST_TTL_SECONDS:
            return len(_REMOTE_COVERS)

    repo = get_storage_repo()
    branch = get_storage_branch()
    url = f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1"
    try:
        with httpx.Client(timeout=timeout, headers=_github_headers()) as client:
            resp = client.get(url)
        if resp.status_code == 200:
            parsed = _parse_tree_entries(resp.json())
            with _MANIFEST_LOCK:
                _REMOTE_COVERS.clear()
                _REMOTE_COVERS.update(parsed)
                _LAST_SYNC_TS = time.time()
                _SYNC_DONE = True
            return len(parsed)
    except Exception:
        pass
    with _MANIFEST_LOCK:
        _SYNC_DONE = True
        _LAST_SYNC_TS = time.time()
        return len(_REMOTE_COVERS)


def has_remote_cover(book_id: str) -> bool:
    with _MANIFEST_LOCK:
        return book_id in _REMOTE_COVERS


def get_remote_cover_sha(book_id: str) -> Optional[str]:
    with _MANIFEST_LOCK:
        return _REMOTE_COVERS.get(book_id)


def remote_cover_count() -> int:
    with _MANIFEST_LOCK:
        return len(_REMOTE_COVERS)


def set_remote_cover_entry(book_id: str, sha: str) -> None:
    """Update local manifest index immediately after a successful upload or in tests."""
    with _MANIFEST_LOCK:
        _REMOTE_COVERS[book_id] = (sha or "1")[:6]


def download_remote_cover_sync(book_id: str, timeout: float = 12.0) -> Optional[Path]:
    """Pull a permanently saved bespoke cover JPEG from `generated-covers` to local disk."""
    if not has_remote_cover(book_id):
        return None
    repo = get_storage_repo()
    branch = get_storage_branch()
    url = f"https://raw.githubusercontent.com/{repo}/{branch}/bespoke_art/{book_id}.jpg"
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url)
        if resp.status_code == 200 and len(resp.content) > 2500:
            BESPOKE_ART_DIR.mkdir(parents=True, exist_ok=True)
            out = BESPOKE_ART_DIR / f"{book_id}.jpg"
            tmp = out.with_suffix(".tmp")
            tmp.write_bytes(resp.content)
            os.replace(tmp, out)
            _clear_rendered_cache(book_id)
            return out
    except Exception:
        pass
    return None


async def upload_bespoke_cover(
    book_id: str,
    jpeg_bytes: bytes,
    timeout: float = 20.0,
) -> Tuple[bool, str]:
    """Commit a generated cover JPEG permanently to the GitHub `generated-covers` branch.

    Returns `(persisted, detail)`.
    """
    token = _get_token()
    if not token:
        return False, "Set GITHUB_COVERS_TOKEN to save generated covers permanently to GitHub."

    repo = get_storage_repo()
    branch = get_storage_branch()
    path = f"bespoke_art/{book_id}.jpg"
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = _github_headers(include_auth=True)

    try:
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            existing_sha = None
            get_resp = await client.get(url, params={"ref": branch})
            if get_resp.status_code == 200:
                existing_sha = (get_resp.json() or {}).get("sha")

            payload: Dict[str, object] = {
                "message": f"Save generated bespoke cover: {book_id}",
                "content": base64.b64encode(jpeg_bytes).decode("ascii"),
                "branch": branch,
            }
            if existing_sha:
                payload["sha"] = existing_sha

            put_resp = await client.put(url, json=payload)
            if put_resp.status_code in (200, 201):
                new_sha = str(((put_resp.json() or {}).get("content") or {}).get("sha") or "1")
                set_remote_cover_entry(book_id, new_sha)
                return True, new_sha[:6]
            return False, f"GitHub HTTP {put_resp.status_code}: {put_resp.text[:180]}"
    except Exception as exc:
        return False, str(exc)[:180]
