"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { HEAT, heatOf } from "@/lib/heat";
import { Attempt, PuzzleResponse } from "@/lib/types";

interface Props {
  puzzle: PuzzleResponse;
  attempts: Attempt[];
  hintsUsed: number;
  gameOver: boolean;
  solved: boolean;
  busy: boolean;
  error: string | null;
  onGuess: (guess: string) => Promise<unknown>;
  onHint: () => Promise<unknown>;
  onShowResult: () => void;
}

export default function GuessPanel({
  puzzle,
  attempts,
  hintsUsed,
  gameOver,
  solved,
  busy,
  error,
  onGuess,
  onHint,
  onShowResult,
}: Props) {
  const [value, setValue] = useState("");
  const [shake, setShake] = useState(false);
  const [confirmHint, setConfirmHint] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const left = puzzle.maxGuesses - attempts.length;
  const hintsLeft = puzzle.hintsAvailable - hintsUsed;
  const guessed = attempts.filter((a) => !a.isHint).map((a) => a.guess.trim().toLowerCase());

  // Typing straight away on a desktop; on a phone, focusing would pop the
  // keyboard over the map before the player has looked at it.
  useEffect(() => {
    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) inputRef.current?.focus();
  }, []);

  // A miss shakes the field; the timer just clears the class.
  useEffect(() => {
    if (!shake) return;
    const timer = setTimeout(() => setShake(false), 450);
    return () => clearTimeout(timer);
  }, [shake]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const guess = value.trim();
    if (!guess || busy || gameOver) return;
    if (guessed.includes(guess.toLowerCase())) {
      setShake(true);
      setNotice("You already tried that one.");
      return;
    }
    setNotice(null);
    const result = (await onGuess(guess)) as { correct?: boolean } | undefined;
    if (result) {
      setValue("");
      if (!result.correct) setShake(true);
      inputRef.current?.focus();
    }
  };

  const takeHint = async () => {
    setConfirmHint(false);
    await onHint();
  };

  return (
    <section className="notes" aria-label="Your guesses">
      <header className="notes-head">
        <p className="eyebrow">Field notes</p>
        <h2>What is this a map of?</h2>
        <p className="notes-sub">
          {gameOver
            ? solved
              ? "You named it. Come back tomorrow for a new plate."
              : "Out of guesses. The title is back on the plate."
            : "Name the statistic. Every miss tells you how warm you are."}
        </p>
      </header>

      {!gameOver && (
        <form className={`guess-form${shake ? " is-shaking" : ""}`} onSubmit={submit}>
          <label htmlFor="guess" className="sr-only">
            Your guess
          </label>
          <input
            id="guess"
            ref={inputRef}
            value={value}
            onChange={(event) => {
              setValue(event.target.value);
              setNotice(null);
            }}
            placeholder="e.g. median home price"
            maxLength={120}
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            enterKeyHint="go"
            disabled={busy}
          />
          <button type="submit" disabled={busy || !value.trim()} aria-label="Submit guess">
            {busy ? (
              <span className="spinner small" />
            ) : (
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            )}
          </button>
        </form>
      )}

      {(error || notice) && (
        <p className="notes-error" role="alert">
          {error ?? notice}
        </p>
      )}

      {/* Announced to screen readers as each result arrives. */}
      <ol className="log" aria-live="polite">
        {Array.from({ length: puzzle.maxGuesses }).map((_, i) => {
          const attempt = attempts[i];
          if (!attempt) {
            return (
              <li key={i} className={`log-row is-empty${i === attempts.length && !gameOver ? " is-next" : ""}`}>
                <span className="log-n">{i + 1}</span>
                <span className="log-blank" />
              </li>
            );
          }
          const heat = heatOf(attempt, puzzle.similarityThreshold);
          return (
            <li key={i} className={`log-row heat-${heat.key}`}>
              <span className="log-n" aria-hidden="true">
                {i + 1}
              </span>
              <div className="log-main">
                <p className="log-guess">{attempt.isHint ? <em>{attempt.guess}</em> : attempt.guess}</p>
                {attempt.nudge && <p className="log-nudge">{attempt.nudge}</p>}
              </div>
              <div className="log-heat">
                {!attempt.isHint && (
                  <span className="meter" aria-hidden="true">
                    {[1, 2, 3, 4, 5].map((step) => (
                      <i key={step} className={step <= heat.level ? "on" : ""} />
                    ))}
                  </span>
                )}
                <span className="log-label">{heat.label}</span>
              </div>
            </li>
          );
        })}
      </ol>

      <footer className="notes-foot">
        {gameOver ? (
          <button type="button" className="btn primary" onClick={onShowResult}>
            See results &amp; share
          </button>
        ) : (
          <>
            <span className="count">
              <strong>{left}</strong> {left === 1 ? "guess" : "guesses"} left
            </span>
            {hintsLeft > 0 &&
              (confirmHint ? (
                <span className="hint-confirm">
                  Spend a guess on a hint?
                  <button type="button" className="btn small" onClick={takeHint} disabled={busy}>
                    Yes
                  </button>
                  <button type="button" className="btn small ghost" onClick={() => setConfirmHint(false)}>
                    No
                  </button>
                </span>
              ) : (
                <button
                  type="button"
                  className="btn ghost"
                  onClick={() => setConfirmHint(true)}
                  disabled={busy || left <= 1}
                  title={left <= 1 ? "A hint costs a guess, and this is your last one" : "A hint costs one guess"}
                >
                  <span className="hint-dot" /> Hint · {hintsLeft} left
                </button>
              ))}
          </>
        )}
      </footer>

      <ul className="key" aria-label="What the labels mean">
        {(["cold", "cool", "warm", "hot", "burning"] as const).map((k) => (
          <li key={k} className={`heat-${k}`}>
            <i /> {HEAT[k].label}
          </li>
        ))}
      </ul>
    </section>
  );
}
