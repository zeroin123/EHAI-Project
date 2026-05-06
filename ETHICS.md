# Ethics and Responsible Use: EHAI Ethiopia

---

## 1. Data

All datasets are publicly licensed. No data was obtained without authorisation.

| Dataset | Licence |
|---|---|
| VIIRS NTL 2025 | Public domain (NOAA/US Government) |
| Ethiopia HFRHIS | HDX Open Data |
| WorldPop 2020 | CC BY 4.0 |
| OCHA COD-AB | CC BY-IGO 3.0 |

The HFRHIS registry contains facility names and GPS coordinates only. No patient data. No individual staff records. No personally identifiable information is used at any point in the pipeline.

---

## 2. What NTL Can and Can't Tell You

The working assumption (that a facility with low nighttime light radiance lacks reliable electricity) is a reasonable proxy. It's not a direct measurement.

**Where it can go wrong in the "Dark" direction (facility incorrectly flagged non-electrified):**
- A solar-powered facility that shuts down after dark emits little light, producing NTL < 1.0 even if it has working daytime power
- Battery-storage systems behave the same way
- Dense woodland or hilly terrain can attenuate light from a facility that is genuinely lit

**Where it can go wrong in the "Well-lit" direction (facility incorrectly flagged operational):**
- Light spill from a nearby market, road, or generator can land within the 500 m buffer
- A facility next to a lit road may score Well-lit with no internal power connection at all

Two other limitations worth knowing:

The VIIRS 2025 composite is a yearly average. It doesn't capture daily power cuts, seasonal variation, or anything that changed after the capture period ended.

The 500 m buffer is a statistical approximation. In dense urban areas, nearby facilities share signal. The number it produces is informative, not definitive.

---

## 3. Population Estimates

WorldPop 2020 at 1 km resolution can't distinguish where people actually live within a woreda. A dense town inside a large rural woreda won't be resolved.

Uncertainty is higher in conflict-affected areas. Tigray, parts of Afar, and parts of Amhara all had active displacement during the reference period — population figures there should be treated with more caution than elsewhere in the country.

Nomadic and pastoralist communities in Afar, Somali, and Borena zones are likely undercounted. Sedentary-population models don't handle mobile populations well.

---

## 4. Facility Registry

The HFRHIS reflects roughly 2021–2022 status. Facilities opened, closed, relocated, or upgraded since then aren't captured.

Some GPS coordinates in the registry are inaccurate. This can misassign a facility to the wrong woreda in the spatial join. It's rare, but it happens.

The analysis applies a uniform NTL threshold regardless of facility type. A health post has different power requirements than a hospital. That distinction isn't made here.

Private and NGO-operated facilities are included. Ownership mix varies a lot by region, which affects how you interpret results in any given area.

---

## 5. Conflict Zones

Tigray, parts of Afar, and parts of Amhara had active armed conflict during the VIIRS 2025 capture period. Dark NTL readings in these areas may reflect conflict damage or deliberate infrastructure destruction, not the kind of chronic absence that an electrification intervention would fix.

Intervention recommendations for conflict-affected woredas need ground-truth verification before anyone acts on them.

---

## 6. What This Tool Is For

Good uses:
- Identifying which woredas should be prioritised for infrastructure site visits
- Quantifying the gap between nominal coverage statistics and operational reality for policy advocacy
- Research contexts where satellite-derived proxies are explicitly acknowledged as approximations

Not appropriate for:
- Pass/fail certification of individual facilities
- Deciding whether a specific facility should receive or lose funding
- Replacing SARA surveys or on-the-ground audits
- Allocation decisions without any supplementary verification

---

## 7. Bias in the Index

Urban woredas tend to score higher on EHAI. Light spillover from surrounding infrastructure inflates their NTL values, and they have more facilities per capita. Don't compare urban and rural woredas directly without accounting for this.

The formula weights effective access at 50%, facility capability at 30%, and density at 20%. In practice, this means a woreda with 50 dark facilities scores better than one with zero facilities, because the density component gives it credit for having infrastructure at all. The zero-facility purple overlay on the national map was added specifically so those facility-absent woredas don't get lost visually.

---

## 8. Transparency

There's no machine learning in the EHAI calculation. It's a deterministic formula with documented weights. Anyone can reproduce it from the published code and data. The pipeline, outputs, and methodology are all open and version-controlled in this repository.

Uncertainty caveats are built into the dashboard interface, not buried in a footnote.
