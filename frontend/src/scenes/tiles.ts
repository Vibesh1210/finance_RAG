/** Helpers for drawings made of many small rectangles. Pure functions: data in, paths out. */
import type { Rect, Tile } from '../lib/scene';

const short = (value: number) => +value.toFixed(1);

export const rectPath = ({ x, y, w, h }: Rect) => `M${short(x)} ${short(y)}h${short(w)}v${short(h)}h${short(-w)}z`;

/** How many shades a vector has on each side of zero. */
export const SHADES = 5;
/** The grid fades in from top to bottom, this many rows at a time. */
const ROWS_PER_TURN = 4;

/**
 * A vector as a square grid, read like a page. The colour gives the sign, the shade the distance
 * from zero. Each shade holds the same number of squares, so that few large values do not hide the rest.
 */
export function vectorGrid(values: number[], columns: number, at: { x: number; y: number }, cell: number, gap = 1): Tile[] {
  const sizes = values.map(Math.abs).sort((a, b) => a - b);
  const limits = Array.from({ length: SHADES - 1 }, (_, i) => sizes[Math.floor(((i + 1) * sizes.length) / SHADES)]!);
  const paths = new Map<string, Tile>();
  values.forEach((value, i) => {
    const row = Math.floor(i / columns);
    const turn = Math.floor(row / ROWS_PER_TURN);
    const shade = limits.filter((limit) => Math.abs(value) >= limit).length;
    const look = `fills ${value < 0 ? 'below' : 'above'} shade-${shade}`;
    const tile = paths.get(`${turn} ${look}`) ?? { d: '', look, turn };
    tile.d += rectPath({ x: at.x + (i % columns) * cell, y: at.y + row * cell, w: cell - gap, h: cell - gap });
    paths.set(`${turn} ${look}`, tile);
  });
  return [...paths.values()];
}

/** The key of the grid: from far below zero to far above zero. */
export const vectorKey = (at: { x: number; y: number }, cell: number): Tile[] =>
  Array.from({ length: 2 * SHADES }, (_, i) => ({
    d: rectPath({ x: at.x + i * cell, y: at.y, w: cell - 1, h: cell - 1 }),
    look: i < SHADES ? `below shade-${SHADES - 1 - i}` : `above shade-${i - SHADES}`,
  }));
