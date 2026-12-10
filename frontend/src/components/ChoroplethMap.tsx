"use client";

import { CSSProperties, PointerEvent as ReactPointerEvent, useEffect, useId, useMemo, useRef, useState } from "react";
import { fetchBasemap } from "@/lib/api";
import { Basemap, BasemapRegion, MapData } from "@/lib/types";

interface Props {
  map: MapData;
  /** Enables wheel / pinch zoom and drag to pan. Off for the in-page plate so it never traps scrolling. */
  zoomable?: boolean;
}

interface View {
  k: number;
  x: number;
  y: number;
}

const IDENTITY: View = { k: 1, x: 0, y: 0 };
const MAX_ZOOM = 10;
// Below this clearance a state's value goes to the offshore column instead of inside it.
const CALLOUT_MIN_R = 13;

/** Readable ink for a fill: dark on light classes, light on dark ones. */
function inkFor(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.42 ? "#16202b" : "#ffffff";
}

/** Palette as CSS variables, so switching theme repaints without re-rendering. */
export function paletteVars(map: MapData): CSSProperties {
  const vars: Record<string, string> = {};
  map.palette.light.forEach((color, i) => {
    vars[`--l${i}`] = color;
    vars[`--kl${i}`] = inkFor(color);
  });
  map.palette.dark.forEach((color, i) => {
    vars[`--d${i}`] = color;
    vars[`--kd${i}`] = inkFor(color);
  });
  return vars as CSSProperties;
}

export default function ChoroplethMap({ map, zoomable = false }: Props) {
  const [basemap, setBasemap] = useState<Basemap | null>(null);
  const [failed, setFailed] = useState(false);
  const [active, setActive] = useState<string | null>(null);
  const [tip, setTip] = useState<{ x: number; y: number; flip: boolean } | null>(null);
  const [view, setView] = useState<View>(IDENTITY);
  const wrapRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const dragged = useRef(false);
  const patternId = useId().replace(/:/g, "");

  useEffect(() => {
    let live = true;
    setBasemap(null);
    setFailed(false);
    fetchBasemap(map.basemap)
      .then((data) => live && setBasemap(data))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [map.basemap]);

  const byId = useMemo(() => {
    const index = new Map<string, BasemapRegion>();
    basemap?.regions.forEach((region) => index.set(region.id, region));
    return index;
  }, [basemap]);

  const [, , vbW, vbH] = basemap?.viewBox ?? [0, 0, 1000, 600];

  // --- zoom & pan -----------------------------------------------------------

  const clamp = (v: View): View => {
    const k = Math.min(MAX_ZOOM, Math.max(1, v.k));
    return {
      k,
      x: Math.min(0, Math.max(vbW * (1 - k), v.x)),
      y: Math.min(0, Math.max(vbH * (1 - k), v.y)),
    };
  };

  const toMap = (clientX: number, clientY: number) => {
    const rect = svgRef.current!.getBoundingClientRect();
    return { x: ((clientX - rect.left) / rect.width) * vbW, y: ((clientY - rect.top) / rect.height) * vbH };
  };

  const zoomAt = (px: number, py: number, factor: number) =>
    setView((v) => {
      const k = Math.min(MAX_ZOOM, Math.max(1, v.k * factor));
      const ratio = k / v.k;
      return clamp({ k, x: px - (px - v.x) * ratio, y: py - (py - v.y) * ratio });
    });

  useEffect(() => {
    const svg = svgRef.current;
    if (!zoomable || !svg || !basemap) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const p = toMap(event.clientX, event.clientY);
      zoomAt(p.x, p.y, Math.exp(-event.deltaY * 0.0018));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zoomable, basemap, vbW, vbH]);

  const onPointerDown = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (!zoomable) return;
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    dragged.current = false;
  };

  const onPointerMove = (event: ReactPointerEvent<SVGSVGElement>) => {
    const held = pointers.current;
    const previous = held.get(event.pointerId);
    if (zoomable && previous) {
      const rect = svgRef.current!.getBoundingClientRect();
      const scale = vbW / rect.width;
      if (held.size === 1) {
        const dx = (event.clientX - previous.x) * scale;
        const dy = (event.clientY - previous.y) * scale;
        if (Math.abs(dx) + Math.abs(dy) > 0.5) dragged.current = true;
        setView((v) => clamp({ ...v, x: v.x + dx, y: v.y + dy }));
      } else if (held.size === 2) {
        const other = [...held.entries()].find(([id]) => id !== event.pointerId)![1];
        const before = Math.hypot(previous.x - other.x, previous.y - other.y);
        const after = Math.hypot(event.clientX - other.x, event.clientY - other.y);
        const mid = toMap((event.clientX + other.x) / 2, (event.clientY + other.y) / 2);
        if (before > 0) zoomAt(mid.x, mid.y, after / before);
        dragged.current = true;
      }
      held.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (dragged.current) {
        svgRef.current!.setPointerCapture(event.pointerId);
        return;
      }
    }
    hover(event);
  };

  const onPointerUp = (event: ReactPointerEvent<SVGSVGElement>) => {
    pointers.current.delete(event.pointerId);
  };

  // --- hover / tap ----------------------------------------------------------

  const hover = (event: ReactPointerEvent<SVGSVGElement>) => {
    const id = (event.target as SVGElement).dataset?.id ?? null;
    if (!id) {
      if (event.pointerType === "mouse") {
        setActive(null);
        setTip(null);
      }
      return;
    }
    const rect = wrapRef.current!.getBoundingClientRect();
    const x = event.clientX - rect.left;
    setActive(id);
    setTip({ x, y: event.clientY - rect.top, flip: x > rect.width * 0.62 });
  };

  const clear = () => {
    setActive(null);
    setTip(null);
  };

  if (failed) {
    return <div className="cm cm-empty">The map geometry failed to load. Reload to try again.</div>;
  }
  if (!basemap) {
    return (
      <div className="cm cm-empty" aria-busy="true">
        <span className="spinner" />
      </div>
    );
  }

  const labelled = map.labelMode === "all";
  const activeRegion = active ? byId.get(active) : undefined;
  const activeEntry = active ? map.regions[active] : undefined;
  const stagger = 650 / basemap.regions.length;

  return (
    <div className={`cm${zoomable ? " cm-zoomable" : ""}`} style={paletteVars(map)} ref={wrapRef}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${vbW} ${vbH}`}
        style={{ aspectRatio: `${vbW} / ${vbH}` }}
        role="img"
        aria-label={`Choropleth map of ${basemap.label} by ${basemap.unit}. The subject is hidden: that is the puzzle.`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onPointerLeave={(event) => {
          onPointerUp(event);
          if (event.pointerType === "mouse") clear();
        }}
        onClick={(event) => {
          if (!(event.target as SVGElement).dataset?.id) clear();
        }}
        onDoubleClick={() => zoomable && setView(IDENTITY)}
      >
        <defs>
          <pattern id={patternId} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" className="cm-nodata-bg" />
            <line x1="0" y1="0" x2="0" y2="6" className="cm-nodata-line" />
          </pattern>
        </defs>
        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {basemap.sphere && <path d={basemap.sphere} className="cm-sphere" />}
          {basemap.graticule && <path d={basemap.graticule} className="cm-graticule" />}

          <g className={labelled ? "cm-regions" : "cm-regions cm-fine"}>
            {basemap.regions.map((region, i) => {
              const entry = map.regions[region.id];
              return (
                <path
                  key={region.id}
                  d={region.d}
                  data-id={region.id}
                  className={entry ? `cm-r c${entry.c}` : "cm-r"}
                  fill={entry ? undefined : `url(#${patternId})`}
                  style={{ animationDelay: `${Math.round(i * stagger)}ms` }}
                />
              );
            })}
          </g>

          {activeRegion && <path d={activeRegion.d} className="cm-active" />}

          {labelled && (
            <g className="cm-labels" aria-hidden="true">
              {basemap.regions.map((region) => {
                const entry = map.regions[region.id];
                if (!entry) return null;
                const [cx, cy] = region.c;
                const size = entry.s ?? 0;
                if (region.callout && (size === 0 || region.r < CALLOUT_MIN_R)) {
                  const [lx, ly] = region.callout;
                  return (
                    <g key={region.id}>
                      {lx - cx > 40 && (
                        <>
                          <line x1={cx} y1={cy} x2={lx - 4} y2={ly - 4} className="cm-leader" />
                          <circle cx={cx} cy={cy} r={1.6} className="cm-dot" />
                        </>
                      )}
                      <text x={lx} y={ly} className="cm-callout">
                        <tspan className="cm-abbr">{region.abbr}</tspan>
                        <tspan dx={4}>{entry.l}</tspan>
                      </text>
                    </g>
                  );
                }
                if (!size) return null;
                return (
                  <text key={region.id} x={cx} y={cy + size * 0.35} fontSize={size} className={`cm-label k${entry.c}`}>
                    {entry.l}
                  </text>
                );
              })}
            </g>
          )}
        </g>
      </svg>

      {tip && activeRegion && (
        <div
          className={`cm-tip${tip.flip ? " cm-tip-flip" : ""}`}
          style={{ left: tip.x, top: tip.y }}
          role="status"
        >
          <span className="cm-tip-name">{activeRegion.name}</span>
          <span className="cm-tip-value">{activeEntry ? activeEntry.l : "no data"}</span>
        </div>
      )}

      {zoomable && (
        <div className="cm-zoom">
          <button type="button" onClick={() => zoomAt(vbW / 2, vbH / 2, 1.6)} aria-label="Zoom in">
            +
          </button>
          <button type="button" onClick={() => zoomAt(vbW / 2, vbH / 2, 1 / 1.6)} aria-label="Zoom out">
            −
          </button>
          <button type="button" onClick={() => setView(IDENTITY)} aria-label="Reset zoom" disabled={view.k === 1}>
            ⤢
          </button>
        </div>
      )}
    </div>
  );
}
