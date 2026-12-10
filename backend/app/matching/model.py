"""The decision model: a small decision tree, trained offline, evaluated here
in plain Python. No network, no model server, microseconds per guess.

``decision_tree.json`` is written by ``backend/training/train_matcher.py``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .features import Lexicon, extract
from .text import tokenize

MODEL_PATH = Path(__file__).with_name("decision_tree.json")

# Closeness is reported on the scale the clients already use: a guess is right
# when similarity >= the puzzle's threshold, and the bands below it drive the
# hot/cold feedback.
CEILING_WRONG = 0.84


@dataclass
class Verdict:
    correct: bool
    closeness: float        # 0..1; >= threshold iff correct
    probability: float      # tree leaf estimate that the guess is right
    features: dict[str, float]


@lru_cache(maxsize=1)
def load_tree() -> dict:
    return json.loads(MODEL_PATH.read_text())


def tree_probability(features: dict[str, float], tree: dict | None = None) -> float:
    node = (tree or load_tree())["tree"]
    while "p" not in node:
        node = node["le"] if features[node["feature"]] <= node["threshold"] else node["gt"]
    return node["p"]


def vetoed(features: dict[str, float]) -> bool:
    """Guard rails applied on top of the tree. These are rules rather than
    something learned, because few puzzles have examples to learn them from.

    - A guess that disagrees with the answer about a negation ("with" vs
      "without health insurance") is wrong however many words it shares.
    - A one-word guess counts only if that word is listed on its own as an
      answer. "fat people" being accepted does not make "fat" correct.
    """
    return features["neg_clash"] >= 1.0 or features.get("lone_unlisted", 0.0) >= 1.0


@lru_cache(maxsize=512)
def _lexicon(phrases: tuple[str, ...]) -> Lexicon:
    return Lexicon.build(list(phrases))


@lru_cache(maxsize=512)
def _related_stems(phrases: tuple[str, ...]) -> tuple[frozenset[str], ...]:
    return tuple(frozenset(t.stem for t in tokenize(p)) for p in phrases if tokenize(p))


def judge(
    guess: str,
    accepted: list[str],
    related: list[str] | None = None,
    threshold: float = 0.85,
) -> Verdict:
    """Decide whether ``guess`` names the same thing as any accepted phrasing.

    accepted: the answer plus its model-written synonyms
    related:  wrong-but-nearby terms, used only to grade how warm a miss is
    """
    lexicon = _lexicon(tuple(accepted))
    features = extract(guess, lexicon)
    probability = 0.0 if vetoed(features) else tree_probability(features)
    correct = probability >= 0.5

    if correct:
        return Verdict(True, max(threshold, 1.0), probability, features)

    # Grade the miss. Word overlap with an accepted phrasing counts most;
    # landing on a related term counts for something.
    closeness = 0.10
    if features["f1"] > 0:
        closeness = 0.35 + 0.47 * features["f1"]
    guess_stems = {t.stem for t in tokenize(guess)}
    for stems in _related_stems(tuple(related or ())):
        if stems <= guess_stems:
            closeness = max(closeness, 0.52)
        elif stems & guess_stems:
            closeness = max(closeness, 0.42)
    return Verdict(False, round(min(closeness, CEILING_WRONG, threshold - 0.01), 4), probability, features)
