"""Static render of a puzzle card (SVG, and PNG when rsvg-convert is installed).

The web client draws the map itself from the card's data. This image is for
places that can only show a picture: link previews, the iOS app, the admin
calendar. It deliberately carries no title - that is the puzzle.
"""

from __future__ import annotations

import shutil
import subprocess
from html import escape
from pathlib import Path

from . import basemap

PAPER, INK, MUTED, NO_DATA = "#f3eee3", "#1d2733", "#6b7480", "#ddd6c7"
FONT = "'Helvetica Neue', Helvetica, Arial, sans-serif"
WIDTH = 1200
PAD = 28
LEGEND_H = 78


def _ink_for(hex_color: str) -> str:
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return INK if lum > 0.42 else "#ffffff"


def svg(card: dict) -> str:
    m = card["map"]
    base = basemap.load(m["basemap"])
    _, _, vw, vh = base["viewBox"]
    k = (WIDTH - 2 * PAD) / vw
    map_h = vh * k
    height = round(map_h + 2 * PAD + LEGEND_H)
    colors = m["palette"]["light"]
    stroke_w = 0.9 if m["labelMode"] == "all" else 0.35

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" font-family="{FONT}">',
        '<defs><pattern id="nodata" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="6" height="6" fill="{NO_DATA}"/><line x1="0" y1="0" x2="0" y2="6" stroke="#b9b09d" stroke-width="1.6"/></pattern></defs>',
        f'<rect width="{WIDTH}" height="{height}" fill="{PAPER}"/>',
        f'<g transform="translate({PAD},{PAD}) scale({k:.5f})">',
    ]
    if base.get("sphere"):
        out.append(f'<path d="{base["sphere"]}" fill="#e9e3d5"/>')
        out.append(f'<path d="{base["graticule"]}" fill="none" stroke="#cfc7b6" stroke-width="0.4"/>')

    labels, leaders = [], []
    for region in base["regions"]:
        entry = m["regions"].get(region["id"])
        fill = colors[entry["c"]] if entry else "url(#nodata)"
        out.append(
            f'<path d="{region["d"]}" fill="{fill}" stroke="{PAPER}" stroke-width="{stroke_w}" stroke-linejoin="round"/>'
        )
        if not entry or m["labelMode"] != "all":
            continue
        cx, cy = region["c"]
        callout = region.get("callout")
        if callout and (entry["s"] == 0 or region["r"] < basemap.US_CALLOUT_MIN_R):
            lx, ly = callout
            if lx - cx > 40:  # offshore column: draw a leader back to the state
                leaders.append(f'<line x1="{cx}" y1="{cy}" x2="{lx - 4}" y2="{ly - 4}" stroke="{MUTED}" stroke-width="0.7"/>')
                leaders.append(f'<circle cx="{cx}" cy="{cy}" r="1.6" fill="{INK}"/>')
            labels.append(
                f'<text x="{lx}" y="{ly}" font-size="12.5" fill="{INK}">'
                f'<tspan fill="{MUTED}" font-size="10">{region.get("abbr", "")}</tspan>'
                f'<tspan dx="4" font-weight="700">{escape(entry["l"])}</tspan></text>'
            )
        elif entry["s"]:
            labels.append(
                f'<text x="{cx}" y="{cy + entry["s"] * 0.35:.1f}" font-size="{entry["s"]}" font-weight="700" '
                f'text-anchor="middle" fill="{_ink_for(fill)}">{escape(entry["l"])}</text>'
            )
    out.extend(leaders)
    out.extend(labels)
    out.append("</g>")

    # Legend: one swatch per class with the break values between them.
    n = len(colors)
    sw, sh = 86, 16
    x0 = (WIDTH - n * sw) / 2
    y0 = map_h + 2 * PAD + 12
    for i, color in enumerate(colors):
        out.append(f'<rect x="{x0 + i * sw:.1f}" y="{y0:.1f}" width="{sw - 2}" height="{sh}" rx="2" fill="{color}"/>')
    for i, label in enumerate(m["breakLabels"]):
        out.append(
            f'<text x="{x0 + (i + 1) * sw - 1:.1f}" y="{y0 + sh + 18:.1f}" font-size="14" text-anchor="middle" fill="{INK}">{escape(label)}</text>'
        )
    if m["missing"]:
        nx = x0 + n * sw + 26
        out.append(f'<rect x="{nx:.1f}" y="{y0:.1f}" width="24" height="{sh}" rx="2" fill="url(#nodata)"/>')
        out.append(f'<text x="{nx + 32:.1f}" y="{y0 + 13:.1f}" font-size="13" fill="{MUTED}">no data</text>')
    out.append(
        f'<text x="{PAD}" y="{height - 16}" font-size="13" fill="{MUTED}" letter-spacing="1.5">CAN YOU GUESS THE MAP?</text>'
    )
    out.append("</svg>")
    return "".join(out)


def write(card: dict, out_dir: Path) -> tuple[Path, Path | None]:
    """Write <dataset>.svg and, if possible, <dataset>.png. Returns both paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / f"{card['datasetId']}.svg"
    svg_path.write_text(svg(card))
    converter = shutil.which("rsvg-convert")
    if not converter:
        return svg_path, None
    png_path = svg_path.with_suffix(".png")
    subprocess.run([converter, "-w", str(WIDTH), "-o", str(png_path), str(svg_path)], check=True)
    return svg_path, png_path
