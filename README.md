# Can You Guess the Map?

A daily game: one choropleth map with its title removed. Work out what it shows
in seven guesses.

- **Maps are generated, not found.** A pipeline pulls figures straight from the
  publishing agency (CDC, Census Bureau, NOAA, BLS, World Bank) and the browser
  draws the map from that data. See [`pipeline/README.md`](pipeline/README.md).
- **Guesses are judged locally.** A model writes each puzzle's synonyms once,
  when the puzzle is made. At play time a small decision tree compares the guess
  with those synonyms. No embedding or LLM call per guess.
- **One database, no bucket.** Puzzles, their preview images and player
  attempts all live in the app's database: SQLite locally, Postgres on Railway.

## Layout

```
pipeline/     mapgen: fetch data, build maps, publish puzzles
backend/      FastAPI: puzzles, guesses, hints, stats, admin
  app/matching/   the guess-matching decision model
  training/       its labelled guesses and training script
  tests/
frontend/     Next.js: the game and the admin screens
  public/basemaps/  pre-projected geometry the maps are drawn on
ios/          SwiftUI client (uses the same API; shows the PNG render)
scripts/      older helpers for image-based puzzles
```

## Run it locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt -r pipeline/requirements.txt

# 1. API on :8000. An empty database is filled from backend/app/seed on startup.
cd backend && ALLOW_GAME_RESET=true ../.venv/bin/uvicorn app.main:app --reload

# 2. Site on :3000
cd frontend && npm install && npm run dev
```

To review every seeded puzzle on one page (map, answer, source, hints,
accepted phrasings): `cd pipeline && ../.venv/bin/python -m mapgen audit`.

## How a guess is judged

1. **Authoring time, once per puzzle.** A model (or a person) writes the
   accepted phrasings of the answer, a list of related-but-wrong terms, and a
   few nudges. These are stored with the puzzle.
2. **Play time, every guess.** `backend/app/matching`:
   - strips filler ("map of", "by state", "rate", "percent of people"), stems
     lightly and tolerates typos;
   - measures the guess against each accepted phrasing (word overlap, coverage,
     character similarity, negation);
   - a depth-4 decision tree turns those numbers into right or wrong;
   - a guess that disagrees with the answer about a negation ("with" versus
     "without health insurance") is always wrong.
3. A miss is graded cold to burning from its word overlap and whether it lands
   on a related term, and may trigger a nudge.

Retrain or check the tree:

```bash
.venv/bin/pip install -r backend/training/requirements.txt
.venv/bin/python backend/training/train_matcher.py --check   # held-out accuracy, no write
.venv/bin/python backend/training/train_matcher.py           # also writes decision_tree.json
.venv/bin/python backend/training/train_matcher.py --extra real_guesses.jsonl
```

Accuracy is measured by holding whole puzzles out. The labelled guesses in
`backend/training/labels.json` were written by hand alongside the synonyms, so
treat the score as an upper bound until real player guesses are added with
`--extra`.

Puzzles made before this change keep working: their stored synonyms feed the
same decision model. Set `MATCH_ENGINE=legacy` to send puzzles marked
`embedding` or `llm` back through OpenAI as before.

## Tests

```bash
cd backend && ../.venv/bin/python -m pytest tests -q
cd frontend && npx tsc --noEmit && npm run build
```

## API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/puzzle` | GET | Today's puzzle: map data, never the answer |
| `/api/puzzle/{id}` | GET | A specific puzzle |
| `/api/puzzle/{id}/guess` | POST | Submit a guess |
| `/api/puzzle/{id}/attempts` | GET | A player's guesses so far |
| `/api/puzzle/{id}/hint` | GET | Next hint (costs a guess) |
| `/api/player/stats` | GET | Streaks and guess distribution |
| `/health` | GET | Health check |

"Today" is the admin's active puzzle if set, else whatever the calendar has for
the date (US Eastern), else the puzzle whose id is the date, else the most
recent earlier puzzle.

## Puzzle storage

Everything is in the database named by `DATABASE_URL`, in a `stored_objects`
table keyed by path:

```
puzzles/index.json             all puzzles, the daily schedule, the endless pool
puzzles/2026-12-09.json        one puzzle
puzzles/images/2026-12-09.png  static render (link previews, iOS, admin thumbnails)
```

Images are served at `/puzzle-assets/puzzles/images/...`. Puzzle documents hold
the answers and are never served.

- **Seeding.** `backend/app/seed/` ships with the code. On startup, any seed
  puzzle the database lacks is added; existing puzzles are never overwritten.
- **Adding puzzles.** Rebuild the seed folder (`python -m mapgen publish --start
  <date>`) and deploy, or write straight to a database with
  `DATABASE_URL=... python -m mapgen publish --store db --public-base https://<api host> --start <date>`.
- **Moving off S3.** `scripts/migrate_s3_to_db.py` copies the old bucket into
  the database and rewrites image links. It only reads the bucket.

A generated puzzle carries a `map` block (values, labels and colour classes per
region) and a `provenance` block (publisher, series, period, retrieval time).

## Configuration

Backend (`backend/.env`, see `.env.example`):

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | Puzzles, images and player attempts. Railway's `postgres://` URL works as is | `sqlite:///./map_guessing.db` |
| `PUBLIC_BASE_URL` | This API's public URL, for image links. On Railway it is taken from `RAILWAY_PUBLIC_DOMAIN` | `http://localhost:8000` |
| `PUZZLE_STORE` | `db`, or `s3` to keep reading the old bucket | `db` |
| `MATCH_ENGINE` | `decision` or `legacy` | `decision` |
| `OPENAI_API_KEY` | Authoring only (synonym generation), and `legacy` matching | empty |
| `ADMIN_PASSWORD` | Admin screens | change it |
| `ALLOW_GAME_RESET` | Enables the reset endpoint (dev only) | `false` |

Frontend: `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

Deployment notes are in [`DEPLOYMENT.md`](DEPLOYMENT.md).
