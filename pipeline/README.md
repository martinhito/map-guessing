# mapgen: the map pipeline

Every puzzle starts as a number per place from the agency that collects it.
`mapgen` fetches those numbers, keeps a dated copy, and turns them into a
puzzle the game can draw. No map images are sourced from anywhere.

```
datasets/<id>.toml    what to fetch, how to format it, the answer and its lexicon
snapshots/<id>.json   the fetched values + provenance (committed, so builds are repeatable)
geo/                  boundary files the base maps are built from
build/                built cards and preview PNGs (git-ignored)
mapgen/               the code
```

## Commands

Run from `pipeline/` with the repo's virtualenv.

```bash
python -m mapgen list                       # datasets and their status
python -m mapgen fetch [ids] [--refresh]    # pull values from the publisher
python -m mapgen build [ids]                # card JSON + preview PNG in build/
python -m mapgen publish --start 2026-12-09 # schedule one per day into backend/app/seed
python -m mapgen publish --start 2027-01-06 --store db --public-base https://<api host>
                                            # same, straight into DATABASE_URL
python -m mapgen audit                      # build/audit.html: review every seeded puzzle
python -m mapgen enrich <id>                # model-written synonyms (OPENAI_API_KEY)
python -m mapgen basemaps                   # rebuild frontend/public/basemaps/*.json
```

`publish` never overwrites a date that already has a puzzle unless you pass
`--overwrite`; it moves on to the next free day.

## Sources

All keyless. Each fetcher lives in `mapgen/sources.py`.

| `source.type`   | Publisher                                              | Geography  |
|-----------------|--------------------------------------------------------|------------|
| `cdc`           | CDC open data (BRFSS, NCHS) via data.cdc.gov           | US states  |
| `census_popest` | U.S. Census Bureau, Population Estimates (flat file)   | US states  |
| `noaa`          | NOAA NCEI, Climate at a Glance                         | US states  |
| `bls_laus`      | Bureau of Labor Statistics, state unemployment         | US states  |
| `bls_qcew`      | Bureau of Labor Statistics, QCEW wages                 | US states  |
| `worldbank`     | World Bank, World Development Indicators               | Countries  |

Rules the fetchers follow:

- A place the publisher has no figure for is left out and drawn as "no data".
  Nothing is estimated or carried over.
- CDC series use the newest year in which at least 50 of 51 states report, so a
  year with suppressed states is skipped rather than shown with holes.
- World Bank series use each country's latest value from the last six years.
  The spread of years is recorded in the snapshot.

The Census Bureau's main API (ACS: income, rent, commuting, education...) now
requires a key, so there is no fetcher for it yet. With a free key it is a
small addition and would open up a lot of puzzles.

Boundaries: U.S. Census Bureau cartographic boundary files (via `us-atlas`,
pre-projected to Albers USA) and Natural Earth 1:50m countries (via
`world-atlas`), projected here to Equal Earth.

## Adding a puzzle

1. Copy a spec in `datasets/` and edit the `[source]` block.
2. `python -m mapgen fetch <id>` and look at `snapshots/<id>.json`.
3. Write the `[lexicon]`, or run `python -m mapgen enrich <id>` to have a model
   draft it into `<id>.lexicon.json`, then read it. **`synonyms`** are every
   phrasing that should count as right; **`related`** are wrong-but-nearby terms
   that make a miss read as warm; **`[[guided]]`** are one-line nudges.
4. `python -m mapgen build <id>` and open `build/<id>.png`. Check the `clue`
   against the printed extremes: clues name real places and must match the data.
5. Add right and wrong example guesses to `backend/training/labels.json` and run
   `python backend/training/train_matcher.py --check`.

The build refuses a lexicon in which a synonym boils down to the same words as
a related term (for example accepting "aging population" while listing "age" as
merely related), because the matcher could not tell them apart.
