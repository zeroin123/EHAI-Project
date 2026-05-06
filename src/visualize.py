"""
Static map and chart generation for EHAI Ethiopia.
Used for notebooks and standalone exports (PNG/PDF).
"""

from pathlib import Path

import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

OUTPUTS_DIR = Path(__file__).resolve().parent.parent / "data" / "outputs"
FIGURES_DIR = OUTPUTS_DIR / "figures"
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

TIER_COLORS = {"Well-lit": "#1a9850", "Dim": "#fee090", "Dark": "#d73027"}
EHAI_CMAP = "RdYlGn"


# ---------------------------------------------------------------------------
# Facility tier map
# ---------------------------------------------------------------------------

def plot_facility_tiers(
    facilities_gdf: gpd.GeoDataFrame,
    woreda_gdf: gpd.GeoDataFrame = None,
    save_path: str = None,
) -> plt.Figure:
    """Scatter map of facilities coloured by operational tier."""
    fig, ax = plt.subplots(figsize=(10, 12))

    if woreda_gdf is not None:
        wrd = woreda_gdf if woreda_gdf.crs.to_epsg() == 4326 else woreda_gdf.to_crs(4326)
        wrd.boundary.plot(ax=ax, linewidth=0.3, color="grey")

    fac = facilities_gdf if facilities_gdf.crs.to_epsg() == 4326 else facilities_gdf.to_crs(4326)
    for tier, color in TIER_COLORS.items():
        subset = fac[fac["operational_tier"] == tier]
        if len(subset):
            subset.plot(ax=ax, color=color, markersize=1.5, alpha=0.6, label=tier)

    ax.set_title("Health Facility Operational Tiers — Ethiopia\n(VIIRS NTL proxy)", fontsize=13)
    ax.legend(title="Tier", loc="lower left")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    plt.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"[VIZ] Saved: {save_path}")
    return fig


# ---------------------------------------------------------------------------
# Woreda EHAI choropleth
# ---------------------------------------------------------------------------

def plot_ehai_choropleth(
    woreda_gdf: gpd.GeoDataFrame,
    save_path: str = None,
) -> plt.Figure:
    """Choropleth of EHAI scores across Ethiopia woredas."""
    gdf = woreda_gdf if woreda_gdf.crs.to_epsg() == 4326 else woreda_gdf.to_crs(4326)
    fig, ax = plt.subplots(figsize=(10, 12))
    gdf.plot(
        column="EHAI",
        cmap=EHAI_CMAP,
        linewidth=0.2,
        edgecolor="white",
        legend=True,
        legend_kwds={"label": "EHAI Score (0-100)", "shrink": 0.6},
        ax=ax,
        missing_kwds={"color": "lightgrey"},
    )
    ax.set_title("Effective Healthcare Access Index (EHAI) — Ethiopia", fontsize=13)
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    plt.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"[VIZ] Saved: {save_path}")
    return fig


# ---------------------------------------------------------------------------
# Coverage gap bar chart
# ---------------------------------------------------------------------------

def plot_coverage_gap_by_region(
    woreda_gdf: gpd.GeoDataFrame,
    save_path: str = None,
) -> plt.Figure:
    """Grouped bar: nominal vs effective access % by region."""
    region_agg = (
        woreda_gdf.groupby("region")
        .agg(
            nominal=("nominal_access_pct", "mean"),
            effective=("effective_access_pct", "mean"),
        )
        .sort_values("effective", ascending=False)
        .reset_index()
    )

    x = np.arange(len(region_agg))
    width = 0.35
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.bar(x - width / 2, region_agg["nominal"], width, label="Nominal Access", color="#4575b4", alpha=0.85)
    ax.bar(x + width / 2, region_agg["effective"], width, label="Effective Access", color="#1a9850", alpha=0.85)

    ax.set_xticks(x)
    ax.set_xticklabels(region_agg["region"], rotation=30, ha="right")
    ax.set_ylabel("Coverage (%)")
    ax.set_title("Nominal vs Effective Healthcare Access by Region")
    ax.legend()
    ax.yaxis.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    return fig


# ---------------------------------------------------------------------------
# EHAI histogram
# ---------------------------------------------------------------------------

def plot_ehai_histogram(
    woreda_gdf: gpd.GeoDataFrame,
    save_path: str = None,
) -> plt.Figure:
    """Histogram of EHAI scores with red/amber/green bands."""
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.axvspan(0, 33, alpha=0.12, color="#d73027", label="Low (0-33)")
    ax.axvspan(33, 66, alpha=0.12, color="#fee090", label="Medium (33-66)")
    ax.axvspan(66, 100, alpha=0.12, color="#1a9850", label="High (66-100)")

    ax.hist(woreda_gdf["EHAI"].dropna(), bins=30, color="#4575b4", edgecolor="white", alpha=0.85)
    ax.set_xlabel("EHAI Score")
    ax.set_ylabel("Number of Woredas")
    ax.set_title("Distribution of EHAI Scores — Ethiopia Woredas")
    ax.legend(loc="upper right")
    plt.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    return fig


# ---------------------------------------------------------------------------
# Scatter: nominal vs effective
# ---------------------------------------------------------------------------

def plot_nominal_vs_effective(
    woreda_gdf: gpd.GeoDataFrame,
    save_path: str = None,
) -> plt.Figure:
    """Scatter plot: nominal access (x) vs effective access (y). Points below diagonal = paper coverage."""
    gdf = woreda_gdf.copy()
    fig, ax = plt.subplots(figsize=(8, 7))

    paper = gdf.get("is_paper_coverage", pd.Series(False, index=gdf.index))
    ax.scatter(
        gdf.loc[~paper, "nominal_access_pct"],
        gdf.loc[~paper, "effective_access_pct"],
        alpha=0.4, s=15, color="#4575b4", label="Standard",
    )
    if paper.any():
        ax.scatter(
            gdf.loc[paper, "nominal_access_pct"],
            gdf.loc[paper, "effective_access_pct"],
            alpha=0.7, s=25, color="#d73027", label="Paper Coverage",
        )

    # Perfect parity diagonal
    lim = max(gdf["nominal_access_pct"].max(), gdf["effective_access_pct"].max(), 10)
    ax.plot([0, lim], [0, lim], "k--", linewidth=0.8, alpha=0.5, label="Parity line")

    ax.set_xlabel("Nominal Access %")
    ax.set_ylabel("Effective Access %")
    ax.set_title("Paper Coverage Gap: Nominal vs Effective Access\n(Below diagonal = facilities exist but are non-operational)")
    ax.legend()
    plt.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    return fig


# ---------------------------------------------------------------------------
# Save all static figures
# ---------------------------------------------------------------------------

def save_all_figures(woreda_gdf, facilities_gdf) -> None:
    plot_facility_tiers(facilities_gdf, woreda_gdf, save_path=str(FIGURES_DIR / "facility_tiers.png"))
    plot_ehai_choropleth(woreda_gdf, save_path=str(FIGURES_DIR / "ehai_choropleth.png"))
    plot_coverage_gap_by_region(woreda_gdf, save_path=str(FIGURES_DIR / "coverage_gap_region.png"))
    plot_ehai_histogram(woreda_gdf, save_path=str(FIGURES_DIR / "ehai_histogram.png"))
    plot_nominal_vs_effective(woreda_gdf, save_path=str(FIGURES_DIR / "nominal_vs_effective.png"))
    print(f"[VIZ] All figures saved to {FIGURES_DIR}")
