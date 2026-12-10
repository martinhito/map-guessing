"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Attempt, GameState, GuessResponse, HintResponse } from "@/lib/types";
import { fetchAttempts, fetchHint, fetchPuzzle, fetchPuzzleById, submitGuess } from "@/lib/api";

const initialState: GameState = {
  puzzle: null,
  attempts: [],
  hintsUsed: 0,
  solved: false,
  gameOver: false,
  loading: true,
  busy: false,
  error: null,
  answer: null,
  sourceUrl: null,
  period: null,
};

/** Game state for today's puzzle, or for a specific one when ``puzzleId`` is given. */
export function useGame(puzzleId?: string) {
  const [state, setState] = useState<GameState>(initialState);
  const busy = useRef(false);

  const load = useCallback(async () => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const puzzle = puzzleId ? await fetchPuzzleById(puzzleId) : await fetchPuzzle();
      const saved = await fetchAttempts(puzzle.id);
      const used = saved.gameState?.totalGuesses ?? 0;
      const solved = saved.gameState?.solved ?? false;
      setState({
        ...initialState,
        puzzle,
        attempts: saved.attempts,
        hintsUsed: saved.gameState?.hintsRevealed ?? 0,
        solved,
        gameOver: solved || used >= puzzle.maxGuesses,
        answer: saved.answer,
        sourceUrl: saved.sourceUrl,
        period: saved.period,
        loading: false,
      });
    } catch (error) {
      setState((prev) => ({
        ...prev,
        loading: false,
        error: error instanceof Error ? error.message : "Failed to load puzzle",
      }));
    }
  }, [puzzleId]);

  useEffect(() => {
    load();
  }, [load]);

  const run = useCallback(async <T,>(work: () => Promise<T>, fallback: string): Promise<T | undefined> => {
    if (busy.current) return undefined;
    busy.current = true;
    setState((prev) => ({ ...prev, busy: true, error: null }));
    try {
      return await work();
    } catch (error) {
      setState((prev) => ({ ...prev, error: error instanceof Error ? error.message : fallback }));
      return undefined;
    } finally {
      busy.current = false;
      setState((prev) => ({ ...prev, busy: false }));
    }
  }, []);

  const makeGuess = useCallback(
    async (guess: string): Promise<GuessResponse | undefined> => {
      const puzzle = state.puzzle;
      if (!puzzle || state.gameOver) return undefined;
      return run(async () => {
        const result = await submitGuess(puzzle.id, guess);
        const attempt: Attempt = {
          guess,
          similarity: result.similarity,
          correct: result.correct,
          timestamp: new Date().toISOString(),
          nudge: result.guidedHint,
        };
        setState((prev) => ({
          ...prev,
          attempts: [...prev.attempts, attempt],
          solved: result.correct,
          gameOver: result.gameOver,
          answer: result.answer,
          sourceUrl: result.sourceUrl,
          period: result.period,
        }));
        return result;
      }, "Failed to submit guess");
    },
    [state.puzzle, state.gameOver, run]
  );

  const revealHint = useCallback(async (): Promise<HintResponse | undefined> => {
    const puzzle = state.puzzle;
    if (!puzzle || state.gameOver) return undefined;
    const hint = await run(async () => {
      const result = await fetchHint(puzzle.id);
      const attempt: Attempt = {
        guess: result.hintText,
        similarity: 0,
        correct: false,
        timestamp: new Date().toISOString(),
        isHint: true,
      };
      setState((prev) => ({
        ...prev,
        attempts: [...prev.attempts, attempt],
        hintsUsed: prev.hintsUsed + 1,
        gameOver: result.gameOver ?? false,
      }));
      return result;
    }, "Failed to get hint");
    // A hint can spend the last guess; reload to pick up the revealed answer.
    if (hint?.gameOver) await load();
    return hint;
  }, [state.puzzle, state.gameOver, run, load]);

  return { ...state, makeGuess, revealHint, reload: load };
}
