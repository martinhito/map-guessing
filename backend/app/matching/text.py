"""Text normalisation for guess matching: lowercase, strip filler, stem lightly."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz.distance import OSA

# Multi-word spellings collapsed to one token before splitting.
PHRASES = [
    (r"\bper (cap\w+|person|head|resident|inhabitant)\b", " percapita "),
    (r"\bgross domestic product\b", " gdp "),
    (r"\bcarbon dioxide\b", " co2 "),
    (r"\bunited states( of america)?\b|\bu\.s\.a?\.?", " "),
    (r"\bkm2\b|\bsq\.? ?(km|mi|miles?|kilomet\w+)\b|\bsquare (kilometers?|kilometres?|miles?|km|mi)\b", " sqarea "),
    (r"\be[- ]cig(arette)?s?\b", " ecigarette "),
    (r"%", " percent "),
    (r"\$", " dollar "),
]

# Words that carry no meaning for "what does this map show".
STOP = frozenset("""
a an the of in on by for to with at from is are was be been being that who which what whom whose how it its
there their they them this these those each every across among and or as do does did have has had having per
can will would than then so if into over under about up out off very just also many much
map maps shows show showing shown state states country countries us usa america american americans world
worldwide global globally national nation nations region regions regional place places here
i think maybe guess probably something like kind sort
""".split())

# Negations flip the meaning ("with" vs "without health insurance") and must survive.
NEGATIONS = frozenset("no not without lack lacks lacking lacked non never none dont".split())

# Generic measurement words. Dropped when the phrase has anything else to say,
# kept when they are all there is ("population", "number of people").
WEAK = frozenset("""
rate rates percent percentage pct share proportion fraction number numbers amount amounts level levels total
count average avg mean median typical annual annually yearly year years people person persons population
populations adult adults resident residents prevalence overall ratio figure figures value values data
statistic statistics stat stats measure measured size
fahrenheit celsius degree degrees inch inches dollar dollars usd tonne tonnes ton tons 1000 100000 thousand
""".split())

_WEAK_LONG = tuple(w for w in WEAK if len(w) >= 6)


def _is_weak(word: str) -> bool:
    """Weak words stay weak when misspelled ("populaton", "averge")."""
    if word in WEAK:
        return True
    return len(word) >= 6 and any(
        word[0] == w[0] and OSA.normalized_similarity(word, w) >= 0.85 for w in _WEAK_LONG
    )


@dataclass(frozen=True)
class Token:
    raw: str
    stem: str

    def matches(self, other: "Token") -> bool:
        if self.stem == other.stem:
            return True
        # Typos: same first letter, long enough to be unambiguous, nearly the same
        # spelling. The first-letter rule keeps "employment" apart from "unemployment".
        for a, b in ((self.raw, other.raw), (self.stem, other.stem)):
            # OSA distance counts a swapped pair of letters ("brith") as one slip.
            if len(a) >= 5 and len(b) >= 5 and a[0] == b[0] and OSA.normalized_similarity(a, b) >= 0.8:
                return True
        return False


def stem(word: str) -> str:
    """A deliberately small suffix stripper; both sides go through it, so it only
    has to be consistent, not linguistically right."""
    w = word
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 4 and w.endswith("sses"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    for suffix, min_len in (
        # "-er" is left alone on purpose: farmers are not farming, smokers are listed
        # next to smoking in the synonyms when both should count.
        ("ization", 9), ("isation", 9), ("ness", 7), ("ment", 7), ("ity", 6), ("ing", 6), ("ed", 5),
    ):
        if len(w) >= min_len and w.endswith(suffix):
            w = w[: -len(suffix)]
            break
    if len(w) >= 4 and w.endswith("e"):
        w = w[:-1]
    return w


def _clean(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).replace("₂", "2")
    for pattern, replacement in PHRASES:
        text = re.sub(pattern, replacement, text)
    text = text.replace("'", "").replace("’", "")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 1,000 -> 1000
    return re.findall(r"[a-z0-9]+", text)


def tokenize(text: str, keep_weak: bool = False) -> list[Token]:
    """Content tokens of a phrase, in order, de-duplicated.

    Generic measurement words ("rate", "percent", "people") are dropped when
    the phrase says anything else. ``keep_weak`` keeps them, which shows how
    many words the phrase really had.
    """
    words = _clean(text)
    kept: list[str] = []
    for word in words:
        if word in NEGATIONS:
            word = "NEG"
        elif word in STOP:
            continue
        kept.append(word)
    strong = [w for w in kept if not _is_weak(w)]
    chosen = kept if keep_weak else strong if any(w != "NEG" for w in strong) else kept
    seen: set[str] = set()
    out: list[Token] = []
    for word in chosen:
        s = word if word == "NEG" else stem(word)
        if s not in seen:
            seen.add(s)
            out.append(Token(word, s))
    return out


def canonical(text: str) -> str:
    return " ".join(sorted(t.stem for t in tokenize(text)))
