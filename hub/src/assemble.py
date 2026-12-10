"""Assemble hub/index.html (loads data.js) and a single self-contained HTML with the data inlined."""
import sys
from pathlib import Path
src = Path(__file__).parent
hub = src.parent
base = Path(sys.argv[1]).read_text()   # Option A base CSS
head = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>Metrics Hub</title>\n<meta name="claude:search" content="A metrics catalogue proof of concept that treats business metrics such as Net revenue as the core record and links each to the LookML, Power BI DAX and dbt definitions that calculate it. Users browse metrics, compare definitions side by side, trace lineage to tables and dashboards, and map unowned measures. Green and black console layout with light and dark themes.">\n'
        '<script>try{document.documentElement.dataset.theme=localStorage.getItem("mh-theme")||"light"}catch(e){document.documentElement.dataset.theme="light"}</script>\n'
        '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
        '<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">\n'
        '<style>' + base + (src / "extra.css").read_text() + '</style></head>\n')
body = (src / "body.html").read_text()
(hub / "index.html").write_text(head + body.replace("<!--DATA-->", '<script src="data.js"></script>'))
data = (hub / "data.js").read_text().replace("</", "<\\/")
(hub.parent / "metrics-hub-real-metrics.html").write_text(head + body.replace("<!--DATA-->", "<script>\n" + data + "</script>"))
print("ok")
