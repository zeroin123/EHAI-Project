"""
EHAI Ethiopia — Main Streamlit Dashboard Entry Point
"""

import os
import streamlit as st

st.set_page_config(
    page_title="EHAI Ethiopia",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "About": "Effective Healthcare Access Index — Ethiopia | HabTech Hackathon 2025",
    },
)

# Load Inter font + light-mode CSS
css_path = os.path.join(os.path.dirname(__file__), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path) as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

from dashboard.components import load_kpis, load_woreda_data, render_kpi_cards, pipeline_warning

import sys
from pathlib import Path

DASHBOARD_DIR = Path(__file__).resolve().parent
PROJECT_ROOT  = DASHBOARD_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))

PAGES_DIR = DASHBOARD_DIR / "pages"

# ---- Navigation (absolute paths so Streamlit always finds the files) ----
pg = st.navigation(
    [
        st.Page(str(PAGES_DIR / "00_home.py"),             title="Overview",          icon="🏥"),
        st.Page(str(PAGES_DIR / "01_national_map.py"),     title="National Map",      icon="🗺️"),
        st.Page(str(PAGES_DIR / "02_dark_facilities.py"),  title="Dark Facilities",   icon="🔴"),
        st.Page(str(PAGES_DIR / "03_coverage_gap.py"),     title="Coverage Gap",      icon="📊"),
        st.Page(str(PAGES_DIR / "04_priority_woredas.py"), title="Priority Woredas",  icon="📋"),
    ],
    position="sidebar",
)

# ---- Sidebar branding ----
st.sidebar.title("🇪🇹 EHAI Ethiopia")
st.sidebar.markdown(
    "**Effective Healthcare Access Index**\n\n"
    "Distinguishes *paper coverage* (facility exists) "
    "from *effective access* (operational, electrified facility)."
)
st.sidebar.divider()
st.sidebar.markdown("**Data Sources**")
st.sidebar.markdown(
    "- VIIRS NTL v22 (NOAA EOG, 2025)\n"
    "- Ethiopia MoH HFRHIS (~40k facilities)\n"
    "- WorldPop 2020 (1 km resolution)\n"
    "- OCHA COD-AB Admin Boundaries"
)
st.sidebar.divider()

if st.sidebar.button("Reload Data"):
    st.cache_data.clear()
    st.rerun()

pipeline_warning()

pg.run()
