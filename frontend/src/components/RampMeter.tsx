import { Heat } from "@/lib/heat";

/** How close a guess was, shown on the day's own colour scale: the guess
 *  lands on one of the six steps, coldest on the left. */
export default function RampMeter({ heat, compact = false }: { heat: Heat; compact?: boolean }) {
  return (
    <span className={`ramp${compact ? " is-compact" : ""}`} role="img" aria-label={`${heat.label}, step ${heat.step} of 6`}>
      {[1, 2, 3, 4, 5, 6].map((step) => (
        <i key={step} className={`s${step - 1}${step === heat.step ? " on" : ""}`} />
      ))}
    </span>
  );
}
