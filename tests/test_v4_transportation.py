from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from ttsd_forecast import pipeline_v4
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, FIGURES_DIR, PROCESSED_DIR, RAW_DIR, REPORTS_DIR, REPO_ROOT
from ttsd_forecast.policy.transportation_v4 import (
    BUS_CAPACITY_BASE,
    LOCAL_TTSD_COST_SHARE,
    OPTION_SPECS_V4,
    build_v4_transportation_and_walkzones,
)
from ttsd_forecast.report.build_v4 import build_v4_report, generate_v4_report_markdown
from ttsd_forecast.report.figures_v4 import generate_v4_figures

EXPECTED_V4_FIGURES = (
    "14_proposed_2028_29_boundaries_and_shifts.png",
    "15_walk_zone_and_transportation_impact.png",
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LEAK_PATTERN = re.compile(r"\b(NaN|nan|None|<NA>|inf|-inf)\b")


def test_transportation_outputs_conservation_and_ors_rules() -> None:
    """Verify exact 4,282.9 student conservation, ORS 327.043 walk rules, and ORS 327.013 70%/30% math."""
    pq_path = PROCESSED_DIR / "v4_transportation_and_walkzone.parquet"
    csv_path = PROCESSED_DIR / "v4_transportation_and_walkzone.csv"
    sc_path = PROCESSED_DIR / "v4_spatial_transport_scorecard.json"
    assert pq_path.exists() and csv_path.exists() and sc_path.exists()

    df_pq = pd.read_parquet(pq_path)
    df_csv = pd.read_csv(csv_path)
    assert len(df_pq) == len(df_csv) == 120  # 10 option_summary + 110 school_walkzone
    assert list(df_pq.columns) == list(df_csv.columns)

    sc_raw = sc_path.read_text(encoding="utf-8")
    for bad in ("NaN", "Infinity", "-Infinity"):
        assert bad not in sc_raw
    scorecard = json.loads(sc_raw)
    assert scorecard["data_status"] == "scenario_estimate"
    assert scorecard["conservation_max_abs_diff"] < 1e-6

    opt_df = df_pq[df_pq["record_type"] == "option_summary"].copy()
    sch_df = df_pq[df_pq["record_type"] == "school_walkzone"].copy()
    assert len(opt_df) == 10
    assert len(sch_df) == 110
    assert opt_df.isna().sum().sum() == 0

    expected_opts = [s["option_id"] for s in OPTION_SPECS_V4]
    assert opt_df["option_id"].tolist() == expected_opts

    po = pd.read_parquet(PROCESSED_DIR / "v3_policy_options_comparison.parquet")
    v3_31 = po[(po["record_type"] == "school_utilization") & (po["fall_year"] == 2031) & (po["variant"] == "v2_Base")]
    fin = pd.read_parquet(PROCESSED_DIR / "v3_split_grade_and_finance.parquet")
    fin_idx = fin[fin["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")

    for _, row in opt_df.iterrows():
        oid = str(row["option_id"])
        assert math.isclose(float(row["headcount_2031_v2_base"]), 4282.894546595853, abs_tol=1e-4)
        assert math.isclose(
            float(row["walk_zone_students_base"]) + float(row["bus_eligible_students_base"]),
            float(row["headcount_2031_v2_base"]),
            abs_tol=1e-6,
        )
        # Circuity monotonicity: 1.20x walk >= 1.28x walk >= 1.35x walk
        assert row["walk_zone_pct_low_circ"] >= row["walk_zone_pct_base"] >= row["walk_zone_pct_high_circ"]
        # Cost sensitivity monotonicity: Low <= Base <= High
        assert row["total_10yr_transport_local_low_usd"] <= row["total_10yr_transport_local_usd"] <= row["total_10yr_transport_local_high_usd"]
        # Exact ORS 327.013 30% local / 70% state share
        assert math.isclose(
            float(row["total_10yr_transport_local_usd"]),
            LOCAL_TTSD_COST_SHARE * float(row["total_10yr_transport_gross_usd"]),
            rel_tol=0.0,
            abs_tol=1e-6,
        )
        # School sum matches option summary
        sub_sch = sch_df[sch_df["option_id"] == oid]
        assert sorted(sub_sch["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)
        assert math.isclose(float(sub_sch["headcount_2031_v2_base"].sum()), float(row["headcount_2031_v2_base"]), abs_tol=1e-6)
        assert math.isclose(float(sub_sch["walk_zone_students_base"].sum()), float(row["walk_zone_students_base"]), abs_tol=1e-6)

        # Match v3 school headcounts & financial totals
        v3_s = v3_31[v3_31["option_id"] == oid].set_index("canonical_school_name")
        for _, srow in sub_sch.iterrows():
            sname = str(srow["canonical_school_name"])
            expected_hc = 0.0 if bool(v3_s.loc[sname, "is_school_closed"]) else float(v3_s.loc[sname, "headcount"])
            assert math.isclose(float(srow["headcount_2031_v2_base"]), expected_hc, abs_tol=1e-6)

        v3_ex = float(fin_idx.loc[oid, "net_10yr_true_savings_ex_replacement_usd"])
        assert math.isclose(
            float(row["net_10yr_after_transport_local_usd"]),
            v3_ex - float(row["total_10yr_transport_local_usd"]),
            abs_tol=1e-4,
        )
        assert math.isclose(
            float(row["net_10yr_after_transport_gross_usd"]),
            v3_ex - float(row["total_10yr_transport_gross_usd"]),
            abs_tol=1e-4,
        )

    # Swing shuttle sanity: 2028 Durham (~392.2) + 2029 Bridgeport (~250.6 in Opt 0; ~443.5 in Opt 3b)
    opt_idx = opt_df.set_index("option_id")
    assert opt_idx.loc["Option_0_TTSD_Proposed_B2", "swing_durham_routes_base"] == math.ceil(392.2 / BUS_CAPACITY_BASE)
    assert opt_idx.loc["Option_0_TTSD_Proposed_B2", "swing_bridgeport_routes_base"] == 6
    assert opt_idx.loc["Option_0_TTSD_Proposed_B2", "swing_total_route_years_base"] == 14
    assert opt_idx.loc["Option_3b_Direct_West_No_Cascade", "swing_total_route_years_base"] == 17


def test_per_shift_and_privacy_clean_street_transport_lookup() -> None:
    """Verify per-shift #1..#9 transport metrics and privacy-clean 1,696-row street transport lookup."""
    ps_pq = pd.read_parquet(PROCESSED_DIR / "v4_per_shift_transport.parquet")
    ps_csv = pd.read_csv(PROCESSED_DIR / "v4_per_shift_transport.csv")
    assert len(ps_pq) == len(ps_csv) == 8
    assert ps_pq["shift_change_num"].tolist() == [1, 2, 3, 4, 6, 7, 8, 9]
    assert ps_pq.isna().sum().sum() == 0
    assert (ps_pq["parcels_losing_walk_zone"] <= ps_pq["n_family_eligible_res"]).all()
    assert int(ps_pq.loc[ps_pq["shift_change_num"] == 1, "parcels_walk_zone_option0"].iloc[0]) == 0

    # Wave 1 v4_street_lookup stays untouched (9 cols, 1,696 rows); Wave 2 writes v4_street_transport_lookup (14 cols)
    base_sl = pd.read_parquet(PROCESSED_DIR / "v4_street_lookup.parquet")
    st_pq = pd.read_parquet(PROCESSED_DIR / "v4_street_transport_lookup.parquet")
    st_csv = pd.read_csv(PROCESSED_DIR / "v4_street_transport_lookup.csv")
    assert len(base_sl) == len(st_pq) == len(st_csv) == 1_696
    assert list(st_pq.columns) == [
        *list(base_sl.columns),
        "current_road_mi",
        "option0_road_mi",
        "option0_delta_mi",
        "loses_walk_zone_opt0",
        "option1_road_mi",
    ]
    assert st_pq.isna().sum().sum() == 0
    assert int(st_pq["n_res_parcels"].sum()) == 26_881
    pd.testing.assert_frame_equal(st_pq[list(base_sl.columns)], base_sl)
    for forbidden in ("SITEADDR", "OWNER1", "OWNER", "TLID", "PRIMACCNUM"):
        assert forbidden not in st_pq.columns
    assert not st_pq["normalized_street"].str.match(r"^\s*\d").any()

    # In-memory idempotency check
    rebuilt = build_v4_transportation_and_walkzones(write_outputs=False)
    pd.testing.assert_frame_equal(rebuilt.transport_df, pd.read_parquet(PROCESSED_DIR / "v4_transportation_and_walkzone.parquet"))
    pd.testing.assert_frame_equal(rebuilt.per_shift_df, ps_pq)
    pd.testing.assert_frame_equal(rebuilt.street_transport_df, st_pq)


def test_v4_figures_generated_with_valid_png_headers(tmp_path: Path) -> None:
    """Verify figures_v4.py sets Agg/MPLCONFIGDIR before pyplot and produces valid 300-DPI PNGs."""
    fig_src = (REPO_ROOT / "src" / "ttsd_forecast" / "report" / "figures_v4.py").read_text(encoding="utf-8")
    assert 'os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")' in fig_src
    assert 'matplotlib.use("Agg")' in fig_src
    assert fig_src.index('matplotlib.use("Agg")') < fig_src.index("import matplotlib.pyplot")

    for fname in EXPECTED_V4_FIGURES:
        fpath = FIGURES_DIR / fname
        assert fpath.exists(), f"Missing v4 figure: {fpath}"
        raw = fpath.read_bytes()
        assert raw.startswith(PNG_MAGIC)
        assert len(raw) > 100_000

    rebuilt = generate_v4_figures(processed_dir=PROCESSED_DIR, raw_dir=RAW_DIR, figures_dir=tmp_path)
    assert [p.name for p in rebuilt] == list(EXPECTED_V4_FIGURES)
    for p in rebuilt:
        assert p.exists()
        assert p.read_bytes().startswith(PNG_MAGIC)


def test_build_v4_report_deterministic_and_no_leaks(tmp_path: Path) -> None:
    """Verify reports/v4_boundaries_and_transportation.md matches fresh generation with zero leaks."""
    report_path = REPORTS_DIR / "v4_boundaries_and_transportation.md"
    assert report_path.exists()
    disk_text = report_path.read_text(encoding="utf-8")

    rebuilt_path = build_v4_report(processed_dir=PROCESSED_DIR, reports_dir=tmp_path)
    assert rebuilt_path.read_text(encoding="utf-8") == disk_text
    assert generate_v4_report_markdown(processed_dir=PROCESSED_DIR) == disk_text

    assert not LEAK_PATTERN.findall(disk_text), f"Found leaks: {LEAK_PATTERN.findall(disk_text)}"
    assert not re.findall(r"\{[^}]+\}", disk_text), f"Found uninterpolated braces: {re.findall(r'\\{[^}]+\\}', disk_text)}"

    for fname in EXPECTED_V4_FIGURES:
        assert f"(figures/{fname})" in disk_text
    for school in CANONICAL_11_SCHOOLS:
        assert school in disk_text
    for phrase in ("ORS 327.043", "ORS 327.013", "4,282.9", "26,881", "King City 55+", "SW LOCUST ST"):
        assert phrase in disk_text


def test_pipeline_v4_cli_and_orchestration(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify pipeline_v4.py CLI --skip-fetch flag and exact 4-stage execution order."""
    assert pipeline_v4._parse_args([]).skip_fetch is False
    assert pipeline_v4._parse_args(["--skip-fetch"]).skip_fetch is True
    proc = subprocess.run(
        [sys.executable, "-m", "ttsd_forecast.pipeline_v4", "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--skip-fetch" in proc.stdout

    calls: list[str] = []

    def _rec(name: str, ret):
        def _fn(*args, **kwargs):
            calls.append(name)
            return ret

        return _fn

    monkeypatch.setattr(
        pipeline_v4.proposed_boundaries,
        "build_proposed_boundaries_and_audit",
        _rec("proposed_boundaries", SimpleNamespace(parcel_assignments_df=[1])),
    )
    monkeypatch.setattr(
        pipeline_v4.transportation_v4,
        "run_all",
        _rec(
            "transportation_v4",
            SimpleNamespace(
                street_transport_df=[1],
                transport_df=[1],
                per_shift_df=[1],
                scorecard={"conservation_max_abs_diff": 0.0},
            ),
        ),
    )
    monkeypatch.setattr(
        pipeline_v4.figures_v4,
        "generate_v4_figures",
        _rec("figures_v4", [Path(f) for f in EXPECTED_V4_FIGURES]),
    )
    monkeypatch.setattr(
        pipeline_v4.build_v4,
        "build_v4_report",
        _rec("build_v4", tmp_path / "v4_boundaries_and_transportation.md"),
    )

    summary = pipeline_v4.run_pipeline(
        skip_fetch=True,
        processed_dir=tmp_path / "processed",
        figures_dir=tmp_path / "figures",
        reports_dir=tmp_path / "reports",
    )
    assert summary["skip_fetch"] is True
    assert calls == ["proposed_boundaries", "transportation_v4", "figures_v4", "build_v4"]
