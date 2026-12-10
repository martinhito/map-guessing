import re
from typing import Optional

from fastapi import APIRouter, Depends, Cookie, Header, HTTPException, Request
from sqlalchemy.orm import Session
from rapidfuzz import fuzz

from app.config import get_settings
from app.db.database import get_db
from app.limiter import limiter
from app.matching import judge
from app.models.puzzle import GuessRequest, GuessResponse, PuzzleMetadata
from app.services.s3 import get_s3_service, S3PuzzleService
from app.services.embedding import get_embedding_service, EmbeddingService
from app.services.llm import get_llm_service, LLMService, LLMUnavailableError
from app.services.similarity import cosine_similarity
from app.services.attempts import AttemptService

router = APIRouter(prefix="/api", tags=["guess"])

_SAFE_PUZZLE_ID = re.compile(r"^[\w-]{1,64}$")


def _validate_puzzle_id(puzzle_id: str) -> None:
    if not _SAFE_PUZZLE_ID.match(puzzle_id):
        raise HTTPException(status_code=400, detail="Invalid puzzle ID format")


MAX_GUESS_LENGTH = 200


def _accepted_phrasings(puzzle: PuzzleMetadata) -> list[str]:
    """The answer plus every synonym written for it when the puzzle was made."""
    phrases = [puzzle.answer]
    if puzzle.answerVariants:
        phrases.extend(v.text for v in puzzle.answerVariants if v.text)
    return phrases


class _Pending:
    """The guess being judged, shaped like a stored attempt."""

    is_hint = False
    is_correct = False

    def __init__(self, guess_text: str, similarity_score: float):
        self.guess_text, self.similarity_score = guess_text, similarity_score


def replay_guided_hints(puzzle: PuzzleMetadata, attempts: list) -> list[Optional[str]]:
    """The nudge each attempt earned, in order (None where there was none).

    A nudge fires when a wrong guess contains one of its trigger words and
    falls in its similarity range. Each nudge is given once; if several match,
    the lowest priority number wins.
    """
    shown: set[str] = set()
    result: list[Optional[str]] = []
    for attempt in attempts:
        best: tuple[int, str] | None = None
        if puzzle.guidedHints and not attempt.is_hint and not attempt.is_correct:
            text = attempt.guess_text.lower()
            for hint in puzzle.guidedHints:
                low, high = hint.similarityRange
                if (
                    hint.hint not in shown
                    and low <= attempt.similarity_score <= high
                    and any(word.lower() in text for word in hint.triggerWords)
                    and (best is None or hint.priority < best[0])
                ):
                    best = (hint.priority, hint.hint)
        if best:
            shown.add(best[1])
        result.append(best[1] if best else None)
    return result


async def _score(
    puzzle: PuzzleMetadata,
    guess_text: str,
    embedding_service: EmbeddingService,
    llm_service: LLMService,
) -> tuple[bool, float]:
    """Return (correct, similarity). similarity >= puzzle.similarityThreshold iff correct."""
    legacy = get_settings().match_engine == "legacy" and puzzle.similarityMode in ("embedding", "llm")
    if not legacy:
        # Local decision model over the stored synonyms: no network, no per-guess cost.
        verdict = judge(
            guess_text,
            _accepted_phrasings(puzzle),
            related=puzzle.relatedTerms,
            threshold=puzzle.similarityThreshold,
        )
        return verdict.correct, verdict.closeness
    return await _score_legacy(puzzle, guess_text, embedding_service, llm_service)


async def _score_legacy(
    puzzle: PuzzleMetadata,
    guess_text: str,
    embedding_service: EmbeddingService,
    llm_service: LLMService,
) -> tuple[bool, float]:
    """The original matcher: fuzzy string match, then OpenAI embeddings, then
    (for "llm" puzzles) a GPT call. Kept behind MATCH_ENGINE=legacy."""
    answer_texts = [text.lower() for text in _accepted_phrasings(puzzle)]
    variant_texts = answer_texts[1:]
    best_fuzzy = max(fuzz.token_sort_ratio(guess_text, text) / 100.0 for text in answer_texts)

    if best_fuzzy >= 0.90:
        return True, max(best_fuzzy, puzzle.similarityThreshold)

    guess_embedding = await embedding_service.embed(guess_text)
    best_similarity = cosine_similarity(puzzle.answerEmbedding or [], guess_embedding)
    for variant in puzzle.answerVariants or []:
        if variant.embedding:
            best_similarity = max(best_similarity, cosine_similarity(variant.embedding, guess_embedding))
    similarity = max(best_similarity, best_fuzzy)

    if similarity >= puzzle.similarityThreshold:
        return True, similarity
    if puzzle.similarityMode == "llm":
        try:
            is_correct, _ = await llm_service.check_guess_match(
                answer=puzzle.answer,
                guess=guess_text,
                variants=variant_texts or None,
            )
        except LLMUnavailableError:
            raise HTTPException(
                status_code=503,
                detail="Guess evaluation service temporarily unavailable. Please try again.",
            )
        if is_correct:
            return True, max(similarity, puzzle.similarityThreshold)
    return False, similarity


@router.post("/puzzle/{puzzle_id}/guess", response_model=GuessResponse)
@limiter.limit("60/minute")
async def submit_guess(
    request: Request,
    puzzle_id: str,
    body: GuessRequest,
    player_id: Optional[str] = Cookie(None),
    x_player_id: Optional[str] = Header(None),
    s3_service: S3PuzzleService = Depends(get_s3_service),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_service: LLMService = Depends(get_llm_service),
    db: Session = Depends(get_db),
):
    """Submit a guess and get similarity score."""
    _validate_puzzle_id(puzzle_id)

    # Accept player ID from header (mobile) or cookie (desktop)
    effective_player_id = x_player_id or player_id
    if not effective_player_id:
        raise HTTPException(status_code=400, detail="Player ID required")

    if not body.guess or not body.guess.strip():
        raise HTTPException(status_code=400, detail="Guess cannot be empty")

    # Get puzzle data
    try:
        puzzle = s3_service.get_puzzle(puzzle_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    attempt_service = AttemptService(db)

    # Check current game state
    game_state = attempt_service.get_game_state(effective_player_id, puzzle_id)

    # Already solved
    if game_state and game_state.solved:
        return GuessResponse(
            correct=True,
            gameOver=True,
            similarity=1.0,
            remainingGuesses=puzzle.maxGuesses - game_state.total_guesses,
            message="Already solved!",
            answer=puzzle.answer,
            attemptsUsed=game_state.total_guesses,
            sourceUrl=puzzle.sourceUrl,
        )

    # Out of guesses
    if game_state and game_state.total_guesses >= puzzle.maxGuesses:
        return GuessResponse(
            correct=False,
            gameOver=True,
            similarity=0.0,
            remainingGuesses=0,
            message="No guesses remaining",
            answer=puzzle.answer,
            attemptsUsed=game_state.total_guesses,
            sourceUrl=puzzle.sourceUrl,
        )

    guess_text = body.guess.strip().lower()[:MAX_GUESS_LENGTH]
    is_correct, similarity = await _score(puzzle, guess_text, embedding_service, llm_service)

    # A near miss may earn a free nudge (it does not cost a guess).
    guided_hint_text = None
    if not is_correct:
        prior = attempt_service.get_user_attempts(effective_player_id, puzzle_id)
        guided_hint_text = replay_guided_hints(puzzle, [*prior, _Pending(guess_text, similarity)])[-1]

    # Record attempt
    updated_state = attempt_service.record_attempt(
        user_id=effective_player_id,
        puzzle_date=puzzle_id,
        guess_text=guess_text,
        similarity_score=similarity,
        is_correct=is_correct,
    )

    remaining = max(puzzle.maxGuesses - updated_state.total_guesses, 0)
    game_over = is_correct or remaining == 0

    if is_correct:
        message = "Correct! You got it!"
    elif remaining > 0:
        message = "Keep trying!"
    else:
        message = "Out of guesses"

    return GuessResponse(
        correct=is_correct,
        gameOver=game_over,
        similarity=similarity,
        remainingGuesses=remaining,
        message=message,
        answer=puzzle.answer if game_over else None,
        attemptsUsed=updated_state.total_guesses,
        sourceUrl=puzzle.sourceUrl if game_over else None,
        period=(puzzle.provenance or {}).get("period") if game_over else None,
        guidedHint=guided_hint_text,
    )


@router.post("/puzzle/{puzzle_id}/reset")
async def reset_game(
    puzzle_id: str,
    player_id: Optional[str] = Cookie(None),
    x_player_id: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    """Reset game state for debugging. Only available when ALLOW_GAME_RESET=true."""
    settings = get_settings()
    if not settings.allow_game_reset:
        raise HTTPException(status_code=403, detail="Game reset is not enabled on this server")

    _validate_puzzle_id(puzzle_id)

    effective_player_id = x_player_id or player_id
    if not effective_player_id:
        raise HTTPException(status_code=400, detail="Player ID required")

    attempt_service = AttemptService(db)
    attempt_service.reset_game(effective_player_id, puzzle_id)

    return {"success": True, "message": f"Game reset for puzzle {puzzle_id}"}
