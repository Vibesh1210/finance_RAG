/** A time line with marks. The labels stand above it, right of their mark, so that a line on the mark never crosses them. */
import type { Rect, SceneNode } from '../../../lib/scene';

export function TimeAxis({ node, rect: { x, y, w, h } }: { node: SceneNode; rect: Rect }) {
  const base = y + h;
  return (
    <g class="node axis" data-node={node.id}>
      <rect class="shape" x={x} y={y} width={w} height={h} />
      <path class="axis-line" d={`M${x} ${base}h${w}${(node.ticks ?? []).map((tick) => `M${x + tick.at * w} ${base}v-9`).join('')}`} />
      {node.ticks?.map((tick) => {
        const late = tick.at > 0.9;
        return <text key={tick.label} class="tick" text-anchor={late ? 'end' : 'start'} x={x + tick.at * w + (late ? -6 : 6)} y={base - 6}>{tick.label}</text>;
      })}
    </g>
  );
}
