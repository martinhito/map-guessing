#!/usr/bin/env python3
"""Build the design mocks: inject one real puzzle's map into each template.

    .venv/bin/python design/mocks/build.py

Templates live in src/ and carry a <!--MAP--> marker. The map is plain SVG
with classes (r c0..c5 for regions, lb k0..k5 for labels), so each mock
colours and letters it with its own CSS.
"""

import json
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PUZZLE = "2026-12-10"  # adult obesity rate, US states


def map_svg() -> str:
    doc = json.loads((ROOT / "backend/app/seed/puzzles" / f"{PUZZLE}.json").read_text())
    base = json.loads((ROOT / "frontend/public/basemaps/us-states.json").read_text())
    regions = doc["map"]["regions"]
    shapes, labels = [], []
    for reg in base["regions"]:
        entry = regions.get(reg["id"])
        cls = f"r c{entry['c']}" if entry else "r nodata"
        shapes.append(f'<path class="{cls}" d="{reg["d"]}"/>')
        if not entry:
            continue
        cx, cy = reg["c"]
        size = entry.get("s", 0)
        if reg.get("callout") and (size == 0 or reg["r"] < 13):
            lx, ly = reg["callout"]
            if lx - cx > 40:
                labels.append(f'<line class="leader" x1="{cx}" y1="{cy}" x2="{lx - 4}" y2="{ly - 4}"/>')
            labels.append(f'<text class="callout" x="{lx}" y="{ly}"><tspan class="abbr">{reg["abbr"]}</tspan><tspan dx="4">{escape(entry["l"])}</tspan></text>')
        elif size:
            labels.append(f'<text class="lb k{entry["c"]}" x="{cx}" y="{cy + size * 0.35:.1f}" font-size="{size}">{escape(entry["l"])}</text>')
    return f'<svg class="map" viewBox="0 0 1000 610" role="img" aria-label="Map"><g class="land">{"".join(shapes)}</g><g class="labels">{"".join(labels)}</g></svg>'


def main() -> None:
    svg = map_svg()
    for src in sorted((HERE / "src").glob("*.html")):
        out = HERE / src.name
        out.write_text(src.read_text().replace("<!--MAP-->", svg))
        print(f"{out.relative_to(ROOT)}  {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
