"""
Dark Facilities — Map and explorer
"""

import io
import sys
from pathlib import Path

import os

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from dashboard.components import OUTPUTS, load_dark_facilities, load_kpis, render_kpi_cards

st.title("🔴 Dark Facilities")
st.markdown(
    "Facilities classified as **Dark** (NTL < 1 nW/cm²/sr) likely lack reliable electricity "
    "and may have severely limited operational capability."
)

_kpi_mtime = os.path.getmtime(str(OUTPUTS / "kpi_summary.json")) if (OUTPUTS / "kpi_summary.json").exists() else 0.0
kpis = load_kpis(_mtime=_kpi_mtime)
render_kpi_cards(kpis)
st.divider()

_d_mtime = os.path.getmtime(str(OUTPUTS / "dark_facilities.geojson")) if (OUTPUTS / "dark_facilities.geojson").exists() else 0.0
dark_gdf = load_dark_facilities(_mtime=_d_mtime)
if len(dark_gdf) == 0:
    st.info("No dark facilities data available. Run the pipeline first.")
    st.stop()

dark_df = dark_gdf.copy()
dark_df["Latitude"]  = dark_df.geometry.y
dark_df["Longitude"] = dark_df.geometry.x
dark_df = dark_df.drop(columns=["geometry"], errors="ignore")

# ---- Sidebar filters ----
st.sidebar.header("Filters")

# Facility type — works for both HFRHIS (facility_type) and OSM (healthcare/amenity)
type_col = next((c for c in ["facility_type", "healthcare", "amenity"] if c in dark_df.columns), None)
if type_col:
    fac_types = sorted(dark_df[type_col].dropna().unique().tolist())
    selected_types = st.sidebar.multiselect("Facility Type", fac_types, default=fac_types)
    dark_df = dark_df[dark_df[type_col].isin(selected_types)]

# Ownership filter (HFRHIS only)
if "ownership" in dark_df.columns:
    owners = sorted(dark_df["ownership"].dropna().unique().tolist())
    selected_owners = st.sidebar.multiselect("Ownership", owners, default=owners)
    dark_df = dark_df[dark_df["ownership"].isin(selected_owners)]

if "region" in dark_df.columns:
    regions = sorted(dark_df["region"].dropna().unique().tolist())
    selected_regions = st.sidebar.multiselect("Region", regions, default=regions)
    dark_df = dark_df[dark_df["region"].isin(selected_regions)]

if "pop_catchment" in dark_df.columns:
    max_pop = int(dark_df["pop_catchment"].clip(lower=0).max() or 0)
    min_pop = st.sidebar.slider("Min. catchment population (5 km)", 0, max(max_pop, 1), 0, step=500)
    dark_df = dark_df[dark_df["pop_catchment"] >= min_pop]

st.markdown(f"**{len(dark_df):,}** dark facilities match current filters")

# ---- Map ----
st.subheader("Dark Facility Locations")
if len(dark_df) > 0:
    map_df = dark_df[["Latitude", "Longitude", "name"]].copy()
    if "pop_catchment" in dark_df.columns:
        map_df["Pop (5 km)"] = dark_df["pop_catchment"].clip(lower=0).fillna(0)
    map_df = map_df.dropna(subset=["Latitude", "Longitude"])

    fig = px.scatter_mapbox(
        map_df,
        lat="Latitude",
        lon="Longitude",
        hover_name="name",
        hover_data={c: True for c in map_df.columns if c not in ("Latitude", "Longitude", "name")},
        color_discrete_sequence=["#c0392b"],
        mapbox_style="carto-positron",
        center={"lat": 9.0, "lon": 40.5},
        zoom=4,
        opacity=0.75,
    )
    fig.update_traces(marker=dict(size=5))
    fig.update_layout(
        height=460,
        margin={"r": 0, "t": 10, "l": 0, "b": 0},
        paper_bgcolor="white",
        font=dict(family="Inter, sans-serif"),
    )
    st.plotly_chart(fig, use_container_width=True)

# ---- Detail table ----
st.subheader("Facility Details")

display_map = {
    "name":                 "Facility Name",
    "facility_type":        "Type",
    "healthcare":           "Type",
    "ownership":            "Ownership",
    "region":               "Region",
    "zone":                 "Zone",
    "woreda_name":          "Woreda",
    "ntl_mean":             "NTL Radiance",
    "pop_catchment":        "Pop Catchment (5 km)",
    "nearest_well_lit_km":  "Nearest Well-lit (km)",
}
keep = [c for c in display_map if c in dark_df.columns]
# Deduplicate: if both facility_type and healthcare exist, keep only facility_type
if "facility_type" in keep and "healthcare" in keep:
    keep.remove("healthcare")

table = dark_df[keep].rename(columns=display_map).copy()
for col in ("NTL Radiance", "Pop Catchment (5 km)", "Nearest Well-lit (km)"):
    if col in table.columns:
        table[col] = pd.to_numeric(table[col], errors="coerce").round(2)

sort_col = "Pop Catchment (5 km)" if "Pop Catchment (5 km)" in table.columns else table.columns[0]
st.dataframe(
    table.sort_values(sort_col, ascending=False),
    use_container_width=True,
    height=440,
    hide_index=True,
)

# ---- Download ----
buf = io.StringIO()
table.to_csv(buf, index=False)
st.download_button(
    label="Download Dark Facilities CSV",
    data=buf.getvalue(),
    file_name="dark_facilities.csv",
    mime="text/csv",
)
