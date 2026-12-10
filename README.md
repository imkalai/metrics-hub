# Metrics Hub · reworked around real metrics

The feedback was that the hub listed metadata (tables, fields, dashboards), not metrics.
This version makes the **business metric** the core record (for example, Net revenue), and links it to
every **definition in code** that calculates it: LookML measures, Power BI DAX measures and dbt metrics.
Tables and columns stay as supporting detail for lineage.

See **HANDOVER.md** for the data model, contracts and the plan to port this into the existing app.

## Files
- `metrics-hub-real-metrics.html`: the whole UI in one file. Open it in a browser.
- `hub/index.html` + `hub/data.js`: the same UI with data in a separate file (swap in real data here).
- `extractor/extract_metrics.py`: reads LookML (with the `lkml` library), Power BI TMDL and dbt Semantic Layer YAML from Git and writes `metrics.json`.
- `extractor/glossary.json`: the hub-owned layer: business metrics, which code definition maps to which metric, golden definitions, sample values and usage.
- `extractor/build_hub_data.py`: merges `metrics.json` + `glossary.json` into `hub/data.js`.
- `sample-repos/`: small but realistic Looker, Power BI (PBIP/TMDL) and dbt repos. Every definition in the UI was parsed from these.
- `hub/src/`: page source (`base.css` from Option A, `extra.css`, `body.html`, `assemble.py`).

## Re-run end to end
```
pip install lkml pyyaml
cd extractor
python extract_metrics.py --looker ../sample-repos/looker-analytics \
    --powerbi ../sample-repos/powerbi-finance --dbt ../sample-repos/dbt-warehouse --out metrics.json
python build_hub_data.py --metrics metrics.json --glossary glossary.json --out ../hub/data.js
python ../hub/src/assemble.py ../hub/src/base.css
```
Point the three flags at your real repos to extract your own measures.

## Screens (hash routes)
`#dashboard`, `#metrics`, `#metric/<id>`, `#defs/<definition id>`, `#conflicts/<metric id>`, `#lineage/<node id>`, `#review`, `#sources`.

## What is real and what is illustrative
- Real: every definition, its code, file and line, resolved SQL, filters, explores and source table come from running the extractor on `sample-repos/`.
- Illustrative: values per tool (Nov 2026), dashboard usage, owners, and the estate-wide totals (214 metrics, 1,720 definitions…). The 1,060 LookML count, 5,948 tables and 412,572 fields come from the current POC catalogue.
