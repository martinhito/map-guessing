"""Load the puzzles shipped with the code into the database.

``app/seed/`` holds puzzle documents and preview images written by
``python -m mapgen publish``. On startup:

- a seed puzzle the database does not have is added;
- a seed puzzle the database has an OLDER copy of (lower ``seedVersion``) is
  refreshed: hints, synonyms, map and image are replaced, while its place in
  the schedule and the endless pool is kept;
- everything else is left alone, including puzzles made in the admin screens.

Editing a seeded puzzle in the admin screens is safe until the seed version is
next bumped; after that the shipped content wins.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.models.puzzle import PuzzleMetadata
from app.services.s3 import S3PuzzleService

PREFIX = "puzzles/"


def seed_puzzles(service: S3PuzzleService, seed_dir: str | Path) -> list[str]:
    """Returns the ids that were added or refreshed."""
    root = Path(seed_dir) / "puzzles"
    if not root.is_dir():
        return []
    index = service.get_puzzle_index()
    known = {p.id for p in index.puzzles}
    changed: list[str] = []
    for path in sorted(root.glob("*.json")):
        if path.name == "index.json":  # the pipeline's own bookkeeping
            continue
        doc = json.loads(path.read_text())
        puzzle_id = doc["id"]

        if puzzle_id in known:
            stored = service.get_puzzle(puzzle_id)
            if (stored.seedVersion or 0) >= (doc.get("seedVersion") or 0) or stored.datasetId != doc.get("datasetId"):
                continue
            # Refresh the content, keep how the puzzle has been scheduled.
            doc["scheduledDate"] = stored.scheduledDate
            doc["inEndlessPool"] = stored.inEndlessPool
            doc["createdAt"] = stored.createdAt
        elif doc.get("scheduledDate") in index.dailySchedule:
            # A date someone has already scheduled by hand keeps its puzzle.
            doc["scheduledDate"] = None

        image = root / "images" / f"{puzzle_id}.png"
        if image.exists():
            image_key = f"{PREFIX}images/{puzzle_id}.png"
            service.s3_client.put_object(
                Bucket=service.settings.s3_bucket_name, Key=image_key, Body=image.read_bytes(), ContentType="image/png"
            )
            doc["imageUrl"] = service.object_url(image_key)
        puzzle = PuzzleMetadata(**doc)
        service._save_puzzle(puzzle)
        service.update_puzzle_in_index(puzzle)
        index = service.get_puzzle_index()
        changed.append(puzzle_id)
    return changed
