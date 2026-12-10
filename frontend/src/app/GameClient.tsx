"use client";

import { useEffect, useState } from "react";
import GuessPanel from "@/components/GuessPanel";
import HelpModal from "@/components/HelpModal";
import MapPlate from "@/components/MapPlate";
import ResultModal from "@/components/ResultModal";
import { useGame } from "@/hooks/useGame";
import { resetPuzzle } from "@/lib/api";

interface Props {
  /** Play a specific puzzle instead of today's (admin preview). */
  puzzleId?: string;
}

const HELP_SEEN_KEY = "map_guess_help_seen";

function formatDate(id: string): string {
  const parsed = /^\d{4}-\d{2}-\d{2}$/.test(id) ? new Date(`${id}T12:00:00`) : null;
  return parsed
    ? parsed.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" })
    : id;
}

export default function GameClient({ puzzleId }: Props) {
  const game = useGame(puzzleId);
  const { puzzle, attempts, solved, gameOver, loading, error, answer } = game;
  const [showResult, setShowResult] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark" | null>(null);
  const [canReset, setCanReset] = useState(false);

  useEffect(() => {
    setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
    setCanReset(["localhost", "127.0.0.1"].includes(window.location.hostname));
    if (!localStorage.getItem(HELP_SEEN_KEY)) {
      setShowHelp(true);
      localStorage.setItem(HELP_SEEN_KEY, "1");
    }
  }, []);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    setTheme(next);
  };

  const guess = async (text: string) => {
    const result = await game.makeGuess(text);
    if (result?.gameOver) setTimeout(() => setShowResult(true), 900);
    return result;
  };

  return (
    <div className="page">
      <header className="masthead">
        <div className="masthead-inner">
          <a className="brand" href="/">
            <svg className="brand-mark" viewBox="0 0 40 40" aria-hidden="true">
              <circle cx="20" cy="20" r="18" />
              <path className="needle-n" d="M20 5l5 15h-10z" />
              <path className="needle-s" d="M20 35l-5-15h10z" />
              <circle className="pin" cx="20" cy="20" r="2.2" />
            </svg>
            <span>
              <strong>Can You Guess the Map?</strong>
              <em>One untitled map a day</em>
            </span>
          </a>
          <div className="masthead-meta">
            {puzzle && <span className="dateline">{formatDate(puzzle.id)}</span>}
            <button type="button" className="icon-btn" onClick={toggleTheme} aria-label="Switch between light and dark">
              {theme === "dark" ? (
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5" />
                </svg>
              ) : (
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M20 14.5A8 8 0 019.5 4a8 8 0 1010.5 10.5z" />
                </svg>
              )}
            </button>
            <button type="button" className="icon-btn" onClick={() => setShowHelp(true)} aria-label="How to play">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                <circle cx="12" cy="12" r="9.5" />
                <path d="M9.4 9.3a2.7 2.7 0 015.2 1c0 1.8-2.6 2.2-2.6 3.9" />
                <circle cx="12" cy="17.2" r="0.6" fill="currentColor" />
              </svg>
            </button>
          </div>
        </div>
      </header>

      <main className="stage">
        {loading && !puzzle ? (
          <div className="state">
            <span className="spinner" />
            <p>Unrolling today&rsquo;s map…</p>
          </div>
        ) : !puzzle ? (
          <div className="state">
            <h2>No map on the table.</h2>
            <p>{error ?? "There is no puzzle scheduled right now."}</p>
            <button type="button" className="btn" onClick={game.reload}>
              Try again
            </button>
          </div>
        ) : (
          <div className="board">
            <MapPlate
              puzzle={puzzle}
              answer={gameOver ? answer : null}
              solved={solved}
              sourceUrl={game.sourceUrl}
              period={game.period}
            />
            <GuessPanel
              puzzle={puzzle}
              attempts={attempts}
              hintsUsed={game.hintsUsed}
              gameOver={gameOver}
              solved={solved}
              busy={game.busy}
              error={error}
              onGuess={guess}
              onHint={game.revealHint}
              onShowResult={() => setShowResult(true)}
            />
          </div>
        )}
      </main>

      <footer className="colophon">
        <p>
          Maps are drawn from figures published by the agencies that collect them. Boundaries: U.S. Census Bureau and
          Natural Earth.
        </p>
        {canReset && puzzle && (
          <button
            type="button"
            className="link-btn"
            onClick={async () => {
              if (await resetPuzzle(puzzle.id)) window.location.reload();
            }}
          >
            Reset this puzzle (local only)
          </button>
        )}
      </footer>

      {showResult && puzzle && answer && (
        <ResultModal
          puzzle={puzzle}
          solved={solved}
          answer={answer}
          attempts={attempts}
          sourceUrl={game.sourceUrl}
          period={game.period}
          onClose={() => setShowResult(false)}
        />
      )}
      {showHelp && <HelpModal onClose={() => setShowHelp(false)} />}
    </div>
  );
}
