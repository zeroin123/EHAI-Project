"""
National Map — EHAI Choropleth
"""

import json
import os
import sys
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from dashboard.components import OUTPUTS, load_kpis, load_woreda_data, render_kpi_cards

st.title("🗺️ National EHAI Choropleth Map")

_kpi_mtime = os.path.getmtime(str(OUTPUTS / "kpi_summary.json")) if (OUTPUTS / "kpi_summary.json").exists() else 0.0
kpis = load_kpis(_mtime=_kpi_mtime)
render_kpi_cards(kpis)
st.divider()

_w_mtime = os.path.getmtime(str(OUTPUTS / "woreda_ehai.geojson")) if (OUTPUTS / "woreda_ehai.geojson").exists() else 0.0
woreda_gdf = load_woreda_data(_mtime=_w_mtime)

# ---- Sidebar filters ----
st.sidebar.header("Map Filters")
regions = sorted(woreda_gdf["region"].dropna().unique().tolist())
selected_regions = st.sidebar.multiselect("Region", regions, default=regions)
color_col = st.sidebar.radio(
    "Colour by",
    ["EHAI", "effective_access_pct", "dark_count", "access_gap_pct"],
    format_func=lambda c: {
        "EHAI": "EHAI Score",
        "effective_access_pct": "Effective Access %",
        "dark_count": "Dark Facilities",
        "access_gap_pct": "Access Gap %",
    }.get(c, c),
)

# ---- Filter ----
filtered = woreda_gdf[woreda_gdf["region"].isin(selected_regions)].copy()

# Split zero-facility woredas for separate overlay
if "facility_count" in filtered.columns:
    no_fac_df  = filtered[filtered["facility_count"] == 0].copy()
    has_fac_df = filtered[filtered["facility_count"] > 0].copy()
else:
    no_fac_df  = filtered.iloc[0:0].copy()
    has_fac_df = filtered.copy()
if len(filtered) == 0:
    st.warning("No data for selected filters.")
    st.stop()

# ---- Choropleth (has-facilities layer; zero-facility woredas get purple overlay) ----
plot_df = has_fac_df if len(no_fac_df) > 0 else filtered
geojson = json.loads(plot_df.to_json())
plot_df["woreda_id"] = plot_df["woreda_id"].astype(str)
for feat in geojson["features"]:
    feat["id"] = str(feat["properties"].get("woreda_id", ""))

col_label_map = {
    "EHAI": "EHAI Score",
    "effective_access_pct": "Effective Access %",
    "dark_count": "Dark Facilities",
    "access_gap_pct": "Access Gap %",
}

hover_cols = {k: v for k, v in {
    "woreda_name": True,
    "region": True,
    "zone": True,
    "EHAI": ":.1f",
    "effective_access_pct": ":.1f",
    "nominal_access_pct": ":.1f",
    "dark_count": True,
    "facility_count": True,
}.items() if k in plot_df.columns}

# High dark_count / high access_gap = danger → use green→red (inverted)
# High EHAI / high effective_access = good → use red→green (normal)
DANGER_HIGH = {"dark_count", "access_gap_pct"}
color_scale = (
    ["#1a9850", "#91cf60", "#fee090", "#fc8d59", "#d73027"]
    if color_col in DANGER_HIGH
    else ["#d73027", "#fc8d59", "#fee090", "#91cf60", "#1a9850"]
)

fig = px.choropleth_mapbox(
    plot_df,
    geojson=geojson,
    locations="woreda_id",
    color=color_col,
    color_continuous_scale=color_scale,
    range_color=(0, 100) if color_col in ("EHAI", "effective_access_pct", "access_gap_pct") else None,
    mapbox_style="carto-positron",
    center={"lat": 9.0, "lon": 40.5},
    zoom=5,
    hover_data=hover_cols,
    labels={color_col: col_label_map.get(color_col, color_col)},
    opacity=0.75,
)

# ---- Zero-facility overlay (always-on purple layer) ----
if len(no_fac_df) > 0:
    no_fac_df = no_fac_df.copy()
    no_fac_df["woreda_id"] = no_fac_df["woreda_id"].astype(str)
    geojson_nf = json.loads(no_fac_df.to_json())
    for feat in geojson_nf["features"]:
        feat["id"] = str(feat["properties"].get("woreda_id", ""))

    fig.add_trace(go.Choroplethmapbox(
        geojson=geojson_nf,
        locations=no_fac_df["woreda_id"],
        z=[1] * len(no_fac_df),
        colorscale=[[0, "#7d3c98"], [1, "#7d3c98"]],
        showscale=False,
        name="No Facilities",
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "Region: %{customdata[1]}<br>"
            "Zone: %{customdata[2]}<br>"
            "<b>No health facilities registered</b>"
            "<extra>No Facilities</extra>"
        ),
        customdata=no_fac_df[["woreda_name", "region", "zone"]].fillna("—").values,
        marker_opacity=0.80,
        marker_line_width=0.5,
        marker_line_color="white",
    ))

fig.update_layout(
    height=650,
    margin={"r": 0, "t": 10, "l": 0, "b": 0},
    coloraxis_colorbar=dict(title=col_label_map.get(color_col, color_col)),
    paper_bgcolor="white",
    font=dict(family="Inter, sans-serif"),
)
st.plotly_chart(fig, use_container_width=True)

if len(no_fac_df) > 0:
    st.caption(
        f"🟣 **Purple woredas ({len(no_fac_df)})** have zero registered health facilities — "
        "they show 0% access on all metrics but are among the highest-priority for new construction."
    )

# ---- Regional summary table ----
st.subheader("Regional Summary")
if "region" in filtered.columns:
    agg_dict = {
        "Woredas": ("woreda_id", "count"),
        "Mean EHAI": ("EHAI", "mean"),
        "Dark Facilities": ("dark_count", "sum"),
        "Effective Access %": ("effective_access_pct", "mean"),
    }
    if "is_paper_coverage" in filtered.columns:
        agg_dict["Paper Coverage Woredas"] = ("is_paper_coverage", "sum")

    summary = (
        filtered.groupby("region")
        .agg(**agg_dict)
        .round(1)
        .sort_values("Mean EHAI")
        .reset_index()
        .rename(columns={"region": "Region"})
    )
    st.dataframe(summary, use_container_width=True, hide_index=True)
