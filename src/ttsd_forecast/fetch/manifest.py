from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Literal

import httpx
from pydantic import BaseModel, Field

from ttsd_forecast.config import MANIFEST_PATH, REPO_ROOT, USER_AGENT

FileKind = Literal["pdf", "xlsx", "xls", "csv", "zip", "json", "geojson", "html", "any"]


class ManifestEntry(BaseModel):
    id: str
    category: str
    source_publisher: str
    source_url: str
    resolved_url: str
    downloaded_at_utc: str
    http_status: int
    local_path: str
    bytes: int
    sha256: str
    notes: str = ""


class ManifestStore:
    def __init__(self, path: Path = MANIFEST_PATH) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._entries: dict[str, ManifestEntry] = {}
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("files", raw) if isinstance(raw, dict) else raw
            for item in items:
                entry = ManifestEntry(**item)
                self._entries[entry.id] = entry

    def get(self, entry_id: str) -> ManifestEntry | None:
        with self._lock:
            return self._entries.get(entry_id)

    def has_sha256(self, sha256: str) -> ManifestEntry | None:
        with self._lock:
            for entry in self._entries.values():
                if entry.sha256 == sha256:
                    return entry
            return None

    def upsert(self, entry: ManifestEntry) -> None:
        with self._lock:
            self._entries[entry.id] = entry
            self._save_locked()

    def entries(self) -> list[ManifestEntry]:
        with self._lock:
            return [self._entries[k] for k in sorted(self._entries)]

    def save(self) -> None:
        with self._lock:
            self._save_locked()

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entries_sorted = [self._entries[k] for k in sorted(self._entries)]
        payload = {
            "schema_version": 1,
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "files": [e.model_dump() for e in entries_sorted],
        }
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_magic_bytes(data: bytes, expected_kinds: Iterable[FileKind]) -> str:
    kinds = set(expected_kinds)
    if not data:
        raise ValueError("Empty response body (0 bytes)")

    head = data[:1024]
    head_lower = head.lstrip().lower()
    is_html = (
        head_lower.startswith(b"<!doctype html")
        or head_lower.startswith(b"<html")
        or b"<title>" in head_lower[:512]
    )

    if "any" in kinds and not is_html:
        return "any"

    if "pdf" in kinds and head.startswith(b"%PDF"):
        return "pdf"
    if "zip" in kinds and head.startswith(b"PK\x03\x04"):
        return "zip"
    if "xlsx" in kinds and head.startswith(b"PK\x03\x04"):
        return "xlsx"
    if ("json" in kinds or "geojson" in kinds) and not is_html:
        stripped = head_lower.lstrip()
        if stripped.startswith(b"{") or stripped.startswith(b"["):
            return "geojson" if "geojson" in kinds else "json"
    if "xls" in kinds:
        if head.startswith(b"\xd0\xcf\x11\xe0"):
            return "xls"
        if head.startswith(b"PK\x03\x04"):
            return "xlsx"
        if head_lower.startswith(b"<?xml"):
            return "xls"
    if "csv" in kinds and not is_html:
        if b"," in head or b"\t" in head:
            return "csv"

    if is_html and "html" not in kinds:
        raise ValueError(f"Expected {sorted(kinds)}, got HTML page instead")
    raise ValueError(
        f"Magic bytes {head[:16]!r} did not match expected kinds {sorted(kinds)}"
    )


def make_http_client(timeout: float = 60.0) -> httpx.Client:
    return httpx.Client(
        follow_redirects=True,
        timeout=timeout,
        headers={"User-Agent": USER_AGENT},
    )


def download_file(
    client: httpx.Client,
    url: str,
    dest_path: Path,
    expected_kinds: Iterable[FileKind],
    manifest: ManifestStore,
    entry_id: str,
    category: str,
    source_publisher: str,
    notes: str = "",
    force: bool = False,
    dedup_by_sha: bool = False,
) -> ManifestEntry | None:
    existing = manifest.get(entry_id)
    if existing and not force:
        abs_existing = REPO_ROOT / existing.local_path
        if abs_existing.exists() and compute_file_sha256(abs_existing) == existing.sha256:
            return existing

    resp = client.get(url)
    resp.raise_for_status()
    data = resp.content
    detected = validate_magic_bytes(data, expected_kinds)
    sha = compute_sha256(data)

    if dedup_by_sha:
        dup = manifest.has_sha256(sha)
        if dup is not None and (REPO_ROOT / dup.local_path).exists():
            return dup

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_bytes(data)

    rel_path = dest_path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    entry = ManifestEntry(
        id=entry_id,
        category=category,
        source_publisher=source_publisher,
        source_url=url,
        resolved_url=str(resp.url),
        downloaded_at_utc=datetime.now(timezone.utc).isoformat(),
        http_status=resp.status_code,
        local_path=rel_path,
        bytes=len(data),
        sha256=sha,
        notes=f"{notes} [detected={detected}]".strip(),
    )
    manifest.upsert(entry)
    return entry
