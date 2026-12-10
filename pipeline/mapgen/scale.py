"""Classification, colour ramps and number formatting for choropleths."""

from __future__ import annotations

import math

# --------------------------------------------------------------------------- #
# Colour: single-hue sequential ramps generated in OKLCH
# --------------------------------------------------------------------------- #

# name -> (hue at the light end, hue at the dark end). A small hue drift keeps
# the steps distinguishable without turning the ramp into a rainbow.
RAMPS = {
    "tide": (200, 255),     # sea blue
    "moss": (125, 165),     # green
    "ember": (75, 28),      # amber to brick
    "plum": (340, 300),     # rose to violet
    "lagoon": (165, 215),   # teal
    "clay": (60, 20),       # sand to terracotta
    "iris": (265, 290),     # periwinkle to indigo
}

# The lightest class must stay clear of the paper, the darkest clear of the ink.
_LIGHT = {"l": (0.93, 0.36), "c": (0.045, 0.125)}
# Dark mode keeps the same direction as light: darker always means more. The
# steps are lifted so the darkest class still stands clear of the night surface.
_DARK = {"l": (0.95, 0.47), "c": (0.05, 0.135)}


def _oklch_to_hex(l: float, c: float, h: float) -> str:
    a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
    l_ = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )

    def encode(u: float) -> int:
        u = max(0.0, min(1.0, u))
        u = 12.92 * u if u <= 0.0031308 else 1.055 * u ** (1 / 2.4) - 0.055
        return round(max(0.0, min(1.0, u)) * 255)

    return "#" + "".join(f"{encode(u):02x}" for u in rgb)


def ramp(name: str, steps: int, mode: str = "light") -> list[str]:
    h0, h1 = RAMPS[name]
    spec = _LIGHT if mode == "light" else _DARK
    out = []
    for i in range(steps):
        t = i / (steps - 1) if steps > 1 else 0
        lightness = spec["l"][0] + (spec["l"][1] - spec["l"][0]) * t
        # chroma peaks in the middle of the ramp, where the gamut is widest
        chroma = spec["c"][0] + (spec["c"][1] - spec["c"][0]) * math.sin(math.pi * (0.15 + 0.7 * t))
        hue = h0 + (h1 - h0) * t
        out.append(_oklch_to_hex(lightness, chroma, hue))
    return out


# --------------------------------------------------------------------------- #
# Classification
# --------------------------------------------------------------------------- #

def _nice_unit(span: float) -> float:
    if span <= 0:
        return 1.0
    raw = span / 40
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def breaks(values: list[float], classes: int = 6, min_unit: float = 0.0) -> list[float]:
    """Quantile class breaks snapped to round numbers.

    Quantiles keep skewed series (GDP, density) readable; snapping keeps the
    legend legible. Returns at most ``classes - 1`` strictly increasing breaks.
    """
    vals = sorted(values)
    if len(vals) < 2 or vals[0] == vals[-1]:
        return []
    # Snap relative to the spread of the middle of the distribution so a few
    # extreme values don't flatten every break to the same round number.
    lo, hi = vals[int(len(vals) * 0.05)], vals[int(len(vals) * 0.95) - 1]
    # Never snap finer than the labels can show, or two breaks would read the same.
    unit = max(_nice_unit((hi - lo) or (vals[-1] - vals[0])), min_unit)
    out: list[float] = []
    for k in range(1, classes):
        pos = k * (len(vals) - 1) / classes
        i = int(pos)
        q = vals[i] + (vals[min(i + 1, len(vals) - 1)] - vals[i]) * (pos - i)
        snapped = round(round(q / unit) * unit, 10)
        if vals[0] < snapped <= vals[-1] and (not out or snapped > out[-1]):
            out.append(snapped)
    return out


def classify(value: float, brks: list[float]) -> int:
    """Index of the class ``value`` falls in (breaks are lower bounds)."""
    cls = 0
    for b in brks:
        if value >= b:
            cls += 1
    return cls


# --------------------------------------------------------------------------- #
# Number formatting
# --------------------------------------------------------------------------- #

def format_value(value: float, fmt: dict) -> str:
    """fmt keys: prefix, suffix, decimals, compact (k / M / B), sign"""
    prefix, suffix = fmt.get("prefix", ""), fmt.get("suffix", "")
    decimals = int(fmt.get("decimals", 0))
    sign = "+" if fmt.get("sign") and value > 0 else ""
    magnitude = abs(value)
    scale_suffix = ""
    if fmt.get("compact"):
        for limit, letter in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
            if magnitude >= limit:
                value, scale_suffix = value / limit, letter
                break
        if scale_suffix:
            # three significant figures: 72.3k, 1.25M, 104k
            whole = len(str(int(abs(value))))
            decimals = max(0, min(2, 3 - whole))
        text = f"{abs(value):,.{decimals}f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
    else:
        text = f"{abs(value):,.{decimals}f}"
    minus = "−" if value < 0 and float(text.replace(",", "")) != 0 else ""
    return f"{minus}{sign}{prefix}{text}{scale_suffix}{suffix}"
