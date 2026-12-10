import { CSSProperties } from "react";
import { MapData } from "./types";

/** Readable ink for a fill: dark on light colours, light on dark ones. */
export function inkFor(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.42 ? "#1f1b2e" : "#ffffff";
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Darker always means more, in both themes. Puzzles built before that rule
 *  carry a dark-mode ramp that runs the other way (dim = low, bright = high);
 *  for those, dark mode uses the light ramp instead. */
export function darkSteps(light: string[], dark: string[]): string[] {
  return dark.length && luminance(dark[0]) > luminance(dark[dark.length - 1]) ? dark : light;
}

// Used for older image-only puzzles, which carry no palette of their own.
const FALLBACK = {
  light: ["#ffe0ab", "#f5b06f", "#d98a50", "#b46538", "#8c452c", "#5f2623"],
  dark: ["#ffe6b8", "#f8ba7c", "#e0975f", "#c0764a", "#9c573d", "#783a33"],
};

function sixSteps(colors: string[]): string[] {
  if (colors.length === 6) return colors;
  return Array.from({ length: 6 }, (_, i) => colors[Math.round((i * (colors.length - 1)) / 5)]);
}

/** The day's six interface colours, light and dark. */
export function uiRamp(map: MapData | null): { light: string[]; dark: string[] } {
  if (!map) return FALLBACK;
  const { light, dark } = map.palette.ui ?? { light: sixSteps(map.palette.light), dark: sixSteps(map.palette.dark) };
  return { light, dark: darkSteps(light, dark) };
}

/** The ramp as CSS variables for the whole page. globals.css picks the light
 *  or dark set, so switching theme repaints without re-rendering. */
export function rampVars(map: MapData | null): CSSProperties {
  const ramp = uiRamp(map);
  const vars: Record<string, string> = {};
  ramp.light.forEach((color, i) => {
    vars[`--sl${i}`] = color;
    vars[`--skl${i}`] = inkFor(color);
  });
  ramp.dark.forEach((color, i) => {
    vars[`--sd${i}`] = color;
    vars[`--skd${i}`] = inkFor(color);
  });
  return vars as CSSProperties;
}
