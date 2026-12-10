"""Turn (guess, accepted phrasings) into the numbers the decision model reads."""

from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from .text import Token, canonical, tokenize

FEATURES = [
    "f1",          # best overlap with any single accepted phrasing
    "coverage",    # share of that phrasing's words the guess contains
    "precision",   # share of the guess's words that phrasing contains
    "missing",     # how many of its words the guess lacks
    "extra",       # how many guess words it does not have
    "char",        # best character-level similarity (catches typos in short words)
    "vocab",       # share of guess words seen in ANY accepted phrasing
    "neg_clash",   # guess and phrasing disagree about a negation
    "n_guess",     # words in the guess
    "n_variant",   # words in the best phrasing
    "lone_unlisted",  # a one-word guess that is not itself listed as a one-word answer
]


@dataclass
class Lexicon:
    """A puzzle's accepted phrasings, pre-tokenised once."""

    variants: list[list[Token]]
    canon: list[str]
    vocab: list[Token]
    lone: list[Token]  # answers that are a single word as written ("obesity", "smokers")

    @classmethod
    def build(cls, phrases: list[str]) -> "Lexicon":
        variants, canon, seen = [], [], set()
        lone: list[Token] = []
        for phrase in phrases:
            written = tokenize(phrase, keep_weak=True)
            if len(written) == 1:
                lone.append(written[0])
            tokens = tokenize(phrase)
            # De-duplicate on the spelled-out words, not the stems: "urban" and
            # "urbanization" share a stem, but a typo of one is not near the other.
            spelled = " ".join(sorted(t.raw for t in tokens))
            if tokens and spelled not in seen:
                seen.add(spelled)
                variants.append(tokens)
                canon.append(" ".join(sorted(t.stem for t in tokens)))
        vocab: dict[str, Token] = {}
        for tokens in variants:
            for token in tokens:
                vocab.setdefault(token.raw, token)
        return cls(variants, canon, list(vocab.values()), lone)


def _overlap(guess: list[Token], variant: list[Token]) -> tuple[int, int]:
    """(guess tokens found in variant, variant tokens found in guess)"""
    g_hit = sum(1 for g in guess if any(g.matches(v) for v in variant))
    v_hit = sum(1 for v in variant if any(v.matches(g) for g in guess))
    return g_hit, v_hit


def extract(guess: str, lexicon: Lexicon) -> dict[str, float]:
    tokens = tokenize(guess)
    zero = dict.fromkeys(FEATURES, 0.0)
    if not tokens or not lexicon.variants:
        return zero
    canon = canonical(guess)
    # "fat people" may be an accepted phrasing, and "people" is filler, but that
    # must not make the bare word "fat" an answer. One-word guesses only count
    # when that word is listed on its own.
    written = tokenize(guess, keep_weak=True)
    lone_unlisted = len(written) == 1 and not any(written[0].matches(word) for word in lexicon.lone)
    guess_neg = any(t.stem == "NEG" for t in tokens)

    best = None
    best_char = 0.0
    for variant, variant_canon in zip(lexicon.variants, lexicon.canon):
        g_hit, v_hit = _overlap(tokens, variant)
        precision, coverage = g_hit / len(tokens), v_hit / len(variant)
        f1 = 2 * precision * coverage / (precision + coverage) if precision + coverage else 0.0
        char = fuzz.ratio(canon, variant_canon) / 100.0
        best_char = max(best_char, char)
        candidate = (f1, char, precision, coverage, len(variant) - v_hit, len(tokens) - g_hit, variant)
        if best is None or candidate[:2] > best[:2]:
            best = candidate

    f1, _, precision, coverage, missing, extra, variant = best
    vocab_hits = sum(1 for g in tokens if any(g.matches(v) for v in lexicon.vocab))
    return {
        "f1": f1,
        "coverage": coverage,
        "precision": precision,
        "missing": float(missing),
        "extra": float(extra),
        "char": best_char,
        "vocab": vocab_hits / len(tokens),
        "neg_clash": float(guess_neg != any(t.stem == "NEG" for t in variant)),
        "n_guess": float(min(len(tokens), 6)),
        "n_variant": float(min(len(variant), 6)),
        "lone_unlisted": float(lone_unlisted),
    }
