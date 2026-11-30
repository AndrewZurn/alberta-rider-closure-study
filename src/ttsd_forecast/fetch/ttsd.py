from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from ttsd_forecast.config import RAW_DIR
from ttsd_forecast.fetch.manifest import ManifestEntry, ManifestStore, download_file

TTSD_DIRECT_DOCS = [
    (
        "ttsd_closure_boundary_report_2026_11_05",
        "https://resources.finalsite.net/images/v1794009225/ttsdschoolsorg/paorceobyflqbta0wge2/ClosureBoundaryReport11526.pdf",
        "ClosureBoundaryReport11526.pdf",
        "ttsd",
        "TTSD November 5, 2026 Elementary Closure and Boundary Report",
    ),
    (
        "ttsd_boundary_map_2026_27",
        "https://www.ttsdschools.org/fs/resource-manager/view/52828948-38a1-4e99-b081-a02a5f654059",
        "TTSD_Official_2026_27_Elementary_Boundary_Map.pdf",
        "ttsd",
        "TTSD official 2026-27 elementary boundary map",
    ),
]

TTSD_CRAWL_PAGES = [
    "https://www.ttsdschools.org/about-us/boundary-map-and-school-locator/boundary-updates/frequently-requested-documents",
    "https://www.ttsdschools.org/about-us/boundary-map-and-school-locator/boundary-updates",
    "https://www.ttsdschools.org/about-us/boundary-map-and-school-locator",
]


def _sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "document.pdf"


def _is_relevant_doc(url: str, label: str) -> bool:
    combined = f"{url} {label}".lower()
    is_pdf = (
        ".pdf" in url.lower()
        or "/fs/resource-manager/view/" in url.lower()
        or "resources.finalsite.net" in url.lower()
    )
    if not is_pdf:
        return False
    keywords = [
        "forecast",
        "enrollment",
        "demograph",
        "psu",
        "prc",
        "facility",
        "lrfp",
        "boundary",
        "closure",
        "rutkin",
        "elementary",
        "capacity",
        "river terrace",
        "map",
        "report",
    ]
    return any(k in combined for k in keywords)


def _classify_doc(url: str, label: str) -> tuple[str, Path]:
    combined = f"{url} {label}".lower()
    if any(k in combined for k in ["enrollment forecast", "psu", "prc", "demographer", "forecasts"]):
        if "closure" not in combined and "boundary" not in combined:
            return "psu_forecasts", RAW_DIR / "psu_forecasts"
    if "forecast" in combined and "long range" not in combined and "closure" not in combined:
        return "psu_forecasts", RAW_DIR / "psu_forecasts"
    return "ttsd", RAW_DIR / "ttsd"


def fetch_ttsd_docs(client: httpx.Client, manifest: ManifestStore) -> list[ManifestEntry]:
    results: list[ManifestEntry] = []
    seen_urls: set[str] = set()

    for entry_id, url, fname, cat, notes in TTSD_DIRECT_DOCS:
        seen_urls.add(url)
        dest_dir = RAW_DIR / cat
        try:
            entry = download_file(
                client=client,
                url=url,
                dest_path=dest_dir / fname,
                expected_kinds=["pdf"],
                manifest=manifest,
                entry_id=entry_id,
                category=cat,
                source_publisher="Tigard-Tualatin School District",
                notes=notes,
                dedup_by_sha=True,
            )
            if entry:
                results.append(entry)
                print(f"[TTSD] Downloaded {fname} ({entry.bytes} bytes)")
        except Exception as exc:
            print(f"[TTSD] Failed direct doc {url}: {exc}")

    pages_to_visit = list(TTSD_CRAWL_PAGES)
    visited_pages: set[str] = set()
    while pages_to_visit:
        page_url = pages_to_visit.pop(0)
        if page_url in visited_pages:
            continue
        visited_pages.add(page_url)
        try:
            r = client.get(page_url)
            r.raise_for_status()
        except Exception as exc:
            print(f"[TTSD] Failed page {page_url}: {exc}")
            continue

        soup = BeautifulSoup(r.text, "lxml")
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith("#") or href.startswith("mailto:"):
                continue
            abs_url = urljoin(page_url, href)
            label = " ".join(a.get_text(" ", strip=True).split())
            parsed = urlparse(abs_url)

            # Follow relevant subpages on ttsdschools.org up to one level
            if (
                parsed.netloc.endswith("ttsdschools.org")
                and "/fs/resource-manager/view/" not in abs_url
                and not abs_url.lower().endswith(".pdf")
                and abs_url not in visited_pages
                and any(
                    k in abs_url.lower()
                    for k in ["boundary", "closure", "facility", "enrollment", "rutkin", "frequently-requested"]
                )
            ):
                if len(visited_pages) < 15:
                    pages_to_visit.append(abs_url)
                continue

            if abs_url in seen_urls or not _is_relevant_doc(abs_url, label):
                continue
            seen_urls.add(abs_url)

            cat, dest_dir = _classify_doc(abs_url, label)
            url_name = Path(parsed.path).name
            if url_name and url_name.lower().endswith(".pdf"):
                fname = _sanitize(url_name)
            else:
                slug = _sanitize(label[:70]) if label else _sanitize(url_name)
                fname = f"ttsd_{slug}.pdf"
            entry_id = f"{cat}_{_sanitize(fname)}"

            try:
                entry = download_file(
                    client=client,
                    url=abs_url,
                    dest_path=dest_dir / fname,
                    expected_kinds=["pdf"],
                    manifest=manifest,
                    entry_id=entry_id,
                    category=cat,
                    source_publisher="Tigard-Tualatin School District",
                    notes=f"Discovered on {page_url}; link text: {label}",
                    dedup_by_sha=True,
                )
                if entry:
                    results.append(entry)
                    print(f"[TTSD] Downloaded {fname} -> {cat} ({entry.bytes} bytes)")
            except Exception as exc:
                print(f"[TTSD] Skipped {abs_url} ({label}): {exc}")

    return results
