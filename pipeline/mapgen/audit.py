"""One page showing every seeded puzzle with everything needed to check it:
the map, the answer, the source and period, hints, accepted phrasings,
related terms, nudges and the extremes the clue should agree with."""

from __future__ import annotations

import json
from html import escape

from . import basemap, build, publish

CSS = """
body{font:15px/1.45 -apple-system,'Helvetica Neue',Arial,sans-serif;margin:0;background:#f3eee3;color:#1b2530}
header{padding:28px 32px 8px}h1{margin:0 0 6px;font-size:26px}header p{margin:0;color:#5b6570;max-width:70ch}
main{display:grid;gap:22px;padding:20px 32px 60px}
article{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:24px;background:#faf6ee;border:1px solid #cfc6b3;padding:18px}
img{width:100%;height:auto;border:1px solid #ddd5c3}h2{margin:0 0 2px;font-size:21px}
.meta{font:12px ui-monospace,Menlo,monospace;color:#6b7480;margin-bottom:12px}
h3{font:600 11px ui-monospace,Menlo,monospace;letter-spacing:.12em;text-transform:uppercase;color:#6b7480;margin:14px 0 5px}
ul{margin:0;padding-left:18px}.chips{display:flex;flex-wrap:wrap;gap:5px}
.chips span{padding:2px 8px;border-radius:999px;background:#e4ecdf;font-size:13px}.chips.rel span{background:#f1e4d3}
a{color:#b53a20}.warn{color:#b53a20;font-weight:600}
@media(max-width:900px){article{grid-template-columns:1fr}}
"""


def page() -> str:
    seed = publish.SEED_DIR / "puzzles"
    out = [
        "<!doctype html><meta charset=utf-8><title>Puzzle audit</title>",
        f"<style>{CSS}</style>",
        "<header><h1>Puzzle audit</h1><p>Every seeded puzzle, in play order. Check that the answer matches the "
        "source series, that the clue agrees with the listed extremes, and that every green phrasing deserves to "
        "count as correct while no orange one does.</p></header><main>",
    ]
    docs = [json.loads(p.read_text()) for p in sorted(seed.glob("*.json")) if p.name != "index.json"]
    names = {bid: {r["id"]: r["name"] for r in basemap.load(bid)["regions"]} for bid in basemap.BUILDERS}
    for doc in docs:
        regions = doc["map"]["regions"]
        label = names[doc["map"]["basemap"]]
        ranked = sorted(regions, key=lambda k: regions[k]["v"])
        fmt = lambda ids: ", ".join(f"{escape(label[i])} {escape(regions[i]['l'])}" for i in ids)  # noqa: E731
        prov = doc.get("provenance", {})
        image = (seed / "images" / f"{doc['id']}.png").resolve().as_uri()
        missing = doc["map"]["missing"]
        out.append(
            f"<article><div><img loading=lazy src='{image}' alt=''></div><div>"
            f"<h2>{escape(doc['answer'])}</h2>"
            f"<div class=meta>{doc['id']} · {escape(doc['datasetId'])} · {len(regions)} places"
            + (f" · <span class=warn>{missing} without data</span>" if missing else "")
            + "</div>"
            f"<div>{escape(doc['sourceText'])} · period {escape(str(prov.get('period', '?')))}"
            f"{' (' + escape(prov['periodNote']) + ')' if prov.get('periodNote') else ''} · "
            f"<a href='{escape(doc['sourceUrl'])}'>source page</a></div>"
            f"<div class=meta>series: {escape(str(prov.get('series') or prov.get('seriesId', '')))} · retrieved {escape(str(prov.get('retrieved', '')))}</div>"
            f"<h3>Highest</h3>{fmt(ranked[-4:][::-1])}<h3>Lowest</h3>{fmt(ranked[:4])}"
            "<h3>Hints, in order (each costs a guess)</h3><ul>" + "".join(f"<li>{escape(h)}</li>" for h in doc["hints"]) + "</ul>"
            "<h3>Counts as correct</h3><div class=chips>" + "".join(f"<span>{escape(v['text'])}</span>" for v in doc["answerVariants"]) + "</div>"
            "<h3>Wrong but warm</h3><div class='chips rel'>" + "".join(f"<span>{escape(t)}</span>" for t in doc.get("relatedTerms") or []) + "</div>"
            "<h3>Nudges</h3><ul>"
            + "".join(f"<li>{escape(g['hint'])} <span class=meta>on: {escape(', '.join(g['triggerWords']))}</span></li>" for g in doc.get("guidedHints") or [])
            + "</ul></div></article>"
        )
    out.append("</main>")
    return "".join(out)


def write() -> str:
    build.BUILD_DIR.mkdir(parents=True, exist_ok=True)
    path = build.BUILD_DIR / "audit.html"
    path.write_text(page())
    return str(path)
