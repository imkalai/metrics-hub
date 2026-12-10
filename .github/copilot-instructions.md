# Copilot instructions: Metrics Hub

Read `HANDOVER.md` at the repo root before you make any change. It explains the data model change (from metadata to business metrics), the data contract, the extractor and the step-by-step porting plan.

This repo is the **reference** for the reworked Metrics Hub. The production app lives in a separate codebase (`Develop/metrics-hub`). When you work there, copy this file and `HANDOVER.md` into that repo, or open both folders in one workspace, and follow §6 of the handover in order, starting with Step 0 (write `docs/port-map.md` before changing code).

Rules:
- The core record is a **business metric** linked to **definitions in code** (LookML measures, Power BI DAX measures, dbt metrics). Tables, columns, Terraform, STB and EDH are supporting metadata. Never count them as metrics.
- Keep definition ids stable: `looker.<view>.<measure>`, `powerbi.<model>.<table>.<measure>`, `dbt.<metric>`.
- The extractor must not overwrite hub-owned fields (`metric_id`, golden definition, tier, owner, steward).
- `hub/data.js` is the API/UI contract. Keep the same keys and shapes.
- UI: Option A design. Tokens are in `hub/src/base.css`. Light theme is the default; the theme is stored in `localStorage["mh-theme"]`. Green on black or white; amber and red only for conflicts and problems. Escape all data before inserting it into HTML.
- Label illustrative values (per-tool values, usage, estate totals) as sample data until real values flow.
- Never commit credentials (Looker API keys, Power BI service principals, BigQuery keys).
- Verify with `extractor/metrics.json`: running the extractor on `sample-repos/` must reproduce it (25 definitions).
