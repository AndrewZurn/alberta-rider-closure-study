from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from ttsd_forecast.fetch.manifest import ManifestStore, make_http_client
from ttsd_forecast.fetch.ode import fetch_ode_files
from ttsd_forecast.fetch.oha import fetch_oha_births
from ttsd_forecast.fetch.psu import fetch_psu_pdxscholar
from ttsd_forecast.fetch.ttsd import fetch_ttsd_docs


def _run_source(name: str, fn, manifest: ManifestStore) -> tuple[str, int]:
    with make_http_client() as client:
        entries = fn(client, manifest)
        return name, len(entries)


def run_all_fetches() -> None:
    manifest = ManifestStore()
    tasks = [
        ("ODE Fall Membership", fetch_ode_files),
        ("TTSD Docs", fetch_ttsd_docs),
        ("PSU PDXScholar", fetch_psu_pdxscholar),
        ("OHA Births", fetch_oha_births),
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            pool.submit(_run_source, name, fn, manifest): name for name, fn in tasks
        }
        for fut in as_completed(futures):
            name = futures[fut]
            try:
                _, count = fut.result()
                print(f"[DONE] {name}: {count} entries processed")
            except Exception as exc:
                print(f"[ERROR] {name}: {exc}")
    print(f"Manifest saved with {len(manifest.entries())} files.")


if __name__ == "__main__":
    run_all_fetches()
