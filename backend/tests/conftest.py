import json
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# Point the app at a throwaway store and database before it is imported.
_tmp = Path(tempfile.mkdtemp(prefix="mapguess-test-"))
os.environ.update(
    PUZZLE_STORE="local",
    PUZZLE_STORE_DIR=str(_tmp / "store"),
    DATABASE_URL=f"sqlite:///{_tmp / 'test.db'}",
    MATCH_ENGINE="decision",
    ALLOW_GAME_RESET="true",
)

PUZZLE = {
    "id": "2020-01-01",
    "imageUrl": "http://localhost:8000/puzzle-assets/puzzles/images/2020-01-01.png",
    "answer": "Adult obesity rate",
    "maxGuesses": 6,
    "similarityThreshold": 0.85,
    "similarityMode": "decision",
    "answerVariants": [{"text": t} for t in ["adult obesity rate", "obesity", "obese adults", "people with a bmi over 30"]],
    "relatedTerms": ["overweight", "bmi", "diabetes"],
    "hints": ["Category: Health", "The numbers are: percent of adults"],
    "guidedHints": [
        {"triggerWords": ["overweight", "bmi"], "similarityRange": [0.0, 0.84], "hint": "Think of the clinical category.", "priority": 1}
    ],
    "sourceText": "CDC",
    "sourceUrl": "https://data.cdc.gov/d/hn4x-zwk7",
    "provenance": {"period": "2024"},
    "map": {"basemap": "us-states", "regions": {"01": {"v": 39.0, "l": "39%", "c": 5}}},
    "scheduledDate": "2020-01-01",
}

store = _tmp / "store" / "puzzles"
store.mkdir(parents=True)
(store / "2020-01-01.json").write_text(json.dumps(PUZZLE))
(store / "index.json").write_text(
    json.dumps(
        {
            "puzzles": [{"id": "2020-01-01", "answer": PUZZLE["answer"], "imageUrl": PUZZLE["imageUrl"]}],
            "dailySchedule": {"2020-01-01": "2020-01-01"},
            "endlessPool": [],
        }
    )
)
