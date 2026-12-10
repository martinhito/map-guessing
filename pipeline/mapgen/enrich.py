"""One-off model call that writes the words a puzzle is matched against.

This is the only place a language model is involved, and it runs once per
dataset at authoring time. The output is saved beside the spec as
``<dataset>.lexicon.json`` so it can be reviewed and edited by hand. Guesses
are then judged locally by the decision model in ``backend/app/matching``;
no model is called while people play.
"""

from __future__ import annotations

import json
import os

import httpx

from . import build

MODEL = os.environ.get("MAPGEN_LLM_MODEL", "gpt-4o-mini")

PROMPT = """You are writing the answer key for a daily game. Players see an unlabeled
choropleth map and type what statistic they think it shows.

The answer is: "{answer}"
Geography: {geography}. Unit: {unit}. Category: {category}.

Return JSON with three keys.

"synonyms": 18-25 lowercase phrasings that should ALL count as a correct guess.
  - Cover formal and casual wording, short and long forms, and word-order changes.
  - Include the shortest phrasing you would still accept (e.g. "obesity" for
    "adult obesity rate"). Do not include anything broader or merely related.
  - Do not mention the geography ("by state", "in the US"); players leave it out.

"related": 12-20 lowercase words or short phrases that are WRONG but in the
  right neighbourhood - same topic, different statistic. These make the game
  say "warm" instead of "cold".

"guided": 2-3 objects {{"triggers": [...], "hint": "..."}}. Each fires when a
  wrong guess contains one of the lowercase trigger words, and gives a nudge of
  at most twelve words that does not reveal the answer.
"""


def enrich(dataset_id: str) -> dict:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    spec = build.load_spec(dataset_id)
    prompt = PROMPT.format(
        answer=spec["answer"],
        geography="US states" if spec["basemap"] == "us-states" else "countries of the world",
        unit=spec["unit_hint"],
        category=spec["category"],
    )
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.6,
            "response_format": {"type": "json_object"},
        },
        timeout=60.0,
    )
    resp.raise_for_status()
    data = json.loads(resp.json()["choices"][0]["message"]["content"])
    lexicon = {
        "synonyms": sorted({str(s).strip().lower() for s in data.get("synonyms", []) if str(s).strip()}),
        "related": sorted({str(s).strip().lower() for s in data.get("related", []) if str(s).strip()}),
        "guided": [
            {"triggers": [str(t).lower() for t in g["triggers"]], "hint": str(g["hint"])}
            for g in data.get("guided", [])
            if g.get("triggers") and g.get("hint")
        ],
        "model": MODEL,
    }
    path = build.DATASETS_DIR / f"{dataset_id}.lexicon.json"
    path.write_text(json.dumps(lexicon, indent=1) + "\n")
    return lexicon
