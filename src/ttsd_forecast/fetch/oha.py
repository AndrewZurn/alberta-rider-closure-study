from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from ttsd_forecast.config import RAW_DIR
from ttsd_forecast.fetch.manifest import ManifestEntry, ManifestStore, download_file

OHA_BIRTH_INDEX_URL = (
    "https://www.oregon.gov/oha/ph/birthdeathcertificates/pages/statsoregonbirthdata.aspx"
)


def _sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "oha_births.xlsx"


def fetch_oha_births(client: httpx.Client, manifest: ManifestStore) -> list[ManifestEntry]:
    dest_dir = RAW_DIR / "oha"
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: list[ManifestEntry] = []
    seen_urls: set[str] = set()

    pages_to_visit = [OHA_BIRTH_INDEX_URL]
    visited: set[str] = set()

    while pages_to_visit and len(visited) < 10:
        page_url = pages_to_visit.pop(0)
        if page_url in visited:
            continue
        visited.add(page_url)
        try:
            r = client.get(page_url)
            r.raise_for_status()
        except Exception as exc:
            print(f"[OHA] Failed {page_url}: {exc}")
            continue

        soup = BeautifulSoup(r.text, "lxml")
        for a in soup.find_all("a", href=True):
            abs_url = urljoin(page_url, a["href"].strip())
            label = " ".join(a.get_text(" ", strip=True).split())
            low = f"{abs_url} {label}".lower()

            is_data = any(ext in abs_url.lower() for ext in [".xlsx", ".xls", ".csv", ".pdf"])
            if not is_data:
                if (
                    "oregon.gov/oha" in abs_url.lower()
                    and "birth" in low
                    and ("annual" in low or "county" in low or "table" in low or "data" in low)
                    and abs_url not in visited
                ):
                    pages_to_visit.append(abs_url)
                continue

            if not any(k in low for k in ["county", "birth", "resident", "maternal", "age"]):
                continue
            if abs_url in seen_urls:
                continue
            seen_urls.add(abs_url)

            fname = _sanitize(Path(urlparse(abs_url).path).name)
            ext = Path(fname).suffix.lower()
            kinds = ["xlsx"] if ext == ".xlsx" else ["xls"] if ext == ".xls" else ["csv"] if ext == ".csv" else ["pdf"]
            # Focus on county/trend tables or annual birth spreadsheets
            if not any(k in low for k in ["county", "trend", "annual", "birth", "202", "201"]):
                continue

            try:
                entry = download_file(
                    client=client,
                    url=abs_url,
                    dest_path=dest_dir / fname,
                    expected_kinds=kinds,
                    manifest=manifest,
                    entry_id=f"oha_{fname}",
                    category="oha",
                    source_publisher="Oregon Health Authority",
                    notes=f"Label: {label} (from {page_url})",
                    dedup_by_sha=True,
                )
                if entry:
                    results.append(entry)
                    print(f"[OHA] Downloaded {fname} ({entry.bytes} bytes)")
            except Exception as exc:
                print(f"[OHA] Skipped {abs_url} ({label}): {exc}")

    return results
