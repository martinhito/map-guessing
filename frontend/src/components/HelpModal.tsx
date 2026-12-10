"use client";

import Modal from "./Modal";
import { HEAT, HEAT_ORDER } from "@/lib/heat";

export default function HelpModal({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="How to play" onClose={onClose}>
      <p className="eyebrow">How to play</p>
      <h2 className="modal-title">Every map has lost its title.</h2>
      <p className="modal-lede">
        Each day there is one map, drawn from public data. The numbers and colours are all there. What they measure
        is not. Work out what the map shows in six guesses.
      </p>

      <ol className="steps">
        <li>
          <strong>Read the map.</strong> Hover or tap a place to see its value. Switch to <em>List</em> for the full
          ranking.
        </li>
        <li>
          <strong>Name the statistic.</strong> Plain words are fine: wording, word order and small typos do not
          matter. You do not need to say “by state” or “by country”.
        </li>
        <li>
          <strong>Follow the heat.</strong> Each miss is graded by how close it is. Some come with a nudge.
        </li>
        <li>
          <strong>Hints cost a guess.</strong> They go from the broad category to something more pointed.
        </li>
      </ol>

      <ul className="heat-scale">
        {HEAT_ORDER.map((key) => (
          <li key={key} className={`heat-${key}`}>
            <span className="meter" aria-hidden="true">
              {[1, 2, 3, 4, 5].map((step) => (
                <i key={step} className={step <= HEAT[key].level ? "on" : ""} />
              ))}
            </span>
            {HEAT[key].label}
          </li>
        ))}
      </ul>

      <p className="modal-fine">
        A new map appears at midnight, US Eastern time. Figures come straight from the publishing agency, such as the
        CDC, the Census Bureau, NOAA, the Bureau of Labor Statistics or the World Bank; the source is named on the
        plate once you finish.
      </p>
    </Modal>
  );
}
