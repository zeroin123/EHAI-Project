"""
Priority Woredas — Intervention Ranking
"""

import io
import os
import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from dashboard.components import OUTPUTS, load_kpis, load_woreda_data, render_kpi_cards

st.title("📋 Priority Woredas")
st.markdown(
    "Woredas ranked by EHAI score — lowest scores indicate the greatest unmet need. "
    "Each woreda receives a recommended infrastructure intervention."
)

_kpi_mtime = os.path.getmtime(str(OUTPUTS / "kpi_summary.json")) if (OUTPUTS / "kpi_summary.json").exists() else 0.0
kpis = load_kpis(_mtime=_kpi_mtime)
render_kpi_cards(kpis)
st.divider()

_w_mtime = os.path.getmtime(str(OUTPUTS / "woreda_ehai.geojson")) if (OUTPUTS / "woreda_ehai.geojson").exists() else 0.0
woreda_gdf = load_woreda_data(_mtime=_w_mtime)

PLOT_DEFAULTS = dict(
    paper_bgcolor="white",
    plot_bgcolor="white",
    font=dict(family="Inter, sans-serif", color="#1a1a2e"),
)

ACTION_COLORS = {
    "Electrification Priority": "#e67e22",
    "New Facility Required":    "#1a9850",
    "HEW Deployment":           "#2980b9",
    "Monitor":                  "#7f8c8d",
}
ACTION_ICONS = {
    "Electrification Priority": "🔌",
    "New Facility Required":    "🏥",
    "HEW Deployment":           "👩‍⚕️",
    "Monitor":                  "📡",
}

def _priority_tier(pop_at_risk: float) -> str:
    """Assign a population-weighted urgency tier alongside the action type."""
    if pop_at_risk >= 100_000:
        return "🔴 Critical"
    elif pop_at_risk >= 50_000:
        return "🟠 High"
    elif pop_at_risk >= 10_000:
        return "🟡 Medium"
    else:
        return "🟢 Low"

# ---- Sidebar ----
st.sidebar.header("Filters")
n_top = st.sidebar.slider("Priority woredas to show", 10, 300, 50, step=10)

if "region" in woreda_gdf.columns:
    regions = sorted(woreda_gdf["region"].dropna().unique().tolist())
    selected_regions = st.sidebar.multiselect("Region", regions, default=regions)
    wdf = woreda_gdf[woreda_gdf["region"].isin(selected_regions)].copy()
else:
    wdf = woreda_gdf.copy()

action_options = ["Electrification Priority", "New Facility Required", "HEW Deployment", "Monitor"]
action_filter = st.sidebar.multiselect("Recommended Action", action_options, default=action_options)
if "recommended_action" in wdf.columns:
    wdf = wdf[wdf["recommended_action"].isin(action_filter)]

tier_options = ["🔴 Critical", "🟠 High", "🟡 Medium", "🟢 Low"]
tier_filter = st.sidebar.multiselect("Priority Tier", tier_options, default=tier_options)

# ---- Compute priority tier from pop_at_risk ----
pop_risk_col = next(
    (c for c in ["pop_at_risk", "pop_dark_only"] if c in wdf.columns), None
)
if pop_risk_col:
    wdf = wdf.copy()
    wdf["priority_tier"] = wdf[pop_risk_col].fillna(0).apply(_priority_tier)
    wdf = wdf[wdf["priority_tier"].isin(tier_filter)]

# ---- Priority table — sort by tier first, then EHAI within tier ----
TIER_ORDER = {"🔴 Critical": 0, "🟠 High": 1, "🟡 Medium": 2, "🟢 Low": 3}
if "priority_tier" in wdf.columns:
    wdf = wdf.copy()
    wdf["_tier_rank"] = wdf["priority_tier"].map(TIER_ORDER).fillna(9)
    priority_df = (
        wdf.sort_values(["_tier_rank", "EHAI"], ascending=[True, True])
        .drop(columns=["_tier_rank"])
        .head(n_top)
        .reset_index(drop=True)
    )
else:
    priority_df = wdf.sort_values("EHAI", ascending=True).head(n_top).reset_index(drop=True)
priority_df.index += 1

woreda_pop_col = "woreda_pop_total" if "woreda_pop_total" in priority_df.columns else None

display_map = {
    "woreda_name":       "Woreda",
    "region":            "Region",
    "zone":              "Zone",
    "priority_tier":     "Priority Tier",
    "EHAI":              "EHAI Score",
    "facility_count":    "Facilities",
    "dark_count":        "Dark Facilities",
    "access_gap_pct":    "Access Gap %",
    "is_paper_coverage": "Paper Coverage",
    "recommended_action":"Recommended Action",
}
if pop_risk_col:
    display_map[pop_risk_col] = "Population at Risk"
if woreda_pop_col:
    display_map[woreda_pop_col] = "Woreda Population"

keep = [c for c in display_map if c in priority_df.columns]
table = priority_df[keep].rename(columns=display_map).copy()

for col in ("EHAI Score", "Access Gap %"):
    if col in table.columns:
        table[col] = table[col].round(1)
for col in ("Population at Risk", "Woreda Population"):
    if col in table.columns:
        table[col] = table[col].fillna(0).astype(int)
if "Paper Coverage" in table.columns:
    table["Paper Coverage"] = table["Paper Coverage"].map({True: "Yes", False: "No"}).fillna("No")
if "Recommended Action" in table.columns:
    table["Recommended Action"] = table["Recommended Action"].map(
        lambda x: f"{ACTION_ICONS.get(x, '')} {x}"
    )

st.subheader(f"Top {len(table)} Priority Woredas")
st.caption(
    "**Priority Tier** is based on population at risk: "
    "🔴 Critical >100k · 🟠 High 50k–100k · 🟡 Medium 10k–50k · 🟢 Low <10k"
)
st.dataframe(table, use_container_width=True, height=520)

buf = io.StringIO()
table.to_csv(buf, index=True)
st.download_button(
    label="Download Priority Woredas CSV",
    data=buf.getvalue(),
    file_name="priority_woredas.csv",
    mime="text/csv",
)

st.divider()

# ---- Action distribution ----
st.subheader("Recommended Action Distribution")
if "recommended_action" in wdf.columns:
    action_counts = (
        wdf["recommended_action"].value_counts()
        .reset_index()
        .rename(columns={"recommended_action": "Action", "count": "Woredas"})
    )
    fig1 = px.bar(
        action_counts, x="Action", y="Woredas",
        color="Action",
        color_discrete_map=ACTION_COLORS,
        text="Woredas",
        height=360,
    )
    fig1.update_traces(textposition="outside")
    fig1.update_layout(
        showlegend=False,
        yaxis=dict(gridcolor="#f0f0f0"),
        xaxis=dict(gridcolor="#f0f0f0"),
        **PLOT_DEFAULTS,
    )
    st.plotly_chart(fig1, use_container_width=True)

# ---- EHAI vs Pop at Risk scatter ----
if pop_risk_col and pop_risk_col in wdf.columns:
    st.subheader("EHAI Score vs Population at Risk")
    scatter_df = wdf[["woreda_name", "EHAI", pop_risk_col, "region", "recommended_action"]].dropna().copy()
    scatter_df["Pop at Risk (thousands)"] = scatter_df[pop_risk_col] / 1000

    fig2 = px.scatter(
        scatter_df,
        x="EHAI", y="Pop at Risk (thousands)",
        color="recommended_action",
        hover_name="woreda_name",
        hover_data={"region": True, "EHAI": ":.1f", "Pop at Risk (thousands)": ":.0f"},
        labels={"EHAI": "EHAI Score", "recommended_action": "Recommended Action"},
        color_discrete_map=ACTION_COLORS,
        opacity=0.65, height=420,
    )
    fig2.update_layout(
        legend_title="Recommended Action",
        yaxis=dict(gridcolor="#f0f0f0"),
        xaxis=dict(gridcolor="#f0f0f0"),
        **PLOT_DEFAULTS,
    )
    st.plotly_chart(fig2, use_container_width=True)
    st.caption(
        "Upper-left quadrant (low EHAI, high population at risk) = highest-priority intervention targets."
    )
