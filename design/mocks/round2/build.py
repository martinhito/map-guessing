#!/usr/bin/env python3
"""Build the round-two mocks: three takes on "the day's map colours become the
interface" (idea B) built from chunky sticker-like parts (option D).

    .venv/bin/python design/mocks/round2/build.py

Every template in src/ is rendered for several real puzzles and states, so
each take can be judged on a US map, a world map, a different palette, dark
mode, and a solved game. Templates share one set of generated markup (map,
key, guess rows) and differ only in their CSS and page structure.
"""

import json
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from mapgen import scale  # noqa: E402

STEPS = ["Cold", "Cool", "Warm", "Hot", "Burning", "Correct"]

# (file suffix, puzzle id, dark?, guesses as (text, step 1-6, nudge))
VARIANTS = [
    ("us", "2026-12-10", False, [
        ("volcano eruptions", 1, None),
        ("overweight", 5, "Right scale. Think of the clinical category, not just extra weight."),
        ("diabetes rate", 3, None),
    ]),
    ("world", "2026-12-11", False, [
        ("population", 1, None),
        ("military size", 4, "Right sector. Count the money, not the people or hardware."),
        ("government spending", 3, None),
    ]),
    ("iris", "2026-12-28", False, [
        ("poverty rate", 3, None),
        ("health insurance", 5, "Right topic. Are these the people who have it, or who do not?"),
    ]),
    ("dark", "2026-12-10", True, [
        ("volcano eruptions", 1, None),
        ("overweight", 5, "Right scale. Think of the clinical category, not just extra weight."),
        ("diabetes rate", 3, None),
    ]),
    ("solved", "2026-12-10", False, [
        ("volcano eruptions", 1, None),
        ("overweight", 5, "Right scale. Think of the clinical category, not just extra weight."),
        ("diabetes rate", 3, None),
        ("obesity rate", 6, None),
    ]),
]


def ink(hex_color: str) -> str:
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return "#1f1b2e" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.42 else "#ffffff"


def css_vars(doc: dict, dark: bool) -> str:
    mode = "dark" if dark else "light"
    ui = scale.ramp(doc["map"]["palette"]["name"], 6, mode)
    classes = doc["map"]["palette"][mode]
    out = []
    for i, color in enumerate(ui):
        out.append(f"--s{i}:{color};--sk{i}:{ink(color)}")
    for i, color in enumerate(classes):
        out.append(f"--c{i}:{color};--k{i}:{ink(color)}")
    return ";".join(out)


def map_svg(doc: dict) -> str:
    base = json.loads((ROOT / "frontend/public/basemaps" / f"{doc['map']['basemap']}.json").read_text())
    regions = doc["map"]["regions"]
    _, _, w, h = base["viewBox"]
    shapes, labels = [], []
    for reg in base["regions"]:
        entry = regions.get(reg["id"])
        shapes.append(f'<path class="r {"c%d" % entry["c"] if entry else "nodata"}" d="{reg["d"]}"/>')
        if not entry or doc["map"]["labelMode"] != "all":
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
    sphere = f'<path class="sphere" d="{base["sphere"]}"/><path class="grat" d="{base["graticule"]}"/>' if base.get("sphere") else ""
    kind = "world" if base.get("sphere") else "us"
    return (
        f'<svg class="map {kind}" viewBox="0 0 {w} {h}" role="img" aria-label="Map">{sphere}'
        f'<g class="land">{"".join(shapes)}</g><g class="labels">{"".join(labels)}</g></svg>'
    )


def key_html(doc: dict) -> str:
    labels = doc["map"]["breakLabels"]
    last = len(labels)
    blocks = []
    for i in range(last + 1):
        top = f"&lt; {labels[0]}" if i == 0 else f"{labels[last - 1]} +" if i == last else labels[i - 1]
        sub = "lowest" if i == 0 else "highest" if i == last else f"to {labels[i]}"
        blocks.append(f'<span class="kb c{i}"><b>{top}</b><em>{sub}</em></span>')
    return f'<div class="key">{"".join(blocks)}</div>'


def rows_html(guesses: list, total: int = 6) -> str:
    out = []
    for n, (text, step, nudge) in enumerate(guesses, 1):
        ramp = "".join(f'<i class="s{i}{" on" if i == step - 1 else ""}"></i>' for i in range(6))
        note = f'<p class="nudge">{escape(nudge)}</p>' if nudge else ""
        out.append(
            f'<li class="row st{step}"><span class="n">{n}</span><div class="main"><b class="g">{escape(text)}</b>{note}</div>'
            f'<div class="heat"><span class="lab">{STEPS[step - 1]} <small>{step}/6</small></span><span class="ramp">{ramp}</span></div></li>'
        )
    solved = bool(guesses) and guesses[-1][1] == 6
    if not solved:
        for n in range(len(guesses) + 1, total + 1):
            out.append(f'<li class="row empty"><span class="n">{n}</span></li>')
    return "".join(out)


def render(template: str, puzzle_id: str, dark: bool, guesses: list) -> str:
    doc = json.loads((ROOT / "backend/app/seed/puzzles" / f"{puzzle_id}.json").read_text())
    index = sorted(p.stem for p in (ROOT / "backend/app/seed/puzzles").glob("2*.json")).index(puzzle_id) + 1
    solved = guesses[-1][1] == 6
    left = 6 - len(guesses)
    title = (
        f'<span class="answer">{escape(doc["answer"])}</span>'
        if solved
        else '<span class="unknown"><i class="s1">?</i><i class="s3">?</i><i class="s5">?</i></span>'
    )
    fills = {
        "/*VARS*/": css_vars(doc, dark),
        "<!--MAP-->": map_svg(doc),
        "<!--KEY-->": key_html(doc),
        "<!--ROWS-->": rows_html(guesses),
        "{{THEME}}": "dark" if dark else "light",
        "{{STATE}}": "solved" if solved else "playing",
        "{{NO}}": f"{index:03d}",
        "{{DATE}}": f"{puzzle_id[8:]} Dec 2026",
        "{{GEO}}": "United States · by state" if doc["map"]["basemap"] == "us-states" else "World · by country",
        "{{TITLE}}": title,
        "{{PROMPT}}": f"Solved in {len(guesses)}. New map tomorrow." if solved else "What is it showing? You get six tries.",
        "{{PIPS}}": "".join(f'<i class="{"on" if i < left else ""}"></i>' for i in range(6)),
        "{{SOURCE}}": escape(doc["sourceText"]) if solved else "",
    }
    for key, value in fills.items():
        template = template.replace(key, value)
    return template


def main() -> None:
    body = (HERE / "src" / "_body.html").read_text()
    for src in sorted((HERE / "src").glob("h*.html")):
        template = src.read_text().replace("<!--BODY-->", body)
        for suffix, puzzle_id, dark, guesses in VARIANTS:
            out = HERE / f"{src.stem}-{suffix}.html"
            out.write_text(render(template, puzzle_id, dark, guesses))
        print(f"{src.stem}: {len(VARIANTS)} variants")


if __name__ == "__main__":
    main()
