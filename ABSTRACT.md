# Technical Abstract: EHAI Ethiopia
## Effective Healthcare Access Index
HabTech Hackathon 2025 | Track 2: Health Trend & Risk Analysis

---

### Problem Statement

Ethiopia counts a woreda as "covered" if a registered health facility sits within five kilometres of its population. That number is misleading. A facility without reliable electricity can't refrigerate vaccines, run diagnostic equipment, or do much of anything after dark. It's in the registry. It's not really there.

Our analysis puts a number on this gap: 64.3% of Ethiopia's 40,478 registered health facilities are likely non-electrified, leaving around 107 million people (roughly 85% of the population) in woredas where effective healthcare access falls below 30%. The mean EHAI score across 1,148 woredas is 18.1 out of 100. Nobody is measuring this. Nobody is reporting it.

---

### Proposed Approach

We built the Effective Healthcare Access Index (EHAI): a woreda-level composite score that separates what's on paper from what's actually working.

Three data sources:

1. **VIIRS 2025 nighttime light composites** (NOAA EOG) as an electrification proxy. Facilities are classified as Well-lit (NTL >= 5.0 nW/cm2/sr), Dim (1.0–4.9), or Dark (<1.0) using 500 m buffer zonal statistics. Dark means likely non-electrified.

2. **Ethiopia MoH HFRHIS facility registry** (~40,000 facilities). The most complete geocoded facility dataset available for Ethiopia. Not crowd-sourced, not sampled.

3. **WorldPop 2020 population estimates** (1 km resolution), extracted at the woreda polygon level so every person in a woreda without a Well-lit facility is counted in the denominator.

EHAI per woreda:

> EHAI = 0.5 x effective_access_pct + 0.3 x capability_norm x 100 + 0.2 x density_norm x 100

Normalised 0–100. Each woreda gets a recommended intervention (Electrification Priority, New Facility Required, HEW Deployment, or Monitor) and a population-weighted priority tier: Critical (>100k at risk), High (50–100k), Medium (10–50k), Low (<10k).

---

### Expected Outputs

- Interactive Streamlit dashboard: Overview, National Map with zero-facility overlay, Dark Facilities explorer, Coverage Gap analysis, Priority Woredas ranking
- Woreda-level EHAI GeoJSON and CSV for all 1,148 woredas
- Dark facilities dataset (26,019 facilities) with population catchment and nearest well-lit distance
- Intervention priority table ranked by population at risk, CSV download included
- Reproducible open-source pipeline (Python, geopandas, rasterio, rasterstats)

---

### 2-Week Execution Plan

| Days | Work |
|---|---|
| 1–2 | Data acquisition: VIIRS download, automated HFRHIS / WorldPop / OCHA pulls |
| 3–4 | Raster pipeline: clip VIIRS to Ethiopia, reproject to EPSG:32637, NTL extraction at 40k facilities |
| 5–6 | Index calculation: tier classification, woreda aggregation, EHAI formula, intervention assignment |
| 7–9 | Streamlit dashboard: 5 pages, KPI cards, choropleth map, priority table, coverage gap charts |
| 10–11 | Validation: nodata fix, population denominator correction, colour scale logic |
| 12–13 | Documentation: README, ETHICS.md, abstract, GitHub cleanup |
| 14 | Demo video, final review, submission |

---

### Ethics

VIIRS measures light, not electricity reliability. Solar-powered facilities and sites in conflict-affected areas (Tigray, parts of Afar and Amhara) can be misclassified. WorldPop estimates are less reliable in displacement-affected zones. HFRHIS reflects roughly 2021–2022 status. All datasets are publicly licensed. No personally identifiable information is used at any stage.

This is a planning tool. It's meant to identify candidate woredas for ground-truth verification and investment prioritisation, not to certify, penalise, or make decisions about individual facilities. Full limitations are in `ETHICS.md`.
