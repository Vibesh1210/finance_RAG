/**
 * Places the companies of the graph. The companies that filed stand at fixed places, the others
 * settle around them by a small, repeatable calculation at build time: linked points attract,
 * all points push each other away. There is no chance in it, so every build draws the same picture.
 */
import type { Point, Rect, Web } from '../lib/scene';

const ROUNDS = 500;

type Link = { source: number; target: number; named_by: number };

/** `hubs`: company → its fixed place. `reach`: the wished length of a link. */
export function companyWeb(ids: number[], links: Link[], hubs: Map<number, Point>, area: Rect, reach: number): Web {
  const index = new Map(ids.map((id, i) => [id, i]));
  const pairs = links.map((link): [number, number] => {
    const other = link.source === link.named_by ? link.target : link.source;
    return [index.get(link.named_by)!, index.get(other)!];
  });
  const middle: Point = [area.x + area.w / 2, area.y + area.h / 2];
  const hubOf = new Map<number, Point>();
  for (const [hub, other] of pairs) if (!hubOf.has(other)) hubOf.set(other, hubs.get(ids[hub]!) ?? middle);
  const places = ids.map((id, i): Point => {
    const fixed = hubs.get(id);
    if (fixed) return [...fixed];
    const [x, y] = hubOf.get(i) ?? middle;
    const turn = i * 2.399963; // the golden angle spreads the points evenly
    return [x + Math.cos(turn) * reach, y + Math.sin(turn) * reach];
  });

  for (let round = 0; round < ROUNDS; round += 1) {
    const heat = 1 - round / ROUNDS;
    const push: Point[] = places.map(() => [0, 0]);
    for (let a = 0; a < places.length; a += 1) {
      for (let b = a + 1; b < places.length; b += 1) {
        const [dx, dy] = [places[a]![0] - places[b]![0], places[a]![1] - places[b]![1]];
        const distance = Math.hypot(dx, dy) || 0.1;
        const force = Math.min(8, (reach * 6) / (distance * distance));
        push[a]![0] += (dx / distance) * force; push[a]![1] += (dy / distance) * force;
        push[b]![0] -= (dx / distance) * force; push[b]![1] -= (dy / distance) * force;
      }
    }
    for (const [a, b] of pairs) {
      const [dx, dy] = [places[b]![0] - places[a]![0], places[b]![1] - places[a]![1]];
      const distance = Math.hypot(dx, dy) || 0.1;
      const force = (distance - reach) * 0.06;
      push[a]![0] += (dx / distance) * force; push[a]![1] += (dy / distance) * force;
      push[b]![0] -= (dx / distance) * force; push[b]![1] -= (dy / distance) * force;
    }
    places.forEach((place, i) => {
      if (hubs.has(ids[i]!)) return;
      place[0] = Math.max(area.x, Math.min(area.x + area.w, place[0] + push[i]![0] * heat));
      place[1] = Math.max(area.y, Math.min(area.y + area.h, place[1] + push[i]![1] * heat));
    });
  }
  const filers = [...hubs.keys()].map((id) => index.get(id)!);
  return { points: places, groups: filers.map((hub) => pairs.filter(([from]) => from === hub)) };
}
