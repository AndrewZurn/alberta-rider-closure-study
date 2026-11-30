from __future__ import annotations

import json
from pathlib import Path

from ttsd_forecast.config import MANIFEST_PATH, RAW_DIR, REPO_ROOT
from ttsd_forecast.fetch.manifest import compute_file_sha256, validate_magic_bytes


def test_manifest_exists_and_all_raw_files_tracked() -> None:
    assert MANIFEST_PATH.exists(), "data/manifest.json missing"
    data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    entries = data["files"]
    assert len(entries) > 0, "Manifest contains zero entries"

    tracked_paths = set()
    for entry in entries:
        rel = Path(entry["local_path"])
        abs_path = REPO_ROOT / rel
        assert abs_path.exists(), f"Tracked file missing on disk: {rel}"
        assert abs_path.stat().st_size == entry["bytes"]
        assert entry["bytes"] > 0
        assert compute_file_sha256(abs_path) == entry["sha256"]
        tracked_paths.add(abs_path.resolve())

        ext = abs_path.suffix.lower().lstrip(".")
        if ext in {"pdf", "xlsx", "xls", "csv"}:
            validate_magic_bytes(abs_path.read_bytes()[:2048], [ext])

    raw_files = {p.resolve() for p in RAW_DIR.rglob("*") if p.is_file() and p.name != ".DS_Store"}
    untracked = raw_files - tracked_paths
    assert not untracked, f"Untracked files in data/raw: {sorted(map(str, untracked))}"
