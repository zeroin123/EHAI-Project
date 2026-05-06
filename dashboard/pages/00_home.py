"""
Overview -- EHAI Ethiopia Home Page
"""

import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from dashboard.components import OUTPUTS, load_kpis, pipeline_warning, render_kpi_cards

st.title("EHAI Ethiopia -- Effective Healthcare Access Index")
st.markdown(
    "This dashboard distinguishes **paper coverage** (a facility exists within 5 km) "
    "from **effective access** (the facility is electrified and likely operational), "
    "using VIIRS nighttime light satellite data as an electrification proxy."
)

pipeline_warning()

_mtime = os.path.getmtime(str(OUTPUTS / "kpi_summary.json")) if (OUTPUTS / "kpi_summary.json").exists() else 0.0
kpis = load_kpis(_mtime=_mtime)
render_kpi_cards(kpis)

st.divider()
st.subheader("Key Findings")
col1, col2 = st.columns(2)
with col1:
    st.info(
        f"**{kpis.get('dark_facility_pct', 0):.1f}% of facilities are Dark** -- "
        "classified as non-electrified based on VIIRS NTL < 1 nW/cm2/sr."
    )
    st.info(
        f"**{kpis.get('paper_coverage_woreda_count', 0):,} woredas** have paper coverage "
        "(nominal access > 60% but effective access < 30%)."
    )
with col2:
    st.info(
        f"**{kpis.get('population_at_risk_millions', 0):.2f}M people** live in woredas "
        "where effective healthcare access falls below 30%."
    )
    st.info(
        f"**Mean EHAI score: {kpis.get('mean_ehai', 0):.1f}/100** across "
        f"{kpis.get('total_woredas', 0):,} woredas -- indicating critically low effective access."
    )

st.divider()
st.subheader("Methodology")
st.markdown(
    """
| Step | Method |
|---|---|
| Facility electrification | VIIRS NTL 2025 annual composite -- 500 m buffer zonal stats at each facility |
| Tier classification | Well-lit >= 5.0, Dim 1.0-4.9, Dark < 1.0 nW/cm2/sr |
| Nominal access | % woreda population within 5 km of any facility |
| Effective access | % woreda population within 5 km of a Well-lit facility |
| EHAI formula | 0.5 x effective_access + 0.3 x capability_norm + 0.2 x density_norm, normalised 0-100 |
| Population source | WorldPop 2020, 1 km resolution |
| Admin boundaries | OCHA COD-AB Admin 3 (woreda level) |
| Health facilities | Ethiopia MoH HFRHIS -- ~40 k facilities |
"""
)

st.divider()
st.subheader("Responsible Use")
st.warning(
    "**Limitations**: VIIRS detects light, not electricity supply reliability. Solar-powered "
    "facilities in rural areas may show NTL > 0 despite grid absence. WorldPop estimates carry "
    "higher uncertainty in conflict-affected zones. OSM coverage is incomplete in some woredas. "
    "HFRHIS data reflects ~2021-2022 registry status and may not capture recent openings or closures.\n\n"
    "This tool is intended for **planning and prioritisation** only, not for individual facility audits."
)
