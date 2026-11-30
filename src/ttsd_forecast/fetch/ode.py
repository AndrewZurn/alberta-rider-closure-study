from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from ttsd_forecast.config import RAW_DIR
from ttsd_forecast.fetch.manifest import ManifestEntry, ManifestStore, download_file

ODE_URLS = [
    "https://www.oregon.gov/ode/reports-and-data/students/pages/student-enrollment-reports.aspx",
    "https://www.oregon.gov/ode/transparency/Pages/default.aspx",
]

OREGON_LIB_NODES = [
    ("2025-26", "https://digitalcollections.library.oregon.gov/nodes/view/318311"),
    ("2024-25", "https://digitalcollections.library.oregon.gov/nodes/view/301415"),
]

OREGON_LIB_SEARCH_URLS = [
    "https://digitalcollections.library.oregon.gov/nodes/search?q=Fall+Membership+Report",
]


def _infer_school_year(text: str) -> str | None:
    m = re.search(r"(20\d{2})\s*[-–_]\s*(\d{2,4})", text)
    if m:
        y1 = int(m.group(1))
        y2_raw = m.group(2)
        y2 = int(y2_raw[-2:])
        if y2 == (y1 + 1) % 100:
            return f"{y1}-{y2:02d}"
    m2 = re.search(r"\b(20\d{2})\s+(?:Fall\s+Membership|Membership)\b", text, re.I)
    if m2:
        # e.g. "2026 Fall Membership Report" in State Library is often 2025-26 or fall year; inspect carefully
        return f"year_{m2.group(1)}"
    m3 = re.search(r"(\d{2})(\d{2})", text)
    if m3:
        a, b = int(m3.group(1)), int(m3.group(2))
        if 10 <= a <= 26 and b == a + 1:
            return f"20{a:02d}-{b:02d}"
    return None


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
    return cleaned or "download.xlsx"


def _extract_links(html: str, base_url: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    out: list[tuple[str, str]] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#") or href.startswith("mailto:"):
            continue
        abs_url = urljoin(base_url, href)
        label = " ".join(a.get_text(" ", strip=True).split())
        out.append((abs_url, label))
    return out


def _find_library_download_url(client: httpx.Client, node_url: str) -> tuple[str | None, str]:
    resp = client.get(node_url)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    candidates: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        abs_url = urljoin(node_url, href)
        low = abs_url.lower()
        text = a.get_text(" ", strip=True).lower()
        if any(ext in low for ext in [".xlsx", ".xls", ".csv"]):
            candidates.append(abs_url)
        elif "download" in low or "download" in text or "/assets/" in low or "/files/" in low:
            if "nodes/view" not in low:
                candidates.append(abs_url)
    # Also check meta or script tags for asset URLs
    if not candidates:
        for m in re.findall(r"https?://[^\s\"'<>]+\.(?:xlsx?|csv)", resp.text, re.I):
            candidates.append(m)
        for m in re.findall(r"/[^\s\"'<>]+download[^\s\"'<>]*", resp.text, re.I):
            candidates.append(urljoin(node_url, m))
    return (candidates[0] if candidates else None), title


def fetch_ode_files(client: httpx.Client, manifest: ManifestStore) -> list[ManifestEntry]:
    dest_dir = RAW_DIR / "ode"
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: list[ManifestEntry] = []
    seen_urls: set[str] = set()
    node_pages: list[tuple[str, str]] = list(OREGON_LIB_NODES)

    for page_url in ODE_URLS:
        try:
            r = client.get(page_url)
            r.raise_for_status()
        except Exception as exc:
            print(f"[ODE] Warning: failed to fetch index {page_url}: {exc}")
            continue
        for abs_url, label in _extract_links(r.text, page_url):
            low_u = abs_url.lower()
            low_l = label.lower()
            if "digitalcollections.library.oregon.gov/nodes/view/" in low_u and (
                "fall" in low_l or "membership" in low_l or "enrollment" in low_l
            ):
                node_pages.append((label, abs_url))
                continue
            is_spreadsheet = any(ext in low_u for ext in [".xlsx", ".xls", ".csv"])
            is_membership = (
                ("fall" in low_l and "membership" in low_l)
                or ("fall" in low_u and "membership" in low_u)
                or ("fallmembership" in low_u)
                or ("membership" in low_l and ("report" in low_l or "school" in low_l or "20" in low_l))
                or ("enrollment" in low_l and is_spreadsheet)
            )
            if is_spreadsheet and is_membership and abs_url not in seen_urls:
                seen_urls.add(abs_url)
                fname = _sanitize_filename(Path(urlparse(abs_url).path).name)
                if not any(fname.lower().endswith(e) for e in [".xlsx", ".xls", ".csv"]):
                    fname += ".xlsx"
                yr = _infer_school_year(f"{label} {fname}") or "unknown"
                entry_id = f"ode_{yr}_{fname}"
                try:
                    entry = download_file(
                        client=client,
                        url=abs_url,
                        dest_path=dest_dir / fname,
                        expected_kinds=["xlsx", "xls", "csv"],
                        manifest=manifest,
                        entry_id=entry_id,
                        category="ode",
                        source_publisher="Oregon Department of Education",
                        notes=f"ODE link label: {label} (from {page_url})",
                        dedup_by_sha=True,
                    )
                    if entry:
                        results.append(entry)
                        print(f"[ODE] Downloaded {fname} ({entry.bytes} bytes)")
                except Exception as exc:
                    print(f"[ODE] Skipped {abs_url} ({label}): {exc}")

    # Search State Library of Oregon Digital Collections for additional Fall Membership Reports
    for search_url in OREGON_LIB_SEARCH_URLS:
        try:
            r = client.get(search_url)
            r.raise_for_status()
            for abs_url, label in _extract_links(r.text, search_url):
                if "/nodes/view/" in abs_url and ("membership" in label.lower() or "fall" in label.lower() or not label):
                    node_pages.append((label or abs_url, abs_url))
        except Exception as exc:
            print(f"[ODE] State Library search failed {search_url}: {exc}")

    seen_nodes: set[str] = set()
    for label, node_url in node_pages:
        if node_url in seen_nodes:
            continue
        seen_nodes.add(node_url)
        try:
            dl_url, title = _find_library_download_url(client, node_url)
            if not dl_url:
                print(f"[ODE] No direct asset found on State Library node {node_url} ({title})")
                continue
            if dl_url in seen_urls:
                continue
            seen_urls.add(dl_url)
            node_id = node_url.rstrip("/").split("/")[-1]
            yr = _infer_school_year(f"{label} {title}") or f"node_{node_id}"
            fname_raw = Path(urlparse(dl_url).path).name
            ext = Path(fname_raw).suffix.lower()
            if ext not in {".xlsx", ".xls", ".csv"}:
                ext = ".xlsx"
            fname = _sanitize_filename(f"ode_fall_membership_{yr}_{node_id}{ext}")
            entry = download_file(
                client=client,
                url=dl_url,
                dest_path=dest_dir / fname,
                expected_kinds=["xlsx", "xls", "csv"],
                manifest=manifest,
                entry_id=f"ode_slo_{node_id}_{yr}",
                category="ode",
                source_publisher="Oregon Department of Education / State Library of Oregon",
                notes=f"Node title: {title}; label: {label}; node: {node_url}",
                dedup_by_sha=True,
            )
            if entry:
                results.append(entry)
                print(f"[ODE] Downloaded State Library {fname} ({entry.bytes} bytes)")
        except Exception as exc:
            print(f"[ODE] Failed State Library node {node_url}: {exc}")

    return results
