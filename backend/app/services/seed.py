"""Load the puzzles shipped with the code into the database.

``app/seed/`` holds puzzle documents and preview images written by
``python -m mapgen publish --store seed``. On startup, any seed puzzle the
database does not have yet is added. Puzzles already there are never touched,
so edits made in the admin screens survive a redeploy.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.models.puzzle import PuzzleMetadata
from app.services.s3 import S3PuzzleService

PREFIX = "puzzles/"


def seed_puzzles(service: S3PuzzleService, seed_dir: str | Path) -> list[str]:
    root = Path(seed_dir) / "puzzles"
    if not root.is_dir():
        return []
    index = service.get_puzzle_index()
    known = {p.id for p in index.puzzles}
    added: list[str] = []
    for path in sorted(root.glob("*.json")):
        if path.name == "index.json":  # the pipeline's own bookkeeping
            continue
        doc = json.loads(path.read_text())
        puzzle_id = doc["id"]
        if puzzle_id in known:
            continue
        image = root / "images" / f"{puzzle_id}.png"
        if image.exists():
            image_key = f"{PREFIX}images/{puzzle_id}.png"
            service.s3_client.put_object(
                Bucket=service.settings.s3_bucket_name, Key=image_key, Body=image.read_bytes(), ContentType="image/png"
            )
            doc["imageUrl"] = service.object_url(image_key)
        # A date someone has already scheduled by hand keeps its puzzle.
        if doc.get("scheduledDate") in index.dailySchedule:
            doc["scheduledDate"] = None
        puzzle = PuzzleMetadata(**doc)
        service._save_puzzle(puzzle)
        service.add_puzzle_to_index(puzzle)
        index = service.get_puzzle_index()
        added.append(puzzle_id)
    return added
