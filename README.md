# EHAI Ethiopia — Effective Healthcare Access Index

> Distinguishing *paper coverage* (a facility exists) from *effective access* (the facility is electrified and operational) across Ethiopia's 1,148 woredas.

Built for the **HabTech Hackathon 2025** using VIIRS 2025 nighttime light satellite data, the Ethiopia MoH HFRHIS facility registry (~40,000 facilities), and WorldPop 2020 population estimates.

---

## Key Findings

| Metric | Value |
|---|---|
| Dark facilities (likely non-electrified) | **26,019 of 40,478** (64.3%) |
| Effective healthcare coverage | **7.4%** of the population |
| Population at risk | **107.3 million people** |
| Paper-coverage woredas | **1,026 woredas** — high nominal but low effective access |
| Mean EHAI score | **18.1 / 100** across 1,148 woredas |

---

## Quick Start — Dashboard Only (no pipeline needed)

Pre-computed outputs are included in this repository. The dashboard runs immediately after install.

```bash
git clone <repo-url>
cd healthcare-access-index
pip install -r requirements.txt
streamlit run dashboard/app.py
```

Open http://localhost:8501 in your browser.

> **Python version note**: The geospatial stack (rasterio, geopandas, rasterstats) requires Python 3.11.
> If your default `python` is newer, use the full path:
> ```
> C:\Users\<you>\AppData\Local\Programs\Python\Python311\python.exe -m streamlit run dashboard/app.py
> ```

---

## Full Pipeline Reproduction

To re-run the full analysis from raw data (re-extracts NTL values, recalculates EHAI scores):

### Step 1 — Download VIIRS NTL (manual, one-time, free account required)

The VIIRS raw file is ~11.6 GB and cannot be hosted on GitHub.

1. Go to **https://eogdata.mines.edu/products/vnl/**
2. Create a free account (Colorado School of Mines / NOAA EOG)
3. Navigate to: Annual VNL V2 → 2025 → vcmslcfg → average_masked
4. Download the global composite `.tif.gz`
5. Decompress and save to:
   ```
   data/raw/ethiopia_ntl_viirs.tif
   ```

### Step 2 — Download all other datasets (automated)

```bash
C:\...\Python311\python.exe -c "from src.download import download_all; download_all()"
```

Downloads automatically:
- Ethiopia MoH HFRHIS health facilities (HDX, ~40k facilities)
- WorldPop 2020 population raster (worldpop.org)
- OCHA COD-AB Admin 3 boundaries (HDX)

### Step 3 — Run the pipeline

```bash
C:\...\Python311\python.exe run_pipeline.py
```

Runtime: approximately 30–60 minutes (NTL extraction at 40k facilities is the bottleneck).

### Step 4 — Reload the dashboard

If Streamlit is already running, click **Reload Data** in the sidebar.
Otherwise: `streamlit run dashboard/app.py`

---

## Project Structure

```
healthcare-access-index/
├── dashboard/
│   ├── app.py                    # Streamlit entry point + navigation
│   ├── components.py             # Shared data loaders and KPI cards
│   ├── assets/style.css          # Light-mode CSS, Inter font
│   └── pages/
│       ├── 00_home.py            # Overview, KPIs, methodology, responsible use
│       ├── 01_national_map.py    # EHAI choropleth — colour by EHAI / access / dark count
│       ├── 02_dark_facilities.py # Map + table of 26k dark facilities
│       ├── 03_coverage_gap.py    # Nominal vs effective access analysis
│       └── 04_priority_woredas.py# Population-weighted intervention ranking
├── src/
│   ├── download.py               # Automated dataset downloaders
│   ├── raster_utils.py           # Clip, reproject, zonal stats (NTL + population)
│   ├── access_index.py           # EHAI formula, tier classification, intervention logic
│   └── visualize.py              # Static map helpers
├── data/
│   ├── raw/                      # Source datasets (VIIRS excluded — too large)
│   ├── processed/                # Clipped + reprojected rasters (included, ~10 MB)
│   └── outputs/                  # Dashboard-ready outputs (included, ~22 MB)
│       ├── woreda_ehai.geojson
│       ├── dark_facilities.geojson
│       ├── woreda_ehai.csv
│       ├── paper_coverage_woredas.csv
│       └── kpi_summary.json
├── run_pipeline.py               # One-command end-to-end runner
├── requirements.txt
├── ABSTRACT.md
└── ETHICS.md
```

---

## Methodology

| Step | Method |
|---|---|
| Facility electrification | VIIRS NTL 2025 annual composite — 500 m buffer zonal stats at each facility |
| Tier classification | Well-lit >= 5.0 nW/cm2/sr, Dim 1.0–4.9, Dark < 1.0 |
| Nominal access | % woreda population within 5 km of any facility |
| Effective access | % woreda population within 5 km of a Well-lit facility |
| EHAI formula | 0.5 x effective_access + 0.3 x capability_norm + 0.2 x density_norm, normalised 0–100 |
| Population denominator | WorldPop 2020 zonal stats over entire woreda polygon |
| Population at risk | woreda_pop_total x (1 - effective_access_pct / 100) |
| Intervention logic | Electrification Priority / New Facility Required / HEW Deployment / Monitor |
| Priority tier | Critical >100k at risk, High 50–100k, Medium 10–50k, Low <10k |

---

## Data Sources and Licences

| Dataset | Source | Licence | Notes |
|---|---|---|---|
| VIIRS NTL 2025 | NOAA EOG / Colorado School of Mines | Public domain | Raw file not included (11.6 GB) |
| Health Facilities (HFRHIS) | Ethiopia MoH via HDX | HDX Open Data | 40,478 facilities |
| Population | WorldPop 2020, University of Southampton | CC BY 4.0 | 1 km resolution |
| Admin Boundaries | OCHA COD-AB Admin 3 | CC BY-IGO 3.0 | Woreda level |

All datasets are publicly licensed. No personally identifiable information is used at any stage.

---

## Dashboard Pages

| Page | What it shows |
|---|---|
| Overview | National KPIs, key findings, methodology summary, responsible use statement |
| National Map | EHAI choropleth — colour by EHAI score, effective access %, dark facility count, or access gap %. Zero-facility woredas always shown in purple. |
| Dark Facilities | Interactive map + sortable table of all 26,019 dark facilities. Filters by region, type, ownership, and minimum catchment population. |
| Coverage Gap | Nominal vs effective access by region, woreda-level scatter, EHAI distribution histogram, population at risk by region (absolute and percentage). |
| Priority Woredas | Top woredas ranked by population-weighted urgency tier (Critical / High / Medium / Low), then EHAI score. CSV download included. |

---

## Ethics and Limitations

See `ETHICS.md` for full details. Key caveats:

- VIIRS detects emitted light, not electricity supply reliability. Solar-powered facilities and conflict-affected areas may be misclassified.
- WorldPop 2020 estimates carry higher uncertainty in Tigray, Afar, and parts of Amhara.
- HFRHIS reflects approximately 2021–2022 registry status.
- This tool is for **planning and prioritisation only** — not for individual facility auditing or certification.

---

*HabTech Hackathon 2025 — Track 2: Health Trend & Risk Analysis*
