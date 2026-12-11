"use client";

import Modal from "./Modal";
import RampMeter from "./RampMeter";
import { HEAT, HEAT_ORDER, spellCount } from "@/lib/heat";

export default function HelpModal({ tries, onClose }: { tries: number; onClose: () => void }) {
  return (
    <Modal title="How to play" onClose={onClose}>
      <p className="eyebrow">How to play</p>
      <h2 className="modal-title">Every map has lost its title.</h2>
      <p className="modal-lede">
        Each day there is one map, drawn from public data. The numbers and colours are all there. What they measure
        is not. Work out what the map shows in {spellCount(tries)} guesses.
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
          <strong>Read your guess on the map&rsquo;s own scale.</strong> Each miss lands on one of the day&rsquo;s six
          colours, from far off to nearly there. Some come with a nudge.
        </li>
        <li>
          <strong>Hints cost a guess.</strong> They go from the broad category to something more pointed.
        </li>
      </ol>

      <ul className="heat-scale">
        {HEAT_ORDER.map((key) => (
          <li key={key} className={`heat-${key}`}>
            <RampMeter heat={HEAT[key]} compact />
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
