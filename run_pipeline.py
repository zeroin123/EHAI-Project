"""
EHAI Ethiopia — Full Pipeline Runner

Runs data download + full processing pipeline end-to-end.
Run from the project root: python run_pipeline.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
OUTPUTS_DIR = ROOT / "data" / "outputs"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)


def run():
    print("\n" + "=" * 60)
    print("EHAI ETHIOPIA - FULL PIPELINE")
    print("=" * 60 + "\n")

    # ---- Step 1: Download data ----
    print("STEP 1: Downloading datasets...")
    from src.download import download_all
    results = download_all()

    missing = [k for k, v in results.items() if v is None or not Path(str(v)).exists()]
    if "viirs_ntl" in missing:
        print(
            "\n[STOP] VIIRS NTL raster is required but could not be downloaded automatically.\n"
            "Please follow the manual download instructions printed above, then re-run.\n"
        )
        sys.exit(1)

    # ---- Step 2: Prepare rasters ----
    print("\nSTEP 2: Clipping and reprojecting rasters...")
    from src.raster_utils import prepare_ntl_raster, prepare_worldpop_raster

    ntl_raw = RAW_DIR / "ethiopia_ntl_viirs.tif"
    ntl_clipped = PROCESSED_DIR / "eth_ntl_clipped_4326.tif"
    ntl_32637 = PROCESSED_DIR / "eth_ntl_32637.tif"
    worldpop_raw = RAW_DIR / "eth_worldpop_2020.tif"
    worldpop_32637 = PROCESSED_DIR / "eth_worldpop_32637.tif"

    ntl_ready = prepare_ntl_raster(str(ntl_raw), str(ntl_clipped), str(ntl_32637))
    wp_ready = prepare_worldpop_raster(str(worldpop_raw), str(worldpop_32637))

    # ---- Step 3: Run full access index pipeline ----
    print("\nSTEP 3: Running EHAI access index pipeline...")
    from src.access_index import run_full_pipeline

    # Prefer HFRHIS CSV (MoH registry, ~40k facilities) over OSM GeoJSON fallback
    hfrhis_csv = RAW_DIR / "ethiopian-health-facilities.csv"
    osm_geojson = RAW_DIR / "eth_health_facilities.geojson"
    if hfrhis_csv.exists():
        facilities_path = str(hfrhis_csv)
        print(f"  [DATA] Using HFRHIS facility registry: {hfrhis_csv.name}")
    else:
        facilities_path = str(osm_geojson)
        print(f"  [DATA] HFRHIS CSV not found, falling back to OSM: {osm_geojson.name}")

    paths = run_full_pipeline(
        facilities_path=facilities_path,
        ntl_raster_path=str(ntl_ready),
        worldpop_raster_path=str(wp_ready),
        admin_raw_dir=str(RAW_DIR),
        output_dir=str(OUTPUTS_DIR),
    )

    # ---- Step 4: Verify outputs ----
    print("\nSTEP 4: Verifying outputs...")
    import json
    all_ok = True
    for name, path in paths.items():
        p = Path(str(path))
        ok = p.exists() and p.stat().st_size > 100
        status = "OK  " if ok else "MISSING/EMPTY"
        print(f"  [{status}]  {p.name}")
        if not ok:
            all_ok = False

    kpi_path = OUTPUTS_DIR / "kpi_summary.json"
    if kpi_path.exists():
        kpis = json.loads(kpi_path.read_text())
        print("\n  KPIs:")
        print(f"    Effective coverage:  {kpis['effective_coverage_pct']:.1f}%")
        print(f"    Dark facilities:     {kpis['dark_facility_count']:,}")
        print(f"    Population at risk:  {kpis['population_at_risk_millions']:.2f}M")
        print(f"    Paper-coverage woredas: {kpis['paper_coverage_woreda_count']}")

    if all_ok:
        print("\n" + "=" * 60)
        print("PIPELINE COMPLETE")
        print("=" * 60)
        print("\nLaunch the dashboard with:")
        print("  streamlit run dashboard/app.py\n")
    else:
        print("\n[WARNING] Some output files are missing. Check errors above.")
        sys.exit(1)


if __name__ == "__main__":
    run()
