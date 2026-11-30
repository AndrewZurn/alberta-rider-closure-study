from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
MANIFEST_PATH = DATA_DIR / "manifest.json"
REPORTS_DIR = REPO_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

CANONICAL_11_SCHOOLS: list[str] = [
    "Alberta Rider",
    "Art Rutkin",
    "Bridgeport",
    "Charles F. Tigard",
    "Deer Creek",
    "Durham",
    "Edward Byrom",
    "James Templeton",
    "Mary Woodward",
    "Metzger",
    "Tualatin",
]

GRADES_K5: list[str] = ["K", "1", "2", "3", "4", "5"]

USER_AGENT = (
    "TTSD-Independent-Enrollment-Research/0.1 "
    "(+https://github.com/local/alberta-rider; public-data-audit)"
)
