"""
Shared dashboard components for EHAI Ethiopia.
"""

import json
import os
from pathlib import Path

import geopandas as gpd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = ROOT / "data" / "outputs"


@st.cache_data
def load_kpis(_mtime: float = 0.0) -> dict:
    p = OUTPUTS / "kpi_summary.json"
    if not p.exists():
        return _demo_kpis()
    with open(p) as f:
        return json.load(f)


@st.cache_data
def load_woreda_data(_mtime: float = 0.0) -> gpd.GeoDataFrame:
    p = OUTPUTS / "woreda_ehai.geojson"
    if not p.exists():
        st.error("woreda_ehai.geojson not found. Run the data pipeline first.")
        st.stop()
    gdf = gpd.read_file(str(p))
    gdf["geometry"] = gdf.geometry.simplify(tolerance=0.01, preserve_topology=True)
    return gdf


@st.cache_data
def load_dark_facilities(_mtime: float = 0.0) -> gpd.GeoDataFrame:
    p = OUTPUTS / "dark_facilities.geojson"
    if not p.exists():
        return gpd.GeoDataFrame()
    return gpd.read_file(str(p))


@st.cache_data
def load_all_facilities() -> gpd.GeoDataFrame:
    """Load full facility dataset if present in outputs."""
    p = OUTPUTS / "facilities_classified.geojson"
    if not p.exists():
        return load_dark_facilities()
    return gpd.read_file(str(p))


def render_kpi_cards(kpis: dict) -> None:
    col1, col2, col3 = st.columns(3)
    col1.metric(
        label="Effective Coverage",
        value=f"{kpis.get('effective_coverage_pct', 0):.1f}%",
        help="% of served population within 5 km of a Well-lit (operational) facility",
    )
    col2.metric(
        label="Dark Facilities",
        value=f"{kpis.get('dark_facility_count', 0):,}",
        delta=f"{kpis.get('dark_facility_pct', 0):.1f}% of all facilities",
        delta_color="inverse",
        help="Facilities classified as Dark (NTL < 1 nW/cm²/sr) — likely non-electrified",
    )
    col3.metric(
        label="Population at Risk",
        value=f"{kpis.get('population_at_risk_millions', 0):.2f}M",
        help="People whose nearest facility is Dark-tier only",
    )


def pipeline_warning() -> None:
    """Show a warning if output files are missing."""
    if not (OUTPUTS / "kpi_summary.json").exists():
        st.warning(
            "Output files not found. Run the data pipeline first:\n\n"
            "```bash\npython run_pipeline.py\n```\n\n"
            "Or follow the notebooks in `notebooks/`."
        )


def _demo_kpis() -> dict:
    """Return placeholder KPIs when real data is not yet available."""
    return {
        "effective_coverage_pct": 0.0,
        "dark_facility_count": 0,
        "dark_facility_pct": 0.0,
        "population_at_risk_millions": 0.0,
        "paper_coverage_woreda_count": 0,
        "total_facilities": 0,
        "well_lit_count": 0,
        "dim_count": 0,
        "total_woredas": 0,
        "mean_ehai": 0.0,
        "computed_at": "N/A",
    }
