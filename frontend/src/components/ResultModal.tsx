"use client";

import { useEffect, useState } from "react";
import Modal from "./Modal";
import { fetchStats } from "@/lib/api";
import { heatOf } from "@/lib/heat";
import { Attempt, PlayerStats, PuzzleResponse } from "@/lib/types";

interface Props {
  puzzle: PuzzleResponse;
  solved: boolean;
  answer: string;
  attempts: Attempt[];
  sourceUrl: string | null;
  period: string | null;
  onClose: () => void;
}

const SITE = "canyouguessthemap.com";

/** Time until the next puzzle: midnight in New York, which is when the server rolls over. */
function untilNextPuzzle(): string {
  const now = new Date();
  const ny = new Date(now.toLocaleString("en-US", { timeZone: "America/New_York" }));
  const midnight = new Date(ny);
  midnight.setHours(24, 0, 0, 0);
  const seconds = Math.max(0, Math.floor((midnight.getTime() - ny.getTime()) / 1000));
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(Math.floor(seconds / 3600))}:${pad(Math.floor((seconds % 3600) / 60))}:${pad(seconds % 60)}`;
}

export default function ResultModal({ puzzle, solved, answer, attempts, sourceUrl, period, onClose }: Props) {
  const [stats, setStats] = useState<PlayerStats | null>(null);
  const [countdown, setCountdown] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    fetchStats().then(setStats).catch(() => setStats(null));
  }, []);

  useEffect(() => {
    setCountdown(untilNextPuzzle());
    const timer = setInterval(() => setCountdown(untilNextPuzzle()), 1000);
    return () => clearInterval(timer);
  }, []);

  const used = attempts.length;
  const squares = attempts.map((a) => heatOf(a, puzzle.similarityThreshold).emoji).join("");
  const shareText = [
    `Can You Guess the Map? №${puzzle.number ?? puzzle.id}`,
    `${solved ? used : "X"}/${puzzle.maxGuesses}  ${squares}`,
    `https://${SITE}`,
  ].join("\n");

  const share = async () => {
    try {
      if (navigator.share && /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent)) {
        await navigator.share({ text: shareText });
        return;
      }
      await navigator.clipboard.writeText(shareText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2200);
    } catch {
      // Dismissed share sheet or blocked clipboard: nothing to recover.
    }
  };

  const distribution = stats?.guessDistribution ?? {};
  const most = Math.max(1, ...Object.values(distribution));

  return (
    <Modal title="Result" onClose={onClose}>
      <div className={`stamp ${solved ? "is-solved" : "is-missed"}`}>
        {solved ? `Solved in ${used}` : "Unsolved"}
      </div>
      <p className="eyebrow">Map № {puzzle.number ? String(puzzle.number).padStart(3, "0") : puzzle.id} showed</p>
      <h2 className="modal-title answer">{answer}</h2>
      {puzzle.sourceText && (
        <p className="modal-source">
          {puzzle.sourceText}
          {period && <> · {period}</>}
          {sourceUrl && (
            <>
              {" · "}
              <a href={sourceUrl} target="_blank" rel="noopener noreferrer">
                see the data
              </a>
            </>
          )}
        </p>
      )}

      <div className="trail" aria-label="Your guesses">
        {attempts.map((attempt, i) => {
          const heat = heatOf(attempt, puzzle.similarityThreshold);
          return (
            <span
              key={i}
              className={`trail-chip ${heat.step ? `s${heat.step - 1}` : "is-hint"}`}
              title={`${attempt.guess} · ${heat.label}`}
            >
              {i + 1}
            </span>
          );
        })}
      </div>

      {stats && stats.totalPlayed > 0 && (
        <>
          <dl className="stats">
            <div>
              <dt>Played</dt>
              <dd>{stats.totalPlayed}</dd>
            </div>
            <div>
              <dt>Solved</dt>
              <dd>{Math.round(stats.successRate * 100)}%</dd>
            </div>
            <div>
              <dt>Streak</dt>
              <dd>{stats.currentStreak}</dd>
            </div>
            <div>
              <dt>Best</dt>
              <dd>{stats.maxStreak}</dd>
            </div>
          </dl>
          <div className="dist" aria-label="Guesses needed on solved maps">
            {Array.from({ length: puzzle.maxGuesses }).map((_, i) => {
              const count = distribution[String(i + 1)] ?? 0;
              return (
                <div key={i} className={`dist-row${solved && used === i + 1 ? " is-today" : ""}`}>
                  <span>{i + 1}</span>
                  <i style={{ width: `${Math.max(count ? 8 : 2, (count / most) * 100)}%` }} />
                  <b>{count}</b>
                </div>
              );
            })}
          </div>
        </>
      )}

      <div className="result-actions">
        <div className="next">
          <span>Next map in</span>
          <strong suppressHydrationWarning>{countdown}</strong>
        </div>
        <button type="button" className="btn primary" onClick={share}>
          {copied ? "Copied to clipboard" : "Share result"}
        </button>
      </div>
    </Modal>
  );
}
