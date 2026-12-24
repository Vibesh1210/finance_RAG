/**
 * The marks that the charts share. Positions are percentages, so one drawing fits every width and
 * the words around it stay HTML text of a readable size.
 */
import type { ComponentChildren } from 'preact';

export type Kind = 'base' | 'noise' | 'better' | 'worse';
const TICKS = [0, 0.25, 0.5, 0.75, 1];

/** The verdict has a shape and a colour: a square, a dot, an upward and a downward triangle. */
function Shape({ kind }: { kind: Kind }) {
  switch (kind) {
    case 'base': return <rect class="mark-base" x={-5.5} y={-5.5} width={11} height={11} />;
    case 'noise': return <circle class="mark-noise" r={5.5} />;
    case 'better': return <path class="mark-better" d="M0-7.5 7.5 6h-15z" />;
    case 'worse': return <path class="mark-worse" d="M0 7.5 7.5-6h-15z" />;
  }
}

export function Strip({ value, parent, kind }: { value: number; parent?: number; kind: Kind }) {
  const at = (share: number) => `${share * 100}%`;
  return (
    <svg class="strip-svg" width="100%" height="44" aria-hidden="true">
      {TICKS.map((tick) => <line key={tick} class="tick" x1={at(tick)} x2={at(tick)} y1="0" y2="44" />)}
      {parent !== undefined && <line class="change" x1={at(parent)} x2={at(value)} y1="22" y2="22" />}
      {/* Filled, so that the line starts at the ring and not in its middle. */}
      {parent !== undefined && <circle class="parent" cx={at(parent)} cy="22" r="9" />}
      <svg x={at(value)} y="22" overflow="visible"><Shape kind={kind} /></svg>
    </svg>
  );
}
Strip.Shape = Shape;

export function Axis() {
  return (
    <div class="plot-axis small quiet" aria-hidden="true">
      <p>{TICKS.map((tick) => <span key={tick} style={{ left: `${tick * 100}%` }}>{tick}</span>)}</p>
    </div>
  );
}

/** A place that waits for a measurement. */
export function Hatch({ children }: { children: ComponentChildren }) {
  return <p class="hatch small"><span>{children}</span></p>;
}
