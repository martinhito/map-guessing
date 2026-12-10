#!/usr/bin/env python3
"""Train the guess-matching decision tree and write it to
``backend/app/matching/decision_tree.json``.

    python backend/training/train_matcher.py            # evaluate + write model
    python backend/training/train_matcher.py --check    # evaluate only
    python backend/training/train_matcher.py --extra guesses.jsonl

Training data is ``labels.json``: for each dataset, guesses a player might type
and whether they should count. The accepted phrasings come from the dataset
specs in ``pipeline/datasets``. ``--extra`` adds real traffic, one JSON object
per line: {"guess": ..., "accepted": [...], "correct": true|false}.

Accuracy is measured by leaving whole puzzles out, so the score reflects
puzzles the tree has never seen. Needs scikit-learn; the game itself does not.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.matching.features import FEATURES, Lexicon, extract  # noqa: E402
from app.matching.model import MODEL_PATH, vetoed  # noqa: E402

DATASETS = ROOT / "pipeline" / "datasets"
MAX_DEPTH = 4
MIN_LEAF = 6


def load_examples(extra: Path | None) -> list[dict]:
    labels = json.loads((Path(__file__).with_name("labels.json")).read_text())
    examples = []
    for dataset_id, groups in labels.items():
        spec = tomllib.loads((DATASETS / f"{dataset_id}.toml").read_text())
        accepted = [spec["answer"], *spec["lexicon"]["synonyms"]]
        lexicon = Lexicon.build(accepted)
        for label, key in ((1, "correct"), (0, "wrong")):
            for guess in groups[key]:
                examples.append({"group": dataset_id, "guess": guess, "y": label, "x": extract(guess, lexicon)})
    if extra:
        for n, line in enumerate(extra.read_text().splitlines()):
            if line.strip():
                row = json.loads(line)
                lexicon = Lexicon.build(row["accepted"])
                examples.append(
                    {"group": f"extra-{n % 10}", "guess": row["guess"], "y": int(row["correct"]), "x": extract(row["guess"], lexicon)}
                )
    return examples


def learnable(example: dict) -> bool:
    """Leave out the few guesses that only a guard rail can get right: they
    share every word with an accepted phrasing yet are wrong ("fat" against
    "fat people"), so they would teach the tree that word overlap means nothing."""
    return not (vetoed(example["x"]) and example["x"]["f1"] >= 0.73 and not example["y"])


def matrix(examples):
    return [[e["x"][f] for f in FEATURES] for e in examples], [e["y"] for e in examples]


def export(tree) -> dict:
    t = tree.tree_

    def walk(i: int) -> dict:
        if t.children_left[i] == -1:
            neg, pos = t.value[i][0]
            return {"p": round(float(pos / (neg + pos)), 4), "n": int(t.n_node_samples[i])}
        return {
            "feature": FEATURES[t.feature[i]],
            "threshold": round(float(t.threshold[i]), 4),
            "le": walk(t.children_left[i]),
            "gt": walk(t.children_right[i]),
        }

    return walk(0)


def describe(node: dict, depth: int = 0) -> str:
    pad = "  " * depth
    if "p" in node:
        return f"{pad}-> {'ACCEPT' if node['p'] >= 0.5 else 'reject'}  (p={node['p']:.2f}, n={node['n']})\n"
    return (
        f"{pad}{node['feature']} <= {node['threshold']}\n{describe(node['le'], depth + 1)}"
        f"{pad}{node['feature']} >  {node['threshold']}\n{describe(node['gt'], depth + 1)}"
    )


def main() -> int:
    from sklearn.model_selection import GroupKFold
    from sklearn.tree import DecisionTreeClassifier

    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="evaluate without writing the model")
    parser.add_argument("--extra", type=Path, help="JSONL of additional labelled guesses")
    args = parser.parse_args()

    examples = load_examples(args.extra)
    X, y = matrix(examples)
    groups = [e["group"] for e in examples]
    print(f"{len(examples)} labelled guesses over {len(set(groups))} puzzles ({sum(y)} right, {len(y) - sum(y)} wrong)\n")

    def new_tree():
        return DecisionTreeClassifier(max_depth=MAX_DEPTH, min_samples_leaf=MIN_LEAF, random_state=0)

    # Held-out evaluation: every puzzle is scored by a tree that never saw it.
    predictions = [0] * len(examples)
    for train_idx, test_idx in GroupKFold(n_splits=7).split(X, y, groups):
        fit_idx = [i for i in train_idx if learnable(examples[i])]
        model = new_tree().fit([X[i] for i in fit_idx], [y[i] for i in fit_idx])
        for i, pred in zip(test_idx, model.predict([X[i] for i in test_idx])):
            # Score what the game does: the tree, then the negation guard rail.
            predictions[i] = 0 if vetoed(examples[i]["x"]) else int(pred)

    def report(name: str, preds: list[int]) -> None:
        tp = sum(1 for p, t in zip(preds, y) if p and t)
        fp = sum(1 for p, t in zip(preds, y) if p and not t)
        fn = sum(1 for p, t in zip(preds, y) if not p and t)
        acc = sum(1 for p, t in zip(preds, y) if p == t) / len(y)
        print(f"{name:34} accuracy {acc:.1%}   wrongly accepted {fp:3}   wrongly rejected {fn:3}   (of {tp + fn} right, {len(y) - tp - fn} wrong)")

    report("decision tree (held-out puzzles)", predictions)
    report("baseline: exact phrase match", [int(e["x"]["f1"] >= 0.999) for e in examples])
    report("baseline: f1 >= 0.8", [int(e["x"]["f1"] >= 0.8) for e in examples])

    misses = [(e, p) for e, p in zip(examples, predictions) if p != e["y"]]
    if misses:
        print("\nHeld-out mistakes:")
        for e, p in misses:
            kind = "accepted but wrong" if p else "rejected but right"
            print(f"  {kind:19} {e['group']:30} {e['guess']!r}  f1={e['x']['f1']:.2f} vocab={e['x']['vocab']:.2f} char={e['x']['char']:.2f}")

    keep = [i for i, e in enumerate(examples) if learnable(e)]
    final = new_tree().fit([X[i] for i in keep], [y[i] for i in keep])
    tree = export(final)
    print("\nTree trained on all data:\n" + describe(tree))
    if not args.check:
        MODEL_PATH.write_text(
            json.dumps(
                {"features": FEATURES, "trainedOn": len(examples), "maxDepth": MAX_DEPTH, "minLeaf": MIN_LEAF, "tree": tree},
                indent=1,
            )
            + "\n"
        )
        print(f"wrote {MODEL_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
