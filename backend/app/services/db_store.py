"""Puzzle storage in the application database.

Puzzles, their index and their preview images are stored as rows keyed by the
same paths the S3 bucket used (``puzzles/2026-12-09.json``,
``puzzles/images/2026-12-09.png``). This class answers the three S3 calls the
puzzle service makes, so the rest of the app does not care which is in use.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone

from botocore.exceptions import ClientError

from app.db.database import SessionLocal
from app.db.models import StoredObject


class DbObjectClient:
    def get_object(self, Bucket: str, Key: str) -> dict:  # noqa: N803 - boto3's argument names
        with SessionLocal() as db:
            row = db.get(StoredObject, Key)
            if row is None:
                raise ClientError({"Error": {"Code": "NoSuchKey", "Message": Key}}, "GetObject")
            return {"Body": io.BytesIO(row.body), "ContentType": row.content_type}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str | None = None) -> dict:  # noqa: N803
        with SessionLocal() as db:
            row = db.get(StoredObject, Key)
            if row is None:
                row = StoredObject(key=Key)
                db.add(row)
            row.body = Body
            row.content_type = ContentType or "application/octet-stream"
            row.updated_at = datetime.now(timezone.utc)
            db.commit()
        return {}

    def delete_object(self, Bucket: str, Key: str) -> dict:  # noqa: N803
        with SessionLocal() as db:
            row = db.get(StoredObject, Key)
            if row is not None:
                db.delete(row)
                db.commit()
        return {}

    def has(self, key: str) -> bool:
        with SessionLocal() as db:
            return db.get(StoredObject, key) is not None
