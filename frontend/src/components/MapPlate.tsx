"use client";

import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import ChoroplethMap, { paletteVars } from "./ChoroplethMap";
import { fetchBasemap } from "@/lib/api";
import { Basemap, PuzzleResponse } from "@/lib/types";

interface Props {
  puzzle: PuzzleResponse;
  /** Set once the game is over: the plate's redacted title is filled in. */
  answer: string | null;
  solved: boolean;
  sourceUrl: string | null;
  period: string | null;
}

const GEOGRAPHY: Record<string, string> = {
  "us-states": "United States · by state",
  world: "World · by country",
};

/** The map, framed like a plate from an atlas whose title has been blacked out. */
export default function MapPlate({ puzzle, answer, solved, sourceUrl, period }: Props) {
  const [view, setView] = useState<"map" | "list">("map");
  const [expanded, setExpanded] = useState(false);
  const [sourceShown, setSourceShown] = useState(false);
  const map = puzzle.map;
  const plateNo = puzzle.number ? String(puzzle.number).padStart(3, "0") : "—";

  useEffect(() => {
    if (!expanded) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setExpanded(false);
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [expanded]);

  return (
    <section className="plate" aria-label="Today's map">
      <span className="plate-corner tl" />
      <span className="plate-corner tr" />
      <span className="plate-corner bl" />
      <span className="plate-corner br" />

      <header className="plate-head">
        <div className="plate-no">
          <span>Plate</span>
          <strong>№ {plateNo}</strong>
        </div>
        <div className="plate-title">
          {answer ? (
            <h2 className={`plate-answer${solved ? " is-solved" : ""}`}>{answer}</h2>
          ) : (
            <h2 className="plate-redacted" aria-label="Title redacted">
              <span style={{ width: "5.5ch" }} />
              <span style={{ width: "9ch" }} />
              <span style={{ width: "4ch" }} />
            </h2>
          )}
          <p className="plate-geo">{map ? GEOGRAPHY[map.basemap] : "Map"}</p>
        </div>
        <div className="plate-tools">
          {map && (
            <div className="seg" role="tablist" aria-label="View">
              <button type="button" role="tab" aria-selected={view === "map"} onClick={() => setView("map")}>
                Map
              </button>
              <button type="button" role="tab" aria-selected={view === "list"} onClick={() => setView("list")}>
                List
              </button>
            </div>
          )}
          <button type="button" className="icon-btn" onClick={() => setExpanded(true)} aria-label="Expand map">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
            </svg>
          </button>
        </div>
      </header>

      <div className="plate-body">
        {map ? (
          view === "map" ? (
            <ChoroplethMap map={map} />
          ) : (
            <RegionList puzzle={puzzle} />
          )
        ) : (
          // Older puzzles are a picture of a map rather than data.
          // eslint-disable-next-line @next/next/no-img-element
          <img className="plate-image" src={puzzle.imageUrl} alt="Map puzzle" onClick={() => setExpanded(true)} />
        )}
      </div>

      <footer className="plate-foot">
        {map && <Legend puzzle={puzzle} />}
        <div className="plate-source">
          {puzzle.sourceText &&
            (sourceShown || answer ? (
              <span>
                Data: {puzzle.sourceText}
                {answer && period && <> · {period}</>}
                {answer && sourceUrl && (
                  <>
                    {" · "}
                    <a href={sourceUrl} target="_blank" rel="noopener noreferrer">
                      open the source
                    </a>
                  </>
                )}
              </span>
            ) : (
              <button type="button" className="link-btn" onClick={() => setSourceShown(true)}>
                Reveal who published the data
              </button>
            ))}
        </div>
      </footer>

      {expanded &&
        // Portalled to <body>: the plate's entrance animation leaves a transform
        // behind, which would otherwise trap a fixed-position child inside it.
        createPortal(
        <div className="lightbox" role="dialog" aria-modal="true" aria-label="Map, enlarged">
          <button type="button" className="lightbox-close" onClick={() => setExpanded(false)} aria-label="Close">
            ×
          </button>
          <div className="lightbox-stage">
            {map ? (
              <>
                <ChoroplethMap map={map} zoomable />
                <Legend puzzle={puzzle} />
                <p className="lightbox-hint">Scroll or pinch to zoom · drag to pan · double-click to reset</p>
              </>
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img className="lightbox-image" src={puzzle.imageUrl} alt="Map puzzle" />
            )}
          </div>
        </div>,
        document.body
      )}
    </section>
  );
}

function Legend({ puzzle }: { puzzle: PuzzleResponse }) {
  const map = puzzle.map!;
  return (
    <div className="legend" style={paletteVars(map)} aria-label="Colour scale, low to high">
      <span className="legend-end">low</span>
      <div className="legend-scale">
        {map.palette.light.map((_, i) => (
          <span key={i} className={`legend-swatch c${i}`}>
            {i < map.breakLabels.length && <em>{map.breakLabels[i]}</em>}
          </span>
        ))}
      </div>
      <span className="legend-end">high</span>
      {map.missing > 0 && (
        <span className="legend-nodata">
          <i /> no data
        </span>
      )}
    </div>
  );
}

/** The same data as a ranked table: the accessible view, and the practical one on a phone. */
function RegionList({ puzzle }: { puzzle: PuzzleResponse }) {
  const map = puzzle.map!;
  const [basemap, setBasemap] = useState<Basemap | null>(null);

  useEffect(() => {
    fetchBasemap(map.basemap).then(setBasemap).catch(() => setBasemap(null));
  }, [map.basemap]);

  const rows = useMemo(() => {
    if (!basemap) return [];
    return basemap.regions
      .filter((region) => map.regions[region.id])
      .map((region) => ({ name: region.name, ...map.regions[region.id] }))
      .sort((a, b) => b.v - a.v);
  }, [basemap, map]);

  if (!basemap) {
    return (
      <div className="cm cm-empty" aria-busy="true">
        <span className="spinner" />
      </div>
    );
  }

  return (
    <div className="region-list" style={paletteVars(map)}>
      <table>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">{basemap.unit === "state" ? "State" : "Country"}</th>
            <th scope="col">Value</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={row.name}>
              <td>{i + 1}</td>
              <td>
                <i className={`c${row.c}`} />
                {row.name}
              </td>
              <td>{row.l}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
