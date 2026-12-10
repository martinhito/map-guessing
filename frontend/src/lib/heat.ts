import { Attempt } from "./types";

/** How close a guess was, as a band. The server returns a similarity that is
 *  at or above the puzzle's threshold only when the guess is right. */
export type HeatKey = "correct" | "burning" | "hot" | "warm" | "cool" | "cold" | "hint";

export interface Heat {
  key: HeatKey;
  label: string;
  level: number; // filled segments on the five-step meter
  emoji: string;
}

export const HEAT: Record<HeatKey, Heat> = {
  correct: { key: "correct", label: "Correct", level: 5, emoji: "🟩" },
  burning: { key: "burning", label: "Burning", level: 4, emoji: "🟥" },
  hot: { key: "hot", label: "Hot", level: 3, emoji: "🟧" },
  warm: { key: "warm", label: "Warm", level: 2, emoji: "🟨" },
  cool: { key: "cool", label: "Cool", level: 1, emoji: "🟦" },
  cold: { key: "cold", label: "Cold", level: 0, emoji: "⬛" },
  hint: { key: "hint", label: "Hint", level: 0, emoji: "🟪" },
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

export const HEAT_ORDER: HeatKey[] = ["cold", "cool", "warm", "hot", "burning", "correct"];
