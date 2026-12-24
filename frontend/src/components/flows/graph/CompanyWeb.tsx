/** Every stored link as a thin line and every company as a point. The lines grow, one filing company after the other. */
import type { Web } from '../../../lib/scene';

export function CompanyWeb({ web: { points, groups }, active }: { web: Web; active: boolean }) {
  const at = (index: number) => points[index]!.map((value) => +value.toFixed(1)).join(' ');
  return (
    <g class={`web${active ? ' active' : ''}`}>
      {groups.map((links, i) => (
        <path key={i} class="web-links" style={{ '--turn': i }} pathLength={1} d={links.map(([from, to]) => `M${at(from)}L${at(to)}`).join('')} />
      ))}
      {points.map(([x, y], i) => <circle key={i} class="web-point" cx={+x.toFixed(1)} cy={+y.toFixed(1)} r={4} />)}
    </g>
  );
}
