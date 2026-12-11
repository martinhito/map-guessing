import { Attempt } from "./types";

/** How close a guess was, as a band. The server returns a similarity that is
 *  at or above the puzzle's threshold only when the guess is right. */
export type HeatKey = "correct" | "burning" | "hot" | "warm" | "cool" | "cold" | "hint";

export interface Heat {
  key: HeatKey;
  label: string;
  step: number; // position on the six-step scale, 1 = coldest, 6 = correct; 0 for hints
  emoji: string;
}

export const HEAT: Record<HeatKey, Heat> = {
  correct: { key: "correct", label: "Correct", step: 6, emoji: "🟩" },
  burning: { key: "burning", label: "Burning", step: 5, emoji: "🟥" },
  hot: { key: "hot", label: "Hot", step: 4, emoji: "🟧" },
  warm: { key: "warm", label: "Warm", step: 3, emoji: "🟨" },
  cool: { key: "cool", label: "Cool", step: 2, emoji: "🟦" },
  cold: { key: "cold", label: "Cold", step: 1, emoji: "⬛" },
  hint: { key: "hint", label: "Hint", step: 0, emoji: "🟪" },
};

export function heatOf(attempt: Attempt, threshold: number): Heat {
  if (attempt.isHint) return HEAT.hint;
  if (attempt.correct) return HEAT.correct;
  const ratio = threshold > 0 ? attempt.similarity / threshold : 0;
  if (ratio >= 0.85) return HEAT.burning;
  if (ratio >= 0.7) return HEAT.hot;
  if (ratio >= 0.55) return HEAT.warm;
  if (ratio >= 0.4) return HEAT.cool;
  return HEAT.cold;
}

/** "seven" for 7, so copy can follow the puzzle's own guess limit. */
export function spellCount(n: number): string {
  return ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][n] ?? String(n);
}

export const HEAT_ORDER: HeatKey[] = ["cold", "cool", "warm", "hot", "burning", "correct"];
