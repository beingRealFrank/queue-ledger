"""Build per-state planned-project pages (EIA-860M only) and rewrite docs/sitemap.xml.

Run after collector/site.py:  python collector/pages.py <root>
Reads data/latest/eia860m.csv, data/status.json and (if present) data/changes/all_changes.csv.
Writes docs/state/<ST>.html, docs/state/<ST>.csv, docs/state/index.html and docs/sitemap.xml
(index + every state page + any docs/changes/*.html). Standard library only.
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import json
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
DATA = os.path.join(ROOT, "data")
DOCS = os.path.join(ROOT, "docs")
SITE = "https://beingrealfrank.github.io/queue-ledger/"
REPO = "https://github.com/beingRealFrank/queue-ledger"
APIFY = "https://apify.com/civic_data_feeds/us-power-plant-pipeline"
e = html.escape
PRO = "https://buy.polar.sh/polar_cl_0K2xh3J5SBkT0QZWAqdI9GJVWJxKOrJbly1cy3l2DLY"

STATES = {
    "AK": "Alaska", "AL": "Alabama", "AR": "Arkansas", "AZ": "Arizona", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DC": "District of Columbia", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "IA": "Iowa", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "MA": "Massachusetts", "MD": "Maryland", "ME": "Maine",
    "MI": "Michigan", "MN": "Minnesota", "MO": "Missouri", "MS": "Mississippi", "MT": "Montana",
    "NC": "North Carolina", "ND": "North Dakota", "NE": "Nebraska", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NV": "Nevada", "NY": "New York", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VA": "Virginia", "VT": "Vermont", "WA": "Washington",
    "WI": "Wisconsin", "WV": "West Virginia", "WY": "Wyoming",
}
STATUS_LABEL = {"P": "Planned, approvals not started", "L": "Approvals pending", "T": "Approvals received",
                "U": "Under construction (50% or less)", "V": "Under construction (over 50%)",
                "TS": "Construction complete, not yet operating", "OT": "Other"}

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from person import looks_like_person  # noqa: E402


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def mw(r):
    try:
        return float(r.get("mw") or 0)
    except ValueError:
        return 0.0


def fmt_mw(x):
    return f"{x:,.0f}" if x >= 10 else f"{x:,.1f}"


def code(r):
    m = re.match(r"^\((\w+)\)", r.get("status", ""))
    return m.group(1) if m else ""


status = json.load(open(os.path.join(DATA, "status.json")))
today = status["date"]
eia_url = status["sources"].get("eia860m", {}).get("url", "")
m = re.search(r"/([a-z]+)_generator(\d{4})\.xlsx", eia_url)
release = f"{m.group(1).capitalize()} {m.group(2)}" if m else today
rows = [r for r in read(os.path.join(DATA, "latest", "eia860m.csv")) if r["record_type"] == "planned"]
for r in rows:
    if looks_like_person(r["developer"]):
        r["developer"] = ""
changes = [c for c in read(os.path.join(DATA, "changes", "all_changes.csv")) if c["iso"] == "EIA-860M"]
by_state = defaultdict(list)
for r in rows:
    if r["state"] in STATES:
        by_state[r["state"]].append(r)
_last_chg = max((c["date"] for c in changes), default=today)
chg_state = defaultdict(list)
for c in changes:
    chg_state[c["state"]].append(c)

CSS = """
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;max-width:1100px;margin:0 auto;padding:24px;color:#1b1f23}
h1{margin:0 0 4px;font-size:26px} h2{margin-top:30px;border-bottom:1px solid #ddd;padding-bottom:4px}
.sub{color:#555;margin:0 0 18px} table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border-bottom:1px solid #eee;padding:5px 6px;text-align:left;vertical-align:top} th{background:#f6f8fa;cursor:pointer}
td.n,th.n{text-align:right} .muted{color:#666;font-size:13px} a{color:#0550ae}
.tiles{display:flex;gap:12px;flex-wrap:wrap} .tile{border:1px solid #ddd;border-radius:8px;padding:8px 14px}
.tile b{display:block;font-size:20px}
"""
SORT_JS = """<script>
document.querySelectorAll('table.sort th').forEach(function(th,i){th.addEventListener('click',function(){
var t=th.closest('table'),b=t.tBodies[0],rs=Array.prototype.slice.call(b.rows),d=th.dataset.d=th.dataset.d==='1'?'-1':'1';
rs.sort(function(a,c){var x=a.cells[i].dataset.v||a.cells[i].textContent,y=c.cells[i].dataset.v||c.cells[i].textContent,
nx=parseFloat(x),ny=parseFloat(y);if(!isNaN(nx)&&!isNaN(ny))return(nx-ny)*d;return x.localeCompare(y)*d;});
rs.forEach(function(r){b.appendChild(r);});});});
</script>"""
FOOT = (f'<p class=muted style="margin-top:36px">Source: U.S. Energy Information Administration, Preliminary Monthly Electric '
        f'Generator Inventory (Form EIA-860M), {e(release)} release; public domain. Preliminary data, so check the raw file in the '
        f'<a href="{REPO}">archive</a> before relying on a row. Not affiliated with or endorsed by EIA. '
        f'Back to <a href="{SITE}">Queue Ledger</a>. Query the same data from code: '
        f'<a href="{APIFY}">US Power Plant Pipeline on Apify</a>. '
        f'Want release-by-release change digests, slip tracking and every 100 MW+ project in a private repo rebuilt daily? '
        f'<a href="{PRO}">Queue Ledger Pro, $19/month</a>.</p>')


def page(title, desc, body, ld, path):
    doc = (f"<!doctype html><html lang=en><head><meta charset=utf-8>"
           f'<meta name=viewport content="width=device-width,initial-scale=1"><title>{e(title)}</title>'
           f'<meta name=description content="{e(desc)}"><link rel=canonical href="{SITE}{path}">'
           f"<style>{CSS}</style>"
           f'<script async src="{SITE}gc.js"></script>'
           f'<script type="application/ld+json">{json.dumps(ld).replace("</", "<\\/")}</script></head>'
           f"<body>{body}{FOOT}{SORT_JS}</body></html>")
    full = os.path.join(DOCS, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as f:
        f.write(doc)


CSV_FIELDS = ["queue_id", "project_name", "developer", "technology", "fuel", "mw", "state", "county",
              "status", "proposed_cod", "latitude", "longitude"]
urls = [""]
index_rows = []
os.makedirs(os.path.join(DOCS, "state"), exist_ok=True)
for st in sorted(by_state):
    name = STATES[st]
    rs = sorted(by_state[st], key=mw, reverse=True)
    total = sum(mw(r) for r in rs)
    tech = Counter()
    techn = Counter()
    for r in rs:
        tech[r["technology"]] += mw(r)
        techn[r["technology"]] += 1
    codes = Counter(code(r) for r in rs)
    with open(os.path.join(DOCS, "state", f"{st}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rs)
    tiles = "".join(f"<div class=tile>{e(t)}<b>{fmt_mw(v)} MW</b><span class=muted>{techn[t]} projects</span></div>"
                    for t, v in tech.most_common(6))
    status_li = "".join(f"<li>{e(STATUS_LABEL.get(c, c))} ({e(c)}): {n}</li>" for c, n in sorted(codes.items()))
    trs = "".join(
        f"<tr><td>{e(r['project_name'])}</td><td>{e(r['developer'])}</td><td>{e(r['technology'])}</td>"
        f"<td class=n data-v=\"{mw(r)}\">{fmt_mw(mw(r))}</td><td>{e(r['county'])}</td>"
        f"<td>{e(STATUS_LABEL.get(code(r), r['status']))}</td><td>{e(r['proposed_cod'])}</td></tr>" for r in rs)
    sc = sorted(chg_state.get(st, []), key=lambda c: c["date"], reverse=True)
    if sc:
        chg = ("<h2>Changes since the previous release</h2><table><tr><th>Date</th><th>Plant</th><th>Change</th></tr>" + "".join(
            f"<tr><td>{e(c['date'])}</td><td>{e(c['project_name'])}</td><td>"
            f"{e('new project' if c['event'] == 'new' else c['field'] + ': ' + c['old'] + ' to ' + c['new'] if c['event'] == 'changed' else 'dropped from the report')}"
            f"</td></tr>" for c in sc[:200]) + "</table>")
    else:
        chg = (f"<h2>Changes since the previous release</h2><p class=muted>No changes in the {_last_chg} release. "
               "Queue Ledger started capturing EIA-860M in November 2026.</p>")
    body = (f"<h1>Planned power plants in {e(name)}</h1>"
            f"<p class=sub>{len(rs):,} planned projects, {fmt_mw(total)} MW, from the EIA-860M {e(release)} release. "
            f"<a href=\"{st}.csv\">Download CSV</a> · <a href=\"./\">All states</a></p>"
            f"<div class=tiles>{tiles}</div><h2>Where they are in the process</h2><ul>{status_li}</ul>"
            f"<h2>All planned projects</h2><table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th>"
            f"<th class=n>MW</th><th>County</th><th>Status</th><th>Planned operation</th></tr>{trs}</table>{chg}")
    ld = {"@context": "https://schema.org", "@type": "Dataset",
          "name": f"Planned power plants in {name} (EIA-860M, {release})",
          "description": f"Every planned US generator of 1 MW or more in {name} from EIA Form EIA-860M, with owner, "
                         f"technology, capacity, county, status and planned operating month.",
          "url": f"{SITE}state/{st}.html", "license": "https://creativecommons.org/publicdomain/zero/1.0/",
          "creator": {"@type": "Person", "name": "Frank Gilroy"},
          "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/",
          "temporalCoverage": f"{today[:4]}/..", "spatialCoverage": {"@type": "Place", "name": f"{name}, United States"},
          "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{SITE}state/{st}.csv"}]}
    page(f"Planned power plants in {name} (EIA-860M, {release})",
         f"{len(rs)} planned power plants in {name}, {fmt_mw(total)} MW: owner, technology, county, status and planned "
         f"operating month from EIA-860M.", body, ld, f"state/{st}.html")
    urls.append(f"state/{st}.html")
    index_rows.append((st, name, len(rs), total, tech.most_common(1)[0][0] if tech else ""))

irs = "".join(f"<tr><td><a href=\"{st}.html\">{e(n)}</a></td><td class=n data-v=\"{c}\">{c:,}</td>"
              f"<td class=n data-v=\"{t}\">{fmt_mw(t)}</td><td>{e(top)}</td></tr>"
              for st, n, c, t, top in sorted(index_rows, key=lambda x: -x[3]))
ibody = (f"<h1>Planned power plants by state</h1><p class=sub>{sum(x[2] for x in index_rows):,} planned US generators, "
         f"{fmt_mw(sum(x[3] for x in index_rows))} MW, EIA-860M {e(release)} release. Each state page has a project table, "
         f"a CSV download and the change history.</p><table class=sort><tr><th>State</th><th class=n>Projects</th>"
         f"<th class=n>MW</th><th>Largest technology (MW)</th></tr>{irs}</table>")
ild = {"@context": "https://schema.org", "@type": "Dataset", "name": f"Planned US power plants by state (EIA-860M, {release})",
       "description": "Planned US generators of 1 MW or more by state, from EIA Form EIA-860M.",
       "url": f"{SITE}state/", "license": "https://creativecommons.org/publicdomain/zero/1.0/",
       "creator": {"@type": "Person", "name": "Frank Gilroy"}, "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/",
       "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv",
                         "contentUrl": "https://raw.githubusercontent.com/beingRealFrank/queue-ledger/main/data/latest/eia860m.csv"}]}
page(f"Planned power plants by state (EIA-860M, {release})", "Planned US power plants by state: projects, MW and technology from EIA-860M.",
     ibody, ild, "state/index.html")
urls.insert(1, "state/")

# Per-technology pages (solar, batteries, gas, wind, ...) for long-tail searches.
def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


by_tech = defaultdict(list)
for r in rows:
    if r["technology"] and r["state"] in STATES:
        by_tech[r["technology"]].append(r)
os.makedirs(os.path.join(DOCS, "technology"), exist_ok=True)
tech_index = []
for tn, rs in sorted(by_tech.items()):
    if len(rs) < 5:
        continue
    sl = slug(tn)
    rs = sorted(rs, key=mw, reverse=True)
    total = sum(mw(r) for r in rs)
    sm_mw, sm_n = Counter(), Counter()
    for r in rs:
        sm_mw[r["state"]] += mw(r)
        sm_n[r["state"]] += 1
    with open(os.path.join(DOCS, "technology", f"{sl}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rs)
    srows = "".join(f"<tr><td><a href=\"../state/{s}.html\">{e(STATES[s])}</a></td><td class=n data-v=\"{sm_n[s]}\">{sm_n[s]:,}</td>"
                    f"<td class=n data-v=\"{v}\">{fmt_mw(v)}</td></tr>" for s, v in sm_mw.most_common())
    trs = "".join(
        f"<tr><td>{e(r['project_name'])}</td><td>{e(r['developer'])}</td><td>{e(STATES[r['state']])}</td>"
        f"<td>{e(r['county'])}</td><td class=n data-v=\"{mw(r)}\">{fmt_mw(mw(r))}</td>"
        f"<td>{e(STATUS_LABEL.get(code(r), r['status']))}</td><td>{e(r['proposed_cod'])}</td></tr>" for r in rs)
    body = (f"<h1>Planned {e(tn)} projects in the US</h1>"
            f"<p class=sub>{len(rs):,} planned projects, {fmt_mw(total)} MW, in {len(sm_mw)} states, from the EIA-860M "
            f"{e(release)} release. <a href=\"{sl}.csv\">Download CSV</a> · <a href=\"./\">All technologies</a></p>"
            f"<h2>By state</h2><table class=sort><tr><th>State</th><th class=n>Projects</th><th class=n>MW</th></tr>{srows}</table>"
            f"<h2>All projects</h2><table class=sort><tr><th>Project</th><th>Owner</th><th>State</th><th>County</th>"
            f"<th class=n>MW</th><th>Status</th><th>Planned operation</th></tr>{trs}</table>")
    ld = {"@context": "https://schema.org", "@type": "Dataset",
          "name": f"Planned US {tn} projects (EIA-860M, {release})",
          "description": f"Every planned US {tn} generator of 1 MW or more from EIA Form EIA-860M, with owner, state, "
                         f"county, capacity, status and planned operating month.",
          "url": f"{SITE}technology/{sl}.html", "license": "https://creativecommons.org/publicdomain/zero/1.0/",
          "creator": {"@type": "Person", "name": "Frank Gilroy"},
          "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/",
          "spatialCoverage": {"@type": "Place", "name": "United States"},
          "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{SITE}technology/{sl}.csv"}]}
    page(f"Planned {tn} projects in the US (EIA-860M, {release})",
         f"{len(rs)} planned US {tn} projects, {fmt_mw(total)} MW, by state, with owner, county, status and planned "
         f"operating month from EIA-860M.", body, ld, f"technology/{sl}.html")
    urls.append(f"technology/{sl}.html")
    tech_index.append((sl, tn, len(rs), total, len(sm_mw)))
trows = "".join(f"<tr><td><a href=\"{sl}.html\">{e(tn)}</a></td><td class=n data-v=\"{c}\">{c:,}</td>"
                f"<td class=n data-v=\"{t}\">{fmt_mw(t)}</td><td class=n>{ns}</td></tr>"
                for sl, tn, c, t, ns in sorted(tech_index, key=lambda x: -x[3]))
tbody = (f"<h1>Planned US power plants by technology</h1><p class=sub>EIA-860M {e(release)} release. Solar, battery storage, "
         f"gas, wind, hydro and more, each with a state breakdown, project table and CSV.</p>"
         f"<table class=sort><tr><th>Technology</th><th class=n>Projects</th><th class=n>MW</th><th class=n>States</th></tr>{trows}</table>")
tld = {"@context": "https://schema.org", "@type": "Dataset", "name": f"Planned US power plants by technology (EIA-860M, {release})",
       "description": "Planned US generators of 1 MW or more by technology, from EIA Form EIA-860M.",
       "url": f"{SITE}technology/", "license": "https://creativecommons.org/publicdomain/zero/1.0/",
       "creator": {"@type": "Person", "name": "Frank Gilroy"}, "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/"}
page(f"Planned US power plants by technology (EIA-860M, {release})",
     "Planned US power plants by technology: solar, batteries, gas, wind and more, with MW by state.", tbody, tld, "technology/index.html")
urls.insert(2, "technology/")

# State x technology pages, a largest-projects page and a findings page (all EIA-860M only).
def cod_year(r):
    m2 = re.search(r"(20\d\d)", r.get("proposed_cod", ""))
    return m2.group(1) if m2 else ""


st_tech = defaultdict(list)
for r in rows:
    if r["technology"] and r["state"] in STATES:
        st_tech[(r["state"], r["technology"])].append(r)
combo = 0
for (s, tn), rs in sorted(st_tech.items()):
    if len(rs) < 8:
        continue
    sl = slug(tn) + "-" + s.lower()
    rs = sorted(rs, key=mw, reverse=True)
    total = sum(mw(r) for r in rs)
    yrs = Counter()
    for r in rs:
        yrs[cod_year(r) or "unknown"] += mw(r)
    yli = "".join(f"<li>{e(y)}: {fmt_mw(v)} MW</li>" for y, v in sorted(yrs.items()))
    trs = "".join(
        f"<tr><td>{e(r['project_name'])}</td><td>{e(r['developer'])}</td><td>{e(r['county'])}</td>"
        f"<td class=n data-v=\"{mw(r)}\">{fmt_mw(mw(r))}</td><td>{e(STATUS_LABEL.get(code(r), r['status']))}</td>"
        f"<td>{e(r['proposed_cod'])}</td></tr>" for r in rs)
    name = STATES[s]
    body = (f"<h1>Planned {e(tn)} projects in {e(name)}</h1>"
            f"<p class=sub>{len(rs):,} planned projects, {fmt_mw(total)} MW, from the EIA-860M {e(release)} release. "
            f"See also: <a href=\"../state/{s}.html\">all planned plants in {e(name)}</a> · "
            f"<a href=\"{slug(tn)}.html\">{e(tn)} across the US</a></p>"
            f"<h2>Planned MW by operating year</h2><ul>{yli}</ul>"
            f"<h2>All projects</h2><table class=sort><tr><th>Project</th><th>Owner</th><th>County</th><th class=n>MW</th>"
            f"<th>Status</th><th>Planned operation</th></tr>{trs}</table>")
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": f"Planned {tn} projects in {name} (EIA-860M, {release})",
          "description": f"Every planned {tn} generator of 1 MW or more in {name} from EIA Form EIA-860M.",
          "url": f"{SITE}technology/{sl}.html", "license": "https://creativecommons.org/publicdomain/zero/1.0/",
          "creator": {"@type": "Person", "name": "Frank Gilroy"}, "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/",
          "spatialCoverage": {"@type": "Place", "name": f"{name}, United States"}}
    page(f"Planned {tn} projects in {name} (EIA-860M, {release})",
         f"{len(rs)} planned {tn} projects in {name}, {fmt_mw(total)} MW: owner, county, status and planned operating month.",
         body, ld, f"technology/{sl}.html")
    urls.append(f"technology/{sl}.html")
    combo += 1

big = sorted(rows, key=mw, reverse=True)[:100]
btrs = "".join(
    f"<tr><td>{e(r['project_name'])}</td><td>{e(r['developer'])}</td><td>{e(r['technology'])}</td><td>{e(STATES.get(r['state'], r['state']))}</td>"
    f"<td class=n data-v=\"{mw(r)}\">{fmt_mw(mw(r))}</td><td>{e(STATUS_LABEL.get(code(r), r['status']))}</td><td>{e(r['proposed_cod'])}</td></tr>"
    for r in big)
bbody = (f"<h1>The 100 largest planned US power plants</h1><p class=sub>By nameplate MW, EIA-860M {e(release)} release. "
         f"<a href=\"technology/\">By technology</a> · <a href=\"state/\">By state</a></p>"
         f"<table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th><th>State</th><th class=n>MW</th><th>Status</th>"
         f"<th>Planned operation</th></tr>{btrs}</table>")
bld = {"@context": "https://schema.org", "@type": "Dataset", "name": f"The 100 largest planned US power plants (EIA-860M, {release})",
       "description": "The largest planned US generators by capacity from EIA Form EIA-860M.", "url": f"{SITE}largest.html",
       "license": "https://creativecommons.org/publicdomain/zero/1.0/", "creator": {"@type": "Person", "name": "Frank Gilroy"},
       "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/"}
page(f"The 100 largest planned US power plants (EIA-860M, {release})",
     "The 100 largest planned US power plants by MW with owner, technology, state, status and planned operating month.",
     bbody, bld, "largest.html")
urls.append("largest.html")

tot = sum(mw(r) for r in rows)
tm = Counter()
for r in rows:
    tm[r["technology"] or "Unspecified"] += mw(r)
sm2 = Counter()
for r in rows:
    sm2[r["state"]] += mw(r)
yrs2 = Counter()
for r in rows:
    yrs2[cod_year(r) or "unknown"] += mw(r)
uc = sum(1 for r in rows if code(r) in ("U", "V", "TS"))
li_t = "".join(f"<li>{e(t)}: {fmt_mw(v)} MW ({v / tot * 100:.0f}%)</li>" for t, v in tm.most_common(6))
li_s = "".join(f"<li><a href=\"state/{s}.html\">{e(STATES.get(s, s))}</a>: {fmt_mw(v)} MW</li>" for s, v in sm2.most_common(8))
li_y = "".join(f"<li>{e(y)}: {fmt_mw(v)} MW</li>" for y, v in sorted(yrs2.items()))
fbody = (f"<h1>What is in the US power-plant pipeline: EIA-860M, {e(release)}</h1>"
         f"<p class=sub>{len(rows):,} planned generators of 1 MW or more, {fmt_mw(tot)} MW in total; {uc:,} are already under "
         f"construction or built and awaiting operation. Every number below is computed from the published file.</p>"
         f"<h2>By technology</h2><ul>{li_t}</ul><h2>Top states by planned MW</h2><ul>{li_s}</ul>"
         f"<h2>By planned operating year</h2><ul>{li_y}</ul>"
         f"<p>Details: <a href=\"technology/\">by technology</a>, <a href=\"state/\">by state</a>, "
         f"<a href=\"largest.html\">the 100 largest</a>, <a href=\"changes/\">monthly change reports</a>, <a href=\"delayed.html\">delayed projects</a>, <a href=\"county/\">top counties</a>, <a href=\"online/\">expected online by month</a>, <a href=\"eia-860m-status-codes.html\">status codes explained</a>. Queue Ledger keeps every monthly release, so the next report will show "
         f"what slipped, what was canceled and what is new.</p>")
fld = {"@context": "https://schema.org", "@type": "Article", "headline": f"What is in the US power-plant pipeline: EIA-860M, {release}",
       "author": {"@type": "Person", "name": "Frank Gilroy"}, "datePublished": today, "mainEntityOfPage": f"{SITE}findings.html"}
page(f"What is in the US power-plant pipeline: EIA-860M, {release}",
     f"{len(rows):,} planned US generators, {fmt_mw(tot)} MW: breakdown by technology, state and planned operating year.",
     fbody, fld, "findings.html")
urls.append("findings.html")
print("extra pages:", combo, "state-technology + largest + findings")

# Monthly EIA-860M change report from data/changes/<date>.csv (days with EIA events).
import csv as _csv, glob as _glob
os.makedirs(os.path.join(DOCS, "changes"), exist_ok=True)
_idx = []
_tl = []
def _ym(d):
    return d[:7]
for fp in sorted(_glob.glob(os.path.join(DATA, "changes", "20??-??-??.csv"))):
    day = os.path.basename(fp)[:-4]
    ev = [x for x in _csv.DictReader(open(fp)) if x["iso"] == "EIA-860M"]
    if not ev:
        continue
    new = [x for x in ev if x["event"] == "new"]
    rem = [x for x in ev if x["event"] == "removed_from_report"]
    ch = [x for x in ev if x["event"] == "changed"]
    def fm(x):
        try: return float(x["mw"] or 0)
        except ValueError: return 0.0
    def sd(f): return [x for x in ch if x["field"] == f]
    slip = [x for x in sd("proposed_cod") if x["old"] and x["new"] and x["new"] > x["old"]]
    pull = [x for x in sd("proposed_cod") if x["old"] and x["new"] and x["new"] < x["old"]]
    bys = {}
    for x in new:
        b = bys.setdefault(x["state"], [0, 0.0]); b[0] += 1; b[1] += fm(x)
    srows = "".join(f"<tr><td><a href=\"{day}-{s_}.html\">{e(STATES.get(s_, s_))}</a></td><td class=n>{c}</td><td class=n data-v=\"{m_}\">{fmt_mw(m_)}</td></tr>"
                    for s_, (c, m_) in sorted(bys.items(), key=lambda kv: -kv[1][1]))
    trs = "".join(f"<tr><td>{e(x['project_name'])}</td><td>{e(x['developer'])}</td><td>{e(x['technology'])}</td><td>{e(STATES.get(x['state'], x['state']))}</td><td class=n data-v=\"{fm(x)}\">{fmt_mw(fm(x))}</td><td>{e(x['proposed_cod'])}</td></tr>"
                  for x in sorted(new, key=fm, reverse=True)[:25])
    rtrs = "".join(f"<tr><td>{e(x['project_name'])}</td><td>{e(x['developer'])}</td><td>{e(x['technology'])}</td><td>{e(STATES.get(x['state'], x['state']))}</td><td class=n>{fmt_mw(fm(x))}</td></tr>"
                   for x in sorted(rem, key=fm, reverse=True)[:25])
    st = sd("status")
    techlinks = ' · '.join(f'<a href="{day}-tech-{slug(t_)}.html">{e(t_)}</a>' for t_ in sorted({x['technology'] for x in new + rem + slip if x['technology']}) if len([y for y in new + rem + slip if y['technology'] == t_]) >= 3)
    title = f"New US power projects in the EIA-860M queue, {day}: {len(new)} added, {len(rem)} dropped"
    body = (f"<h1>What changed in the US power-plant pipeline, {e(day)}</h1>"
            f"<p class=sub>Diff of the two latest EIA Form EIA-860M files archived by Queue Ledger. "
            f"<a href=\"../findings.html\">Pipeline overview</a> · <a href=\"../largest.html\">100 largest</a></p>"
            f"<div class=tiles><div class=tile><b>{len(new)}</b>new projects, {fmt_mw(sum(fm(x) for x in new))} MW</div>"
            f"<div class=tile><b>{len(rem)}</b>dropped from the report</div>"
            f"<div class=tile><b>{len(slip)}</b>operating dates pushed later</div>"
            f"<div class=tile><b>{len(pull)}</b>operating dates pulled earlier</div>"
            f"<div class=tile><b>{len(st)}</b>status changes</div></div>"
            f"<h2>By technology</h2><p>{techlinks}</p><h2>New projects by state</h2><table class=sort><tr><th>State</th><th class=n>Projects</th><th class=n>MW</th></tr>{srows}</table>"
            f"<h2>Largest new projects</h2><table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th><th>State</th><th class=n>MW</th><th>Planned operation</th></tr>{trs}</table>"
            f"<h2>Dropped from the report</h2><p class=muted>Absent from the newer file: canceled, withdrawn, or moved to operating.</p>"
            f"<table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th><th>State</th><th class=n>MW</th></tr>{rtrs}</table>"
            f"<p class=muted>Source: <a href=\"https://www.eia.gov/electricity/data/eia860m/\">EIA-860M</a>, public domain. Event rows: "
            f"<a href=\"https://github.com/beingRealFrank/queue-ledger/blob/main/data/changes/{day}.csv\">data/changes/{day}.csv</a>.</p>")
    page(title, f"{len(new)} new US power projects ({fmt_mw(sum(fm(x) for x in new))} MW) entered EIA-860M, {len(rem)} dropped, {len(slip)} delayed. By state.",
         body, {"@context": "https://schema.org", "@type": "Article", "headline": title, "author": {"@type": "Person", "name": "Frank Gilroy"},
                "datePublished": day, "mainEntityOfPage": f"{SITE}changes/{day}.html"}, f"changes/{day}.html")
    for st_ in sorted({x["state"] for x in new + rem if x["state"]}):
        sn = [x for x in new if x["state"] == st_]; sr = [x for x in rem if x["state"] == st_]
        sl_ = [x for x in slip if x["state"] == st_]; sname = STATES.get(st_, st_)
        def _row(x): return f"<tr><td>{e(x['project_name'])}</td><td>{e(x['developer'])}</td><td>{e(x['technology'])}</td><td>{e(x['county'])}</td><td class=n data-v=\"{fm(x)}\">{fmt_mw(fm(x))}</td><td>{e(x['proposed_cod'])}</td></tr>"
        hdr = "<tr><th>Project</th><th>Owner</th><th>Technology</th><th>County</th><th class=n>MW</th><th>Planned operation</th></tr>"
        t2 = f"New power projects in {sname}, EIA-860M {day}: {len(sn)} added, {len(sr)} dropped"
        b2 = (f"<h1>{e(sname)}: what changed in the planned power-plant pipeline, {e(day)}</h1>"
              f"<p class=sub>{len(sn)} new projects ({fmt_mw(sum(fm(x) for x in sn))} MW), {len(sr)} dropped, {len(sl_)} operating dates pushed later. "
              f"<a href=\"{day}.html\">All states</a> · <a href=\"../state/{st_}.html\">All planned projects in {e(sname)}</a></p>"
              + (f"<h2>New</h2><table class=sort>{hdr}{''.join(_row(x) for x in sorted(sn, key=fm, reverse=True))}</table>" if sn else "")
              + (f"<h2>Dropped from the report</h2><table class=sort>{hdr}{''.join(_row(x) for x in sorted(sr, key=fm, reverse=True))}</table>" if sr else "")
              + f"<p class=muted>Source: <a href=\"https://www.eia.gov/electricity/data/eia860m/\">EIA-860M</a>, public domain.</p>")
        page(t2, f"{len(sn)} new and {len(sr)} dropped planned power projects in {sname} in the {day} EIA-860M update, with owner, county, MW.", b2,
             {"@context": "https://schema.org", "@type": "Article", "headline": t2, "author": {"@type": "Person", "name": "Frank Gilroy"}, "datePublished": day,
              "mainEntityOfPage": f"{SITE}changes/{day}-{st_}.html"}, f"changes/{day}-{st_}.html")
        urls.append(f"changes/{day}-{st_}.html")
    for tn_ in sorted({x["technology"] for x in new + rem + slip if x["technology"]}):
        tn_new = [x for x in new if x["technology"] == tn_]; tn_rem = [x for x in rem if x["technology"] == tn_]
        tn_slip = [x for x in slip if x["technology"] == tn_]
        if len(tn_new) + len(tn_rem) + len(tn_slip) < 3:
            continue
        tsl = slug(tn_)
        def _r3(x): return f"<tr><td>{e(x['project_name'])}</td><td>{e(x['developer'])}</td><td>{e(STATES.get(x['state'], x['state']))}</td><td class=n data-v=\"{fm(x)}\">{fmt_mw(fm(x))}</td><td>{e(x['proposed_cod'])}</td></tr>"
        h3 = "<tr><th>Project</th><th>Owner</th><th>State</th><th class=n>MW</th><th>Planned operation</th></tr>"
        t3 = f"Planned {tn_} projects, EIA-860M {day}: {len(tn_new)} added, {len(tn_rem)} dropped, {len(tn_slip)} delayed"
        sl3 = "".join(f"<tr><td>{e(x['project_name'])}</td><td>{e(STATES.get(x['state'], x['state']))}</td><td>{e(x['old'])}</td><td>{e(x['new'])}</td><td class=n>{fmt_mw(fm(x))}</td></tr>" for x in sorted(tn_slip, key=fm, reverse=True)[:40])
        b3 = (f"<h1>Planned {e(tn_)} projects: what changed, {e(day)}</h1><p class=sub>{len(tn_new)} added ({fmt_mw(sum(fm(x) for x in tn_new))} MW), "
              f"{len(tn_rem)} dropped, {len(tn_slip)} with a later planned operating month. <a href=\"{day}.html\">All technologies</a> · <a href=\"../technology/\">Planned {e(tn_)} by state</a></p>"
              + (f"<h2>Added</h2><table class=sort>{h3}{''.join(_r3(x) for x in sorted(tn_new, key=fm, reverse=True))}</table>" if tn_new else "")
              + (f"<h2>Dropped from the report</h2><table class=sort>{h3}{''.join(_r3(x) for x in sorted(tn_rem, key=fm, reverse=True))}</table>" if tn_rem else "")
              + (f"<h2>Delayed (largest 40)</h2><table class=sort><tr><th>Project</th><th>State</th><th>Was</th><th>Now</th><th class=n>MW</th></tr>{sl3}</table>" if tn_slip else "")
              + f"<p class=muted>Source: <a href=\"https://www.eia.gov/electricity/data/eia860m/\">EIA-860M</a>, public domain.</p>")
        page(t3, f"{len(tn_new)} new, {len(tn_rem)} dropped and {len(tn_slip)} delayed planned {tn_} projects in the {day} EIA-860M update, by owner and state.", b3,
             {"@context": "https://schema.org", "@type": "Article", "headline": t3, "author": {"@type": "Person", "name": "Frank Gilroy"}, "datePublished": day,
              "mainEntityOfPage": f"{SITE}changes/{day}-tech-{tsl}.html"}, f"changes/{day}-tech-{tsl}.html")
        _tl.append((tn_, f"{day}-tech-{tsl}.html"))
    _idx.append((day, len(new), len(rem), sum(fm(x) for x in new)))
if _idx:
    lis = "".join(f"<li><a href=\"{d}.html\">{d}</a>: {n} new ({fmt_mw(m_)} MW), {r_} dropped</li>" for d, n, r_, m_ in reversed(_idx))
    page("EIA-860M monthly change reports", "Monthly diffs of the US planned power-plant pipeline.",
         f"<h1>EIA-860M monthly change reports</h1><ul>{lis}</ul>", {"@context": "https://schema.org", "@type": "CollectionPage", "name": "EIA-860M monthly change reports"}, "changes/index.html")

# G9: per-state RSS feeds of EIA-860M change events, linked from each state page.
import datetime
from xml.sax.saxutils import escape as _x
for st_ in sorted(by_state):
    evs = sorted(chg_state.get(st_, []), key=lambda c: c["date"], reverse=True)[:100]
    sname = STATES.get(st_, st_)
    def _d(c):
        if c["event"] == "new": return "new project"
        if c["event"] == "changed": return f"{c['field']}: {c['old']} to {c['new']}"
        return "dropped from the report"
    items = "".join(f"<item><title>{_x(sname)}: {_x(c['project_name'] or c['queue_id'])} ({_x(_d(c))})</title><link>{SITE}state/{st_}.html</link>"
                    f"<guid isPermaLink=\"false\">{_x(c['date'] + '-' + c['queue_id'] + '-' + c['event'] + '-' + c['field'])}</guid>"
                    f"<pubDate>{datetime.datetime.strptime(c['date'], '%Y-%m-%d').strftime('%a, %d %b %Y 14:00:00 +0000')}</pubDate>"
                    f"<description>{_x(c['technology'])} {_x(c['mw'])} MW, {_x(c['county'])} County. {_x(_d(c))}.</description></item>" for c in evs)
    with open(os.path.join(DOCS, "state", f"{st_}.xml"), "w") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Planned power projects in {_x(sname)}: changes (EIA-860M)</title>'
                f'<link>{SITE}state/{st_}.html</link><description>New, changed and dropped planned generators in {_x(sname)} from EIA-860M, archived by Queue Ledger.</description>{items}</channel></rss>')
    hp = os.path.join(DOCS, "state", f"{st_}.html")
    h = open(hp).read()
    if "application/rss+xml" not in h:
        h = h.replace("</head>", f'<link rel="alternate" type="application/rss+xml" title="{_x(sname)} changes" href="{SITE}state/{st_}.xml"></head>', 1)
        h = h.replace("</h1>", f'</h1><p class=muted><a href="{SITE}state/{st_}.xml">RSS feed of changes in {_x(sname)}</a></p>', 1)
        open(hp, "w").write(h)

# County pages for the 150 counties with the most planned MW.
_cty = defaultdict(list)
for r in rows:
    if r["state"] in STATES and r["county"]:
        _cty[(r["state"], r["county"])].append(r)
_top_c = sorted(_cty.items(), key=lambda kv: -sum(mw(r) for r in kv[1]))[:150]
_clinks = []
for (st_, cn_), rs in _top_c:
    cs = f"{st_.lower()}-{slug(cn_)}"
    tot_ = sum(mw(r) for r in rs); sname = STATES.get(st_, st_)
    ttl = f"Planned power plants in {cn_} County, {sname}: {len(rs)} projects, {fmt_mw(tot_)} MW (EIA-860M)"
    trs_ = "".join(f"<tr><td>{e(r['project_name'])}</td><td>{e(r['developer'])}</td><td>{e(r['technology'])}</td><td class=n data-v=\"{mw(r)}\">{fmt_mw(mw(r))}</td>"
                   f"<td>{e(STATUS_LABEL.get(code(r), r['status']))}</td><td>{e(r['proposed_cod'])}</td></tr>" for r in sorted(rs, key=mw, reverse=True))
    page(ttl, f"{len(rs)} planned power projects in {cn_} County, {sname}, {fmt_mw(tot_)} MW: owner, technology, status and planned operating month.",
         f"<h1>Planned power plants in {e(cn_)} County, {e(sname)}</h1><p class=sub>{len(rs)} projects, {fmt_mw(tot_)} MW, EIA-860M {e(release)} release. "
         f"<a href=\"../state/{st_}.html\">All of {e(sname)}</a> · <a href=\"index.html\">Top counties</a></p>"
         f"<table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th><th class=n>MW</th><th>Status</th><th>Planned operation</th></tr>{trs_}</table>",
         {"@context": "https://schema.org", "@type": "Dataset", "name": ttl, "description": f"Planned generators in {cn_} County, {sname}, from EIA Form EIA-860M.",
          "url": f"{SITE}county/{cs}.html", "license": "https://creativecommons.org/publicdomain/zero/1.0/", "creator": {"@type": "Person", "name": "Frank Gilroy"},
          "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/"}, f"county/{cs}.html")
    urls.append(f"county/{cs}.html")
    _clinks.append(f"<li><a href=\"{cs}.html\">{e(cn_)} County, {e(sname)}</a>: {len(rs)} projects, {fmt_mw(tot_)} MW</li>")
page("Counties with the most planned US power capacity (EIA-860M)", "The 150 US counties with the most planned generator capacity, linked to project lists.",
     f"<h1>Counties with the most planned power capacity</h1><ul>{''.join(_clinks)}</ul>",
     {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Counties with the most planned power capacity"}, "county/index.html")
urls.append("county/")

# B2: "Expected online in <Month YYYY>" pages for the next 12 months of planned operating dates.
_mon = ["January","February","March","April","May","June","July","August","September","October","November","December"]
_on = defaultdict(list)
for r in rows:
    m_ = re.match(r"(20\d\d)-(\d\d)", r.get("proposed_cod", "") or "")
    if m_ and r["state"] in STATES:
        _on[m_.group(0)].append(r)
_cur = dt.date.today().replace(day=1)
_olinks = []
for _i in range(12):
    _y, _m0 = divmod(_cur.month - 1 + _i, 12)
    ym = f"{_cur.year + _y}-{_m0 + 1:02d}"; mname = f"{_mon[_m0]} {_cur.year + _y}"
    rs = sorted(_on.get(ym, []), key=mw, reverse=True)
    if not rs:
        continue
    tot_ = sum(mw(r) for r in rs)
    _bt = defaultdict(float)
    for r in rs: _bt[r["technology"] or "Other"] += mw(r)
    tli = "".join(f"<li>{e(t_)}: {fmt_mw(v_)} MW</li>" for t_, v_ in sorted(_bt.items(), key=lambda kv: -kv[1]))
    ttl = f"US power plants planned to come online in {mname}: {len(rs)} projects, {fmt_mw(tot_)} MW (EIA-860M)"
    trs_ = "".join(f"<tr><td>{e(r['project_name'])}</td><td>{e(r['developer'])}</td><td>{e(r['technology'])}</td><td>{e(STATES.get(r['state'], r['state']))}</td>"
                   f"<td class=n data-v=\"{mw(r)}\">{fmt_mw(mw(r))}</td><td>{e(STATUS_LABEL.get(code(r), r['status']))}</td></tr>" for r in rs[:300])
    more = f"<p class=muted>Largest 300 of {len(rs)} shown. Full data in the CSV downloads.</p>" if len(rs) > 300 else ""
    page(ttl, f"{len(rs)} US generators with a planned operating month of {mname}, {fmt_mw(tot_)} MW, by owner, technology and state.",
         f"<h1>Power plants expected online in {e(mname)}</h1><p class=sub>{len(rs)} projects, {fmt_mw(tot_)} MW with a planned operating month of {e(mname)} in the EIA-860M {e(release)} release. "
         f"Planned dates often slip: see <a href=\"../delayed.html\">delayed projects</a>. <a href=\"index.html\">Next 12 months</a></p>"
         f"<h2>By technology</h2><ul>{tli}</ul><table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th><th>State</th><th class=n>MW</th><th>Status</th></tr>{trs_}</table>{more}",
         {"@context": "https://schema.org", "@type": "Dataset", "name": ttl, "description": f"US generators planned to begin operating in {mname}, from EIA Form EIA-860M.",
          "url": f"{SITE}online/{ym}.html", "license": "https://creativecommons.org/publicdomain/zero/1.0/", "creator": {"@type": "Person", "name": "Frank Gilroy"},
          "isBasedOn": "https://www.eia.gov/electricity/data/eia860m/"}, f"online/{ym}.html")
    urls.append(f"online/{ym}.html")
    _olinks.append(f"<li><a href=\"{ym}.html\">{e(mname)}</a>: {len(rs)} projects, {fmt_mw(tot_)} MW</li>")
if _olinks:
    page("US power plants expected online in the next 12 months (EIA-860M)", "Planned US generator operating dates by month for the next 12 months, with MW totals.",
         f"<h1>Power plants expected online, next 12 months</h1><ul>{''.join(_olinks)}</ul>",
         {"@context": "https://schema.org", "@type": "CollectionPage", "name": "US power plants expected online by month"}, "online/index.html")
    urls.append("online/")

# Query-shaped pages: delayed projects by state (latest EIA diff) and the EIA-860M status-code FAQ.
if _idx:
    _day = _idx[-1][0]
    _ev = [x for x in _csv.DictReader(open(os.path.join(DATA, "changes", f"{_day}.csv"))) if x["iso"] == "EIA-860M" and x["event"] == "changed" and x["field"] == "proposed_cod" and x["old"] and x["new"] and x["new"] > x["old"]]
    def _mo(a, b):
        try: return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])
        except ValueError: return 0
    def _fm(x):
        try: return float(x["mw"] or 0)
        except ValueError: return 0.0
    _bs = {}
    for x in _ev:
        b = _bs.setdefault(x["state"], [0, 0.0, 0]); b[0] += 1; b[1] += _fm(x); b[2] += _mo(x["old"], x["new"])
    _rows = "".join(f"<tr><td>{(f'<a href=\"changes/{_day}-{s_}.html\">' + e(STATES.get(s_, s_)) + '</a>') if os.path.exists(os.path.join(DOCS, 'changes', f'{_day}-{s_}.html')) else e(STATES.get(s_, s_))}</td><td class=n>{c}</td><td class=n data-v=\"{m_}\">{fmt_mw(m_)}</td><td class=n data-v=\"{mo/c:.2f}\">{mo/c:.1f}</td></tr>"
                    for s_, (c, m_, mo) in sorted(_bs.items(), key=lambda kv: -kv[1][1]))
    _top = "".join(f"<tr><td>{e(x['project_name'])}</td><td>{e(x['developer'])}</td><td>{e(x['technology'])}</td><td>{e(STATES.get(x['state'], x['state']))}</td><td class=n data-v=\"{_fm(x)}\">{fmt_mw(_fm(x))}</td><td>{e(x['old'])}</td><td>{e(x['new'])}</td></tr>"
                   for x in sorted(_ev, key=_fm, reverse=True)[:50])
    _t = f"Delayed US power projects by state: {len(_ev)} planned operating dates pushed later (EIA-860M, {_day})"
    _b = (f"<h1>Which planned US power projects were delayed?</h1><p class=sub>{len(_ev)} generators had their planned operating month moved later in the {e(_day)} EIA-860M update, "
          f"{fmt_mw(sum(_fm(x) for x in _ev))} MW in total. Diff of the two latest files. <a href=\"changes/{_day}.html\">Full change report</a></p>"
          f"<h2>By state</h2><table class=sort><tr><th>State</th><th class=n>Delayed projects</th><th class=n>MW</th><th class=n>Avg months later</th></tr>{_rows}</table>"
          f"<h2>Largest delayed projects</h2><table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th><th>State</th><th class=n>MW</th><th>Was</th><th>Now</th></tr>{_top}</table>")
    page(_t, f"{len(_ev)} planned US power projects slipped in the latest EIA-860M update. Delays by state, with the largest projects, owner and old and new operating month.", _b,
         {"@context": "https://schema.org", "@type": "Article", "headline": _t, "author": {"@type": "Person", "name": "Frank Gilroy"}, "datePublished": _day, "mainEntityOfPage": f"{SITE}delayed.html"}, "delayed.html")
    urls.append("delayed.html")
    # B3: per-state delayed-project pages.
    _bst = defaultdict(list)
    for x in _ev: _bst[x["state"]].append(x)
    _slinks = []
    for s_, xs in sorted(_bst.items()):
        if s_ not in STATES: continue
        sn_ = STATES[s_]; xs = sorted(xs, key=_fm, reverse=True)
        tm_ = sum(_fm(x) for x in xs); avg_ = sum(_mo(x["old"], x["new"]) for x in xs) / len(xs)
        tt_ = f"Delayed power projects in {sn_}: {len(xs)} planned operating dates pushed later (EIA-860M, {_day})"
        rws_ = "".join(f"<tr><td>{e(x['project_name'])}</td><td>{e(x['developer'])}</td><td>{e(x['technology'])}</td><td>{e(x['county'])}</td><td class=n data-v=\"{_fm(x)}\">{fmt_mw(_fm(x))}</td><td>{e(x['old'])}</td><td>{e(x['new'])}</td></tr>" for x in xs)
        page(tt_, f"{len(xs)} planned power projects in {sn_} had their operating month moved later in the {_day} EIA-860M update, {fmt_mw(tm_)} MW, avg {avg_:.1f} months.",
             f"<h1>Delayed power projects in {e(sn_)}</h1><p class=sub>{len(xs)} generators, {fmt_mw(tm_)} MW, average {avg_:.1f} months later, in the {e(_day)} EIA-860M update. "
             f"<a href=\"../state/{s_}.html\">All planned plants in {e(sn_)}</a> · <a href=\"../delayed.html\">All states</a></p>"
             f"<table class=sort><tr><th>Project</th><th>Owner</th><th>Technology</th><th>County</th><th class=n>MW</th><th>Was</th><th>Now</th></tr>{rws_}</table>",
             {"@context": "https://schema.org", "@type": "Article", "headline": tt_, "author": {"@type": "Person", "name": "Frank Gilroy"}, "datePublished": _day}, f"delayed/{s_}.html")
        urls.append(f"delayed/{s_}.html"); _slinks.append(s_)
    if _slinks:
        h_ = open(os.path.join(DOCS, "delayed.html")).read()
        for s_ in _slinks:
            _l = f' <a href="delayed/{s_}.html">(all {len(_bst[s_])})</a>'
            if _l not in h_:
                for _pat in (f'>{e(STATES[s_])}</a></td>', f'<td>{e(STATES[s_])}</td>'):
                    if _pat in h_:
                        h_ = h_.replace(_pat, _pat[:-5] + _l + '</td>', 1); break
        open(os.path.join(DOCS, "delayed.html"), "w").write(h_)
_cnt = Counter(code(r) for r in rows)
_faq = [(c, STATUS_LABEL.get(c, c), _cnt.get(c, 0)) for c in STATUS_LABEL]
_fl = "".join(f"<h2>({e(c)}) {e(l)}</h2><p>{n:,} planned generators currently carry this status code in the latest EIA-860M file.</p>" for c, l, n in _faq)
_ft = "EIA-860M status codes explained: what P, L, T, U, V, TS and OT mean"
page(_ft, "What each EIA-860M planned-generator status code means, with the current count of US generators in each.",
     f"<h1>{e(_ft)}</h1><p class=sub>Form EIA-860M lists planned generators with a two-letter status. Counts are from the {e(release)} file. "
     f"See <a href=\"findings.html\">the pipeline overview</a> and <a href=\"delayed.html\">delayed projects</a>.</p>{_fl}",
     {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": f"What does EIA-860M status {c} mean?", "acceptedAnswer": {"@type": "Answer", "text": f"{l}. {n} planned generators currently have this code."}} for c, l, n in _faq]},
     "eia-860m-status-codes.html")
urls.append("eia-860m-status-codes.html")

# Sitemap: index, state pages, and any monthly change pages already built.
for fn in sorted(os.listdir(os.path.join(DOCS, "changes"))) if os.path.isdir(os.path.join(DOCS, "changes")) else []:
    if fn.endswith(".html"):
        u_ = f"changes/{fn}" if fn != "index.html" else "changes/"
        if u_ not in urls: urls.append(u_)
sm = "\n" + "\n".join(f"<url><loc>{SITE}{u}</loc><lastmod>{today}</lastmod></url>" for u in urls) + "\n"
with open(os.path.join(DOCS, "sitemap.xml"), "w") as f:
    f.write(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
print(f"state pages: {len(index_rows)}, sitemap urls: {len(urls)}, planned rows: {len(rows)}")
