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

    # Puzzle storage: "s3", "local", or "auto" (S3 when a bucket is configured,
    # otherwise the puzzle_store/ directory written by the map pipeline).
    puzzle_store: str = "auto"
    puzzle_store_dir: str = "puzzle_store"
    public_base_url: str = "http://localhost:8000"  # used for local image URLs

    # Guess matching: "decision" judges every guess with the local decision
    # model (no API calls). "legacy" keeps each puzzle's stored mode, calling
    # OpenAI for puzzles marked "embedding" or "llm".
    match_engine: str = "decision"

    # Game settings
    default_similarity_threshold: float = 0.85
    max_guesses: int = 6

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
    def use_local_store(self) -> bool:
        if self.puzzle_store == "auto":
            return not self.s3_bucket_name
        return self.puzzle_store == "local"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
