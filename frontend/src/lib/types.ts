/** One region's entry in a generated map. */
export interface MapRegion {
  v: number; // value
  l: string; // formatted label, e.g. "36%"
  c: number; // colour class, 0 = lowest
  s?: number; // label font size in basemap units; 0 or absent = no in-map label
}

/** Data for a map drawn in the browser. Built by pipeline/mapgen. */
export interface MapData {
  basemap: "us-states" | "world";
  labelMode: "all" | "hover";
  palette: { name: string; light: string[]; dark: string[]; ui?: { light: string[]; dark: string[] } };
  breaks: number[];
  breakLabels: string[];
  regions: Record<string, MapRegion>;
  missing: number;
}

export interface BasemapRegion {
  id: string;
  name: string;
  abbr?: string;
  d: string;
  c: [number, number]; // label anchor
  r: number; // clearance around the anchor
  callout?: [number, number];
}

export interface Basemap {
  id: string;
  label: string;
  unit: string;
  viewBox: [number, number, number, number];
  sphere?: string;
  graticule?: string;
  regions: BasemapRegion[];
}

export interface PuzzleResponse {
  id: string;
  imageUrl: string;
  maxGuesses: number;
  similarityThreshold: number;
  prompt: string;
  hintsAvailable: number;
  sourceText: string | null;
  map: MapData | null; // null for older, image-only puzzles
  number: number | null;
}

export interface GuessResponse {
  correct: boolean;
  gameOver: boolean;
  similarity: number;
  remainingGuesses: number;
  message: string;
  answer: string | null;
  attemptsUsed: number;
  sourceUrl: string | null;
  period: string | null;
  guidedHint: string | null;
}

export interface HintResponse {
  hintIndex: number;
  hintText: string;
  hintsRemaining: number;
  remainingGuesses?: number; // hints cost a guess
  gameOver?: boolean;
}

export interface Attempt {
  guess: string; // for hints, the hint text
  similarity: number; // 0 for hints
  correct: boolean;
  timestamp: string;
  isHint?: boolean;
  nudge?: string | null; // free pointer returned with a near miss
}

export interface GameStateResponse {
  solved: boolean;
  totalGuesses: number;
  hintsRevealed: number;
}

export interface AttemptsResponse {
  attempts: Attempt[];
  gameState: GameStateResponse | null;
  answer: string | null;
  sourceUrl: string | null;
  period: string | null;
}

export interface PlayerStats {
  totalPlayed: number;
  totalSolved: number;
  successRate: number;
  currentStreak: number;
  maxStreak: number;
  averageGuesses: number;
  guessDistribution: Record<string, number>;
  hintsUsed: number;
}

export interface GameState {
  puzzle: PuzzleResponse | null;
  attempts: Attempt[]; // oldest first
  hintsUsed: number;
  solved: boolean;
  gameOver: boolean;
  loading: boolean; // first load
  busy: boolean; // a guess or hint is in flight
  error: string | null;
  answer: string | null;
  sourceUrl: string | null;
  period: string | null;
}
