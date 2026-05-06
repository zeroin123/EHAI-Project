"""
Coverage Gap — Nominal vs Effective Access Analysis
"""

import sys
from pathlib import Path

import os

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from dashboard.components import OUTPUTS, load_kpis, load_woreda_data, render_kpi_cards

st.title("📊 Coverage Gap Analysis")
st.markdown(
    "Nominal access counts any facility within 5 km. Effective access counts only "
    "**Well-lit** (operational) facilities. The gap reveals where infrastructure investment "
    "is most needed."
)

_kpi_mtime = os.path.getmtime(str(OUTPUTS / "kpi_summary.json")) if (OUTPUTS / "kpi_summary.json").exists() else 0.0
kpis = load_kpis(_mtime=_kpi_mtime)
render_kpi_cards(kpis)
st.divider()

_w_mtime = os.path.getmtime(str(OUTPUTS / "woreda_ehai.geojson")) if (OUTPUTS / "woreda_ehai.geojson").exists() else 0.0
woreda_gdf = load_woreda_data(_mtime=_w_mtime)

# ---- Sidebar ----
st.sidebar.header("Filters")
regions = sorted(woreda_gdf["region"].dropna().unique().tolist())
selected_regions = st.sidebar.multiselect("Region", regions, default=regions)
wdf = woreda_gdf[woreda_gdf["region"].isin(selected_regions)].copy()

PLOT_DEFAULTS = dict(
    paper_bgcolor="white",
    plot_bgcolor="white",
    font=dict(family="Inter, sans-serif", color="#1a1a2e"),
)

# ---- Chart 1: Grouped bar by region ----
st.subheader("1. Nominal vs Effective Access by Region")
if "region" in wdf.columns:
    region_agg = (
        wdf.groupby("region")
        .agg(nominal=("nominal_access_pct", "mean"),
             effective=("effective_access_pct", "mean"),
             gap=("access_gap_pct", "mean"))
        .round(1).reset_index().sort_values("gap", ascending=False)
    )

    fig1 = go.Figure()
    fig1.add_trace(go.Bar(
        x=region_agg["region"], y=region_agg["nominal"],
        name="Nominal Access", marker_color="#4575b4", opacity=0.85,
    ))
    fig1.add_trace(go.Bar(
        x=region_agg["region"], y=region_agg["effective"],
        name="Effective Access", marker_color="#1a9850", opacity=0.85,
    ))
    fig1.update_layout(
        barmode="group",
        xaxis_title="Region", yaxis_title="Mean Coverage (%)",
        yaxis=dict(range=[0, 100], gridcolor="#f0f0f0"),
        xaxis=dict(gridcolor="#f0f0f0"),
        legend=dict(orientation="h", y=1.08),
        height=400,
        **PLOT_DEFAULTS,
    )
    st.plotly_chart(fig1, use_container_width=True)

    worst = region_agg.iloc[0]
    best_eff = region_agg.sort_values("effective", ascending=False).iloc[0]
    st.info(
        f"**Largest gap:** {worst['region']} — {worst['gap']:.1f} pp difference "
        f"(nominal {worst['nominal']:.1f}% vs effective {worst['effective']:.1f}%).\n\n"
        f"**Best effective access:** {best_eff['region']} at {best_eff['effective']:.1f}%."
    )

st.divider()

# ---- Chart 2: Scatter nominal vs effective ----
st.subheader("2. Nominal vs Effective Access — Woreda Scatter")
st.markdown("Points **below** the diagonal have facilities on paper but not in practice.")

scatter_df = wdf[["woreda_name", "nominal_access_pct", "effective_access_pct", "region"]].dropna().copy()
scatter_df["Type"] = wdf.get("is_paper_coverage", False).map(
    {True: "Paper Coverage", False: "Normal"}
)

fig2 = px.scatter(
    scatter_df, x="nominal_access_pct", y="effective_access_pct",
    color="Type",
    color_discrete_map={"Paper Coverage": "#c0392b", "Normal": "#4575b4"},
    hover_name="woreda_name",
    hover_data={"region": True, "nominal_access_pct": ":.1f", "effective_access_pct": ":.1f"},
    labels={"nominal_access_pct": "Nominal Access %", "effective_access_pct": "Effective Access %"},
    opacity=0.55, height=440,
)
max_val = max(
    scatter_df["nominal_access_pct"].max(),
    scatter_df["effective_access_pct"].max(), 10,
)
fig2.add_trace(go.Scatter(
    x=[0, max_val], y=[0, max_val], mode="lines",
    line=dict(dash="dash", color="#aaaaaa", width=1),
    name="Parity (nominal = effective)", showlegend=True,
))
fig2.update_layout(
    legend=dict(orientation="h", y=1.06),
    yaxis=dict(gridcolor="#f0f0f0"),
    xaxis=dict(gridcolor="#f0f0f0"),
    **PLOT_DEFAULTS,
)
st.plotly_chart(fig2, use_container_width=True)

paper_count = (scatter_df["Type"] == "Paper Coverage").sum()
if paper_count > 0:
    st.warning(
        f"**{paper_count} woredas** show paper coverage: high nominal access but low effective access."
    )

st.divider()

# ---- Chart 3: EHAI histogram ----
st.subheader("3. Distribution of EHAI Scores")
ehai_vals = wdf["EHAI"].dropna()

fig3 = go.Figure()
fig3.add_vrect(x0=0,  x1=33,  fillcolor="#d73027", opacity=0.07, line_width=0,
               annotation_text="Low",    annotation_position="top left",
               annotation=dict(font=dict(color="#c0392b", family="Inter")))
fig3.add_vrect(x0=33, x1=66,  fillcolor="#f39c12", opacity=0.07, line_width=0,
               annotation_text="Medium", annotation_position="top left",
               annotation=dict(font=dict(color="#d68910", family="Inter")))
fig3.add_vrect(x0=66, x1=100, fillcolor="#1a9850", opacity=0.07, line_width=0,
               annotation_text="High",   annotation_position="top left",
               annotation=dict(font=dict(color="#1a9850", family="Inter")))
fig3.add_trace(go.Histogram(
    x=ehai_vals, nbinsx=30,
    marker_color="#4575b4", opacity=0.85, name="Woredas",
))
fig3.update_layout(
    xaxis_title="EHAI Score", yaxis_title="Number of Woredas",
    height=380, showlegend=False,
    yaxis=dict(gridcolor="#f0f0f0"),
    xaxis=dict(gridcolor="#f0f0f0"),
    **PLOT_DEFAULTS,
)
st.plotly_chart(fig3, use_container_width=True)

low  = (ehai_vals < 33).sum()
mid  = ((ehai_vals >= 33) & (ehai_vals < 66)).sum()
high = (ehai_vals >= 66).sum()
st.info(
    f"**EHAI distribution:** "
    f"🔴 Low (0–33): **{low}** woredas | "
    f"🟡 Medium (33–66): **{mid}** | "
    f"🟢 High (66–100): **{high}**"
)

st.divider()

# ---- Chart 4: Population at risk by region ----
if "pop_at_risk" in wdf.columns or "woreda_pop_total" in wdf.columns:
    st.subheader("4. Population at Risk by Region")
    pop_col = "pop_at_risk" if "pop_at_risk" in wdf.columns else "pop_dark_only"
    risk_agg = (
        wdf.groupby("region")[pop_col].sum() / 1e6
    ).reset_index().rename(columns={pop_col: "Pop at Risk (M)", "region": "Region"})
    risk_agg = risk_agg.sort_values("Pop at Risk (M)", ascending=False)

    fig4 = px.bar(
        risk_agg, x="Region", y="Pop at Risk (M)",
        color="Pop at Risk (M)",
        color_continuous_scale=["#fee090", "#d73027"],
        text=risk_agg["Pop at Risk (M)"].round(2),
        height=380,
    )
    fig4.update_traces(texttemplate="%{text:.2f}M", textposition="outside")
    fig4.update_layout(
        coloraxis_showscale=False,
        yaxis=dict(gridcolor="#f0f0f0"),
        xaxis=dict(gridcolor="#f0f0f0"),
        **PLOT_DEFAULTS,
    )
    st.plotly_chart(fig4, use_container_width=True)

st.divider()

# ---- Chart 5: Population at risk as % of regional population ----
if "pop_at_risk" in wdf.columns and "woreda_pop_total" in wdf.columns:
    st.subheader("5. Population at Risk as % of Regional Population")
    st.markdown(
        "Shows what share of each region's total population lacks access to an operational facility — "
        "controls for region size so smaller regions with high risk aren't hidden."
    )
    risk_pct_agg = (
        wdf.groupby("region")
        .agg(at_risk=("pop_at_risk", "sum"), total=("woreda_pop_total", "sum"))
        .reset_index()
    )
    risk_pct_agg["At Risk %"] = (
        risk_pct_agg["at_risk"] / risk_pct_agg["total"].replace(0, float("nan")) * 100
    ).round(1)
    risk_pct_agg = risk_pct_agg.dropna(subset=["At Risk %"]).sort_values("At Risk %", ascending=False)
    risk_pct_agg = risk_pct_agg.rename(columns={"region": "Region"})

    fig5 = px.bar(
        risk_pct_agg, x="Region", y="At Risk %",
        color="At Risk %",
        color_continuous_scale=["#fee090", "#d73027"],
        text=risk_pct_agg["At Risk %"],
        height=400,
    )
    fig5.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
    fig5.update_layout(
        coloraxis_showscale=False,
        yaxis=dict(range=[0, 110], gridcolor="#f0f0f0", title="% of Regional Population"),
        xaxis=dict(gridcolor="#f0f0f0"),
        **PLOT_DEFAULTS,
    )
    st.plotly_chart(fig5, use_container_width=True)

    worst_pct = risk_pct_agg.iloc[0]
    best_pct  = risk_pct_agg.iloc[-1]
    st.info(
        f"**Highest burden:** {worst_pct['Region']} — {worst_pct['At Risk %']:.1f}% of its population at risk.  \n"
        f"**Lowest burden:** {best_pct['Region']} — {best_pct['At Risk %']:.1f}% of its population at risk."
    )
