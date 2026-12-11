import os

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # OpenAI
    openai_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"

    # AWS S3
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "us-east-1"
    s3_bucket_name: str = ""
    s3_puzzle_prefix: str = "puzzles/"

    # Puzzle storage: "db" keeps puzzles and their images in the application
    # database (DATABASE_URL). "s3" reads the old bucket; it exists so the
    # bucket can be copied across with scripts/migrate_s3_to_db.py.
    puzzle_store: str = "db"
    # Puzzles shipped with the code; loaded into an empty database on startup.
    seed_dir: str = "app/seed"
    # Public URL of this API, used to build image links. On Railway this is
    # worked out from RAILWAY_PUBLIC_DOMAIN when not set explicitly.
    public_base_url: str = ""

    # Guess matching: "decision" judges every guess with the local decision
    # model (no API calls). "legacy" keeps each puzzle's stored mode, calling
    # OpenAI for puzzles marked "embedding" or "llm".
    match_engine: str = "decision"

    # Game settings
    default_similarity_threshold: float = 0.85
    max_guesses: int = 7

    # Database
    database_url: str = "sqlite:///./map_guessing.db"

    # Admin
    admin_password: str = "change-me-in-production"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Feature flags
    allow_game_reset: bool = False  # Set to true in dev to allow game state resets

    class Config:
        env_file = ".env"
        extra = "ignore"

    @property
    def use_db_store(self) -> bool:
        return self.puzzle_store != "s3"

    @property
    def base_url(self) -> str:
        if self.public_base_url:
            return self.public_base_url.rstrip("/")
        domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN")
        return f"https://{domain}" if domain else "http://localhost:8000"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
