"use client";

import { use } from "react";
import GameClient from "../../GameClient";

/** Admin preview: play any puzzle by id, exactly as players will see it. */
export default function TestPuzzlePage({ params }: { params: Promise<{ puzzleId: string }> }) {
  const { puzzleId } = use(params);
  return (
    <>
      <div className="preview-bar">
        <a href="/admin">← Back to admin</a>
        <span>
          Previewing <strong>{puzzleId}</strong>
        </span>
      </div>
      <GameClient puzzleId={puzzleId} />
    </>
  );
}
