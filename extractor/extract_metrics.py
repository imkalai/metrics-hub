#!/usr/bin/env python3
"""
Metrics Hub extractor: pull metric definitions (not table metadata) out of Git repos.

  Looker      every `measure:` in *.view.lkml, parsed with the open-source `lkml` library.
              Also resolves ${field} references into plain SQL and finds the explores
              (business areas) that expose each measure.
  Power BI    every `measure` in a PBIP / TMDL semantic model (definition/tables/*.tmdl),
              with its DAX, format string, folder and the BigQuery table behind it.
  dbt         every metric in a dbt Semantic Layer YAML file (semantic_models + metrics).

Usage
  pip install lkml pyyaml
  python extract_metrics.py --looker  path/to/looker-repo \
                            --powerbi path/to/powerbi-repo \
                            --dbt     path/to/dbt-repo \
                            --out metrics.json

Every flag is optional; pass the repos you have. The output is one JSON file with a list
of definitions in the shape the Metrics Hub UI reads. Mapping definitions to business
metrics ("these three are all Net Revenue") happens in the hub, not here.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
from pathlib import Path

import lkml
import yaml


# ---------------------------------------------------------------- helpers
def git_info(path: Path) -> dict:
    """Last commit that touched a file, if the folder is a git checkout."""
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%h|%an|%ad|%s", "--date=short", "--", path.name],
            cwd=path.parent, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        if out:
            sha, who, when, msg = out.split("|", 3)
            return {"sha": sha, "author": who, "date": when, "message": msg}
    except Exception:
        pass
    return {}


def block_at(text: str, pattern: str) -> tuple[str, int]:
    """Return the raw source block that starts at `pattern` (brace-matched) and its 1-based line."""
    m = re.search(pattern, text)
    if not m:
        return "", 0
    start, depth, i = m.start(), 0, m.start()
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    line_start = text.rfind("\n", 0, start) + 1
    raw = text[line_start:i + 1]
    indent = len(raw) - len(raw.lstrip(" "))
    raw = "\n".join(l[indent:] if l.startswith(" " * indent) else l for l in raw.splitlines())
    return raw, text.count("\n", 0, start) + 1


# ---------------------------------------------------------------- Looker
AGG = {"sum": "SUM({x})", "count_distinct": "COUNT(DISTINCT {x})", "average": "AVG({x})",
       "max": "MAX({x})", "min": "MIN({x})", "median": "APPROX_QUANTILES({x}, 2)[OFFSET(1)]"}


def lookml_filter_sql(field_sql: str, value: str) -> str:
    """Translate the common Looker filter expressions into SQL."""
    v = value.strip()
    if m := re.fullmatch(r"(\d+)\s+days?", v):
        return f"{field_sql} >= DATE_SUB(CURRENT_DATE(), INTERVAL {m.group(1)} DAY)"
    if v.lower() in ("yes", "no"):
        return field_sql if v.lower() == "yes" else f"NOT ({field_sql})"
    if v.startswith("-"):
        vals = [x.strip().lstrip("-") for x in v.split(",")]
        return f"{field_sql} NOT IN ({', '.join(repr(x) for x in vals)})" if len(vals) > 1 else f"{field_sql} <> {vals[0]!r}"
    if re.fullmatch(r"[<>]=?\s*-?\d+(\.\d+)?", v):
        return f"{field_sql} {v}"
    vals = [x.strip() for x in v.split(",")]
    return f"{field_sql} IN ({', '.join(repr(x) for x in vals)})" if len(vals) > 1 else f"{field_sql} = {vals[0]!r}"


def extract_looker(repo: Path) -> list[dict]:
    # 1. explores per view, from model files
    exposed: dict[str, list[str]] = {}
    for mf in sorted(repo.rglob("*.model.lkml")):
        model = mf.name.replace(".model.lkml", "")
        for ex in lkml.load(mf.read_text()).get("explores", []):
            base = ex.get("from") or ex.get("view_name") or ex["name"]
            exposed.setdefault(base, []).append(f"{model}.{ex['name']}")
            for j in ex.get("joins", []):
                exposed.setdefault(j.get("from") or j["name"], []).append(f"{model}.{ex['name']}")

    out = []
    for vf in sorted(repo.rglob("*.view.lkml")):
        text = vf.read_text()
        for view in lkml.load(text).get("views", []):
            vname = view["name"]
            table = (view.get("sql_table_name") or "").strip().strip("`")
            fields: dict[str, str] = {}
            for d in view.get("dimensions", []):
                fields[d["name"]] = d.get("sql", f"${{TABLE}}.{d['name']}")
            for g in view.get("dimension_groups", []):
                for tf in g.get("timeframes", ["date"]):
                    fields[f"{g['name']}_{tf}"] = g.get("sql", "")
            measures = {m["name"]: m for m in view.get("measures", [])}

            def resolve(sql: str, depth: int = 0) -> str:
                if depth > 8:
                    return sql
                def sub(m):
                    ref = m.group(1)
                    if ref == "TABLE":
                        return vname
                    ref = ref.split(".")[-1]
                    if ref in fields:
                        return resolve(fields[ref], depth + 1)
                    if ref in measures:
                        return "(" + measure_sql(measures[ref], depth + 1) + ")"
                    return ref
                return re.sub(r"\$\{([\w.]+)\}", sub, sql)

            def measure_sql(m: dict, depth: int = 0) -> str:
                t = m.get("type", "count")
                x = resolve(m.get("sql", ""), depth) if m.get("sql") else ""
                conds = []
                for group in m.get("filters__all", []):
                    for f in group:
                        for k, v in f.items():
                            conds.append(lookml_filter_sql(resolve(fields.get(k, k), depth), v))
                cond = " AND ".join(conds)
                if t == "count":
                    return f"COUNTIF({cond})" if cond else "COUNT(*)"
                if t in AGG:
                    if cond:
                        x = f"CASE WHEN {cond} THEN {x} END"
                    return AGG[t].format(x=x)
                return x  # type: number / string: already an expression over other measures

            for name, m in measures.items():
                raw, line = block_at(text, rf"measure:\s*{re.escape(name)}\s*\{{")
                refs = sorted(set(r for r in re.findall(r"\$\{(\w+)\}", m.get("sql", "")) if r in measures))
                filters = [f"{k}: {v}" for g in m.get("filters__all", []) for f in g for k, v in f.items()]
                out.append({
                    "id": f"looker.{vname}.{name}",
                    "tool": "Looker",
                    "name": name,
                    "label": m.get("label") or name.replace("_", " ").title(),
                    "description": m.get("description", ""),
                    "type": m.get("type", "count"),
                    "expression": m.get("sql", ""),
                    "resolved_sql": measure_sql(m),
                    "filters": filters,
                    "format": m.get("value_format_name") or m.get("value_format", ""),
                    "container": vname,
                    "exposed_in": sorted(set(exposed.get(vname, []))),
                    "source_table": table,
                    "depends_on": refs,
                    "hidden": m.get("hidden") == "yes",
                    "tags": m.get("tags", []),
                    "folder": m.get("group_label", ""),
                    "file": str(vf.relative_to(repo)),
                    "line": line,
                    "code": raw,
                    "commit": git_info(vf),
                })
    return out


# ---------------------------------------------------------------- Power BI (TMDL)
def extract_powerbi(repo: Path) -> list[dict]:
    out = []
    for tf in sorted(repo.rglob("*.tmdl")):
        lines = tf.read_text().splitlines()
        model = next((p.name.replace(".SemanticModel", "") for p in tf.parents if p.name.endswith(".SemanticModel")), tf.parent.name)
        table = next((l.split(" ", 1)[1].strip("' ") for l in lines if l.startswith("table ")), tf.stem)
        names = re.findall(r'Name="([^"]+)"', tf.read_text())
        source = ".".join(names[-3:]) if len(names) >= 3 else ""
        i, doc = 0, []
        while i < len(lines):
            l = lines[i]
            s = l.strip()
            if s.startswith("///"):
                doc.append(s[3:].strip())
            elif m := re.match(r"\tmeasure\s+('([^']+)'|(\S+))\s*=\s*(.*)$", l):
                name = m.group(2) or m.group(3)
                expr_lines, props, start = [m.group(4)] if m.group(4) else [], {}, i
                i += 1
                while i < len(lines) and (lines[i].startswith("\t\t") or not lines[i].strip()):
                    if not lines[i].strip():
                        if i + 1 < len(lines) and lines[i + 1].startswith("\t\t"):
                            i += 1
                            continue
                        break
                    if lines[i].startswith("\t\t\t"):
                        expr_lines.append(lines[i][3:])
                    elif pm := re.match(r"\t\t(\w+):\s*(.*)$", lines[i]):
                        props[pm.group(1)] = pm.group(2)
                    i += 1
                dax = "\n".join(expr_lines).strip()
                code = "\n".join(x.replace("\t", "    ") for x in lines[start - len(doc):i]).rstrip()
                code = re.sub(r"^ {4}", "", code, flags=re.M)
                deps = sorted(set(re.findall(r"(?<![\w'\]])\[([^\]]+)\]", dax)))
                filters = re.findall(r",\s*(\w+\[\w+\]\s*(?:=|<>|>=|<=|>|<)\s*[^,()]+(?:\(\s*\)[^,()]*)?)", dax)
                fn = (re.match(r"\s*(\w+)", dax) or [None, ""])[1].upper()
                out.append({
                    "id": f"powerbi.{model}.{table}.{name}".replace(" ", "_"),
                    "tool": "Power BI",
                    "name": name,
                    "label": name,
                    "description": " ".join(doc),
                    "type": {"CALCULATE": "calculate", "DIVIDE": "ratio", "DISTINCTCOUNT": "count_distinct",
                             "SUM": "sum", "AVERAGE": "average", "COUNTROWS": "count"}.get(fn, fn.lower()),
                    "expression": dax,
                    "resolved_sql": "",
                    "filters": list(dict.fromkeys(f.strip() for f in filters)),
                    "format": props.get("formatString", "").replace("\\", ""),
                    "container": f"{model} › {table}",
                    "exposed_in": [f"{model} semantic model"],
                    "source_table": source,
                    "depends_on": deps,
                    "hidden": props.get("isHidden") == "true",
                    "tags": [],
                    "folder": props.get("displayFolder", ""),
                    "file": str(tf.relative_to(repo)),
                    "line": start + 1,
                    "code": code,
                    "commit": git_info(tf),
                })
                doc = []
                continue
            elif s:
                doc = []
            i += 1
    return out


# ---------------------------------------------------------------- dbt Semantic Layer
DBT_AGG = {"sum": "SUM({x})", "count_distinct": "COUNT(DISTINCT {x})", "average": "AVG({x})",
           "count": "COUNT({x})", "max": "MAX({x})", "min": "MIN({x})", "sum_boolean": "COUNTIF({x})"}


def extract_dbt(repo: Path) -> list[dict]:
    docs = [(f, yaml.safe_load(f.read_text()) or {}) for f in sorted(repo.rglob("*.yml"))]
    tables = {}
    for _, d in docs:
        for mdl in d.get("models", []) or []:
            c = mdl.get("config", {})
            tables[mdl["name"]] = ".".join(x for x in (c.get("database"), c.get("schema"), c.get("alias", mdl["name"])) if x)
    measures = {}
    for _, d in docs:
        for sm in d.get("semantic_models", []) or []:
            ref = re.search(r"ref\('([^']+)'\)", sm.get("model", ""))
            tbl = tables.get(ref.group(1), ref.group(1)) if ref else ""
            for ms in sm.get("measures", []):
                measures[ms["name"]] = {**ms, "_model": sm["name"], "_table": tbl,
                                        "_grain": (sm.get("defaults") or {}).get("agg_time_dimension", "")}

    def msql(name):
        ms = measures.get(name, {})
        return DBT_AGG.get(ms.get("agg", "sum"), "{x}").format(x=ms.get("expr", name))

    out = []
    for f, d in docs:
        text = f.read_text()
        for met in d.get("metrics", []) or []:
            tp = met.get("type_params", {})
            if met.get("type") == "ratio":
                num, den = tp.get("numerator"), tp.get("denominator")
                num, den = (num.get("name") if isinstance(num, dict) else num), (den.get("name") if isinstance(den, dict) else den)
                sql, deps, base = f"SAFE_DIVIDE({msql(num)}, {msql(den)})", [num, den], measures.get(num, {})
            else:
                ms = tp.get("measure")
                ms = ms.get("name") if isinstance(ms, dict) else ms
                sql, deps, base = msql(ms), [ms], measures.get(ms, {})
            m = re.search(rf"^\s*- name: {re.escape(met['name'])}\s*$", text, re.M)
            line = text.count("\n", 0, m.start()) + 1 if m else 0
            # raw block: from the metric line to the next "- name:" at the same indent
            code = ""
            if m:
                ind = len(m.group(0)) - len(m.group(0).lstrip())
                rest = text[m.start():].splitlines()
                blk = [rest[0]]
                for l in rest[1:]:
                    if l.strip() and (len(l) - len(l.lstrip())) <= ind:
                        break
                    blk.append(l)
                code = "\n".join(x[ind:] for x in blk).rstrip()
            out.append({
                "id": f"dbt.{met['name']}",
                "tool": "dbt",
                "name": met["name"],
                "label": met.get("label", met["name"]),
                "description": met.get("description", ""),
                "type": met.get("type", "simple"),
                "expression": sql,
                "resolved_sql": sql,
                "filters": [met["filter"]] if met.get("filter") else [],
                "format": "",
                "container": base.get("_model", ""),
                "exposed_in": ["dbt Semantic Layer"],
                "source_table": base.get("_table", ""),
                "depends_on": deps,
                "hidden": False,
                "tags": [t for t in [(met.get("meta") or {}).get("tier")] if t],
                "folder": "",
                "owner": (met.get("meta") or {}).get("owner", ""),
                "time_grain": base.get("_grain", ""),
                "file": str(f.relative_to(repo)),
                "line": line,
                "code": code,
                "commit": git_info(f),
            })
    return out


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--looker", type=Path)
    ap.add_argument("--powerbi", type=Path)
    ap.add_argument("--dbt", type=Path)
    ap.add_argument("--out", type=Path, default=Path("metrics.json"))
    a = ap.parse_args()

    defs, repos = [], []
    for tool, path, fn in (("Looker", a.looker, extract_looker), ("Power BI", a.powerbi, extract_powerbi), ("dbt", a.dbt, extract_dbt)):
        if not path:
            continue
        found = fn(path)
        defs += found
        repos.append({"tool": tool, "repo": path.name, "definitions": len(found),
                      "files": len({d["file"] for d in found})})
        print(f"{tool:9} {path.name:22} {len(found):4} definitions in {repos[-1]['files']} files")

    a.out.write_text(json.dumps({"generated": dt.datetime.now().isoformat(timespec="seconds"),
                                 "repos": repos, "definitions": defs}, indent=2))
    print(f"wrote {len(defs)} definitions to {a.out}")


if __name__ == "__main__":
    main()
