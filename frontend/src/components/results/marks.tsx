/** The marks of a verdict. Each has its own shape, so that it is not told by colour alone. */
export type Kind = 'base' | 'noise' | 'better' | 'worse';

/** A square, an empty ring, an upward and a downward triangle. */
export function Mark({ kind }: { kind: Kind }) {
  return (
    <svg class="mark" width="16" height="16" viewBox="-8 -8 16 16" aria-hidden="true">
      {kind === 'base' && <rect class="mark-base" x={-5.5} y={-5.5} width={11} height={11} />}
      {kind === 'noise' && <circle class="mark-noise" r={5} />}
      {kind === 'better' && <path class="mark-better" d="M0-7.5 7.5 6h-15z" />}
      {kind === 'worse' && <path class="mark-worse" d="M0 7.5 7.5-6h-15z" />}
    </svg>
  );
}
