import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Optional, Dict
import time

import boto3
from botocore.exceptions import ClientError

from app.config import get_settings
from app.models.puzzle import PuzzleMetadata, PuzzleIndex, PuzzleIndexEntry
from app.services.local_store import LocalObjectClient


class S3PuzzleService:
    """Puzzle storage: an S3 bucket, or a local directory with the same layout."""

    ACTIVE_PUZZLE_KEY = "puzzles/active.json"
    INDEX_KEY = "puzzles/index.json"
    CACHE_TTL = 300  # 5 minutes

    def __init__(self):
        self.settings = get_settings()
        self.is_local = self.settings.use_local_store
        if self.is_local:
            self.s3_client = LocalObjectClient(self.settings.puzzle_store_dir)
        else:
            self.s3_client = boto3.client(
                "s3",
                region_name=self.settings.aws_region,
                aws_access_key_id=self.settings.aws_access_key_id,
                aws_secret_access_key=self.settings.aws_secret_access_key,
            )
        self._index_cache: tuple[PuzzleIndex, float] | None = None
        self._puzzle_cache: Dict[str, tuple[PuzzleMetadata, float]] = {}
        self._active_puzzle_cache: tuple[Optional[str], float] | None = None

    def get_puzzle(self, puzzle_id: Optional[str] = None) -> PuzzleMetadata:
        """Fetch puzzle from S3 with caching."""
        resolved_id = self._resolve_puzzle_id(puzzle_id)

        # Check cache
        if resolved_id in self._puzzle_cache:
            cached_puzzle, cached_time = self._puzzle_cache[resolved_id]
            if time.time() - cached_time < self.CACHE_TTL:
                return cached_puzzle

        key = f"{self.settings.s3_puzzle_prefix}{resolved_id}.json"

        try:
            response = self.s3_client.get_object(
                Bucket=self.settings.s3_bucket_name,
                Key=key,
            )
            content = response["Body"].read().decode("utf-8")
            data = json.loads(content)
            puzzle = PuzzleMetadata(**data)

            # Cache the result
            self._puzzle_cache[resolved_id] = (puzzle, time.time())

            return puzzle
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                raise ValueError(f"Puzzle not found: {resolved_id}")
            raise

    def object_url(self, key: str) -> str:
        """Public URL of a stored object (an image, usually)."""
        if self.is_local:
            return f"{self.settings.public_base_url.rstrip('/')}/puzzle-assets/{key}"
        return f"https://{self.settings.s3_bucket_name}.s3.{self.settings.aws_region}.amazonaws.com/{key}"

    def _resolve_puzzle_id(self, puzzle_id: Optional[str]) -> str:
        """Which puzzle is "today's"?

        1. the admin's active-puzzle override
        2. whatever the calendar has scheduled for today
        3. a puzzle whose id is today's date
        4. otherwise the most recent earlier puzzle, so the site is never empty
        """
        if puzzle_id and puzzle_id.lower() not in ("latest", ""):
            return puzzle_id

        active_id = self.get_active_puzzle_id()
        if active_id:
            return active_id

        today = self.get_today_puzzle_id()
        index = self._cached_index()
        scheduled = index.dailySchedule.get(today)
        if scheduled:
            return scheduled
        ids = {p.id for p in index.puzzles}
        if today in ids or not ids:
            return today
        earlier = sorted(d for d in index.dailySchedule if d <= today)
        if earlier:
            return index.dailySchedule[earlier[-1]]
        dated = sorted(i for i in ids if i <= today)
        return dated[-1] if dated else today

    def _cached_index(self) -> PuzzleIndex:
        now = time.time()
        if self._index_cache and now - self._index_cache[1] < self.CACHE_TTL:
            return self._index_cache[0]
        index = self.get_puzzle_index()
        self._index_cache = (index, now)
        return index

    def puzzle_number(self, puzzle_id: str) -> Optional[int]:
        """1-based position of a puzzle among all puzzles, oldest first."""
        ids = sorted(p.id for p in self._cached_index().puzzles)
        return ids.index(puzzle_id) + 1 if puzzle_id in ids else None

    def get_today_puzzle_id(self) -> str:
        """Get today's puzzle ID based on EST (New York) date."""
        return datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")

    def get_active_puzzle_id(self) -> Optional[str]:
        """Get the currently active puzzle ID from S3, cached with CACHE_TTL."""
        now = time.time()
        if self._active_puzzle_cache is not None:
            cached_id, cached_time = self._active_puzzle_cache
            if now - cached_time < self.CACHE_TTL:
                return cached_id

        try:
            response = self.s3_client.get_object(
                Bucket=self.settings.s3_bucket_name,
                Key=self.ACTIVE_PUZZLE_KEY,
            )
            content = response["Body"].read().decode("utf-8")
            data = json.loads(content)
            result = data.get("activePuzzleId")
        except ClientError:
            result = None

        self._active_puzzle_cache = (result, now)
        return result

    def set_active_puzzle_id(self, puzzle_id: Optional[str]) -> None:
        """Set the active puzzle ID in S3. Pass None to clear."""
        self._active_puzzle_cache = None  # Invalidate cache
        if puzzle_id:
            content = json.dumps({"activePuzzleId": puzzle_id})
            self.s3_client.put_object(
                Bucket=self.settings.s3_bucket_name,
                Key=self.ACTIVE_PUZZLE_KEY,
                Body=content.encode("utf-8"),
                ContentType="application/json",
            )
        else:
            # Clear active puzzle - delete the file
            try:
                self.s3_client.delete_object(
                    Bucket=self.settings.s3_bucket_name,
                    Key=self.ACTIVE_PUZZLE_KEY,
                )
            except ClientError:
                pass

    # --- Index Management Methods ---

    def get_puzzle_index(self) -> PuzzleIndex:
        """Get the master puzzle index from S3."""
        try:
            response = self.s3_client.get_object(
                Bucket=self.settings.s3_bucket_name,
                Key=self.INDEX_KEY,
            )
            content = response["Body"].read().decode("utf-8")
            data = json.loads(content)
            return PuzzleIndex(**data)
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                return PuzzleIndex()
            raise

    def save_puzzle_index(self, index: PuzzleIndex) -> None:
        """Save the puzzle index to S3."""
        self._index_cache = None
        content = json.dumps(index.model_dump(), indent=2)
        self.s3_client.put_object(
            Bucket=self.settings.s3_bucket_name,
            Key=self.INDEX_KEY,
            Body=content.encode("utf-8"),
            ContentType="application/json",
        )

    def add_puzzle_to_index(self, puzzle: PuzzleMetadata) -> None:
        """Add or update a puzzle in the index."""
        index = self.get_puzzle_index()

        entry = PuzzleIndexEntry(
            id=puzzle.id,
            answer=puzzle.answer,
            imageUrl=puzzle.imageUrl,
            createdAt=puzzle.createdAt,
            inEndlessPool=puzzle.inEndlessPool,
            scheduledDate=puzzle.scheduledDate,
        )

        # Update or add the puzzle entry
        found = False
        for i, p in enumerate(index.puzzles):
            if p.id == puzzle.id:
                index.puzzles[i] = entry
                found = True
                break
        if not found:
            index.puzzles.append(entry)

        # Update endless pool list
        if puzzle.inEndlessPool and puzzle.id not in index.endlessPool:
            index.endlessPool.append(puzzle.id)
        elif not puzzle.inEndlessPool and puzzle.id in index.endlessPool:
            index.endlessPool.remove(puzzle.id)

        # Update daily schedule - only add if scheduledDate is set
        # Don't remove from other dates (allows puzzle reuse)
        if puzzle.scheduledDate:
            index.dailySchedule[puzzle.scheduledDate] = puzzle.id

        self.save_puzzle_index(index)

    def update_puzzle_in_index(self, puzzle: PuzzleMetadata) -> None:
        """Update a puzzle in the index (alias for add_puzzle_to_index)."""
        # Invalidate cache first
        if puzzle.id in self._puzzle_cache:
            del self._puzzle_cache[puzzle.id]
        self.add_puzzle_to_index(puzzle)

    def toggle_endless_pool(self, puzzle_id: str, in_pool: bool) -> PuzzleMetadata:
        """Toggle a puzzle's endless pool membership."""
        puzzle = self.get_puzzle(puzzle_id)
        puzzle.inEndlessPool = in_pool

        # Update puzzle file
        self._save_puzzle(puzzle)

        # Update index
        index = self.get_puzzle_index()
        for p in index.puzzles:
            if p.id == puzzle_id:
                p.inEndlessPool = in_pool
                break

        if in_pool and puzzle_id not in index.endlessPool:
            index.endlessPool.append(puzzle_id)
        elif not in_pool and puzzle_id in index.endlessPool:
            index.endlessPool.remove(puzzle_id)

        self.save_puzzle_index(index)

        # Invalidate cache
        if puzzle_id in self._puzzle_cache:
            del self._puzzle_cache[puzzle_id]

        return puzzle

    def schedule_puzzle(self, puzzle_id: str, date: Optional[str]) -> PuzzleMetadata:
        """Schedule a puzzle for a specific date.

        Puzzles can be assigned to multiple dates (reused).
        Setting date=None will unschedule from the puzzle's current scheduledDate only.
        """
        puzzle = self.get_puzzle(puzzle_id)
        old_date = puzzle.scheduledDate

        # Update index
        index = self.get_puzzle_index()

        if date:
            # Assigning to a new date - add to dailySchedule
            # Update the puzzle's scheduledDate to the latest one
            puzzle.scheduledDate = date
            index.dailySchedule[date] = puzzle_id

            # Update puzzle entry in index
            for p in index.puzzles:
                if p.id == puzzle_id:
                    p.scheduledDate = date
                    break
        else:
            # Unscheduling - only remove from the puzzle's current scheduledDate
            puzzle.scheduledDate = None
            if old_date and old_date in index.dailySchedule:
                if index.dailySchedule[old_date] == puzzle_id:
                    del index.dailySchedule[old_date]

            # Update puzzle entry in index
            for p in index.puzzles:
                if p.id == puzzle_id:
                    p.scheduledDate = None
                    break

        # Update puzzle file
        self._save_puzzle(puzzle)
        self.save_puzzle_index(index)

        # Invalidate cache
        if puzzle_id in self._puzzle_cache:
            del self._puzzle_cache[puzzle_id]

        return puzzle

    def _save_puzzle(self, puzzle: PuzzleMetadata) -> None:
        """Save a puzzle's metadata back to S3."""
        key = f"{self.settings.s3_puzzle_prefix}{puzzle.id}.json"
        content = json.dumps(puzzle.model_dump(exclude_none=True), indent=2)
        self.s3_client.put_object(
            Bucket=self.settings.s3_bucket_name,
            Key=key,
            Body=content.encode("utf-8"),
            ContentType="application/json",
        )

    def get_puzzles_for_month(self, year: int, month: int) -> Dict[str, str]:
        """Get puzzle schedule for a specific month. Returns dict of date -> puzzle_id."""
        index = self.get_puzzle_index()
        prefix = f"{year}-{month:02d}"
        return {
            date: pid for date, pid in index.dailySchedule.items()
            if date.startswith(prefix)
        }

    def get_endless_pool_puzzles(self) -> list[PuzzleIndexEntry]:
        """Get all puzzles in the endless pool."""
        index = self.get_puzzle_index()
        return [p for p in index.puzzles if p.inEndlessPool]

    def get_all_puzzles(self) -> list[PuzzleIndexEntry]:
        """Get all puzzles from the index."""
        index = self.get_puzzle_index()
        return index.puzzles


# Singleton instance
_s3_service: S3PuzzleService | None = None


def get_s3_service() -> S3PuzzleService:
    global _s3_service
    if _s3_service is None:
        _s3_service = S3PuzzleService()
    return _s3_service
