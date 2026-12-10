"""Command line for the map pipeline. Run from ``pipeline/``:

    python -m mapgen basemaps                 rebuild base geometry
    python -m mapgen list                     datasets and what is known about each
    python -m mapgen fetch [ids...] [--refresh]   pull data from the publisher
    python -m mapgen build [ids...]           build cards + preview images
    python -m mapgen enrich <id>              model-written synonyms (needs OPENAI_API_KEY)
    python -m mapgen audit                    one HTML page to review every seeded puzzle
    python -m mapgen publish [ids...] --start YYYY-MM-DD [--store seed|db]
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date

from . import audit, basemap, build, enrich, publish, render


def _ids(args) -> list[str]:
    return args.ids or build.all_dataset_ids()


def cmd_basemaps(args) -> int:
    basemap.build_all()
    return 0


def cmd_list(args) -> int:
    for dataset_id in build.all_dataset_ids():
        spec = build.load_spec(dataset_id)
        snap_path = build.SNAPSHOTS_DIR / f"{dataset_id}.json"
        state = "fetched" if snap_path.exists() else "not fetched"
        print(f"{dataset_id:34} {spec['basemap']:10} {state:12} {spec['answer']}")
    return 0


def cmd_fetch(args) -> int:
    failed = 0
    for dataset_id in _ids(args):
        try:
            snap = build.snapshot(dataset_id, refresh=args.refresh)
            print(f"ok   {dataset_id:34} {len(snap['values']):4} regions  period {snap['meta'].get('period')}")
        except Exception as exc:  # report every dataset, then fail the run
            failed += 1
            print(f"FAIL {dataset_id:34} {type(exc).__name__}: {exc}")
    return 1 if failed else 0


def cmd_build(args) -> int:
    failed = 0
    for dataset_id in _ids(args):
        try:
            card = build.build(dataset_id)
            build.write_card(card)
            _, png = render.write(card, build.BUILD_DIR)
            m = card["map"]
            print(
                f"ok   {dataset_id:34} {len(m['regions']):4} regions, {m['missing']:3} no data, "
                f"breaks {' | '.join(m['breakLabels'])}" + ("" if png else "  (no PNG: rsvg-convert missing)")
            )
        except Exception as exc:
            failed += 1
            print(f"FAIL {dataset_id:34} {type(exc).__name__}: {exc}")
    return 1 if failed else 0


def cmd_enrich(args) -> int:
    for dataset_id in args.ids:
        lexicon = enrich.enrich(dataset_id)
        print(f"{dataset_id}: {len(lexicon['synonyms'])} synonyms, {len(lexicon['related'])} related, {len(lexicon['guided'])} nudges")
    return 0


def cmd_publish(args) -> int:
    ids = _ids(args)
    if args.shuffle is not None:
        random.Random(args.shuffle).shuffle(ids)
    if args.store == "db":
        target = publish.DbTarget(args.public_base)
    else:
        target = publish.SeedTarget()
    for puzzle_id, dataset_id in publish.publish(ids, date.fromisoformat(args.start), target, args.overwrite):
        print(f"{puzzle_id}  {dataset_id}")
    return 0


def cmd_audit(args) -> int:
    print(audit.write())
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="mapgen", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("basemaps").set_defaults(fn=cmd_basemaps)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    sub.add_parser("audit").set_defaults(fn=cmd_audit)

    p = sub.add_parser("fetch")
    p.add_argument("ids", nargs="*")
    p.add_argument("--refresh", action="store_true", help="re-download even if a snapshot exists")
    p.set_defaults(fn=cmd_fetch)

    p = sub.add_parser("build")
    p.add_argument("ids", nargs="*")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("enrich")
    p.add_argument("ids", nargs="+")
    p.set_defaults(fn=cmd_enrich)

    p = sub.add_parser("publish")
    p.add_argument("ids", nargs="*")
    p.add_argument("--start", required=True, help="first puzzle date, YYYY-MM-DD")
    p.add_argument("--store", choices=["seed", "db"], default="seed", help="seed: backend/app/seed (default); db: DATABASE_URL")
    p.add_argument("--public-base", default="", help="the API's public URL, for image links (--store db only)")
    p.add_argument("--shuffle", type=int, metavar="SEED", help="shuffle the order with this seed")
    p.add_argument("--overwrite", action="store_true", help="replace puzzles already on those dates")
    p.set_defaults(fn=cmd_publish)

    args = parser.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
