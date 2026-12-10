from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Index, LargeBinary
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class UserAttempt(Base):
    """Records individual guess attempts and hints."""

    __tablename__ = "user_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(64), nullable=False, index=True)
    puzzle_date = Column(String(10), nullable=False, index=True)
    guess_text = Column(String(512), nullable=False)  # For hints, stores hint text
    similarity_score = Column(Float, nullable=False)  # 0 for hints
    is_correct = Column(Boolean, default=False)
    is_hint = Column(Boolean, default=False)  # True if this is a hint, not a guess
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_user_puzzle_date", "user_id", "puzzle_date"),
    )


class DailyGameState(Base):
    """Tracks overall game state per user per day."""

    __tablename__ = "daily_game_state"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(64), nullable=False)
    puzzle_date = Column(String(10), nullable=False)
    solved = Column(Boolean, default=False)
    total_guesses = Column(Integer, default=0)
    hints_revealed = Column(Integer, default=0)

    __table_args__ = (
        Index("ix_user_date_unique", "user_id", "puzzle_date", unique=True),
    )


class StoredObject(Base):
    """A puzzle document, the puzzle index, or a preview image, keyed by path.

    Replaces the S3 bucket: the keys are the ones the bucket used.
    """

    __tablename__ = "stored_objects"

    key = Column(String(255), primary_key=True)
    content_type = Column(String(100), nullable=False, default="application/octet-stream")
    body = Column(LargeBinary, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
