from contextlib import asynccontextmanager

from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.config import get_settings
from app.routes import puzzle, guess, hints, admin
from app.services.s3 import get_s3_service
from app.services.seed import seed_puzzles
from app.db.database import engine
from app.db.models import Base
from app.limiter import limiter


def run_migrations(engine):
    """Add columns introduced after a table was first created.

    Checks the live schema rather than trying the ALTER and catching the
    failure, because SQLite and Postgres report "already exists" differently.
    """
    from sqlalchemy import inspect, text

    columns = {c["name"] for c in inspect(engine).get_columns("user_attempts")}
    if "is_hint" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE user_attempts ADD COLUMN is_hint BOOLEAN DEFAULT FALSE"))
        print("Migration: Added is_hint column to user_attempts")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Create database tables
    Base.metadata.create_all(bind=engine)
    # Run migrations for new columns
    run_migrations(engine)
    # Load any puzzles shipped with the code that the database lacks
    if get_settings().use_db_store:
        added = seed_puzzles(get_s3_service(), get_settings().seed_dir)
        if added:
            print(f"Seeded or refreshed {len(added)} puzzles: {added[0]} .. {added[-1]}")
    yield
    # Shutdown: cleanup if needed


app = FastAPI(
    title="Map Guessing API",
    description="Wordle-like game for guessing what maps represent",
    version="1.0.0",
    lifespan=lifespan,
)

# Rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",  # Next.js dev server
        "http://127.0.0.1:3000",
        "http://localhost:3050",
        "http://127.0.0.1:3050",
        "http://localhost:3100",
        "http://127.0.0.1:3100",
        "https://map-guessing.vercel.app",
        "https://canyouguessthemap.com",  # Production
        "https://www.canyouguessthemap.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-Player-ID", "X-Admin-Password"],
    expose_headers=["X-Player-ID"],
)

@app.get("/puzzle-assets/{key:path}")
async def puzzle_asset(key: str):
    """Serve a stored image. Puzzle documents hold the answers and are never served here."""
    if not get_settings().use_db_store or "/images/" not in key or key.endswith(".json"):
        raise HTTPException(status_code=404, detail="Not found")
    try:
        found = get_s3_service().s3_client.get_object(Bucket="", Key=key)
    except ClientError:
        raise HTTPException(status_code=404, detail="Not found")
    return Response(
        content=found["Body"].read(),
        media_type=found.get("ContentType", "application/octet-stream"),
        headers={"Cache-Control": "public, max-age=86400"},
    )


# Include routers
app.include_router(puzzle.router)
app.include_router(guess.router)
app.include_router(hints.router)
app.include_router(admin.router)


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.get("/")
async def root():
    return {
        "name": "Map Guessing API",
        "version": "1.0.0",
        "docs": "/docs",
    }
