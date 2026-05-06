"""
EHAI calculation logic for Ethiopia.

Builds the Effective Healthcare Access Index from facility-level NTL scores,
aggregates to woreda level, calculates the composite index, and exports outputs.
"""

import json
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = ROOT / "data" / "outputs"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

TARGET_EPSG = 32637
DISPLAY_EPSG = 4326

# Facility tier thresholds (nW/cm²/sr)
WELL_LIT_THRESHOLD = 5.0
DIM_THRESHOLD = 1.0

# EHAI weights
W_EFFECTIVE = 0.5
W_CAPABILITY = 0.3
W_DENSITY = 0.2

# Paper coverage flags
PAPER_NOMINAL_MIN = 60.0   # nominal access % above which we flag
PAPER_EFFECTIVE_MAX = 30.0  # effective access % below which we flag


# ---------------------------------------------------------------------------
# Facility loading & cleaning
# ---------------------------------------------------------------------------

def load_facilities(path: str) -> gpd.GeoDataFrame:
    """
    Load health facilities from HFRHIS CSV or OSM GeoJSON.
    Auto-detects format from file extension.
    Returns a clean GeoDataFrame in EPSG:4326 with normalised columns.
    """
    p = Path(path)
    if p.suffix.lower() == ".csv":
        return _load_facilities_hfrhis(p)
    return _load_facilities_osm(p)


def _load_facilities_hfrhis(path: Path) -> gpd.GeoDataFrame:
    """Load Ethiopia MoH HFRHIS facility registry CSV."""
    from shapely.geometry import Point

    print(f"[LOAD] Reading HFRHIS facilities from {path.name}...")
    df = pd.read_csv(str(path), low_memory=False)

    # Drop Denied records; keep Approved + Pending
    if "Status" in df.columns:
        before = len(df)
        df = df[df["Status"] != "Denied"].copy()
        print(f"[LOAD] Dropped {before - len(df)} Denied records")

    # Fix messy comma-separated Type values (e.g. "Health Center,Health Center")
    if "Type" in df.columns:
        df["Type"] = df["Type"].str.split(",").str[0].str.strip()
        df["Type"] = df["Type"].fillna("Unknown")

    # Drop rows with missing / out-of-bounds coordinates
    df = df.dropna(subset=["Latitude", "Longitude"])
    df = df[df["Latitude"].between(2.5, 15.5) & df["Longitude"].between(32.5, 48.5)].copy()

    # Build geometry
    geometry = [Point(lon, lat) for lon, lat in zip(df["Longitude"], df["Latitude"])]
    gdf = gpd.GeoDataFrame(df.reset_index(drop=True), geometry=geometry, crs=DISPLAY_EPSG)

    # Normalise column names to pipeline standard
    gdf = gdf.rename(columns={
        "Name":        "name",
        "Type":        "facility_type",
        "Ownership":   "ownership",
        "Id":          "hfrhis_id",
    })

    # Fill missing names
    gdf["name"] = gdf["name"].fillna(
        gdf["facility_type"].fillna("facility") + "_" + gdf.index.astype(str)
    )

    gdf = gdf.reset_index(drop=True)
    gdf["facility_id"] = gdf.index

    counts = gdf["facility_type"].value_counts()
    print(f"[LOAD] {len(gdf)} HFRHIS facilities loaded (EPSG:{DISPLAY_EPSG})")
    print(f"[LOAD]   Health Posts: {counts.get('Health Post', 0):,} | "
          f"Health Centers: {counts.get('Health Center', 0):,} | "
          f"Hospitals: {counts.get('Hospital', 0):,} | "
          f"Other: {len(gdf) - counts.get('Health Post',0) - counts.get('Health Center',0) - counts.get('Hospital',0):,}")
    return gdf


def _load_facilities_osm(path: Path) -> gpd.GeoDataFrame:
    """Load OSM health facilities GeoJSON (legacy / fallback)."""
    print(f"[LOAD] Reading OSM facilities from {path.name}...")
    gdf = gpd.read_file(str(path))
    gdf = gdf[gdf.geometry.geom_type == "Point"].copy()

    if "healthcare" not in gdf.columns:
        gdf["healthcare"] = gdf.get("amenity", pd.Series("unknown", index=gdf.index))
    if "amenity" not in gdf.columns:
        gdf["amenity"] = gdf.get("healthcare", pd.Series("unknown", index=gdf.index))

    # Unified facility_type column
    gdf["facility_type"] = gdf["healthcare"].fillna(gdf["amenity"]).fillna("unknown")
    gdf["ownership"] = "Unknown"

    gdf["name"] = gdf.get("name", pd.Series(dtype=str))
    gdf["name"] = gdf["name"].fillna(
        gdf["facility_type"].fillna("facility") + "_" + gdf.index.astype(str)
    )

    if gdf.crs is None:
        gdf = gdf.set_crs(DISPLAY_EPSG)
    elif gdf.crs.to_epsg() != DISPLAY_EPSG:
        gdf = gdf.to_crs(DISPLAY_EPSG)

    gdf = gdf.reset_index(drop=True)
    gdf["facility_id"] = gdf.index
    print(f"[LOAD] {len(gdf)} OSM facilities loaded (point geometries, EPSG:{DISPLAY_EPSG})")
    return gdf


def load_admin_boundaries(data_raw_dir: str) -> gpd.GeoDataFrame:
    """
    Load Ethiopia Admin3 (woreda) boundaries.
    Searches for shapefiles in data_raw_dir and returns the Admin3 layer.
    """
    raw_dir = Path(data_raw_dir)
    shp_files = list(raw_dir.glob("**/*.shp"))
    if not shp_files:
        raise FileNotFoundError(
            f"No .shp files found in {raw_dir}. "
            "Run download_admin_boundaries() first."
        )

    # Prefer files with 'adm3' or 'woreda' in the name
    admin3_candidates = [
        f for f in shp_files
        if any(k in f.stem.lower() for k in ("adm3", "admin3", "woreda"))
    ]
    chosen = admin3_candidates[0] if admin3_candidates else shp_files[0]
    print(f"[LOAD] Admin boundaries: {chosen.name}")

    gdf = gpd.read_file(chosen)
    if gdf.crs is None:
        gdf = gdf.set_crs(DISPLAY_EPSG)
    elif gdf.crs.to_epsg() != DISPLAY_EPSG:
        gdf = gdf.to_crs(DISPLAY_EPSG)

    # Normalise key column names.
    # Handles two common COD-AB naming conventions:
    #   OCHA standard:  ADM3_EN, ADM2_EN, ADM1_EN, ADM3_PCODE
    #   Ethio GeoPortal / older exports: adm3_name, adm2_name, adm1_name, adm3_pcode
    col_map = {}
    for col in gdf.columns:
        cl = col.lower()
        is_adm3_name = ("adm3" in cl) and ("_en" in cl or "_name" in cl) and ("pcode" not in cl)
        is_adm2_name = ("adm2" in cl) and ("_en" in cl or "_name" in cl) and ("pcode" not in cl)
        is_adm1_name = ("adm1" in cl) and ("_en" in cl or "_name" in cl) and ("pcode" not in cl)
        is_pcode     = "adm3_pcode" in cl or "adm3_pco" in cl

        if is_adm3_name and "woreda_name" not in col_map.values():
            col_map[col] = "woreda_name"
        elif is_adm2_name and "zone" not in col_map.values():
            col_map[col] = "zone"
        elif is_adm1_name and "region" not in col_map.values():
            col_map[col] = "region"
        elif is_pcode and "woreda_id" not in col_map.values():
            col_map[col] = "woreda_id"
    gdf = gdf.rename(columns=col_map)

    for col in ("woreda_name", "zone", "region", "woreda_id"):
        if col not in gdf.columns:
            gdf[col] = "Unknown"

    if "woreda_id" not in gdf.columns or gdf["woreda_id"].isnull().all():
        gdf["woreda_id"] = "W" + gdf.index.astype(str).str.zfill(4)

    gdf = gdf.reset_index(drop=True)
    print(f"[LOAD] {len(gdf)} woredas loaded")
    return gdf


# ---------------------------------------------------------------------------
# Tier classification
# ---------------------------------------------------------------------------

def classify_facility_tier(facilities_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    Classify each facility into Well-lit / Dim / Dark based on ntl_mean.
    Requires 'ntl_mean' column to be present (from extract_ntl_at_facilities).
    """
    assert "ntl_mean" in facilities_gdf.columns, "Run extract_ntl_at_facilities() first"

    gdf = facilities_gdf.copy()

    conditions = [
        gdf["ntl_mean"] >= WELL_LIT_THRESHOLD,
        (gdf["ntl_mean"] >= DIM_THRESHOLD) & (gdf["ntl_mean"] < WELL_LIT_THRESHOLD),
    ]
    tiers = ["Well-lit", "Dim", "Dark"]
    scores = [3, 2, 1]

    gdf["operational_tier"] = np.select(conditions, tiers[:2], default="Dark")
    gdf["capability_score"] = np.select(conditions, scores[:2], default=1)

    counts = gdf["operational_tier"].value_counts()
    print(f"[TIER] Well-lit: {counts.get('Well-lit', 0)}, "
          f"Dim: {counts.get('Dim', 0)}, Dark: {counts.get('Dark', 0)}")
    return gdf


# ---------------------------------------------------------------------------
# Nearest well-lit facility
# ---------------------------------------------------------------------------

def add_nearest_well_lit_distance(facilities_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    For Dark/Dim facilities, compute distance to the nearest Well-lit facility (km).
    Must be called with GeoDataFrame in EPSG:32637 (distances in metres).
    """
    assert facilities_gdf.crs.to_epsg() == TARGET_EPSG, "Must be EPSG:32637"

    gdf = facilities_gdf.copy()
    gdf["nearest_well_lit_km"] = np.nan

    well_lit = gdf[gdf["operational_tier"] == "Well-lit"].copy()
    non_well_lit = gdf[gdf["operational_tier"] != "Well-lit"].copy()

    if len(well_lit) == 0 or len(non_well_lit) == 0:
        return gdf

    nearest = non_well_lit.sjoin_nearest(
        well_lit[["geometry"]],
        how="left",
        distance_col="dist_m",
    )
    # sjoin_nearest may produce duplicates; keep first
    nearest = nearest[~nearest.index.duplicated(keep="first")]
    gdf.loc[non_well_lit.index, "nearest_well_lit_km"] = (
        nearest["dist_m"].values / 1000.0
    )
    return gdf


# ---------------------------------------------------------------------------
# Woreda aggregation
# ---------------------------------------------------------------------------

def aggregate_to_woreda(
    facilities_gdf: gpd.GeoDataFrame,
    woreda_gdf: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """
    Spatial join facilities to woredas, then aggregate statistics.
    Both inputs must be in EPSG:32637.
    """
    assert facilities_gdf.crs.to_epsg() == TARGET_EPSG, "facilities must be EPSG:32637"
    assert woreda_gdf.crs.to_epsg() == TARGET_EPSG, "woredas must be EPSG:32637"

    print("[AGG] Spatial join facilities -> woredas...")
    joined = gpd.sjoin(
        facilities_gdf,
        woreda_gdf[["woreda_id", "woreda_name", "region", "zone", "geometry"]],
        how="left",
        predicate="within",
    )

    print("[AGG] Aggregating per woreda...")
    # Per-woreda facility counts
    agg = (
        joined.groupby("woreda_id")
        .agg(
            facility_count=("facility_id", "count"),
            well_lit_count=("operational_tier", lambda x: (x == "Well-lit").sum()),
            dim_count=("operational_tier", lambda x: (x == "Dim").sum()),
            dark_count=("operational_tier", lambda x: (x == "Dark").sum()),
            capability_score_mean=("capability_score", "mean"),
            ntl_mean_woreda=("ntl_mean", "mean"),
            ntl_variance_woreda=("ntl_mean", "var"),
            pop_served_total=("pop_catchment", "sum"),
            pop_well_lit=("pop_catchment", lambda x: x[joined.loc[x.index, "operational_tier"] == "Well-lit"].sum()),
            pop_dim=("pop_catchment", lambda x: x[joined.loc[x.index, "operational_tier"] == "Dim"].sum()),
            pop_dark_only=("pop_catchment", lambda x: x[joined.loc[x.index, "operational_tier"] == "Dark"].sum()),
        )
        .reset_index()
    )

    # Merge back woreda geometry and metadata (preserve woreda_pop_total if present)
    extra_cols = ["woreda_id", "woreda_name", "region", "zone", "geometry"]
    if "woreda_pop_total" in woreda_gdf.columns:
        extra_cols.append("woreda_pop_total")
    woreda_meta = woreda_gdf[extra_cols].copy()
    result = woreda_meta.merge(agg, on="woreda_id", how="left")

    # Fill woredas with no facilities
    for col in ("facility_count", "well_lit_count", "dim_count", "dark_count"):
        result[col] = result[col].fillna(0).astype(int)
    for col in ("capability_score_mean", "ntl_mean_woreda", "ntl_variance_woreda",
                "pop_served_total", "pop_well_lit", "pop_dim", "pop_dark_only"):
        result[col] = result[col].fillna(0.0)

    # Facility density (per 10,000 km² proxy — we use facility_count / area_km2)
    result["area_km2"] = result.geometry.area / 1e6
    result["facility_density"] = np.where(
        result["area_km2"] > 0,
        result["facility_count"] / result["area_km2"] * 100,  # per 100 km²
        0.0,
    )

    # Nominal access % (any facility -> assume facilities serve within 5km circle)
    # Use pop_served_total as proxy; we'll compute proper coverage in population step
    # Here: effective = pop within 5km of well-lit / total woreda population (estimated)
    # Simple approximation: use pop_well_lit ratio
    total_served = result["pop_served_total"].replace(0, np.nan)
    result["effective_access_pct"] = np.where(
        total_served.notna() & (total_served > 0),
        (result["pop_well_lit"] / total_served * 100).clip(0, 100),
        0.0,
    )
    result["nominal_access_pct"] = np.where(
        total_served.notna() & (total_served > 0),
        ((result["pop_well_lit"] + result["pop_dim"] + result["pop_dark_only"]) / total_served * 100).clip(0, 100),
        0.0,
    )
    result["nominal_access_pct"] = result["nominal_access_pct"].fillna(0.0)
    result["effective_access_pct"] = result["effective_access_pct"].fillna(0.0)
    result["access_gap_pct"] = (result["nominal_access_pct"] - result["effective_access_pct"]).clip(0, 100)

    print(f"[AGG] Done. {len(result)} woredas with facility data")
    return result


# ---------------------------------------------------------------------------
# EHAI calculation
# ---------------------------------------------------------------------------

def calculate_ehai(woreda_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    Compute EHAI composite index (0-100) for each woreda.
    EHAI_raw = 0.5×effective_access + 0.3×capability_norm×100 + 0.2×density_norm×100
    EHAI = min-max normalised to 0-100.
    """
    gdf = woreda_gdf.copy()

    scaler = MinMaxScaler()

    cap_vals = gdf[["capability_score_mean"]].fillna(0)
    den_vals = gdf[["facility_density"]].fillna(0)

    gdf["cap_norm"] = scaler.fit_transform(cap_vals).flatten()
    gdf["density_norm"] = scaler.fit_transform(den_vals).flatten()
    gdf["effective_access_pct"] = gdf["effective_access_pct"].fillna(0.0)

    gdf["EHAI_raw"] = (
        W_EFFECTIVE * gdf["effective_access_pct"]
        + W_CAPABILITY * gdf["cap_norm"] * 100
        + W_DENSITY * gdf["density_norm"] * 100
    )

    ehai_min = gdf["EHAI_raw"].min()
    ehai_max = gdf["EHAI_raw"].max()
    span = ehai_max - ehai_min
    gdf["EHAI"] = np.where(
        span > 0,
        (gdf["EHAI_raw"] - ehai_min) / span * 100,
        50.0,  # all identical -> assign 50
    )
    gdf["EHAI"] = gdf["EHAI"].clip(0, 100)
    gdf["EHAI_rank"] = gdf["EHAI"].rank(method="min", ascending=True).astype(int)

    # Drop intermediate columns
    gdf = gdf.drop(columns=["cap_norm", "density_norm", "EHAI_raw"], errors="ignore")

    print(f"[EHAI] Range: {gdf['EHAI'].min():.1f} - {gdf['EHAI'].max():.1f}, "
          f"Mean: {gdf['EHAI'].mean():.1f}")
    return gdf


# ---------------------------------------------------------------------------
# Paper coverage flagging
# ---------------------------------------------------------------------------

def identify_paper_coverage_woredas(woreda_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    Flag woredas where nominal access > PAPER_NOMINAL_MIN but effective access < PAPER_EFFECTIVE_MAX.
    These represent 'paper coverage' — facilities exist but are non-operational.
    """
    gdf = woreda_gdf.copy()
    gdf["is_paper_coverage"] = (
        (gdf["nominal_access_pct"] > PAPER_NOMINAL_MIN)
        & (gdf["effective_access_pct"] < PAPER_EFFECTIVE_MAX)
    )
    n = gdf["is_paper_coverage"].sum()
    print(f"[PAPER] {n} woredas flagged as paper-coverage "
          f"(nominal>{PAPER_NOMINAL_MIN}% but effective<{PAPER_EFFECTIVE_MAX}%)")
    return gdf


# ---------------------------------------------------------------------------
# Recommended action
# ---------------------------------------------------------------------------

def assign_recommended_action(woreda_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Assign an infrastructure intervention type to each woreda."""
    gdf = woreda_gdf.copy()

    def _action(row):
        if row["dark_count"] > 0 and row["nominal_access_pct"] > 40:
            return "Electrification Priority"
        elif row["facility_count"] == 0:
            return "New Facility Required"
        elif row["pop_served_total"] > 10000 and row["effective_access_pct"] < 20:
            return "HEW Deployment"
        else:
            return "Monitor"

    gdf["recommended_action"] = gdf.apply(_action, axis=1)
    counts = gdf["recommended_action"].value_counts()
    print(f"[ACTION] {dict(counts)}")
    return gdf


# ---------------------------------------------------------------------------
# Export outputs
# ---------------------------------------------------------------------------

def export_outputs(
    woreda_gdf: gpd.GeoDataFrame,
    facilities_gdf: gpd.GeoDataFrame,
    output_dir: str = None,
) -> dict:
    """
    Export all required output files to data/outputs/.
    woreda_gdf and facilities_gdf should be in EPSG:32637 at this point.
    """
    out_dir = Path(output_dir) if output_dir else OUTPUTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    # Reproject to WGS84 for map display / file output
    woreda_4326 = woreda_gdf.to_crs(DISPLAY_EPSG)
    facilities_4326 = facilities_gdf.to_crs(DISPLAY_EPSG) if facilities_gdf.crs.to_epsg() != DISPLAY_EPSG else facilities_gdf

    paths = {}

    # 1. woreda_ehai.geojson (simplify geometry for web)
    woreda_display = woreda_4326.copy()
    woreda_display["geometry"] = woreda_display.geometry.simplify(
        tolerance=0.01, preserve_topology=True
    )
    p = out_dir / "woreda_ehai.geojson"
    woreda_display.to_file(str(p), driver="GeoJSON")
    paths["woreda_geojson"] = p
    print(f"[EXPORT] {p.name}")

    # 2. woreda_ehai.csv (no geometry)
    p = out_dir / "woreda_ehai.csv"
    woreda_4326.drop(columns=["geometry"]).to_csv(str(p), index=False)
    paths["woreda_csv"] = p
    print(f"[EXPORT] {p.name}")

    # 3. dark_facilities.geojson
    dark = facilities_4326[facilities_4326["operational_tier"] == "Dark"].copy()
    p = out_dir / "dark_facilities.geojson"
    dark.to_file(str(p), driver="GeoJSON")
    paths["dark_facilities_geojson"] = p
    print(f"[EXPORT] {p.name} ({len(dark)} dark facilities)")

    # 4. paper_coverage_woredas.csv
    if "is_paper_coverage" in woreda_4326.columns:
        paper = woreda_4326[woreda_4326["is_paper_coverage"]].drop(columns=["geometry"])
        p = out_dir / "paper_coverage_woredas.csv"
        paper.to_csv(str(p), index=False)
        paths["paper_coverage_csv"] = p
        print(f"[EXPORT] {p.name} ({len(paper)} woredas)")

    # 5. kpi_summary.json
    # Effective coverage: mean of per-woreda effective_access_pct (avoids inflated
    # aggregate from overlapping 5km catchment buffers across facilities)
    woreda_with_fac = woreda_4326[woreda_4326["facility_count"] > 0]
    effective_cov = float(woreda_with_fac["effective_access_pct"].mean()) if len(woreda_with_fac) > 0 else 0.0
    effective_cov = min(effective_cov, 100.0)  # safety cap

    # Pop at risk — use woreda_pop_total as true denominator if available.
    # For each woreda, pop at risk = woreda_pop_total * (1 - effective_access_pct/100).
    # This correctly counts everyone in a woreda with zero Well-lit facilities,
    # including the 993 woredas that previously showed 0 because they had no facilities at all.
    if "woreda_pop_total" in woreda_4326.columns:
        woreda_4326 = woreda_4326.copy()
        woreda_4326["pop_at_risk"] = (
            woreda_4326["woreda_pop_total"] *
            (1.0 - woreda_4326["effective_access_pct"].clip(0, 100) / 100.0)
        ).clip(lower=0)
        pop_at_risk = float(woreda_4326["pop_at_risk"].sum())
        # Re-export with pop_at_risk column
        woreda_display2 = woreda_4326.copy()
        woreda_display2["geometry"] = woreda_display2.geometry.simplify(0.01, preserve_topology=True)
        woreda_display2.to_file(str(out_dir / "woreda_ehai.geojson"), driver="GeoJSON")
        woreda_4326.drop(columns=["geometry"]).to_csv(str(out_dir / "woreda_ehai.csv"), index=False)
    else:
        # Fallback: facility-catchment based (old method)
        dark_facs = facilities_4326[facilities_4326["operational_tier"] == "Dark"]
        pop_at_risk = max(0.0, float(dark_facs["pop_catchment"].clip(lower=0).sum()))

    dark_count = int((facilities_4326["operational_tier"] == "Dark").sum())
    total_fac = len(facilities_4326)

    kpis = {
        "effective_coverage_pct": round(effective_cov, 2),
        "dark_facility_count": dark_count,
        "dark_facility_pct": round(dark_count / total_fac * 100, 2) if total_fac > 0 else 0.0,
        "population_at_risk_millions": round(pop_at_risk / 1e6, 3),
        "paper_coverage_woreda_count": int(woreda_4326.get("is_paper_coverage", pd.Series(False)).sum()),
        "total_facilities": total_fac,
        "well_lit_count": int((facilities_4326["operational_tier"] == "Well-lit").sum()),
        "dim_count": int((facilities_4326["operational_tier"] == "Dim").sum()),
        "total_woredas": len(woreda_4326),
        "mean_ehai": round(float(woreda_4326["EHAI"].mean()), 2),
        "computed_at": datetime.utcnow().isoformat() + "Z",
    }
    p = out_dir / "kpi_summary.json"
    with open(p, "w") as f:
        json.dump(kpis, f, indent=2)
    paths["kpi_json"] = p
    print(f"[EXPORT] {p.name}")
    print(f"[KPI] Effective coverage: {kpis['effective_coverage_pct']:.1f}%  "
          f"Dark facilities: {dark_count}  "
          f"Pop at risk: {kpis['population_at_risk_millions']:.2f}M")

    return paths


# ---------------------------------------------------------------------------
# Full pipeline runner
# ---------------------------------------------------------------------------

def run_full_pipeline(
    facilities_path: str,
    ntl_raster_path: str,
    worldpop_raster_path: str,
    admin_raw_dir: str,
    output_dir: str = None,
) -> dict:
    """
    Run the complete EHAI pipeline end-to-end.
    Expects ntl_raster_path and worldpop_raster_path already reprojected to EPSG:32637.
    Returns dict of output file paths.
    """
    from src.raster_utils import (
        extract_ntl_at_facilities,
        extract_population_in_catchment,
        extract_woreda_population,
    )

    # Load
    facilities = load_facilities(facilities_path)
    woredas = load_admin_boundaries(admin_raw_dir)

    # Reproject to EPSG:32637 for all spatial operations
    facilities_32637 = facilities.to_crs(TARGET_EPSG)
    woredas_32637 = woredas.to_crs(TARGET_EPSG)

    # Extract true woreda-level population (fixes zero pop-at-risk for facility-less woredas)
    woredas_32637 = extract_woreda_population(woredas_32637, worldpop_raster_path)

    # Extract raster stats at facility locations
    facilities_32637 = extract_ntl_at_facilities(facilities_32637, ntl_raster_path)
    facilities_32637 = extract_population_in_catchment(facilities_32637, worldpop_raster_path)

    # Classification
    facilities_32637 = classify_facility_tier(facilities_32637)
    facilities_32637 = add_nearest_well_lit_distance(facilities_32637)

    # Woreda aggregation (woreda_pop_total flows through from woredas_32637)
    woreda_agg = aggregate_to_woreda(facilities_32637, woredas_32637)
    woreda_agg = calculate_ehai(woreda_agg)
    woreda_agg = identify_paper_coverage_woredas(woreda_agg)
    woreda_agg = assign_recommended_action(woreda_agg)

    # Export all outputs
    paths = export_outputs(woreda_agg, facilities_32637, output_dir)
    print("\n[PIPELINE] Complete OK")
    return paths


if __name__ == "__main__":
    import sys
    print("Run via: python -m src.access_index or use notebooks/")
