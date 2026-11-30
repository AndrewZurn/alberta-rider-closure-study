from __future__ import annotations

from ttsd_forecast.fetch.census import fetch_census_v2
from ttsd_forecast.fetch.gis_housing import fetch_gis_housing_v2
from ttsd_forecast.fetch.manifest import ManifestStore, make_http_client


def run_v2_fetches() -> None:
    manifest = ManifestStore()
    with make_http_client(timeout=120.0) as client:
        print("=== Fetching Census TIGER, 2020 DHC, and 2024 ACS 5-Year ===")
        fetch_census_v2(client, manifest)
        print("=== Fetching Public Metro RLIS & NCES GIS/Housing Datasets ===")
        fetch_gis_housing_v2(client, manifest)
    print(f"Manifest updated: {len(manifest.entries())} total files tracked.")


if __name__ == "__main__":
    run_v2_fetches()
