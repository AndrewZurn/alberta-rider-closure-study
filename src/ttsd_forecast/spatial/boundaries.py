from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pdfplumber
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.affinity import affine_transform
from shapely.geometry import MultiPoint, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union, voronoi_diagram

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, RAW_DIR

SQFT_TO_SQM: Final[float] = 0.09290304
FT_TO_M: Final[float] = 0.3048
SQFT_TO_SQKM: Final[float] = SQFT_TO_SQM / 1_000_000.0
SQFT_TO_SQMI: Final[float] = 1.0 / (5280.0 * 5280.0)

PDF_BOUNDARY_PATH: Final[Path] = (
    RAW_DIR / "ttsd" / "TTSD_Official_2026_27_Elementary_Boundary_Map.pdf"
)
METRO_DISTRICT_PATH: Final[Path] = (
    RAW_DIR / "gis_housing" / "metro_rlis_ttsd_district.geojson"
)
CENSUS_UNSD_PATH: Final[Path] = RAW_DIR / "census" / "tl_2024_41_unsd.zip"
NCES_SCHOOLS_PATH: Final[Path] = (
    RAW_DIR / "gis_housing" / "nces_ttsd_schools.geojson"
)
METRO_SCHOOLS_PATH: Final[Path] = (
    RAW_DIR / "gis_housing" / "metro_rlis_ttsd_schools.geojson"
)

TTSD_UNSD_GEOID: Final[str] = "4112240"

# Curve indices in TTSD_Official_2026_27_Elementary_Boundary_Map.pdf (page 0)
# verified visually against the PDF rendering, FLO 2026-27 p. 13, and Closure Report maps.
# Note: Curve 1137 wraps Mary Woodward West + Art Rutkin + Deer Creek north finger;
# Curve 1215 wraps Durham + Bridgeport north lobe (Curve 1881).
_CURVE_IDS: Final[tuple[int, ...]] = (
    475,   # Mary Woodward (east/main)
    555,   # Art Rutkin
    556,   # Alberta Rider
    623,   # Deer Creek (main/river)
    788,   # Charles F. Tigard
    861,   # Metzger
    907,   # James Templeton
    980,   # Tualatin
    1053,  # Edward Byrom
    1137,  # Wrapper covering Mary Woodward west + Art Rutkin + Deer Creek north finger
    1215,  # Wrapper covering Durham + Bridgeport north lobe
    1807,  # Bridgeport (south/main)
    1881,  # Bridgeport (north lobe)
)

# Exact outer-boundary geometric corner correspondences:
# (landmark_id, pdf_xy, metro_rlis_epsg3857_xy)
# Target Metro RLIS coordinates are snapped dynamically to the nearest vertex of
# metro_rlis_ttsd_district.geojson in EPSG:3857 to ensure exact reproducibility.
_BOUNDARY_LANDMARKS: Final[tuple[tuple[str, tuple[float, float], tuple[float, float]], ...]] = (
    ("Metzger_NE_corner", (2737.50, 908.00), (-13663762.1, 5693419.3)),
    ("Metzger_N_peak_top", (2164.50, 887.00), (-13666621.6, 5693579.0)),
    ("Metzger_N_peak_base", (2164.50, 913.50), (-13666620.2, 5693431.4)),
    ("Metzger_NW_corner", (1993.00, 906.50), (-13667647.6, 5693364.7)),
    ("Metzger_NW_step_in", (1993.00, 1117.00), (-13667661.6, 5692278.3)),
    ("Metzger_NW_step_out", (1861.50, 1117.00), (-13668350.6, 5692286.7)),
    ("MW_475_E_step", (1275.00, 1822.00), (-13671224.3, 5688812.5)),
    ("MW_475_mid_step", (930.50, 1822.00), (-13672893.1, 5688801.3)),
    ("MW_1137_step_NW", (249.00, 1969.50), (-13676368.4, 5688069.0)),
    ("MW_1137_step_SW", (249.00, 2056.00), (-13676371.3, 5687629.5)),
    ("MW_1137_W_corner", (126.00, 2056.00), (-13676986.1, 5687626.8)),
    ("Bridgeport_SE_corner", (3128.50, 3451.00), (-13662012.1, 5680248.0)),
    ("Bridgeport_S_step", (2747.50, 3451.00), (-13663787.9, 5680260.7)),
    ("Tualatin_NW_corner", (1648.00, 2920.00), (-13669522.5, 5683095.1)),
)

# Schoolhouse vector icons in PDF (area=75.0 pts, 4-pt square) -> NCES school name
_PDF_SCHOOL_ICONS: Final[dict[str, tuple[float, float]]] = {
    "Alberta Rider": (1276.00, 2205.50),
    "Art Rutkin": (530.00, 2448.50),
    "Bridgeport": (3041.00, 3271.50),
    "Charles F. Tigard": (1862.00, 1763.50),
    "Deer Creek": (1235.00, 2519.50),
    "Durham": (2477.00, 2477.50),
    "Edward Byrom": (2127.00, 3694.50),
    "James Templeton": (2055.00, 2174.50),
    "Mary Woodward": (1420.00, 1528.50),
    "Metzger": (2130.00, 1152.50),
    "Tualatin": (2056.00, 3385.50),
}

NCES_SCHOOL_NAME_MAP: Final[dict[str, str]] = {
    "Alberta Rider": "Alberta Rider Elementary School",
    "Art Rutkin": "Art Rutkin Elementary School",
    "Bridgeport": "Bridgeport Elementary School",
    "Charles F. Tigard": "Charles F Tigard Elementary School",
    "Deer Creek": "Deer Creek Elementary School",
    "Durham": "Durham Elementary School",
    "Edward Byrom": "Edward Byrom Elementary School",
    "James Templeton": "James Templeton Elementary School",
    "Mary Woodward": "Mary Woodward Elementary School",
    "Metzger": "Metzger Elementary School",
    "Tualatin": "Tualatin Elementary School",
}


@dataclass(frozen=True)
class GeorefResult:
    """Outputs and QC metadata from attendance boundary extraction & georeferencing."""

    gdf_4326: gpd.GeoDataFrame
    gdf_2913: gpd.GeoDataFrame
    qc: dict[str, Any]


def _extract_raw_pdf_polygons(pdf_path: Path = PDF_BOUNDARY_PATH) -> dict[str, BaseGeometry]:
    """Extract and assemble the 11 elementary attendance polygons in raw PDF coordinates."""
    with pdfplumber.open(pdf_path) as pdf:
        pg = pdf.pages[0]
        curves: dict[int, BaseGeometry] = {}
        for idx in _CURVE_IDS:
            poly = Polygon(pg.curves[idx]["pts"])
            if not poly.is_valid:
                poly = poly.buffer(0)
            curves[idx] = poly

    # Curve 1137 wraps Mary Woodward west + Art Rutkin (555) + Deer Creek north pocket;
    # subtract 555/556/623 and assign connected components >1000 sq pts by adjacency.
    diff_1137 = curves[1137].difference(
        unary_union([curves[555], curves[556], curves[623]]).buffer(0.5)
    )
    parts_1137 = [
        g
        for g in (diff_1137.geoms if hasattr(diff_1137, "geoms") else [diff_1137])
        if g.area > 1000.0
    ]
    mw_west_parts = [g for g in parts_1137 if g.buffer(2.0).intersects(curves[475])]
    dc_north_parts = [g for g in parts_1137 if g.buffer(2.0).intersects(curves[623])]
    if len(mw_west_parts) != 1 or len(dc_north_parts) != 1:
        raise RuntimeError(
            f"Unexpected Curve 1137 split: mw_west={len(mw_west_parts)}, dc_north={len(dc_north_parts)}"
        )

    durham_raw = curves[1215].difference(curves[1881].buffer(0.5))
    if durham_raw.geom_type == "MultiPolygon":
        durham_raw = unary_union([g for g in durham_raw.geoms if g.area > 1000.0])

    raw_polys: dict[str, BaseGeometry] = {
        "Alberta Rider": curves[556],
        "Art Rutkin": curves[555],
        "Bridgeport": unary_union([curves[1807].buffer(2.5), curves[1881].buffer(2.5)]).buffer(-2.5),
        "Charles F. Tigard": curves[788],
        "Deer Creek": unary_union([curves[623].buffer(1.0), dc_north_parts[0].buffer(1.0)]).buffer(-1.0),
        "Durham": durham_raw,
        "Edward Byrom": curves[1053],
        "James Templeton": curves[907],
        "Mary Woodward": unary_union([curves[475].buffer(1.0), mw_west_parts[0].buffer(1.0)]).buffer(-1.0),
        "Metzger": curves[861],
        "Tualatin": curves[980],
    }

    # Drop any tiny micro-pinhole rings formed at union seams
    for school, geom in list(raw_polys.items()):
        if geom.geom_type == "Polygon" and len(geom.interiors) > 0:
            raw_polys[school] = Polygon(geom.exterior)
        elif geom.geom_type == "MultiPolygon":
            cleaned = [
                Polygon(p.exterior) if len(p.interiors) > 0 else p
                for p in geom.geoms
                if p.area > 500.0
            ]
            raw_polys[school] = cleaned[0] if len(cleaned) == 1 else unary_union(cleaned)

    return raw_polys


def _snap_landmarks_and_fit_affine(
    raw_polys: dict[str, BaseGeometry],
    metro_3857: BaseGeometry,
) -> tuple[list[float], dict[str, Any]]:
    """Verify PDF landmark vertices, snap Metro RLIS target vertices, and fit EPSG:2913 affine transform."""
    pdf_union_pts = np.vstack(
        [
            np.asarray(p.exterior.coords)
            for geom in raw_polys.values()
            for p in (list(geom.geoms) if hasattr(geom, "geoms") else [geom])
        ]
    )
    pdf_tree = cKDTree(pdf_union_pts)

    metro_pts = np.asarray(metro_3857.exterior.coords)
    metro_tree = cKDTree(metro_pts)

    tr_to_2913 = Transformer.from_crs("EPSG:3857", "EPSG:2913", always_xy=True)

    src_pts: list[tuple[float, float]] = []
    dst_3857_pts: list[tuple[float, float]] = []
    landmark_records: list[dict[str, Any]] = []

    for lm_id, pdf_xy, approx_3857 in _BOUNDARY_LANDMARKS:
        p_dist, p_idx = pdf_tree.query(pdf_xy)
        snapped_pdf = (float(pdf_union_pts[p_idx, 0]), float(pdf_union_pts[p_idx, 1]))
        if p_dist > 2.0:
            raise RuntimeError(f"Landmark {lm_id} PDF vertex drift too large: {p_dist:.2f} pts")

        m_dist, m_idx = metro_tree.query(approx_3857)
        snapped_3857 = (float(metro_pts[m_idx, 0]), float(metro_pts[m_idx, 1]))
        if m_dist > 30.0:
            raise RuntimeError(f"Landmark {lm_id} Metro vertex drift too large: {m_dist:.2f} m")

        src_pts.append(snapped_pdf)
        dst_3857_pts.append(snapped_3857)
        landmark_records.append(
            {
                "landmark_id": lm_id,
                "pdf_xy": list(snapped_pdf),
                "metro_3857_xy": list(snapped_3857),
            }
        )

    src_arr = np.asarray(src_pts, dtype=float)
    dst_3857_arr = np.asarray(dst_3857_pts, dtype=float)
    dx_2913, dy_2913 = tr_to_2913.transform(dst_3857_arr[:, 0], dst_3857_arr[:, 1])
    dst_2913 = np.column_stack([dx_2913, dy_2913])

    design = np.column_stack([src_arr, np.ones(len(src_arr))])
    cx, _, _, _ = np.linalg.lstsq(design, dst_2913[:, 0], rcond=None)
    cy, _, _, _ = np.linalg.lstsq(design, dst_2913[:, 1], rcond=None)
    aff_matrix = [float(cx[0]), float(cx[1]), float(cy[0]), float(cy[1]), float(cx[2]), float(cy[2])]

    pred_2913 = np.column_stack([design @ cx, design @ cy])
    residuals_m = np.linalg.norm(pred_2913 - dst_2913, axis=1) * FT_TO_M
    rmse_m = float(np.sqrt(np.mean(residuals_m**2)))

    for rec, err_m, tx, ty in zip(landmark_records, residuals_m, pred_2913[:, 0], pred_2913[:, 1]):
        rec["pred_2913_xy"] = [round(float(tx), 2), round(float(ty), 2)]
        rec["residual_m"] = round(float(err_m), 3)

    # Also evaluate similarity transform in EPSG:2913 for reference
    sim_m = np.zeros((2 * len(src_arr), 4), dtype=float)
    sim_rhs = np.zeros(2 * len(src_arr), dtype=float)
    for i, (px, py) in enumerate(src_arr):
        sim_m[2 * i] = [px, py, 1.0, 0.0]
        sim_m[2 * i + 1] = [-py, px, 0.0, 1.0]
        sim_rhs[2 * i] = dst_2913[i, 0]
        sim_rhs[2 * i + 1] = dst_2913[i, 1]
    p_sim, _, _, _ = np.linalg.lstsq(sim_m, sim_rhs, rcond=None)
    pred_sim = (sim_m @ p_sim).reshape(-1, 2)
    sim_rmse_m = float(np.sqrt(np.mean(np.sum((pred_sim - dst_2913) ** 2, axis=1))) * FT_TO_M)

    fit_meta = {
        "transform_type": "least_squares_affine_epsg2913",
        "affine_matrix_shapely": aff_matrix,
        "n_control_points": len(landmark_records),
        "control_point_rmse_m": round(rmse_m, 3),
        "control_point_max_error_m": round(float(residuals_m.max()), 3),
        "similarity_reference_rmse_m": round(sim_rmse_m, 3),
        "control_points": landmark_records,
    }
    return aff_matrix, fit_meta


def _partition_district_exactly(
    transformed_polys: dict[str, BaseGeometry],
    district_poly: BaseGeometry,
    min_sliver_sqft: float = 10_000.0,
) -> dict[str, BaseGeometry]:
    """Partition 100% of the authoritative district polygon with zero gaps and zero overlaps."""
    schools = sorted(transformed_polys.keys())

    # 1. Subtract pairwise overlaps to create strictly disjoint core polygons inside district
    cores: dict[str, BaseGeometry] = {}
    for s in schools:
        others = unary_union([transformed_polys[o] for o in schools if o != s])
        cores[s] = transformed_polys[s].difference(others).intersection(district_poly).buffer(0)

    covered = unary_union(list(cores.values()))
    gaps = district_poly.difference(covered).buffer(0)

    # 2. Assign every uncovered gap region to its nearest school core via dense boundary Voronoi
    if not gaps.is_empty and gaps.area > 0.0:
        pts: list[tuple[float, float]] = []
        owners: list[str] = []
        for s in schools:
            g = cores[s]
            geoms = list(g.geoms) if hasattr(g, "geoms") else [g]
            for poly in geoms:
                if poly.area < 1.0:
                    continue
                ring = poly.exterior
                n_samples = max(12, int(math.ceil(ring.length / 35.0)))
                for d in np.linspace(0.0, ring.length, n_samples, endpoint=False):
                    pt = ring.interpolate(d)
                    pts.append((float(pt.x), float(pt.y)))
                    owners.append(s)

        vor = voronoi_diagram(MultiPoint(pts), envelope=district_poly.envelope.buffer(1000.0))
        pt_tree = cKDTree(np.asarray(pts))
        owner_cells: dict[str, list[BaseGeometry]] = {s: [] for s in schools}
        for cell in vor.geoms:
            rep = cell.representative_point()
            _, idx = pt_tree.query([rep.x, rep.y])
            owner_cells[owners[int(idx)]].append(cell)

        partition: dict[str, BaseGeometry] = {}
        for s in schools:
            fill = unary_union(owner_cells[s]).intersection(gaps).buffer(0)
            partition[s] = unary_union([cores[s], fill]).buffer(0)
    else:
        partition = cores

    # 3. Clean tiny sliver fragments (< min_sliver_sqft) by absorbing into longest-border neighbor
    slivers: list[tuple[str, Polygon]] = []
    kept: dict[str, list[Polygon]] = {s: [] for s in schools}
    for s in schools:
        g = partition[s]
        parts = list(g.geoms) if hasattr(g, "geoms") else [g]
        for p in parts:
            if not isinstance(p, Polygon) or p.area <= 0.0:
                continue
            if p.area < min_sliver_sqft:
                slivers.append((s, p))
            else:
                kept[s].append(p)

    clean_part: dict[str, BaseGeometry] = {
        s: (kept[s][0] if len(kept[s]) == 1 else unary_union(kept[s])).buffer(0)
        for s in schools
    }
    for orig_s, sliver in slivers:
        best_s = orig_s
        best_len = -1.0
        for cand in schools:
            if cand == orig_s:
                continue
            shared_len = clean_part[cand].boundary.intersection(sliver.boundary).length
            if shared_len > best_len:
                best_len = shared_len
                best_s = cand
        clean_part[best_s] = unary_union([clean_part[best_s], sliver]).buffer(0)

    # 4. Fill any interior tiny ring holes caused by precision rounding
    for s in schools:
        g = clean_part[s]
        if g.geom_type == "Polygon" and len(g.interiors) > 0:
            small_holes = [Polygon(r) for r in g.interiors if Polygon(r).area < min_sliver_sqft]
            if small_holes:
                clean_part[s] = unary_union([g, *small_holes]).buffer(0)
        elif g.geom_type == "MultiPolygon":
            updated_parts: list[BaseGeometry] = []
            for p in g.geoms:
                if len(p.interiors) > 0:
                    small_holes = [Polygon(r) for r in p.interiors if Polygon(r).area < min_sliver_sqft]
                    if small_holes:
                        updated_parts.append(unary_union([p, *small_holes]).buffer(0))
                        continue
                updated_parts.append(p)
            clean_part[s] = unary_union(updated_parts).buffer(0)

    return clean_part


def build_attendance_boundaries(
    output_dir: Path = PROCESSED_DIR,
    write_outputs: bool = True,
) -> GeorefResult:
    """Extract, georeference, clip/snap, and QC the 2026-27 TTSD elementary attendance boundaries."""
    raw_polys = _extract_raw_pdf_polygons()

    metro_gdf_4326 = gpd.read_file(METRO_DISTRICT_PATH)
    metro_3857 = metro_gdf_4326.to_crs(epsg=3857).geometry.union_all()
    metro_2913 = metro_gdf_4326.to_crs(epsg=2913).geometry.union_all()

    unsd_gdf = gpd.read_file(f"zip://{CENSUS_UNSD_PATH}")
    ttsd_unsd = unsd_gdf[unsd_gdf["GEOID"] == TTSD_UNSD_GEOID]
    if ttsd_unsd.empty:
        raise RuntimeError(f"GEOID {TTSD_UNSD_GEOID} not found in {CENSUS_UNSD_PATH}")
    unsd_2913 = ttsd_unsd.to_crs(epsg=2913).geometry.union_all()

    aff_matrix, fit_meta = _snap_landmarks_and_fit_affine(raw_polys, metro_3857)
    transformed_2913 = {
        s: affine_transform(geom, aff_matrix).buffer(0)
        for s, geom in raw_polys.items()
    }

    pre_clip_union = unary_union(list(transformed_2913.values()))
    pre_clip_sum_sq_km = sum(g.area for g in transformed_2913.values()) * SQFT_TO_SQKM
    pre_clip_sq_km = pre_clip_union.area * SQFT_TO_SQKM
    metro_sq_km = metro_2913.area * SQFT_TO_SQKM
    unsd_sq_km = unsd_2913.area * SQFT_TO_SQKM

    pre_clip_vs_metro_pct = 100.0 * (pre_clip_sum_sq_km - metro_sq_km) / metro_sq_km
    pre_clip_union_vs_metro_pct = 100.0 * (pre_clip_sq_km - metro_sq_km) / metro_sq_km
    pre_clip_vs_unsd_pct = 100.0 * (pre_clip_sum_sq_km - unsd_sq_km) / unsd_sq_km

    partition_2913 = _partition_district_exactly(transformed_2913, metro_2913)

    # Validate zero gaps and zero overlaps
    schools = sorted(CANONICAL_11_SCHOOLS)
    post_sum_sqft = sum(partition_2913[s].area for s in schools)
    post_union = unary_union([partition_2913[s] for s in schools])
    post_overlap_sq_m = (post_sum_sqft - post_union.area) * SQFT_TO_SQM
    post_gap_sq_m = metro_2913.difference(post_union).area * SQFT_TO_SQM
    post_extra_sq_m = post_union.difference(metro_2913).area * SQFT_TO_SQM
    post_area_diff_pct = 100.0 * (post_sum_sqft - metro_2913.area) / metro_2913.area

    max_pair_overlap_sq_m = 0.0
    adjacency: dict[str, list[str]] = {s: [] for s in schools}
    for i, s1 in enumerate(schools):
        for s2 in schools[i + 1 :]:
            ov_sqft = partition_2913[s1].intersection(partition_2913[s2]).area
            max_pair_overlap_sq_m = max(max_pair_overlap_sq_m, ov_sqft * SQFT_TO_SQM)
            shared_len_ft = partition_2913[s1].boundary.intersection(partition_2913[s2].boundary).length
            if shared_len_ft * FT_TO_M > 10.0:
                adjacency[s1].append(s2)
                adjacency[s2].append(s1)

    # Check school facility points (NCES + Metro RLIS)
    nces_2913 = gpd.read_file(NCES_SCHOOLS_PATH).to_crs(epsg=2913)
    metro_sch_2913 = gpd.read_file(METRO_SCHOOLS_PATH).to_crs(epsg=2913)

    school_records: list[dict[str, Any]] = []
    school_qc: list[dict[str, Any]] = []
    icon_residuals_m: list[float] = []

    for s in schools:
        poly_2913 = partition_2913[s]
        nces_name = NCES_SCHOOL_NAME_MAP[s]
        nces_row = nces_2913[nces_2913["NAME"] == nces_name]
        if nces_row.empty:
            raise RuntimeError(f"NCES school not found: {nces_name}")
        nces_pt = nces_row.iloc[0].geometry
        nces_id = str(nces_row.iloc[0]["NCESSCH"])
        inside_nces = bool(poly_2913.contains(nces_pt))
        if not inside_nces:
            raise AssertionError(f"NCES school {s} ({nces_id}) is NOT inside its polygon!")
        dist_edge_m = float(poly_2913.boundary.distance(nces_pt) * FT_TO_M)

        # Metro RLIS check (pre-Art Rutkin; 10 schools)
        metro_match = metro_sch_2913[
            (metro_sch_2913["LEVEL_NO"] == 1)
            & (metro_sch_2913["NAME"].str.contains(s.replace("Charles F. Tigard", "Charles F. Tigard"), regex=False))
        ]
        inside_metro_pt: bool | None = None
        if not metro_match.empty:
            inside_metro_pt = bool(poly_2913.contains(metro_match.iloc[0].geometry))
            if not inside_metro_pt:
                raise AssertionError(f"Metro RLIS school {s} is NOT inside its polygon!")

        # Diagnostic residual of PDF cartographic schoolhouse icon vs NCES building point
        px, py = _PDF_SCHOOL_ICONS[s]
        pred_icon_pt = affine_transform(Point(px, py), aff_matrix)
        icon_err_m = float(pred_icon_pt.distance(nces_pt) * FT_TO_M)
        icon_residuals_m.append(icon_err_m)

        cent_2913 = poly_2913.centroid
        area_sqft = float(poly_2913.area)
        neighbors = sorted(adjacency[s])

        school_records.append(
            {
                "canonical_school_name": s,
                "school_year": "2026-27",
                "nces_school_id": nces_id,
                "nces_school_name": nces_name,
                "area_sq_km": round(area_sqft * SQFT_TO_SQKM, 6),
                "area_sq_mi": round(area_sqft * SQFT_TO_SQMI, 6),
                "centroid_x_2913": round(float(cent_2913.x), 2),
                "centroid_y_2913": round(float(cent_2913.y), 2),
                "school_inside_polygon": inside_nces,
                "school_dist_to_boundary_m": round(dist_edge_m, 2),
                "adjacent_schools": ",".join(neighbors),
                "geometry": poly_2913,
            }
        )
        school_qc.append(
            {
                "canonical_school_name": s,
                "geom_type": poly_2913.geom_type,
                "area_sq_km": round(area_sqft * SQFT_TO_SQKM, 4),
                "area_sq_mi": round(area_sqft * SQFT_TO_SQMI, 4),
                "nces_school_id": nces_id,
                "nces_inside_polygon": inside_nces,
                "nces_inside_census_unsd_4112240": bool(unsd_2913.contains(nces_pt)),
                "metro_rlis_school_inside_polygon": inside_metro_pt,
                "nces_dist_to_boundary_m": round(dist_edge_m, 2),
                "pdf_icon_cartographic_offset_m": round(icon_err_m, 2),
                "adjacent_schools": neighbors,
            }
        )

    gdf_2913 = gpd.GeoDataFrame(school_records, crs="EPSG:2913")
    gdf_4326 = gdf_2913.to_crs(epsg=4326)
    centroids_4326 = gpd.GeoSeries(gdf_2913.geometry.centroid, crs="EPSG:2913").to_crs(epsg=4326)
    gdf_4326["centroid_lon"] = centroids_4326.x.round(6).values
    gdf_4326["centroid_lat"] = centroids_4326.y.round(6).values
    gdf_2913["centroid_lon"] = gdf_4326["centroid_lon"]
    gdf_2913["centroid_lat"] = gdf_4326["centroid_lat"]

    for rec_qc, row in zip(school_qc, gdf_4326.itertuples()):
        rec_qc["centroid_lon"] = float(row.centroid_lon)
        rec_qc["centroid_lat"] = float(row.centroid_lat)

    qc: dict[str, Any] = {
        "source_pdf": "data/raw/ttsd/TTSD_Official_2026_27_Elementary_Boundary_Map.pdf",
        "authoritative_clip_boundary": "data/raw/gis_housing/metro_rlis_ttsd_district.geojson",
        "census_unsd_reference": f"data/raw/census/tl_2024_41_unsd.zip (GEOID={TTSD_UNSD_GEOID})",
        "clip_boundary_selection_note": (
            "Oregon Metro RLIS TTSD polygon (64.408 sq km) is used as the authoritative clip boundary "
            "because Census TIGER 2024 UNSD 4112240 (62.242 sq km) omits a 1.547 sq km northwest "
            "segment containing Mary Woodward Elementary School itself (99.6m outside UNSD 4112240), "
            "whereas Metro RLIS matches TTSD Official 2026-27 Map, FLO Dec 2025 Figure 1, and contains "
            "all 11/11 NCES TTSD elementary schools."
        ),
        "georeferencing": fit_meta,
        "pdf_icon_diagnostic_rmse_m": round(float(np.sqrt(np.mean(np.square(icon_residuals_m)))), 2),
        "area_reconciliation": {
            "pre_clip_union_sq_km": round(pre_clip_sq_km, 4),
            "pre_clip_polygon_sum_sq_km": round(pre_clip_sum_sq_km, 4),
            "metro_rlis_district_sq_km": round(metro_sq_km, 4),
            "census_unsd_4112240_sq_km": round(unsd_sq_km, 4),
            "pre_clip_discrepancy_vs_metro_pct": round(pre_clip_vs_metro_pct, 4),
            "pre_clip_union_discrepancy_vs_metro_pct": round(pre_clip_union_vs_metro_pct, 4),
            "pre_clip_discrepancy_vs_unsd_pct": round(pre_clip_vs_unsd_pct, 4),
            "post_clip_polygon_sum_sq_km": round(post_sum_sqft * SQFT_TO_SQKM, 6),
            "post_clip_discrepancy_vs_metro_pct": round(post_area_diff_pct, 8),
        },
        "partition_topology_checks": {
            "school_count": len(schools),
            "total_overlap_sq_m": round(float(post_overlap_sq_m), 6),
            "max_pairwise_overlap_sq_m": round(float(max_pair_overlap_sq_m), 6),
            "uncovered_gap_sq_m": round(float(post_gap_sq_m), 6),
            "outside_district_excess_sq_m": round(float(post_extra_sq_m), 6),
            "all_11_nces_schools_inside": all(r["nces_inside_polygon"] for r in school_qc),
            "all_10_metro_elem_schools_inside": all(
                r["metro_rlis_school_inside_polygon"] is not False for r in school_qc
            ),
        },
        "schools": school_qc,
    }

    # Re-plan threshold assertions
    assert qc["georeferencing"]["control_point_rmse_m"] < 250.0, (
        f"RMSE {qc['georeferencing']['control_point_rmse_m']}m >= 250m"
    )
    assert abs(qc["area_reconciliation"]["pre_clip_discrepancy_vs_metro_pct"]) <= 3.0
    assert abs(qc["area_reconciliation"]["post_clip_discrepancy_vs_metro_pct"]) < 1e-4
    assert qc["partition_topology_checks"]["total_overlap_sq_m"] < 1.0
    assert qc["partition_topology_checks"]["uncovered_gap_sq_m"] < 1.0
    assert qc["partition_topology_checks"]["all_11_nces_schools_inside"] is True

    if write_outputs:
        output_dir.mkdir(parents=True, exist_ok=True)
        geojson_path = output_dir / "attendance_boundaries_2026_27.geojson"
        parquet_path = output_dir / "attendance_boundaries_2026_27.parquet"
        qc_path = output_dir / "boundary_georef_qc.json"

        gdf_4326.to_file(geojson_path, driver="GeoJSON")
        gdf_4326.to_parquet(parquet_path, index=False)
        qc_path.write_text(json.dumps(qc, indent=2) + "\n", encoding="utf-8")

    return GeorefResult(gdf_4326=gdf_4326, gdf_2913=gdf_2913, qc=qc)


if __name__ == "__main__":
    res = build_attendance_boundaries()
    print(
        f"[boundaries] Saved 11 attendance boundaries: "
        f"RMSE={res.qc['georeferencing']['control_point_rmse_m']}m, "
        f"pre_clip_diff={res.qc['area_reconciliation']['pre_clip_discrepancy_vs_metro_pct']:+.2f}%, "
        f"post_clip_diff={res.qc['area_reconciliation']['post_clip_discrepancy_vs_metro_pct']:.6f}%, "
        f"all_11_inside={res.qc['partition_topology_checks']['all_11_nces_schools_inside']}"
    )
