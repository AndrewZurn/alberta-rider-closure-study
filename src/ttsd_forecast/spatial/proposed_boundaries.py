from __future__ import annotations

import os

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import io
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image
from pyproj import Transformer
from pypdf import PdfReader
from scipy import ndimage
from shapely import set_precision
from shapely.affinity import affine_transform
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.validation import make_valid

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, RAW_DIR
from ttsd_forecast.spatial.boundaries import (
    FT_TO_M,
    METRO_DISTRICT_PATH,
    NCES_SCHOOL_NAME_MAP,
    NCES_SCHOOLS_PATH,
    SQFT_TO_SQKM,
    SQFT_TO_SQM,
    SQFT_TO_SQMI,
)
from ttsd_forecast.spatial.census_crosswalk import BLOCKS_PATH, DHC_USAGE_NOTE
from ttsd_forecast.spatial.housing_turnover import (
    _round_or_none,
    load_and_spatial_join_taxlots,
    reconcile_and_classify_parcels,
)

CLOSURE_PDF_PATH: Final[Path] = RAW_DIR / "ttsd" / "ClosureBoundaryReport11526.pdf"
BOUNDARIES_2026_27_PATH: Final[Path] = PROCESSED_DIR / "attendance_boundaries_2026_27.geojson"
CROSSWALK_PATH: Final[Path] = PROCESSED_DIR / "block_to_school_crosswalk.parquet"
CLOSURE_MAPPING_PATH: Final[Path] = PROCESSED_DIR / "closure_proposal_mapping.parquet"

DEFAULT_QC_OVERLAY_PATH: Final[Path] = Path(
    "/Users/andrewzurn/.gemini/antigravity/brain/6c7e58d9-5f7d-484e-9daa-83d9723cb4cc/scratch/v4_georef_qc_overlay.png"
)

ELEMENTARY_SHIFT_NUMS: Final[tuple[int, ...]] = (1, 2, 3, 4, 6, 7, 8, 9)

# 1-based PDF page indices in ClosureBoundaryReport11526.pdf
MAP_PDF_PAGES: Final[dict[str, int]] = {
    "mapA": 28,
    "mapB": 29,
    "mapC": 30,
    "mapD": 31,
    "mapE": 32,
    "mapF": 33,
    "mapG": 34,
}

# Expected approximate pixel locations of solid black schoolhouse icon bodies per view
# (detected dynamically via binary_opening connected components within <= 25 px).
_VIEW_ICON_SPECS: Final[dict[str, list[tuple[str, str, tuple[float, float]]]]] = {
    "north": [
        ("icon_MaryWoodward", "Mary Woodward", (478.0, 561.0)),
        ("icon_CFTigard", "Charles F. Tigard", (797.0, 731.0)),
    ],
    "west": [
        ("icon_AlbertaRider", "Alberta Rider", (671.0, 338.5)),
        ("icon_DeerCreek", "Deer Creek", (649.0, 509.0)),
    ],
    "southeast": [
        ("icon_Bridgeport", "Bridgeport", (1376.5, 657.0)),
        ("icon_Tualatin", "Tualatin", (692.5, 736.5)),
    ],
}

# Verified crisp boundary corner GCPs per view: (gcp_id, pixel_xy, approx_2913_xy)
# Target EPSG:2913 coordinates are snapped dynamically to the nearest vertex of
# attendance_boundaries_2026_27.geojson to guarantee exact reproducibility.
_VIEW_CORNER_SPECS: Final[dict[str, list[tuple[str, tuple[float, float], tuple[float, float]]]]] = {
    "north": [
        ("corner_Metzger_NE", (1432.0, 98.5), (7626442.1, 659927.3)),
        ("corner_Metzger_N_peak_top", (1018.5, 84.5), (7619857.3, 660138.9)),
        ("corner_CFT_NW_top", (677.0, 358.5), (7614035.0, 656034.8)),
        ("corner_MW_E_step", (375.5, 761.0), (7608944.9, 649829.5)),
        ("corner_MW_W_step_top", (127.0, 758.0), (7605097.1, 649914.2)),
        ("corner_MW_W_corner", (127.0, 851.0), (7604940.5, 648448.2)),
    ],
    "west": [
        ("corner_MW_SW_corner", (51.5, 246.5), (7595582.6, 647489.1)),
        ("corner_MW_SW_step", (119.5, 246.5), (7597000.2, 647453.9)),
        ("corner_MW_SW_step2", (119.5, 199.5), (7597036.2, 648463.7)),
        ("corner_ArtRutkin_NE", (430.0, 310.0), (7603500.2, 645790.2)),
        ("corner_ArtRutkin_SE", (440.5, 557.0), (7603434.4, 640444.1)),
        ("corner_Byrom_105_Blake", (999.5, 1099.5), (7615236.2, 628017.0)),
        ("corner_Byrom_105_N", (999.5, 1051.0), (7615275.2, 629064.1)),
    ],
    "southeast": [
        ("corner_Tualatin_NW", (412.0, 398.5), (7612494.9, 636576.5)),
        ("corner_Byrom_SW", (412.0, 1083.0), (7612159.5, 623373.6)),
        ("corner_Byrom_SE", (879.0, 1093.0), (7620082.1, 623201.1)),
        ("corner_Bridgeport_S_step", (1178.5, 766.0), (7625277.2, 629758.2)),
        ("corner_Bridgeport_SE", (1441.0, 766.0), (7629639.6, 629544.1)),
    ],
}

TWI_ONLY_OPTION0_SCHOOLS: Final[dict[str, dict[str, Any]]] = {
    "Metzger": {
        "english_strand_receiving_schools": "Charles F. Tigard",
        "shift_numbers": "1",
        "notes": "Metzger converts to TWI-only districtwide in Option 0 (3-year phase-in); English strand moves to Charles F. Tigard (#1).",
    },
    "Bridgeport": {
        "english_strand_receiving_schools": "Tualatin; Edward Byrom",
        "shift_numbers": "7; 8",
        "notes": "Bridgeport converts to TWI-only districtwide in Option 0 (2-year phase-in); English strand north of Borland/Sagert moves to Tualatin (#7) and south moves to Edward Byrom (#8).",
    },
}

_DIRECTIONAL_DOT_RE: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (re.compile(r"\bS\.W\.?\b"), "SW"),
    (re.compile(r"\bN\.W\.?\b"), "NW"),
    (re.compile(r"\bS\.E\.?\b"), "SE"),
    (re.compile(r"\bN\.E\.?\b"), "NE"),
)
_HOUSE_NUM_RE: Final[re.Pattern[str]] = re.compile(r"^\s*\d+[A-Za-z\-]*(?:\s*-\s*\d+[A-Za-z\-]*)?\s+")
_UNIT_TAIL_RE: Final[re.Pattern[str]] = re.compile(
    r"\s+(?:#|APT|UNIT|STE|SUITE|TRLR|BLDG|LOT)\s*[A-Za-z0-9\-]*\s*$"
)


@dataclass(frozen=True)
class ProposedBoundaryBuildResult:
    """In-memory and on-disk outputs of the v4 boundary digitization & spatial audit."""

    qc: dict[str, Any]
    shifts_gdf_4326: gpd.GeoDataFrame
    option0_gdf_4326: gpd.GeoDataFrame
    option1_gdf_4326: gpd.GeoDataFrame
    shifts_summary_df: pd.DataFrame
    street_lookup_df: pd.DataFrame
    parcel_assignments_df: pd.DataFrame


def extract_closure_map_images(pdf_path: Path = CLOSURE_PDF_PATH) -> dict[str, np.ndarray]:
    """Programmatically extract embedded map images (Maps A-G, pp. 28-34) via pypdf."""
    reader = PdfReader(str(pdf_path))
    images: dict[str, np.ndarray] = {}
    for map_key, pno in MAP_PDF_PAGES.items():
        pg = reader.pages[pno - 1]
        if not pg.images:
            raise RuntimeError(f"Expected embedded map image on page {pno} ({map_key}) of {pdf_path}")
        raw_bytes = pg.images[0].data
        arr = np.asarray(Image.open(io.BytesIO(raw_bytes)).convert("RGB"), dtype=np.uint8)
        images[map_key] = arr
    return images


def _detect_school_icon_centroid(img_rgb: np.ndarray, approx_xy: tuple[float, float]) -> tuple[float, float]:
    """Detect the solid black schoolhouse icon body nearest to approx_xy."""
    dark = (img_rgb[:, :, 0] < 45) & (img_rgb[:, :, 1] < 45) & (img_rgb[:, :, 2] < 45)
    opened = ndimage.binary_opening(dark, structure=np.ones((5, 5)))
    lbl, n_comp = ndimage.label(opened)
    best_dist = 1e9
    best_xy: tuple[float, float] | None = None
    for idx in range(1, n_comp + 1):
        ys, xs = np.where(lbl == idx)
        if len(xs) < 120:
            continue
        cx, cy = float(xs.mean()), float(ys.mean())
        dist = float(np.hypot(cx - approx_xy[0], cy - approx_xy[1]))
        if dist < best_dist:
            best_dist = dist
            best_xy = (cx, cy)
    if best_xy is None or best_dist > 25.0:
        raise RuntimeError(f"Failed to locate school icon near {approx_xy} (best_dist={best_dist:.1f})")
    return best_xy


def _snap_boundary_vertex(ab_gdf_2913: gpd.GeoDataFrame, approx_xy: tuple[float, float]) -> tuple[float, float]:
    """Snap an approximate EPSG:2913 corner to the nearest exact vertex of attendance_boundaries_2026_27."""
    best_dist = 1e9
    best_pt: tuple[float, float] | None = None
    for geom in ab_gdf_2913.geometry:
        parts = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
        for poly in parts:
            pts = np.asarray(poly.exterior.coords)
            dists = np.hypot(pts[:, 0] - approx_xy[0], pts[:, 1] - approx_xy[1])
            min_i = int(np.argmin(dists))
            if dists[min_i] < best_dist:
                best_dist = float(dists[min_i])
                best_pt = (float(pts[min_i, 0]), float(pts[min_i, 1]))
    if best_pt is None or best_dist > 50.0:
        raise RuntimeError(f"Boundary vertex snap drift too large near {approx_xy}: {best_dist:.2f} ft")
    return best_pt


def _fit_view_affine(
    view_name: str,
    ref_img: np.ndarray,
    ab_2913: gpd.GeoDataFrame,
    nces_2913: gpd.GeoDataFrame,
) -> tuple[list[float], dict[str, Any]]:
    """Fit least-squares affine pixel_xy -> EPSG:2913 transform for one map view."""
    gcp_records: list[dict[str, Any]] = []
    src_pts: list[tuple[float, float]] = []
    dst_pts: list[tuple[float, float]] = []

    for gcp_id, school_name, approx_px in _VIEW_ICON_SPECS[view_name]:
        px_xy = _detect_school_icon_centroid(ref_img, approx_px)
        nces_name = NCES_SCHOOL_NAME_MAP[school_name]
        row = nces_2913[nces_2913["NAME"] == nces_name]
        if row.empty:
            raise RuntimeError(f"Missing NCES school {nces_name}")
        pt = row.iloc[0].geometry
        t_xy = (float(pt.x), float(pt.y))
        src_pts.append(px_xy)
        dst_pts.append(t_xy)
        gcp_records.append(
            {
                "gcp_id": gcp_id,
                "gcp_type": "nces_school_icon",
                "school_name": school_name,
                "pixel_xy": [round(px_xy[0], 2), round(px_xy[1], 2)],
                "target_2913_xy": [round(t_xy[0], 2), round(t_xy[1], 2)],
            }
        )

    for gcp_id, px_xy, approx_2913 in _VIEW_CORNER_SPECS[view_name]:
        t_xy = _snap_boundary_vertex(ab_2913, approx_2913)
        src_pts.append(px_xy)
        dst_pts.append(t_xy)
        gcp_records.append(
            {
                "gcp_id": gcp_id,
                "gcp_type": "attendance_boundary_corner",
                "school_name": None,
                "pixel_xy": [round(px_xy[0], 2), round(px_xy[1], 2)],
                "target_2913_xy": [round(t_xy[0], 2), round(t_xy[1], 2)],
            }
        )

    src_arr = np.asarray(src_pts, dtype=float)
    dst_arr = np.asarray(dst_pts, dtype=float)
    design = np.column_stack([src_arr, np.ones(len(src_arr))])
    cx = np.linalg.lstsq(design, dst_arr[:, 0], rcond=None)[0]
    cy = np.linalg.lstsq(design, dst_arr[:, 1], rcond=None)[0]
    aff_matrix = [float(cx[0]), float(cx[1]), float(cy[0]), float(cy[1]), float(cx[2]), float(cy[2])]

    pred_2913 = np.column_stack([design @ cx, design @ cy])
    res_m = np.linalg.norm(pred_2913 - dst_arr, axis=1) * FT_TO_M
    rmse_m = float(np.sqrt(np.mean(res_m**2)))

    for rec, err_m, px_pred in zip(gcp_records, res_m, pred_2913):
        rec["pred_2913_xy"] = [round(float(px_pred[0]), 2), round(float(px_pred[1]), 2)]
        rec["residual_m"] = round(float(err_m), 3)

    if rmse_m >= 100.0:
        raise AssertionError(f"View {view_name} affine RMSE {rmse_m:.2f} m >= 100 m")

    meta = {
        "view_name": view_name,
        "image_shape": [int(ref_img.shape[0]), int(ref_img.shape[1])],
        "n_gcps": len(gcp_records),
        "n_icon_gcps": len(_VIEW_ICON_SPECS[view_name]),
        "n_corner_gcps": len(_VIEW_CORNER_SPECS[view_name]),
        "affine_matrix_shapely": aff_matrix,
        "scale_x_ft_per_px": round(float(np.hypot(cx[0], cy[0])), 4),
        "scale_y_ft_per_px": round(float(np.hypot(cx[1], cy[1])), 4),
        "rmse_m": round(rmse_m, 3),
        "max_residual_m": round(float(res_m.max()), 3),
        "gcps": gcp_records,
    }
    return aff_matrix, meta


def _mask_to_shapely_px(mask: np.ndarray, min_area_px: float = 500.0) -> BaseGeometry:
    """Convert a binary raster mask into clean valid Shapely polygons via matplotlib contours."""
    padded = np.pad(mask.astype(float), 1, mode="constant", constant_values=0.0)
    fig, ax = plt.subplots()
    cs = ax.contour(padded, levels=[0.5])
    polys: list[Polygon] = []
    for path in cs.get_paths():
        for seg in path.to_polygons():
            if len(seg) < 4:
                continue
            geom = Polygon(seg - 1.0).buffer(0)
            parts = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
            for part in parts:
                if not part.is_empty and part.area >= min_area_px:
                    polys.append(Polygon(part.exterior))
    plt.close(fig)
    if not polys:
        raise RuntimeError("No polygons extracted from raster mask")
    return unary_union(polys).buffer(0)


def _extract_pink_components(
    pink_rgb: np.ndarray,
    ref_rgb: np.ndarray,
) -> tuple[np.ndarray, int]:
    """Isolate pink shift highlight regions differing from the paired reference map."""
    a = pink_rgb.astype(np.int16)
    b = ref_rgb.astype(np.int16)
    pink = (a[:, :, 0] >= 170) & ((a[:, :, 0] - a[:, :, 1]) >= 20) & ((a[:, :, 2] - a[:, :, 1]) >= 5)
    diff = np.abs(a - b).max(axis=2) > 18
    closed = ndimage.binary_closing(pink & diff, structure=np.ones((7, 7)))
    filled = ndimage.binary_fill_holes(closed)
    return ndimage.label(filled)


def _expand_mask_into_allowed(
    core_mask: np.ndarray,
    allowed_mask: np.ndarray,
    n_iters: int,
) -> np.ndarray:
    """Dilate core_mask strictly within allowed_mask to bridge outer dark border lines."""
    cur = core_mask.copy()
    struct = np.ones((3, 3), dtype=bool)
    for _ in range(n_iters):
        cur = ndimage.binary_dilation(cur, structure=struct) & allowed_mask
    return cur


def _absorb_disconnected_slivers(
    shift_poly: BaseGeometry,
    sending_poly: BaseGeometry,
    max_sliver_sqkm: float = 0.03,
) -> tuple[BaseGeometry, BaseGeometry]:
    """Absorb tiny disconnected outer-edge slivers of sending_poly \\ shift_poly into shift_poly."""
    rem = sending_poly.difference(shift_poly).buffer(0)
    parts = list(rem.geoms) if hasattr(rem, "geoms") else [rem]
    if len(parts) <= 1:
        return shift_poly.intersection(sending_poly).buffer(0), rem

    parts_sorted = sorted(parts, key=lambda p: p.area, reverse=True)
    kept: list[BaseGeometry] = [parts_sorted[0]]
    slivers: list[BaseGeometry] = []
    for p in parts_sorted[1:]:
        area_sqkm = float(p.area) * SQFT_TO_SQKM
        if area_sqkm < max_sliver_sqkm:
            slivers.append(p)
        else:
            kept.append(p)

    if slivers:
        shift_poly = unary_union([shift_poly, *slivers]).intersection(sending_poly).buffer(0)
        rem = sending_poly.difference(shift_poly).buffer(0)
    return shift_poly, rem


def _extract_all_shift_polygons_2913(
    images: dict[str, np.ndarray],
    affines: dict[str, list[float]],
    ab_2913: gpd.GeoDataFrame,
) -> tuple[dict[int, BaseGeometry], dict[str, BaseGeometry]]:
    """Extract and topologically clip all 8 elementary shift polygons (#1,#2,#3,#4,#6,#7,#8,#9) in EPSG:2913."""
    ab_polys = ab_2913.set_index("canonical_school_name")["geometry"].to_dict()

    # Shift #1: exact 2026-27 Metzger polygon
    p1 = ab_polys["Metzger"]

    # Shift #2: Map B pink ∩ 2026-27 Charles F. Tigard (expanding only across orange MW/AR outer edge)
    aB = images["mapB"].astype(np.int16)
    lbl2, n2 = _extract_pink_components(images["mapB"], images["mapA"])
    top2 = max(range(1, n2 + 1), key=lambda i: int((lbl2 == i).sum()))
    m2_core = lbl2 == top2
    tan_only_B = (
        (aB[:, :, 0] >= 205)
        & (aB[:, :, 1] >= 200)
        & (aB[:, :, 2] <= 190)
        & ((aB[:, :, 0] - aB[:, :, 1]) <= 34)
        & ((aB[:, :, 0] - aB[:, :, 2]) >= 45)
    )
    tan_solid_B = ndimage.binary_fill_holes(ndimage.binary_closing(tan_only_B, structure=np.ones((9, 9))))
    orange_B = (
        (aB[:, :, 0] >= 200)
        & (aB[:, :, 1] <= 198)
        & ((aB[:, :, 0] - aB[:, :, 1]) >= 36)
        & ((aB[:, :, 0] - aB[:, :, 2]) >= 55)
    )
    orange_solid_B = ndimage.binary_fill_holes(ndimage.binary_closing(orange_B, structure=np.ones((9, 9))))
    allowed2 = m2_core | (ndimage.binary_dilation(orange_solid_B, structure=np.ones((5, 5))) & (~tan_solid_B))
    m2_exp = _expand_mask_into_allowed(m2_core, allowed2, n_iters=8)
    p2_raw = affine_transform(_mask_to_shapely_px(m2_exp), affines["north"]).buffer(0)
    p2_init = p2_raw.intersection(ab_polys["Charles F. Tigard"]).buffer(0)
    p2, rem_cft = _absorb_disconnected_slivers(p2_init, ab_polys["Charles F. Tigard"], max_sliver_sqkm=0.03)

    # Shifts #3 & #4: Map C light-blue (#3 -> Art Rutkin) vs medium-blue (#4 -> Deer Creek) distance partition
    c_arr = images["mapC"].astype(np.int16)
    light_b = ndimage.binary_opening(
        (c_arr[:, :, 2] >= 215)
        & (c_arr[:, :, 1] >= 205)
        & (c_arr[:, :, 0] >= 185)
        & ((c_arr[:, :, 2] - c_arr[:, :, 0]) >= 10),
        structure=np.ones((3, 3)),
    )
    med_b = ndimage.binary_opening(
        (c_arr[:, :, 2] >= 170)
        & (c_arr[:, :, 2] <= 230)
        & (c_arr[:, :, 0] <= 185)
        & ((c_arr[:, :, 2] - c_arr[:, :, 0]) >= 35),
        structure=np.ones((3, 3)),
    )
    vor_light = ndimage.distance_transform_edt(~light_b) <= ndimage.distance_transform_edt(~med_b)
    p3_vor = affine_transform(_mask_to_shapely_px(vor_light), affines["west"]).buffer(0)
    p3_raw = ab_polys["Alberta Rider"].intersection(p3_vor).buffer(0)
    p3_parts = [
        p
        for p in (list(p3_raw.geoms) if hasattr(p3_raw, "geoms") else [p3_raw])
        if p.area > 50_000.0
    ]
    p3 = unary_union(p3_parts).buffer(0)
    p4 = ab_polys["Alberta Rider"].difference(p3).buffer(0)

    # Verify exact partition of 2026-27 Alberta Rider
    ar_area_err_sqkm = abs((p3.area + p4.area) - ab_polys["Alberta Rider"].area) * SQFT_TO_SQKM
    ar_overlap_sqkm = p3.intersection(p4).area * SQFT_TO_SQKM
    if ar_area_err_sqkm >= 1e-4 or ar_overlap_sqkm >= 1e-6:
        raise AssertionError(
            f"AR partition error: area_err={ar_area_err_sqkm:.6f}, overlap={ar_overlap_sqkm:.6f}"
        )

    # Shift #6: Map E pink ∩ 2026-27 Deer Creek (protecting medium-blue DC remaining)
    aE = images["mapE"].astype(np.int16)
    lbl6, n6 = _extract_pink_components(images["mapE"], images["mapC"])
    top6 = max(range(1, n6 + 1), key=lambda i: int((lbl6 == i).sum()))
    m6_core = lbl6 == top6
    blue_E = (
        (aE[:, :, 2] >= 170)
        & (aE[:, :, 2] <= 230)
        & (aE[:, :, 0] <= 185)
        & ((aE[:, :, 2] - aE[:, :, 0]) >= 35)
    )
    blue_solid_E = ndimage.binary_closing(blue_E, structure=np.ones((5, 5)))
    m6_exp = _expand_mask_into_allowed(m6_core, ~blue_solid_E, n_iters=15)
    p6_raw = affine_transform(_mask_to_shapely_px(m6_exp), affines["west"]).buffer(0)
    p6 = p6_raw.intersection(ab_polys["Deer Creek"]).buffer(0)
    rem_dc = ab_polys["Deer Creek"].difference(p6).buffer(0)

    # Shifts #7 & #8: Map G east pink ∩ 2026-27 Bridgeport (#8); #7 = Bridgeport \ #8
    # Shift #9: Map G SW pink ∩ 2026-27 Tualatin (#9)
    aG = images["mapG"].astype(np.int16)
    lbl89, n89 = _extract_pink_components(images["mapG"], images["mapF"])
    comps89 = sorted(
        [(int((lbl89 == i).sum()), i) for i in range(1, n89 + 1)],
        reverse=True,
    )
    if len(comps89) < 2:
        raise RuntimeError(f"Expected 2 pink components in Map G (#8 & #9), found {len(comps89)}")
    c_top2 = comps89[:2]
    idx8 = max(c_top2, key=lambda item: float(np.where(lbl89 == item[1])[1].mean()))[1]
    idx9 = [item[1] for item in c_top2 if item[1] != idx8][0]

    tan_G = (
        (aG[:, :, 0] >= 200)
        & (aG[:, :, 1] >= 180)
        & (aG[:, :, 2] <= 195)
        & ((aG[:, :, 0] - aG[:, :, 2]) >= 35)
    )
    tan_solid_G = ndimage.binary_closing(tan_G, structure=np.ones((5, 5)))
    m8_exp = _expand_mask_into_allowed(lbl89 == idx8, ~tan_solid_G, n_iters=18)
    m9_exp = _expand_mask_into_allowed(lbl89 == idx9, ~tan_solid_G, n_iters=25)

    p8_raw = affine_transform(_mask_to_shapely_px(m8_exp), affines["southeast"]).buffer(0)
    p8 = p8_raw.intersection(ab_polys["Bridgeport"]).buffer(0)
    p7 = ab_polys["Bridgeport"].difference(p8).buffer(0)
    bp_area_err = abs((p7.area + p8.area) - ab_polys["Bridgeport"].area) * SQFT_TO_SQKM
    if bp_area_err >= 1e-4:
        raise AssertionError(f"Bridgeport partition error: {bp_area_err:.6f} sq km")

    p9_raw = affine_transform(_mask_to_shapely_px(m9_exp), affines["southeast"]).buffer(0)
    p9_init = p9_raw.intersection(ab_polys["Tualatin"]).buffer(0)
    p9, rem_tua = _absorb_disconnected_slivers(p9_init, ab_polys["Tualatin"], max_sliver_sqkm=0.03)

    shifts = {k: set_precision(v, 0.0001) for k, v in {1: p1, 2: p2, 3: p3, 4: p4, 6: p6, 7: p7, 8: p8, 9: p9}.items()}
    remainders = {
        k: set_precision(v, 0.0001)
        for k, v in {"Charles F. Tigard": rem_cft, "Deer Creek": rem_dc, "Tualatin": rem_tua}.items()
    }
    return shifts, remainders


def _verify_partition_topology(
    polys_by_school: dict[str, BaseGeometry],
    metro_2913: BaseGeometry,
    nces_2913: gpd.GeoDataFrame | None = None,
    check_school_points: bool = False,
) -> dict[str, Any]:
    """Verify exact district coverage, zero gaps, zero overlaps, and optional NCES containment."""
    names = sorted(polys_by_school.keys())
    sum_area = sum(float(polys_by_school[n].area) for n in names)
    union_geom = unary_union([polys_by_school[n] for n in names])
    overlap_sqm = (sum_area - float(union_geom.area)) * SQFT_TO_SQM
    gap_sqm = float(metro_2913.difference(union_geom).area) * SQFT_TO_SQM
    excess_sqm = float(union_geom.difference(metro_2913).area) * SQFT_TO_SQM

    max_pair_sqm = 0.0
    for i, s1 in enumerate(names):
        for s2 in names[i + 1 :]:
            ov = float(polys_by_school[s1].intersection(polys_by_school[s2]).area) * SQFT_TO_SQM
            max_pair_sqm = max(max_pair_sqm, ov)

    if overlap_sqm >= 1.0 or gap_sqm >= 1.0 or excess_sqm >= 1.0:
        raise AssertionError(
            f"Partition topology failed: overlap={overlap_sqm:.4f} sqm, gap={gap_sqm:.4f} sqm, excess={excess_sqm:.4f} sqm"
        )

    all_inside = True
    if check_school_points and nces_2913 is not None:
        for s in names:
            pt = nces_2913.loc[nces_2913["NAME"] == NCES_SCHOOL_NAME_MAP[s], "geometry"].iloc[0]
            if not polys_by_school[s].contains(pt):
                all_inside = False
                raise AssertionError(f"NCES school point {s} lies outside its Option 1 polygon")

    return {
        "zone_count": len(names),
        "total_area_sq_km": round(sum_area * SQFT_TO_SQKM, 6),
        "metro_rlis_sq_km": round(float(metro_2913.area) * SQFT_TO_SQKM, 6),
        "total_overlap_sq_m": round(overlap_sqm, 6),
        "max_pairwise_overlap_sq_m": round(max_pair_sqm, 6),
        "uncovered_gap_sq_m": round(gap_sqm, 6),
        "outside_district_excess_sq_m": round(excess_sqm, 6),
        "all_nces_schools_inside": all_inside if check_school_points else None,
    }


def _build_option0_geometries(
    ab_2913: gpd.GeoDataFrame,
    shifts: dict[int, BaseGeometry],
    remainders: dict[str, BaseGeometry],
    metro_2913: BaseGeometry,
    nces_2913: gpd.GeoDataFrame,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Build Option 0 (2028-29 B2) 8 geographic English zones + 2 TWI-only districtwide markers."""
    ab_polys = {s: set_precision(g, 0.0001) for s, g in ab_2913.set_index("canonical_school_name")["geometry"].items()}
    option0_polys: dict[str, BaseGeometry] = {
        "Art Rutkin": set_precision(unary_union([ab_polys["Art Rutkin"], shifts[3]]).buffer(0), 0.0001),
        "Charles F. Tigard": set_precision(unary_union([remainders["Charles F. Tigard"], shifts[1]]).buffer(0), 0.0001),
        "Deer Creek": set_precision(unary_union([remainders["Deer Creek"], shifts[4]]).buffer(0), 0.0001),
        "Durham": ab_polys["Durham"],
        "Edward Byrom": set_precision(unary_union([ab_polys["Edward Byrom"], shifts[8], shifts[9]]).buffer(0), 0.0001),
        "James Templeton": ab_polys["James Templeton"],
        "Mary Woodward": set_precision(unary_union([ab_polys["Mary Woodward"], shifts[2]]).buffer(0), 0.0001),
        "Tualatin": set_precision(unary_union([remainders["Tualatin"], shifts[6], shifts[7]]).buffer(0), 0.0001),
    }
    topo_qc = _verify_partition_topology(option0_polys, metro_2913)

    absorbed_map = {
        "Art Rutkin": "Alberta Rider West (#3)",
        "Charles F. Tigard": "Metzger English strand (#1)",
        "Deer Creek": "Alberta Rider East (#4)",
        "Durham": "Unchanged",
        "Edward Byrom": "Bridgeport South (#8); Tualatin SW (#9)",
        "James Templeton": "Unchanged",
        "Mary Woodward": "Charles F. Tigard West (#2)",
        "Tualatin": "Deer Creek East (#6); Bridgeport North (#7)",
    }

    records: list[dict[str, Any]] = []
    for s in sorted(option0_polys.keys()):
        g = option0_polys[s]
        records.append(
            {
                "canonical_school_name": s,
                "school_year": "2028-29",
                "scenario_id": "Option_0_TTSD_Proposed_B2",
                "zone_role": "english_neighborhood_zone",
                "school_status": "open",
                "twi_only_districtwide": False,
                "is_geographic_partition": True,
                "absorbed_or_shifted_zones": absorbed_map[s],
                "english_strand_receiving_schools": s,
                "area_sq_km": round(float(g.area) * SQFT_TO_SQKM, 6),
                "area_sq_mi": round(float(g.area) * SQFT_TO_SQMI, 6),
                "data_status": "digitized_proposed_boundary",
                "geometry": g,
            }
        )

    for s, info in sorted(TWI_ONLY_OPTION0_SCHOOLS.items()):
        pt = nces_2913.loc[nces_2913["NAME"] == NCES_SCHOOL_NAME_MAP[s], "geometry"].iloc[0]
        records.append(
            {
                "canonical_school_name": s,
                "school_year": "2028-29",
                "scenario_id": "Option_0_TTSD_Proposed_B2",
                "zone_role": "twi_only_districtwide",
                "school_status": "twi_only_districtwide",
                "twi_only_districtwide": True,
                "is_geographic_partition": False,
                "absorbed_or_shifted_zones": f"English strand reassigned via shift(s) #{info['shift_numbers']}",
                "english_strand_receiving_schools": info["english_strand_receiving_schools"],
                "area_sq_km": 0.0,
                "area_sq_mi": 0.0,
                "data_status": "digitized_proposed_boundary",
                "geometry": pt,
            }
        )

    gdf_2913 = gpd.GeoDataFrame(records, crs="EPSG:2913")
    gdf_4326 = gdf_2913.to_crs(epsg=4326)
    gdf_4326["geometry"] = gdf_4326["geometry"].map(_clean_valid_geom)
    return gdf_4326, topo_qc


def _build_option1_north_beef_bend_geometries(
    ab_2913: gpd.GeoDataFrame,
    metro_2913: BaseGeometry,
    nces_2913: gpd.GeoDataFrame,
    shift_6_2913: BaseGeometry | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Build Option 1 North-of-Beef-Bend (+ Shift #6 East of 99W to Tualatin) keeping AR & DC open and KT in DC."""
    ab_polys = ab_2913.set_index("canonical_school_name")["geometry"].to_dict()
    ab_prec = {s: set_precision(ab_polys[s], 0.0001) for s in CANONICAL_11_SCHOOLS}

    # Strict north-of-Beef-Bend corridor leaving Deer Creek ES, SW 130th Ter, and all Kingston Terrace in Deer Creek,
    # paired with TTSD Map E (Shift #6 East of Hwy 99W in Tualatin) moved to Tualatin Elementary.
    dc_nb_mask = box(7598000.0, 641150.0, 7615000.0, 648000.0)
    dc_to_ar = set_precision(ab_prec["Deer Creek"].intersection(dc_nb_mask).buffer(0), 0.0001)
    dc_to_tua = (
        set_precision(ab_prec["Deer Creek"].intersection(shift_6_2913).buffer(0), 0.0001)
        if shift_6_2913 is not None
        else set_precision(ab_prec["Deer Creek"].intersection(box(7613000.0, 634000.0, 7625000.0, 642000.0)).buffer(0), 0.0001)
    )
    dc_rem = set_precision(ab_prec["Deer Creek"].difference(dc_to_ar).difference(dc_to_tua).buffer(0), 0.0001)

    option1_nb_polys: dict[str, BaseGeometry] = {s: ab_prec[s] for s in CANONICAL_11_SCHOOLS}
    option1_nb_polys["Alberta Rider"] = set_precision(unary_union([ab_prec["Alberta Rider"], dc_to_ar]).buffer(0), 0.0001)
    option1_nb_polys["Deer Creek"] = dc_rem
    option1_nb_polys["Tualatin"] = set_precision(unary_union([ab_prec["Tualatin"], dc_to_tua]).buffer(0), 0.0001)

    topo_qc = _verify_partition_topology(
        option1_nb_polys,
        metro_2913,
        nces_2913=nces_2913,
        check_school_points=True,
    )
    change_notes = {
        "Alberta Rider": "Retained open; absorbs Deer Creek neighborhoods strictly north of SW Beef Bend Rd (49 streets / 618 homes).",
        "Deer Creek": "Yields north-of-Beef-Bend streets to Alberta Rider and Shift #6 East-of-99W to Tualatin; retains Deer Creek ES, SW 130th Ter & Kingston Terrace.",
        "Tualatin": "Absorbs Shift #6 (Map E, 41 Tualatin streets / 458 homes east of Hwy 99W) with zero lost walk zones.",
    }
    records: list[dict[str, Any]] = []
    for s in sorted(CANONICAL_11_SCHOOLS):
        g = option1_nb_polys[s]
        records.append(
            {
                "canonical_school_name": s,
                "school_year": "2028-29",
                "scenario_id": "Option_1_North_of_Beef_Bend",
                "school_status": "open",
                "boundary_modified": s in change_notes,
                "redraw_notes": change_notes.get(s, "Unchanged from 2026-27 attendance boundary."),
                "area_sq_km": round(float(g.area) * SQFT_TO_SQKM, 6),
                "area_sq_mi": round(float(g.area) * SQFT_TO_SQMI, 6),
                "data_status": "scenario_boundary_concept",
                "geometry": g,
            }
        )
    gdf_2913 = gpd.GeoDataFrame(records, crs="EPSG:2913")
    gdf_4326 = gdf_2913.to_crs(epsg=4326)
    gdf_4326["geometry"] = gdf_4326["geometry"].map(_clean_valid_geom)
    return gdf_4326, topo_qc


def _build_option1_geometries(
    ab_2913: gpd.GeoDataFrame,
    metro_2913: BaseGeometry,
    nces_2913: gpd.GeoDataFrame,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Build Option 1 West Redraw (scenario_boundary_concept) partitioning all 11 schools cleanly."""
    ab_polys = ab_2913.set_index("canonical_school_name")["geometry"].to_dict()

    # Carve western King City / Kingston Terrace + Beef Bend / Elsner corridor (~75%+ KT pipeline, ~5% DC baseline)
    dc_carve_mask = box(7590000.0, 634000.0, 7603950.0, 646000.0).union(
        box(7590000.0, 634000.0, 7606500.0, 640444.0)
    )
    # Carve minor north edge strip of Alberta Rider into Mary Woodward (keeping AR ES > 90m inside)
    ab_prec = {s: set_precision(ab_polys[s], 0.0001) for s in CANONICAL_11_SCHOOLS}
    dc_to_ar = set_precision(ab_prec["Deer Creek"].intersection(dc_carve_mask).buffer(0), 0.0001)
    dc_rem = set_precision(ab_prec["Deer Creek"].difference(dc_to_ar).buffer(0), 0.0001)

    ar_carve_mask = box(7600000.0, 644620.0, 7607800.0, 647000.0).union(
        box(7607800.0, 645050.0, 7615000.0, 647000.0)
    )
    ar_to_mw = set_precision(ab_prec["Alberta Rider"].intersection(ar_carve_mask).buffer(0), 0.0001)
    ar_rem = set_precision(ab_prec["Alberta Rider"].difference(ar_to_mw).buffer(0), 0.0001)

    option1_polys: dict[str, BaseGeometry] = {s: ab_prec[s] for s in CANONICAL_11_SCHOOLS}
    option1_polys["Alberta Rider"] = set_precision(unary_union([ar_rem, dc_to_ar]).buffer(0), 0.0001)
    option1_polys["Deer Creek"] = dc_rem
    option1_polys["Mary Woodward"] = set_precision(
        unary_union([ab_prec["Mary Woodward"], ar_to_mw]).buffer(0), 0.0001
    )

    topo_qc = _verify_partition_topology(
        option1_polys,
        metro_2913,
        nces_2913=nces_2913,
        check_school_points=True,
    )

    change_notes = {
        "Alberta Rider": "Retained open; absorbs western King City / Kingston Terrace + Beef Bend / Elsner corridor from Deer Creek; yields minor north strip to Mary Woodward.",
        "Deer Creek": "Yields western King City / Kingston Terrace + Beef Bend / Elsner corridor (~75%+ KT pipeline) to Alberta Rider.",
        "Mary Woodward": "Absorbs minor north edge strip of Alberta Rider along Bull Mountain Rd.",
    }
    records: list[dict[str, Any]] = []
    for s in sorted(CANONICAL_11_SCHOOLS):
        g = option1_polys[s]
        records.append(
            {
                "canonical_school_name": s,
                "school_year": "2028-29",
                "scenario_id": "Option_1_Keep_AR_West_Redraw",
                "school_status": "open",
                "boundary_modified": s in change_notes,
                "redraw_notes": change_notes.get(s, "Unchanged from 2026-27 attendance boundary."),
                "area_sq_km": round(float(g.area) * SQFT_TO_SQKM, 6),
                "area_sq_mi": round(float(g.area) * SQFT_TO_SQMI, 6),
                "data_status": "scenario_boundary_concept",
                "geometry": g,
            }
        )

    gdf_2913 = gpd.GeoDataFrame(records, crs="EPSG:2913")
    gdf_4326 = gdf_2913.to_crs(epsg=4326)
    gdf_4326["geometry"] = gdf_4326["geometry"].map(_clean_valid_geom)
    return gdf_4326, topo_qc


def _build_option1_north_beef_bend_geometries(
    ab_2913: gpd.GeoDataFrame,
    metro_2913: BaseGeometry,
    nces_2913: gpd.GeoDataFrame,
    shift_6_2913: BaseGeometry | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Build Option 1 North-of-Beef-Bend (+ Shift #6 East of 99W to Tualatin) keeping AR & DC open and KT in DC."""
    ab_polys = ab_2913.set_index("canonical_school_name")["geometry"].to_dict()
    ab_prec = {s: set_precision(ab_polys[s], 0.0001) for s in CANONICAL_11_SCHOOLS}

    # Strict north-of-Beef-Bend corridor leaving Deer Creek ES, SW 130th Ter, and all Kingston Terrace in Deer Creek,
    # paired with TTSD Map E (Shift #6 East of Hwy 99W in Tualatin) moved to Tualatin Elementary.
    dc_nb_mask = box(7598000.0, 641150.0, 7615000.0, 648000.0)
    dc_to_ar = set_precision(ab_prec["Deer Creek"].intersection(dc_nb_mask).buffer(0), 0.0001)
    dc_to_tua = (
        set_precision(ab_prec["Deer Creek"].intersection(shift_6_2913).buffer(0), 0.0001)
        if shift_6_2913 is not None
        else set_precision(ab_prec["Deer Creek"].intersection(box(7613000.0, 634000.0, 7625000.0, 642000.0)).buffer(0), 0.0001)
    )
    dc_rem = set_precision(ab_prec["Deer Creek"].difference(dc_to_ar).difference(dc_to_tua).buffer(0), 0.0001)

    option1_nb_polys: dict[str, BaseGeometry] = {s: ab_prec[s] for s in CANONICAL_11_SCHOOLS}
    option1_nb_polys["Alberta Rider"] = set_precision(unary_union([ab_prec["Alberta Rider"], dc_to_ar]).buffer(0), 0.0001)
    option1_nb_polys["Deer Creek"] = dc_rem
    option1_nb_polys["Tualatin"] = set_precision(unary_union([ab_prec["Tualatin"], dc_to_tua]).buffer(0), 0.0001)

    topo_qc = _verify_partition_topology(
        option1_nb_polys,
        metro_2913,
        nces_2913=nces_2913,
        check_school_points=True,
    )
    change_notes = {
        "Alberta Rider": "Retained open; absorbs Deer Creek neighborhoods strictly north of SW Beef Bend Rd (49 streets / 618 homes).",
        "Deer Creek": "Yields north-of-Beef-Bend streets to Alberta Rider and Shift #6 East-of-99W to Tualatin; retains Deer Creek ES, SW 130th Ter & Kingston Terrace.",
        "Tualatin": "Absorbs Shift #6 (Map E, 41 Tualatin streets / 458 homes east of Hwy 99W) with zero lost walk zones.",
    }
    records: list[dict[str, Any]] = []
    for s in sorted(CANONICAL_11_SCHOOLS):
        g = option1_nb_polys[s]
        records.append(
            {
                "canonical_school_name": s,
                "school_year": "2028-29",
                "scenario_id": "Option_1_North_of_Beef_Bend",
                "school_status": "open",
                "boundary_modified": s in change_notes,
                "redraw_notes": change_notes.get(s, "Unchanged from 2026-27 attendance boundary."),
                "area_sq_km": round(float(g.area) * SQFT_TO_SQKM, 6),
                "area_sq_mi": round(float(g.area) * SQFT_TO_SQMI, 6),
                "data_status": "scenario_boundary_concept",
                "geometry": g,
            }
        )
    gdf_2913 = gpd.GeoDataFrame(records, crs="EPSG:2913")
    gdf_4326 = gdf_2913.to_crs(epsg=4326)
    gdf_4326["geometry"] = gdf_4326["geometry"].map(_clean_valid_geom)
    return gdf_4326, topo_qc


def normalize_street_name(site_addr: Any) -> str:
    """Strip leading house numbers and normalize directionals/whitespace for privacy-clean street lookup."""
    if site_addr is None or pd.isna(site_addr):
        return "NO SITUS"
    txt = str(site_addr).strip().upper()
    if not txt or txt == "NO SITUS":
        return "NO SITUS"
    txt = _HOUSE_NUM_RE.sub("", txt)
    txt = _UNIT_TAIL_RE.sub("", txt)
    for pat, repl in _DIRECTIONAL_DOT_RE:
        txt = pat.sub(repl, txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt or "NO SITUS"


def _normalize_site_city(site_city: Any, juris_city: Any) -> str:
    """Normalize SITECITY cleanly, replacing bogus 'ADDRESS' or blank entries with JURIS_CITY/UNSPECIFIED."""
    sc = "" if site_city is None or pd.isna(site_city) else str(site_city).strip().upper()
    if not sc or sc == "ADDRESS":
        jc = "" if juris_city is None or pd.isna(juris_city) else str(juris_city).strip().upper()
        return jc if jc else "UNSPECIFIED"
    return sc


def _assign_parcels_and_streets(
    shifts: dict[int, BaseGeometry],
    option1_gdf_4326: gpd.GeoDataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Reuse housing_turnover.py to audit all 26,881 residential parcels across Option 0 and Option 1."""
    primary_df, addl_df, spatial_audit = load_and_spatial_join_taxlots()
    all_parcels, recon_audit = reconcile_and_classify_parcels(primary_df, addl_df)
    if len(all_parcels) != 31_375:
        raise AssertionError(f"Expected 31,375 primary TTSD taxlots, got {len(all_parcels)}")

    res_df = all_parcels[
        (~all_parcels["is_empty_common_tract"]) & (all_parcels["is_sfr"] | all_parcels["is_mfr"])
    ].copy()
    n_sfr = int(res_df["is_sfr"].sum())
    n_mfr = int(res_df["is_mfr"].sum())
    if len(res_df) != 26_881 or n_sfr != 24_562 or n_mfr != 2_319:
        raise AssertionError(f"Unexpected residential parcel counts: total={len(res_df)}, sfr={n_sfr}, mfr={n_mfr}")

    res_df["parcel_type"] = np.where(res_df["is_sfr"], "SFR", "MFR")
    res_df["current_school_2026_27"] = res_df["canonical_school_name"].astype(str)
    res_df["is_king_city_55_plus"] = (res_df["current_school_2026_27"] == "Alberta Rider") & (
        res_df["JURIS_CITY"] == "KING CITY"
    )
    if int(res_df["is_king_city_55_plus"].sum()) != 924:
        raise AssertionError(
            f"Expected exact 924 King City 55+ core parcels, got {int(res_df['is_king_city_55_plus'].sum())}"
        )

    pts_gdf = gpd.GeoDataFrame(
        res_df[["TLID"]].copy(),
        geometry=gpd.points_from_xy(res_df["X_COORD"], res_df["Y_COORD"]),
        crs="EPSG:2913",
    )

    # Spatial join against the 8 elementary shift polygons
    shift_gdf = gpd.GeoDataFrame(
        [
            {"shift_change_num": sid, "geometry": shifts[sid]}
            for sid in ELEMENTARY_SHIFT_NUMS
        ],
        crs="EPSG:2913",
    )
    joined_shift = gpd.sjoin(pts_gdf, shift_gdf, how="left", predicate="within")
    if joined_shift["TLID"].duplicated().any():
        raise AssertionError("Overlapping shift polygons matched duplicate parcel TLIDs")
    shift_map = joined_shift.set_index("TLID")["shift_change_num"].fillna(0).astype(int)
    res_df["shift_change_num"] = res_df["TLID"].map(shift_map).astype(int)

    shift_receiving = {
        1: "Charles F. Tigard",
        2: "Mary Woodward",
        3: "Art Rutkin",
        4: "Deer Creek",
        6: "Tualatin",
        7: "Tualatin",
        8: "Edward Byrom",
        9: "Edward Byrom",
    }
    res_df["option0_school_2028_29"] = res_df.apply(
        lambda r: shift_receiving.get(int(r["shift_change_num"]), str(r["current_school_2026_27"])),
        axis=1,
    )

    # Spatial join against Option 1 boundaries
    opt1_2913 = option1_gdf_4326.to_crs(epsg=2913)[["canonical_school_name", "geometry"]].rename(
        columns={"canonical_school_name": "option1_school_2028_29"}
    )
    joined_opt1 = gpd.sjoin(pts_gdf, opt1_2913, how="left", predicate="within")
    if joined_opt1["option1_school_2028_29"].isna().any():
        raise AssertionError("Some parcels fell outside Option 1 boundaries")
    if joined_opt1["TLID"].duplicated().any():
        raise AssertionError("Option 1 polygons matched duplicate parcel TLIDs")
    opt1_map = joined_opt1.set_index("TLID")["option1_school_2028_29"]
    res_df["option1_school_2028_29"] = res_df["TLID"].map(opt1_map).astype(str)

    # Privacy-clean street lookup
    tr_to_4326 = Transformer.from_crs("EPSG:2913", "EPSG:4326", always_xy=True)
    lon, lat = tr_to_4326.transform(res_df["X_COORD"].to_numpy(float), res_df["Y_COORD"].to_numpy(float))
    res_df["lon_4326"] = lon
    res_df["lat_4326"] = lat
    res_df["normalized_street"] = res_df["SITEADDR"].map(normalize_street_name)
    res_df["site_city"] = [
        _normalize_site_city(sc, jc) for sc, jc in zip(res_df["SITECITY"], res_df["JURIS_CITY"])
    ]

    # Verify zero house-number leaks
    digit_leaks = res_df[res_df["normalized_street"].str.match(r"^\d")]
    if not digit_leaks.empty:
        raise AssertionError(f"House number leak detected in normalized_street: {digit_leaks['normalized_street'].tolist()[:5]}")

    group_cols = [
        "normalized_street",
        "site_city",
        "current_school_2026_27",
        "shift_change_num",
        "option0_school_2028_29",
        "option1_school_2028_29",
    ]
    street_lookup = (
        res_df.groupby(group_cols, as_index=False, dropna=False)
        .agg(
            n_res_parcels=("TLID", "count"),
            centroid_lat=("lat_4326", "mean"),
            centroid_lon=("lon_4326", "mean"),
        )
        .sort_values(
            ["current_school_2026_27", "shift_change_num", "n_res_parcels", "normalized_street"],
            ascending=[True, True, False, True],
        )
        .reset_index(drop=True)
    )
    street_lookup["centroid_lat"] = street_lookup["centroid_lat"].round(6)
    street_lookup["centroid_lon"] = street_lookup["centroid_lon"].round(6)

    parcel_cols = [
        "TLID",
        "X_COORD",
        "Y_COORD",
        "parcel_type",
        "JURIS_CITY",
        "is_king_city_55_plus",
        "current_school_2026_27",
        "shift_change_num",
        "option0_school_2028_29",
        "option1_school_2028_29",
    ]
    parcel_assignments = res_df[parcel_cols].sort_values("TLID").reset_index(drop=True)

    parcel_audit = {
        "n_primary_ttsd_taxlots": int(len(all_parcels)),
        "n_classified_res_parcels": int(len(res_df)),
        "n_sfr_parcels": n_sfr,
        "n_mfr_parcels": n_mfr,
        "n_king_city_55_plus": int(res_df["is_king_city_55_plus"].sum()),
        "n_street_lookup_rows": int(len(street_lookup)),
        "spatial_audit": spatial_audit,
        "reconciliation_audit": recon_audit,
    }
    return res_df, street_lookup, parcel_assignments, parcel_audit


def _build_shifts_summary(
    shifts: dict[int, BaseGeometry],
    res_df: pd.DataFrame,
    street_lookup: pd.DataFrame,
    closure_mapping_path: Path = CLOSURE_MAPPING_PATH,
    crosswalk_path: Path = CROSSWALK_PATH,
    blocks_path: Path = BLOCKS_PATH,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Aggregate parcel metrics, 2020 DHC blocks, and top streets for all 8 elementary shifts."""
    mapping = pd.read_parquet(closure_mapping_path)
    elem_map = (
        mapping[mapping["record_type"] == "boundary_reassignment"]
        .dropna(subset=["boundary_change_num"])
        .copy()
    )
    elem_map["boundary_change_num"] = elem_map["boundary_change_num"].astype(int)
    map_by_num = elem_map.set_index("boundary_change_num")

    ms_row = map_by_num.loc[5]
    shift5_meta = {
        "boundary_change_num": 5,
        "map_ref": str(ms_row["map_ref"]),
        "sending_school": str(ms_row["sending_school"]),
        "receiving_school": str(ms_row["receiving_school"]),
        "grade_level_scope": str(ms_row["grade_level_scope"]),
        "geographic_neighborhood_description": str(ms_row["geographic_neighborhood_description"]),
        "note": "Middle school feeder realignment inside southern Deer Creek Elementary; excluded from the 8 elementary K-5 boundary shift polygons.",
    }

    cw = pd.read_parquet(crosswalk_path)
    blk_dhc = cw[["block_geoid", "dhc_2020_pop", "dhc_2020_age_0_4", "dhc_2020_age_5_9"]].drop_duplicates(
        "block_geoid"
    )
    blocks = gpd.read_file(blocks_path).to_crs(epsg=2913)
    blocks["block_area_sqft"] = blocks.geometry.area
    blocks = blocks.merge(blk_dhc, left_on="GEOID", right_on="block_geoid", how="inner")

    rows: list[dict[str, Any]] = []
    for sid in ELEMENTARY_SHIFT_NUMS:
        geom = shifts[sid]
        m_row = map_by_num.loc[sid]
        sub_res = res_df[res_df["shift_change_num"] == sid]
        sub_sfr = sub_res[sub_res["is_sfr"]]
        yb = sub_sfr.loc[sub_sfr["YEARBUILT"] > 0, "YEARBUILT"]
        al = sub_sfr[sub_sfr["is_arms_length_sale"]]
        s22_25 = al[(al["sale_year"] >= 2022) & (al["sale_year"] <= 2025)]

        n_sfr = int(sub_res["is_sfr"].sum())
        n_mfr = int(sub_res["is_mfr"].sum())
        n_res = n_sfr + n_mfr
        n_kc55 = int(sub_res["is_king_city_55_plus"].sum())
        n_fam = n_res - n_kc55

        # Area-weighted 2020 DHC aggregation
        inter = blocks[blocks.geometry.intersects(geom)].copy()
        w = inter.geometry.intersection(geom).area / inter["block_area_sqft"]
        dhc_pop = float((inter["dhc_2020_pop"] * w).sum())
        dhc_0_4 = float((inter["dhc_2020_age_0_4"] * w).sum())
        dhc_5_9 = float((inter["dhc_2020_age_5_9"] * w).sum())

        # Privacy-clean top streets inside shift
        st_sub = (
            street_lookup[
                (street_lookup["shift_change_num"] == sid)
                & (street_lookup["normalized_street"] != "NO SITUS")
            ]
            .groupby("normalized_street", as_index=False)["n_res_parcels"]
            .sum()
            .sort_values(["n_res_parcels", "normalized_street"], ascending=[False, True])
            .head(6)
        )
        top_streets_str = ", ".join(
            f"{r['normalized_street']} ({int(r['n_res_parcels'])})" for _, r in st_sub.iterrows()
        )

        rows.append(
            {
                "shift_change_num": sid,
                "map_ref": str(m_row["map_ref"]),
                "sending_school": str(m_row["sending_school"]),
                "receiving_school": str(m_row["receiving_school"]),
                "grade_level_scope": str(m_row["grade_level_scope"]),
                "reported_movers_k3": int(m_row["impacted_students_headcount"]),
                "area_sq_km": round(float(geom.area) * SQFT_TO_SQKM, 6),
                "area_sq_mi": round(float(geom.area) * SQFT_TO_SQMI, 6),
                "n_sfr": n_sfr,
                "n_mfr": n_mfr,
                "n_res_parcels": n_res,
                "n_king_city_55_plus": n_kc55,
                "n_family_eligible_res": n_fam,
                "median_year_built": int(round(float(yb.median()))) if not yb.empty else 0,
                "median_sale_price_2022_25": _round_or_none(s22_25["SALEPRICE"].median(), 2),
                "n_sales_2022_25": int(len(s22_25)),
                "dhc_2020_pop": round(dhc_pop, 2),
                "dhc_2020_age_0_4": round(dhc_0_4, 2),
                "dhc_2020_age_5_9": round(dhc_5_9, 2),
                "dhc_2020_age_0_9": round(dhc_0_4 + dhc_5_9, 2),
                "dhc_2020_usage_note": DHC_USAGE_NOTE,
                "top_streets": top_streets_str,
                "geographic_neighborhood_description": str(m_row["geographic_neighborhood_description"]),
            }
        )

    summary_df = pd.DataFrame(rows).sort_values("shift_change_num").reset_index(drop=True)
    return summary_df, shift5_meta


def _render_georef_qc_overlay(
    images: dict[str, np.ndarray],
    affines: dict[str, list[float]],
    view_qcs: dict[str, dict[str, Any]],
    shifts: dict[int, BaseGeometry],
    ab_2913: gpd.GeoDataFrame,
    nces_2913: gpd.GeoDataFrame,
    option1_gdf_4326: gpd.GeoDataFrame,
    output_path: Path,
) -> Path:
    """Render 4-panel visual QC overlay showing all 3 georeferenced views + Option 1 concept."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(18, 14))

    shift_colors = {
        1: "#e69f00",
        2: "#ff3399",
        3: "#00bcd4",
        4: "#1f78b4",
        6: "#e31a1c",
        7: "#ff7f00",
        8: "#984ea3",
        9: "#a65628",
    }

    view_configs = [
        ("north", "mapB", "North View (Map A/B: Shifts #1, #2)", [1, 2], axes[0, 0]),
        ("west", "mapC", "West View (Map C/E: Shifts #3, #4, #6)", [3, 4, 6], axes[0, 1]),
        ("southeast", "mapG", "South/East View (Map F/G: Shifts #7, #8, #9)", [7, 8, 9], axes[1, 0]),
    ]

    for vname, img_key, title, sids, ax in view_configs:
        aff = affines[vname]
        M = np.array([[aff[0], aff[1]], [aff[2], aff[3]]], dtype=float)
        t = np.array([aff[4], aff[5]], dtype=float)
        Minv = np.linalg.inv(M)

        im = images[img_key]
        ax.imshow(im)

        # Plot 2026-27 vector boundaries in crisp black dashed/solid lines
        for _, row in ab_2913.iterrows():
            geom = row.geometry
            for p in (list(geom.geoms) if hasattr(geom, "geoms") else [geom]):
                px = (np.asarray(p.exterior.coords) - t) @ Minv.T
                ax.plot(px[:, 0], px[:, 1], color="#111111", lw=1.2, ls="--", alpha=0.85)

        # Plot extracted shift polygons
        for sid in sids:
            geom = shifts[sid]
            for p in (list(geom.geoms) if hasattr(geom, "geoms") else [geom]):
                px = (np.asarray(p.exterior.coords) - t) @ Minv.T
                ax.fill(px[:, 0], px[:, 1], facecolor=shift_colors[sid], alpha=0.32, edgecolor=shift_colors[sid], lw=2.0, label=f"Shift #{sid}")

        # Plot NCES elementary school points & verified GCPs
        elem_nces = nces_2913[nces_2913["NAME"].isin(NCES_SCHOOL_NAME_MAP.values())]
        for _, row in elem_nces.iterrows():
            px = (np.array([row.geometry.x, row.geometry.y]) - t) @ Minv.T
            if 0 <= px[0] <= im.shape[1] and 0 <= px[1] <= im.shape[0]:
                ax.plot(px[0], px[1], marker="*", color="gold", mec="black", ms=12, zorder=6)

        for gcp in view_qcs[vname]["gcps"]:
            gx, gy = gcp["pixel_xy"]
            ax.plot(gx, gy, marker="o", color="cyan", mec="black", ms=6, zorder=7)

        ax.set_xlim(0, im.shape[1])
        ax.set_ylim(im.shape[0], 0)
        rmse = view_qcs[vname]["rmse_m"]
        n_gcp = view_qcs[vname]["n_gcps"]
        ax.set_title(f"{title}\nAffine RMSE = {rmse:.1f} m (n={n_gcp} GCPs)", fontsize=11, fontweight="bold")
        ax.legend(loc="lower right", fontsize=9, framealpha=0.9)
        ax.set_xticks([])
        ax.set_yticks([])

    # Panel 4: Full TTSD Option 0 shifts vs Option 1 West Redraw vector overlay
    ax4 = axes[1, 1]
    ab_2913.boundary.plot(ax=ax4, color="#333333", lw=1.0, ls=":", label="2026-27 Boundaries")
    for sid in ELEMENTARY_SHIFT_NUMS:
        gpd.GeoSeries([shifts[sid]]).plot(
            ax=ax4,
            facecolor=shift_colors[sid],
            alpha=0.45,
            edgecolor=shift_colors[sid],
            lw=1.2,
            label=f"#{sid}",
        )
    opt1_2913 = option1_gdf_4326.to_crs(epsg=2913)
    opt1_2913[opt1_2913["canonical_school_name"].isin(["Alberta Rider", "Deer Creek", "Mary Woodward"])].boundary.plot(
        ax=ax4, color="navy", lw=2.0, ls="-", label="Option 1 Concept Redraw"
    )
    ax4.set_title(
        "All 8 Elementary Shifts (#1-#4, #6-#9) + Option 1 West Redraw\n(Note: Shift #5 is Middle School Twality -> Hazelbrook inside Deer Creek)",
        fontsize=11,
        fontweight="bold",
    )
    ax4.legend(loc="upper left", ncol=2, fontsize=8, framealpha=0.9)
    ax4.set_xticks([])
    ax4.set_yticks([])

    fig.suptitle(
        "Milestone 4 (v4): ClosureBoundaryReport11526.pdf 3-View Georef & Shift Digitization QC",
        fontsize=14,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return output_path


def _clean_valid_geom(geom: BaseGeometry) -> BaseGeometry:
    """Repair any micro-self-intersections introduced by CRS reprojection."""
    if geom.geom_type == "Point":
        return geom
    repaired = make_valid(geom)
    if repaired.geom_type == "GeometryCollection":
        polys = [
            p
            for p in repaired.geoms
            if p.geom_type in ("Polygon", "MultiPolygon") and p.area > 1e-12
        ]
        repaired = unary_union(polys)
    if not repaired.is_valid:
        repaired = repaired.buffer(0)
    return repaired


def _write_geojson_with_metadata(
    gdf_4326: gpd.GeoDataFrame,
    path: Path,
    metadata: dict[str, Any],
) -> None:
    """Serialize GeoDataFrame to EPSG:4326 GeoJSON with explicit top-level metadata."""
    cleaned = gdf_4326.copy()
    cleaned["geometry"] = cleaned["geometry"].map(_clean_valid_geom)
    gj = json.loads(cleaned.to_json())
    gj["metadata"] = metadata
    path.write_text(json.dumps(gj, indent=2) + "\n", encoding="utf-8")


def build_proposed_boundaries_and_audit(
    output_dir: Path = PROCESSED_DIR,
    qc_overlay_path: Path = DEFAULT_QC_OVERLAY_PATH,
    write_outputs: bool = True,
) -> ProposedBoundaryBuildResult:
    """Digitize Closure Report proposed 2028-29 boundaries, build Option 0/1 partitions, and run parcel/DHC audit."""
    images = extract_closure_map_images(CLOSURE_PDF_PATH)
    ab_2913 = gpd.read_file(BOUNDARIES_2026_27_PATH).to_crs(epsg=2913)
    metro_2913 = gpd.read_file(METRO_DISTRICT_PATH).to_crs(epsg=2913).geometry.union_all()
    nces_2913 = gpd.read_file(NCES_SCHOOLS_PATH).to_crs(epsg=2913)

    view_refs = {
        "north": images["mapA"],
        "west": images["mapC"],
        "southeast": images["mapF"],
    }
    affines: dict[str, list[float]] = {}
    view_qcs: dict[str, dict[str, Any]] = {}
    for vname, ref_img in view_refs.items():
        aff, vqc = _fit_view_affine(vname, ref_img, ab_2913, nces_2913)
        affines[vname] = aff
        view_qcs[vname] = vqc

    shifts, remainders = _extract_all_shift_polygons_2913(images, affines, ab_2913)

    # Verify pairwise zero overlap across all 8 elementary shift polygons
    max_shift_overlap_sqm = 0.0
    for i, s1 in enumerate(ELEMENTARY_SHIFT_NUMS):
        for s2 in ELEMENTARY_SHIFT_NUMS[i + 1 :]:
            ov = float(shifts[s1].intersection(shifts[s2]).area) * SQFT_TO_SQM
            max_shift_overlap_sqm = max(max_shift_overlap_sqm, ov)
    if max_shift_overlap_sqm >= 1.0:
        raise AssertionError(f"Shift polygons overlap by {max_shift_overlap_sqm:.3f} sq m")

    option0_gdf_4326, opt0_topo_qc = _build_option0_geometries(
        ab_2913=ab_2913,
        shifts=shifts,
        remainders=remainders,
        metro_2913=metro_2913,
        nces_2913=nces_2913,
    )
    option1_gdf_4326, opt1_topo_qc = _build_option1_geometries(
        ab_2913=ab_2913,
        metro_2913=metro_2913,
        nces_2913=nces_2913,
    )

    res_df, street_lookup_df, parcel_assignments_df, parcel_audit = _assign_parcels_and_streets(
        shifts=shifts,
        option1_gdf_4326=option1_gdf_4326,
    )
    shifts_summary_df, shift5_meta = _build_shifts_summary(
        shifts=shifts,
        res_df=res_df,
        street_lookup=street_lookup_df,
    )

    # Build shifts GeoDataFrame (EPSG:4326) joined with summary attributes
    shift_geom_records = []
    sum_by_num = shifts_summary_df.set_index("shift_change_num")
    for sid in ELEMENTARY_SHIFT_NUMS:
        row_s = sum_by_num.loc[sid]
        shift_geom_records.append(
            {
                "shift_change_num": sid,
                "map_ref": str(row_s["map_ref"]),
                "sending_school": str(row_s["sending_school"]),
                "receiving_school": str(row_s["receiving_school"]),
                "reported_movers_k3": int(row_s["reported_movers_k3"]),
                "area_sq_km": float(row_s["area_sq_km"]),
                "n_sfr": int(row_s["n_sfr"]),
                "n_mfr": int(row_s["n_mfr"]),
                "n_res_parcels": int(row_s["n_res_parcels"]),
                "n_king_city_55_plus": int(row_s["n_king_city_55_plus"]),
                "n_family_eligible_res": int(row_s["n_family_eligible_res"]),
                "dhc_2020_age_0_4": float(row_s["dhc_2020_age_0_4"]),
                "dhc_2020_age_5_9": float(row_s["dhc_2020_age_5_9"]),
                "dhc_2020_age_0_9": float(row_s["dhc_2020_age_0_9"]),
                "geometry": shifts[sid],
            }
        )
    shifts_gdf_4326 = gpd.GeoDataFrame(shift_geom_records, crs="EPSG:2913").to_crs(epsg=4326)
    shifts_gdf_4326["geometry"] = shifts_gdf_4326["geometry"].map(_clean_valid_geom)

    qc: dict[str, Any] = {
        "source_pdf": "data/raw/ttsd/ClosureBoundaryReport11526.pdf",
        "baseline_boundaries": "data/processed/attendance_boundaries_2026_27.geojson",
        "elementary_shift_numbers": list(ELEMENTARY_SHIFT_NUMS),
        "shift_5_non_elementary_metadata": shift5_meta,
        "views": view_qcs,
        "shift_topology_checks": {
            "n_elementary_shifts": len(ELEMENTARY_SHIFT_NUMS),
            "max_pairwise_shift_overlap_sq_m": round(max_shift_overlap_sqm, 6),
            "ar_split_area_sq_km": {
                "shift_3_art_rutkin": round(float(shifts[3].area) * SQFT_TO_SQKM, 6),
                "shift_4_deer_creek": round(float(shifts[4].area) * SQFT_TO_SQKM, 6),
                "ar_2026_27_total": round(
                    float(ab_2913.loc[ab_2913["canonical_school_name"] == "Alberta Rider", "geometry"].iloc[0].area)
                    * SQFT_TO_SQKM,
                    6,
                ),
            },
            "bp_split_area_sq_km": {
                "shift_7_tualatin": round(float(shifts[7].area) * SQFT_TO_SQKM, 6),
                "shift_8_byrom": round(float(shifts[8].area) * SQFT_TO_SQKM, 6),
                "bp_2026_27_total": round(
                    float(ab_2913.loc[ab_2913["canonical_school_name"] == "Bridgeport", "geometry"].iloc[0].area)
                    * SQFT_TO_SQKM,
                    6,
                ),
            },
        },
        "option0_partition_qc": opt0_topo_qc,
        "option1_partition_qc": opt1_topo_qc,
        "parcel_audit": {
            "n_primary_ttsd_taxlots": parcel_audit["n_primary_ttsd_taxlots"],
            "n_classified_res_parcels": parcel_audit["n_classified_res_parcels"],
            "n_sfr_parcels": parcel_audit["n_sfr_parcels"],
            "n_mfr_parcels": parcel_audit["n_mfr_parcels"],
            "n_king_city_55_plus": parcel_audit["n_king_city_55_plus"],
            "n_street_lookup_rows": parcel_audit["n_street_lookup_rows"],
            "privacy_guarantee": "v4_street_lookup strips all leading house numbers and contains zero owner names or raw SITEADDR values.",
        },
    }

    if write_outputs:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "proposed_boundary_georef_qc.json").write_text(
            json.dumps(qc, indent=2) + "\n", encoding="utf-8"
        )
        _write_geojson_with_metadata(
            shifts_gdf_4326,
            output_dir / "proposed_shift_polygons_2028_29.geojson",
            metadata={
                "source_pdf": "data/raw/ttsd/ClosureBoundaryReport11526.pdf",
                "elementary_shift_numbers": list(ELEMENTARY_SHIFT_NUMS),
                "shift_5_non_elementary": shift5_meta,
            },
        )
        _write_geojson_with_metadata(
            option0_gdf_4326,
            output_dir / "proposed_boundaries_option0_2028_29.geojson",
            metadata={
                "scenario_id": "Option_0_TTSD_Proposed_B2",
                "n_geographic_english_zones": 8,
                "twi_only_districtwide_schools": TWI_ONLY_OPTION0_SCHOOLS,
                "closed_schools": {
                    "Alberta Rider": "Closed as neighborhood elementary school in 2028-29; split across Art Rutkin (#3) and Deer Creek (#4); hosts 2028-29 Durham & 2029-30 Bridgeport swing space."
                },
            },
        )
        _write_geojson_with_metadata(
            option1_gdf_4326,
            output_dir / "proposed_boundaries_option1_west_redraw.geojson",
            metadata={
                "scenario_id": "Option_1_Keep_AR_West_Redraw",
                "data_status": "scenario_boundary_concept",
                "n_open_schools": 11,
                "description": "Conceptual west-side boundary redraw keeping Alberta Rider open by routing western King City / Kingston Terrace + Beef Bend / Elsner corridor from Deer Creek to Alberta Rider and a minor north edge strip of Alberta Rider to Mary Woodward.",
            },
        )
        shifts_summary_df.to_parquet(output_dir / "v4_proposed_shifts_summary.parquet", index=False)
        shifts_summary_df.to_csv(output_dir / "v4_proposed_shifts_summary.csv", index=False)
        street_lookup_df.to_parquet(output_dir / "v4_street_lookup.parquet", index=False)
        street_lookup_df.to_csv(output_dir / "v4_street_lookup.csv", index=False)
        parcel_assignments_df.to_parquet(output_dir / "v4_parcel_assignments.parquet", index=False)

        _render_georef_qc_overlay(
            images=images,
            affines=affines,
            view_qcs=view_qcs,
            shifts=shifts,
            ab_2913=ab_2913,
            nces_2913=nces_2913,
            option1_gdf_4326=option1_gdf_4326,
            output_path=qc_overlay_path,
        )

    return ProposedBoundaryBuildResult(
        qc=qc,
        shifts_gdf_4326=shifts_gdf_4326,
        option0_gdf_4326=option0_gdf_4326,
        option1_gdf_4326=option1_gdf_4326,
        shifts_summary_df=shifts_summary_df,
        street_lookup_df=street_lookup_df,
        parcel_assignments_df=parcel_assignments_df,
    )


def run_all(
    output_dir: Path = PROCESSED_DIR,
    qc_overlay_path: Path = DEFAULT_QC_OVERLAY_PATH,
    write_outputs: bool = True,
) -> ProposedBoundaryBuildResult:
    """Pipeline entrypoint alias for build_proposed_boundaries_and_audit."""
    return build_proposed_boundaries_and_audit(
        output_dir=output_dir,
        qc_overlay_path=qc_overlay_path,
        write_outputs=write_outputs,
    )


if __name__ == "__main__":
    res = build_proposed_boundaries_and_audit()
    print("[proposed_boundaries] View RMSEs (m):")
    for vname, vqc in res.qc["views"].items():
        print(f"  {vname:10s}: RMSE={vqc['rmse_m']:.3f} m (max={vqc['max_residual_m']:.3f} m, n={vqc['n_gcps']})")
    print("\n[proposed_boundaries] Elementary Shifts Summary:")
    cols = [
        "shift_change_num",
        "sending_school",
        "receiving_school",
        "reported_movers_k3",
        "n_sfr",
        "n_mfr",
        "n_king_city_55_plus",
        "n_family_eligible_res",
        "dhc_2020_age_0_9",
        "median_year_built",
        "median_sale_price_2022_25",
    ]
    print(res.shifts_summary_df[cols].to_string(index=False))
