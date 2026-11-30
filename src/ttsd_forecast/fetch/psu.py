from __future__ import annotations

import re
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from ttsd_forecast.config import RAW_DIR
from ttsd_forecast.fetch.manifest import ManifestEntry, ManifestStore, download_file

PDX_SEARCH_URLS = [
    "https://pdxscholar.library.pdx.edu/do/search/?q=Tigard-Tualatin&start=0&context=5019550",
    "https://pdxscholar.library.pdx.edu/enrollmentforecasts/",
]


def _sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "psu_forecast.pdf"


def fetch_psu_pdxscholar(client: httpx.Client, manifest: ManifestStore) -> list[ManifestEntry]:
    dest_dir = RAW_DIR / "psu_forecasts"
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: list[ManifestEntry] = []

    item_pages: list[tuple[str, str]] = []
    seen_items: set[str] = set()
    pages_to_crawl = list(PDX_SEARCH_URLS)
    visited: set[str] = set()

    while pages_to_crawl and len(visited) < 15:
        url = pages_to_crawl.pop(0)
        if url in visited:
            continue
        visited.add(url)
        try:
            r = client.get(url)
            r.raise_for_status()
        except Exception as exc:
            print(f"[PSU] Failed index {url}: {exc}")
            continue

        soup = BeautifulSoup(r.text, "lxml")
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            abs_url = urljoin(url, href)
            label = " ".join(a.get_text(" ", strip=True).split())
            low = f"{abs_url} {label}".lower()

            if re.search(r"/enrollmentforecasts/\d+/?$", abs_url):
                if (
                    "tigard" in low
                    or "tualatin" in low
                    or "enrollmentforecasts/" in url
                    and ("tigard" in label.lower() or "tualatin" in label.lower())
                ):
                    if abs_url not in seen_items:
                        seen_items.add(abs_url)
                        item_pages.append((label, abs_url))
            elif (
                "enrollmentforecasts/index" in abs_url
                and abs_url.endswith(".html")
                and abs_url not in visited
            ):
                pages_to_crawl.append(abs_url)
            elif (
                "pdxscholar.library.pdx.edu/do/search" in abs_url
                and "Tigard-Tualatin" in abs_url
                and abs_url not in visited
            ):
                pages_to_crawl.append(abs_url)

    for label, item_url in item_pages:
        try:
            r = client.get(item_url)
            r.raise_for_status()
        except Exception as exc:
            print(f"[PSU] Failed item page {item_url}: {exc}")
            continue

        soup = BeautifulSoup(r.text, "lxml")
        title = soup.title.get_text(" ", strip=True) if soup.title else label
        pdf_url = None
        for a in soup.find_all("a", href=True):
            abs_u = urljoin(item_url, a["href"].strip())
            if "viewcontent.cgi" in abs_u and "enrollmentforecasts" in abs_u:
                pdf_url = abs_u
                break
        if not pdf_url:
            meta = soup.find("meta", attrs={"name": "citation_pdf_url"})
            if meta and meta.get("content"):
                pdf_url = meta["content"].strip()
        if not pdf_url:
            print(f"[PSU] No PDF link found on {item_url} ({title})")
            continue

        art_id = item_url.rstrip("/").split("/")[-1]
        yr_m = re.search(r"(20\d{2}[-–]\d{2})", f"{label} {title}")
        yr_slug = yr_m.group(1).replace("–", "-") if yr_m else f"item_{art_id}"
        fname = _sanitize(f"psu_ttsd_{yr_slug}_{art_id}.pdf")

        try:
            entry = download_file(
                client=client,
                url=pdf_url,
                dest_path=dest_dir / fname,
                expected_kinds=["pdf"],
                manifest=manifest,
                entry_id=f"psu_pdx_{art_id}_{yr_slug}",
                category="psu_forecasts",
                source_publisher="PSU Population Research Center (PDXScholar)",
                notes=f"Title: {title}; item: {item_url}",
                dedup_by_sha=True,
            )
            if entry:
                results.append(entry)
                print(f"[PSU] Downloaded {fname} ({entry.bytes} bytes)")
        except Exception as exc:
            print(f"[PSU] Skipped {pdf_url}: {exc}")

    return results
