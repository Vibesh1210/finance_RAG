/** The as-of line: what lies right of it was not public yet, and is shaded. It moves by its transform only. */
import type { Rect } from '../../../lib/scene';

export function AsOfLine({ id, frame: { x: left, y, w, h }, x }: { id: string; frame: Rect; x: number }) {
  const place = { transform: `translate(${x}px, 0px)` };
  return (
    <g class="as-of-line">
      <clipPath id={`sweep-${id}`}><rect x={left} y={y} width={w} height={h} /></clipPath>
      <g clip-path={`url(#sweep-${id})`}>
        <rect class="as-of-shade as-of-moves" style={place} x={0} y={y} width={w} height={h} />
      </g>
      <g class="as-of-moves" style={place}>
        <path class="as-of-stroke" d={`M0 ${y}v${h}`} />
        <rect class="as-of-grip" x={-22} y={y} width={44} height={h} />
      </g>
    </g>
  );
}
