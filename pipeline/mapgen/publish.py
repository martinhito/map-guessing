"""Schedule built puzzle cards as daily puzzles.

A published puzzle is the same JSON document the game has always read
(``puzzles/<date>.json`` plus ``puzzles/index.json``), written either to the
local store the backend uses when no S3 bucket is configured, or to S3.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import build, render

ROOT = Path(__file__).resolve().parents[2]
LOCAL_STORE = ROOT / "backend" / "puzzle_store"
PREFIX = "puzzles/"


class LocalTarget:
    def __init__(self, root: Path, public_base: str):
        self.root, self.public_base = root, public_base.rstrip("/")

    def read(self, key: str) -> bytes | None:
        path = self.root / key
        return path.read_bytes() if path.exists() else None

    def write(self, key: str, body: bytes, content_type: str) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    def url(self, key: str) -> str:
        return f"{self.public_base}/puzzle-assets/{key}"


class S3Target:
    def __init__(self):
        import boto3

        self.bucket = os.environ["S3_BUCKET_NAME"]
        self.region = os.environ.get("AWS_REGION", "us-east-1")
        self.client = boto3.client("s3", region_name=self.region)

    def read(self, key: str) -> bytes | None:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except self.client.exceptions.NoSuchKey:
            return None

    def write(self, key: str, body: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=body, ContentType=content_type)

    def url(self, key: str) -> str:
        return f"https://{self.bucket}.s3.{self.region}.amazonaws.com/{key}"


def puzzle_document(card: dict, puzzle_id: str, image_url: str) -> dict:
    answer = card["answer"]
    variants = [answer.lower()] + [s.lower() for s in card["synonyms"] if s.lower() != answer.lower()]
    return {
        "id": puzzle_id,
        "datasetId": card["datasetId"],
        "imageUrl": image_url,
        "answer": answer,
        "maxGuesses": 6,
        "similarityThreshold": 0.85,
        "similarityMode": "decision",
        "answerVariants": [{"text": text} for text in variants],
        "relatedTerms": card["related"],
        "hints": card["hints"],
        "guidedHints": card["guidedHints"],
        "sourceText": card["sourceText"],
        "sourceUrl": card["sourceUrl"],
        "provenance": card["provenance"],
        "map": card["map"],
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "inEndlessPool": True,
        "scheduledDate": puzzle_id,
    }


def publish(dataset_ids: list[str], start: date, target, overwrite: bool = False) -> list[tuple[str, str]]:
    """Assign one dataset per day from ``start``, skipping days already taken."""
    raw = target.read(f"{PREFIX}index.json")
    index = json.loads(raw) if raw else {"puzzles": [], "dailySchedule": {}, "endlessPool": []}
    taken = {p["id"] for p in index["puzzles"]} | set(index["dailySchedule"])

    done = []
    day = start
    for dataset_id in dataset_ids:
        if not overwrite:
            while day.isoformat() in taken:
                day += timedelta(days=1)
        puzzle_id = day.isoformat()
        card = build.build(dataset_id)
        _, png = render.write(card, build.BUILD_DIR)
        if png is None:
            raise RuntimeError("rsvg-convert is required to publish (brew install librsvg)")
        image_key = f"{PREFIX}images/{puzzle_id}.png"
        target.write(image_key, png.read_bytes(), "image/png")
        doc = puzzle_document(card, puzzle_id, target.url(image_key))
        target.write(f"{PREFIX}{puzzle_id}.json", json.dumps(doc, indent=1).encode(), "application/json")

        entry = {
            "id": puzzle_id,
            "answer": doc["answer"],
            "imageUrl": doc["imageUrl"],
            "createdAt": doc["createdAt"],
            "inEndlessPool": True,
            "scheduledDate": puzzle_id,
        }
        index["puzzles"] = [p for p in index["puzzles"] if p["id"] != puzzle_id] + [entry]
        index["dailySchedule"][puzzle_id] = puzzle_id
        if puzzle_id not in index["endlessPool"]:
            index["endlessPool"].append(puzzle_id)
        taken.add(puzzle_id)
        done.append((puzzle_id, dataset_id))
        day += timedelta(days=1)

    index["puzzles"].sort(key=lambda p: p["id"])
    target.write(f"{PREFIX}index.json", json.dumps(index, indent=1).encode(), "application/json")
    return done
