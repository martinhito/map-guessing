#!/usr/bin/env python3
"""Copy every puzzle, the puzzle index and all puzzle images from the S3
bucket into the application database, so the bucket can be retired.

    cd backend
    DATABASE_URL=<railway postgres url> \\
    PUBLIC_BASE_URL=https://<your api host> \\
    S3_BUCKET_NAME=... AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_REGION=... \\
    ../.venv/bin/python ../scripts/migrate_s3_to_db.py [--dry-run] [--overwrite]

Image links inside the puzzle documents are rewritten from the bucket's URL
to this API's /puzzle-assets/ route. Objects already in the database are left
alone unless --overwrite is given. The bucket itself is only read.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import get_settings  # noqa: E402
from app.db.database import engine  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.services.db_store import DbObjectClient  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="list what would be copied")
    parser.add_argument("--overwrite", action="store_true", help="replace objects already in the database")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.s3_bucket_name:
        print("S3_BUCKET_NAME is not set", file=sys.stderr)
        return 1
    s3 = boto3.client(
        "s3",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id or None,
        aws_secret_access_key=settings.aws_secret_access_key or None,
    )
    bucket_url = f"https://{settings.s3_bucket_name}.s3.{settings.aws_region}.amazonaws.com/"
    asset_url = f"{settings.base_url}/puzzle-assets/"

    Base.metadata.create_all(bind=engine)
    store = DbObjectClient()
    copied = skipped = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=settings.s3_bucket_name, Prefix=settings.s3_puzzle_prefix):
        for item in page.get("Contents", []):
            key = item["Key"]
            if key.endswith("/"):
                continue
            if store.has(key) and not args.overwrite:
                skipped += 1
                continue
            if args.dry_run:
                print(f"would copy {key} ({item['Size']} bytes)")
                copied += 1
                continue
            obj = s3.get_object(Bucket=settings.s3_bucket_name, Key=key)
            body = obj["Body"].read()
            if key.endswith(".json"):
                body = body.decode("utf-8").replace(bucket_url, asset_url).encode("utf-8")
            store.put_object(Bucket="", Key=key, Body=body, ContentType=obj.get("ContentType") or "application/octet-stream")
            copied += 1
            print(f"copied {key}")
    print(f"\n{'Would copy' if args.dry_run else 'Copied'} {copied}, skipped {skipped} already present. Image links now point at {asset_url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
