# Metrics Hub: handover notes

**Audience:** GitHub Copilot (agent mode, Claude Opus 5.5) and the developer driving it.
**Goal:** update the existing Metrics Hub app (local path `Develop/metrics-hub`) so it matches the reworked proof of concept in this repo.
**Status:** this repo is a working reference: a clickable UI, a Git extractor that runs, and sample repos. The existing app has its own metastore, API and UI. Port the ideas and the contracts into it. Do not copy this repo over it.

---

## 1. Why the rework

The first POC was reviewed and the feedback was: *"What you capture is not a metric, it's metadata."*

The old app's core record was a catalogue entry: tables, fields, datasets, dashboards, plus "metrics" that were really expressions found in files (for example 2,492 "metrics", of which 1,060 came from LookML).

The new core record is the **business metric**, such as *Net revenue*. Each one links to every **definition in code** that calculates it:

| Tool | What counts as a definition | Where it lives in Git |
|---|---|---|
| Looker | a `measure:` block in a view | `views/*.view.lkml` (explores in `*.model.lkml`) |
| Power BI | a DAX `measure` in a semantic model | PBIP/TMDL: `*.SemanticModel/definition/tables/*.tmdl` |
| BigQuery / dbt | a metric in the dbt Semantic Layer | `models/**/*.yml` (`semantic_models:` + `metrics:`) |

Tables, columns, projects and pipelines (BigQuery, Terraform, EDH/ODCS, STB) stay in the app. They become **supporting metadata**, used for lineage and the source-table panel, and they are **no longer counted as metrics**.

The headline demo for senior management: the same metric gives different answers in different tools. *Net revenue, Nov 2026: £4.91m in Looker, £5.00m in Power BI, £3.99m in dbt.* All three read the same table, so the gap comes from the logic: which orders are excluded, and whether VAT is included.

---

## 2. What is in this repo

```
metrics-hub-real-metrics.html   UI in one file (data inlined). Open in a browser.
hub/index.html + hub/data.js    Same UI, data separate. data.js is the reference data contract.
hub/src/                        UI source: base.css (Option A design), extra.css, body.html, assemble.py
extractor/extract_metrics.py    Git -> metrics.json (LookML via `lkml`, TMDL reader, dbt YAML)
extractor/glossary.json         Hub-owned layer: business metrics, mappings, golden defs, sample values and usage
extractor/build_hub_data.py     metrics.json + glossary.json -> hub/data.js (also builds the lineage graph)
extractor/requirements.txt      lkml, pyyaml
sample-repos/                   Small, realistic Looker / Power BI / dbt repos the extractor runs on
```

Rebuild end to end:

```bash
pip install -r extractor/requirements.txt
cd extractor
python extract_metrics.py --looker ../sample-repos/looker-analytics \
  --powerbi ../sample-repos/powerbi-finance --dbt ../sample-repos/dbt-warehouse --out metrics.json
python build_hub_data.py --metrics metrics.json --glossary glossary.json --out ../hub/data.js
python ../hub/src/assemble.py ../hub/src/base.css
```

**Real:** every definition, with its code, file and line, resolved SQL, filters, explores and source table, comes from running the extractor on `sample-repos/`.
**Illustrative:** the per-tool values, usage counts, owners, history and the estate totals in `glossary.json` → `scale` (214 metrics, 1,720 definitions and so on). Three figures come from the current POC catalogue: 1,060 LookML, 5,948 tables and 412,572 fields.

---

## 3. Data model

### 3.1 Entities

```
BusinessMetric 1 ──< Definition >── 1 Tool repo file
      │                   │
      │                   ├──< Usage (dashboard / report / workbook)
      │                   ├──< ValueSnapshot (period, value)   [optional, for the "gap" demo]
      │                   └──> SourceTable (supporting metadata, existing datasets table)
      └── golden_definition_id -> Definition
Definition ──< MappingDecision (review log)
```

**BusinessMetric** (owned by the hub; people edit it, not the extractor)

| field | type | notes |
|---|---|---|
| id | string | slug, e.g. `net_revenue` |
| name | string | `Net revenue` |
| domain | string | Sales, Payments, Customer, Treasury… |
| definition | text | plain-English business definition |
| owner, steward | string | business owner, data steward |
| tier | enum | `Certified` \| `Draft` \| `Under review` |
| golden_definition_id | fk Definition, nullable | the definition everyone should use |
| unit | string | GBP, %, count |
| facets | string[] | which comparison rows to show (see 3.3) |
| differences | string[] | plain-English notes on why the definitions differ (written by people, or generated later) |

**Definition** (written by the extractor; one row per measure found in Git)

| field | type | notes |
|---|---|---|
| id | string | stable key: `looker.<view>.<measure>`, `powerbi.<model>.<table>.<measure>`, `dbt.<metric>` |
| tool | enum | `Looker` \| `Power BI` \| `dbt` |
| name, label, description | string | as written in code |
| type | string | sum, count_distinct, number, calculate, ratio, simple… |
| expression | text | raw SQL / DAX / dbt expr |
| resolved_sql | text | Looker: `${}` refs and filters expanded to SQL; dbt: aggregated expr |
| filters | string[] | e.g. `status: -cancelled`, `Sales[IsRefund] = FALSE ()` |
| format, folder, tags, hidden | | |
| container | string | Looker view / PBI `model › table` / dbt semantic model |
| exposed_in | string[] | Looker `model.explore`, PBI semantic model, dbt Semantic Layer |
| source_table | string | fully-qualified BigQuery table; joins to the existing datasets table |
| depends_on | string[] | other measures referenced |
| file, line, code, commit | | provenance; `code` is the raw block for display |
| metric_id | fk BusinessMetric, nullable | set by mapping |
| status | enum | `Mapped` \| `Helper` \| `Unmapped` |
| suggest, conf, why | | mapping suggestion for the queue |
| facets | map | facet name -> value, e.g. `{"Excludes": "Cancelled", "VAT": "Included"}` |

**Usage**: `definition_id, consumer_name, consumer_kind, views_30d`. Sources: Looker System Activity, Power BI Scanner/Activity API, dbt SL query logs.
**ValueSnapshot** (optional): `definition_id, period, value_num, value_display`. This needs each definition run against the warehouse, so it's a later phase. Until then, the demo values are in `glossary.json`.
**MappingDecision**: `definition_id, decision (map|new|helper|fix), metric_id, reviewer, comment, at`.

### 3.2 How the old model maps to the new one

| Old (current app) | New |
|---|---|
| "Metric" rows from LookML/Power BI/Terraform/STB | **Definition** rows. Only LookML measures, DAX measures and dbt metrics count. Terraform/STB/EDH expressions become metadata, or are dropped. |
| Review states `Verified / Needs fix / Not a metric / Re-review` | **MappingDecision** `map / fix / helper / new`. *Not a metric* becomes **Helper**. *Re-review* becomes "the definition's code changed since mapping" (compare `commit`/hash). |
| Overlaps (pairs with similarity ≥ 0.92) | **Conflicts**: group definitions by `metric_id` and compare facets. Keep the similarity score as a **mapping suggestion** (`suggest`, `conf`) for unmapped definitions. |
| Datasets / fields / lineage edges | Unchanged, but shown as supporting detail. Lineage gains a `Definition` layer and a `BusinessMetric` layer. |
| KPI tiles (models, datasets, fields, metrics, edges, overlaps) | Business metrics, Definitions in code, Mapped %, Divergent metrics, Unmapped measures, Tables (metadata). |
| "Ossie model id" / "Ossie YAML" | Keep as provenance on Definition if it still applies. Check the existing code. |

### 3.3 Consistency rules (computed)

- `consistency = "Single source"` if the metric has fewer than 2 definitions.
- `consistency = "Aligned"` if all definitions agree (today: same value snapshot; better: same normalised facets).
- `consistency = "Divergent"` otherwise. `spread% = (max - min) / max * 100` over value snapshots.
- In the Conflicts matrix, a cell is highlighted (`≠`) when it differs from the golden definition's value for that facet. With no golden definition, the first definition is the reference.

Facets used in the POC: `Aggregation, Value column, Excludes, VAT, Window, Retries, Numerator, Denominator, Source table`. Today they are hand-written in `glossary.json`. **Phase 2:** derive them from `resolved_sql`/DAX (aggregation function, filter predicates, time window, VAT expression).

### 3.4 Reference JSON

`hub/data.js` is the exact shape the UI reads:
`{ built, extracted, period, scale{…}, repos[], metrics[], defs[], tables{fqtn: [[col,type]]}, nodes[], edges[] }`.
Expose the same shapes from the existing API so the UI port is mechanical. Suggested endpoints:

```
GET  /api/summary                      -> scale + repos + built/extracted
GET  /api/metrics?tool=&consistency=&q= -> BusinessMetric[] (+ tools[], consistency, spread, dashboards[], views)
GET  /api/metrics/{id}                 -> BusinessMetric + defs[] (full) + usage
GET  /api/definitions?tool=&status=&q= -> Definition[] (no `code` in list)
GET  /api/definitions/{id}             -> Definition (with code) + source table columns
GET  /api/conflicts                    -> metrics with >1 definition (+ facet matrix)
GET  /api/lineage?node=&dir=&hops=     -> {nodes, edges}
GET  /api/queue?status=Unmapped|Helper -> Definition[] with suggest/conf/why
POST /api/definitions/{id}/decision    {decision, metric_id?, reviewer, comment}
POST /api/metrics/{id}/golden          {definition_id}
```

---

## 4. Extractor (`extractor/extract_metrics.py`)

- **Looker:** `lkml.load()` on every `*.view.lkml`. Builds a field map (dimensions plus dimension-group timeframes such as `last_txn_date`) and resolves `${TABLE}`, `${field}` and `${measure}` recursively into SQL. Translates common filter syntax (`-x`, `x,y`, `N days`, `yes/no`, comparisons) into `CASE WHEN`. Finds explores and joins per view from `*.model.lkml`. Captures the raw block text and line number for display.
- **Power BI:** a line-based reader for TMDL. It takes `///` descriptions, `measure 'Name' = …` (single-line or indented multi-line DAX), and property lines (`formatString`, `displayFolder`, `isHidden`). It reads the BigQuery table from the partition's M query (`Name="project"` / `"dataset"` / `"table"`). Filters are the `Table[Col] op value` arguments of `CALCULATE`.
- **dbt:** loads all YAML, builds `measures` from `semantic_models`, resolves `ref()` to physical tables through model `config` (database/schema/alias), and supports `simple` and `ratio` metrics.
- **Git info:** `git log -1` per file, when the repo is a checkout.

**Known gaps to close when you point it at the real repos:**
1. LookML: `extends`, refinements (`+view`), `include` wildcards across projects, Liquid in `sql`, `sql_table_name` with Liquid/constants, `type: count` with `sql` on joined views, `filters` on joined fields.
2. TMDL: fenced ```` ``` ```` multi-line expressions, `calculationGroup`, measures in `model.tmdl`, `isHidden`. Treat PBIX files (non-PBIP) as out of scope, or read them through the XMLA endpoint.
3. dbt: `derived`, `cumulative` and `conversion` metric types, metric `filter:` with Jinja, metrics defined in `dbt_project.yml` vars. Prefer `target/semantic_manifest.json` over raw YAML when it exists.
4. Stable ids: keep the id scheme above so mappings survive re-extraction. Detect "code changed since mapping" by hashing `code`.
5. Run it in CI on merge to each BI repo, and upsert into the metastore. Don't overwrite hub-owned fields (`metric_id`, golden, tier, owner).

---

## 5. UI specification

Visual direction: **Option A "Mission control"**, already chosen. Icon rail on the left, a glass top bar, panels on a 12-column grid. Light theme by default; the sun/moon switch is stored in `localStorage["mh-theme"]`. Corporate green on true black or near-white. Amber and red appear only for conflicts and problems.
Design tokens are at the top of `hub/src/base.css` (`--g #00875a` light / `#19e28a` dark, `--amber`, `--red`, `--blue`). Fonts: Space Grotesk (display), Inter (text), JetBrains Mono (ids and code).
Tool colours: Looker `#12b874`, Power BI `#e3b23c`, dbt `#ff7a45`.

| Route | Screen | Shows | Interactions |
|---|---|---|---|
| `#dashboard` | Metric command centre | 6 KPI tiles; **"Same metric, three answers"** (Net revenue values per tool and the £ gap); consistency ring (aligned / divergent / single); tool → domain Sankey flow; "Needs attention" list | tiles and cards link to screens |
| `#metrics` | Business metrics | Table: metric + definition, domain, tool badges, consistency, tier, value(s), dashboards | search, tool chips, consistency filter; row opens detail |
| `#metric/{id}` | Metric detail | value bar per definition, "why they differ", **definition cards** (code with tabs: native code / resolved SQL), ownership, golden definition, where used, history, mini lineage | Compare definitions, Raise a change |
| `#defs/{id}` | Definitions in code | list of every extracted measure + side panel: code, facts (type, format, filters, explores, depends on, source table), mapping state, **source table columns as supporting metadata** | filter by tool and status (Mapped / Helper / Unmapped) |
| `#conflicts/{id}` | Conflicts | list of multi-tool metrics; **facet matrix** (rows: value, facets, used in; columns: definitions; `≠` cells differ from golden); "what differs"; code side by side | Make X golden, Ask owner to align, Split into two metrics |
| `#lineage/{node}` | Lineage | layered graph: raw (EDH) → BigQuery table → definition (tool colour stripe) → business metric → dashboards; dashed edge = "implements" | up / down / both, 1 / 2 / all hops; click a node to re-centre |
| `#review/{id}` | Mapping queue | Unmapped and suggested Helper measures: code, suggestion with confidence, decision (Map / New metric / Helper / Needs fix), target metric, reviewer | keys M/N/H/F, → saves |
| `#sources` | Sources (Git) | 5-step capture pipeline, one card per repo (files read, parser, counts), **"Metric or metadata?"** explainer, supporting metadata feeds, extractor snippet | none |

Global: Ctrl/Cmd+K command palette searching metrics, measures, tables and dashboards. Hash routing.
Implementation notes from the POC: render functions per view (`V.<name>`), all text escaped before it goes into HTML, `ResizeObserver` for SVG charts, and a small regex tokeniser (`hl()`) that colours LookML, DAX, YAML and SQL.

---

## 6. Porting plan for Copilot

Work in order. Finish each step's check before moving on. **Step 0 matters most**, because this repo has never seen the existing app's code.

0. **Discover the existing app.** Read `Develop/metrics-hub`: its stack, metastore schema, ingest jobs (LookML, Terraform BigQuery, EDH/ODCS, Power BI, STB), API routes, UI files (for example `dev/output/reports/ui_wireframe.html`) and review-state storage. Write `docs/port-map.md` mapping each concept in §3.2 to real files, tables and functions. *Check:* every row of §3.2 has a concrete location, or a note saying "not present".
1. **Schema.** Add `business_metric`, `definition`, `definition_usage`, `value_snapshot` (optional) and `mapping_decision` beside the existing tables, through the app's normal migration mechanism. Keep datasets, fields and lineage as they are. *Check:* migrations run clean on an empty DB and on a copy of the current one.
2. **Extractor.** Bring in `extract_metrics.py`, or rewrite it in the app's language, and wire it into the existing ingest for the Looker, Power BI and dbt repos. Upsert by definition id, and keep hub-owned fields. Close the gaps in §4 that the real repos hit. *Check:* run it on `sample-repos/`; the output must match `extractor/metrics.json` (25 definitions, same ids and resolved SQL). Then run it on the real repos and report counts per tool.
3. **Migrate review data.** Convert old review states to `mapping_decision` (§3.2). Seed `business_metric` from `extractor/glossary.json` for the demo, and confirm the real list with the business owners. *Check:* no old review decision is lost.
4. **API.** Add the endpoints in §3.4, returning the shapes in `hub/data.js`. Compute consistency and spread as in §3.3. *Check:* a contract test loads `hub/data.js` as a fixture and compares keys and types.
5. **UI.** Rebuild the screens in §5 inside the existing UI framework, with the Option A tokens. Replace the old Metrics / Datasets / Overlaps / Spot-check screens with Business metrics / Definitions / Conflicts / Mapping queue. Keep Datasets reachable only as supporting detail (the definition panel and lineage). *Check:* every route in §5 renders with the sample data in light and dark, with no console errors, and works at 360 px width.
6. **Usage and values (phase 2).** Pull usage from Looker System Activity and the Power BI Scanner API. Compute value snapshots by running each definition's resolved SQL (or DAX through XMLA) for the last full month. Then derive facets automatically.
7. **Clean up.** Remove "metrics" counts that come from Terraform, STB or EDH. Update the README and screenshots.

**Guardrails:** don't delete existing metadata tables or ingest. Keep definition ids stable. Mark every illustrative figure in the UI as sample data until real values flow. Keep secrets (Looker API keys, Power BI service principal, BigQuery credentials) out of the repo.

---

## 7. Open questions for the team

- Which tool is the default golden source per domain? (In the POC, Finance metrics use dbt.)
- Active customers: is the window 30 or 90 days? Payment failure rate: are retries included or not?
- Is dbt the BigQuery metric layer, or are curated BigQuery views also in scope?
- Are Power BI models saved as PBIP in Git, or only as PBIX? This decides between the TMDL reader and XMLA.
- Who owns the business metric glossary, and where is it edited: in the hub, or as YAML in Git?

---

## 8. Prompt to start Copilot with

> Read `HANDOVER.md` in the metrics-hub reference repo, then do Step 0 of §6 on this codebase and write `docs/port-map.md`. Don't change any code until I've reviewed the port map. After that, work through §6 one step at a time, and run each step's check before moving on.
