"""A directory that answers the three S3 calls the puzzle service makes.

Lets the whole app (game, admin, pipeline output) run with no AWS account:
puzzles live in ``backend/puzzle_store/`` using the same keys as the bucket.
"""

from __future__ import annotations

import io
from pathlib import Path

from botocore.exceptions import ClientError


class LocalObjectClient:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError(f"Key escapes the store: {key!r}")
        return path

    def get_object(self, Bucket: str, Key: str) -> dict:  # noqa: N803 - boto3's argument names
        path = self._path(Key)
        if not path.is_file():
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": Key}}, "GetObject")
        return {"Body": io.BytesIO(path.read_bytes())}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str | None = None) -> dict:  # noqa: N803
        path = self._path(Key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Body)
        return {}

    def delete_object(self, Bucket: str, Key: str) -> dict:  # noqa: N803
        self._path(Key).unlink(missing_ok=True)
        return {}
