/** Small, pure helpers for drawing: rounded lines, arrowheads, text widths. */
import type { Point, Rect } from './scene';

const CORNER = 6;
export const HEAD = 9;

const length = (a: Point, b: Point) => Math.hypot(b[0] - a[0], b[1] - a[1]);

/** The point `distance` before `to` on the way from `from`. */
function before(from: Point, to: Point, distance: number): Point {
  const whole = length(from, to) || 1;
  const part = Math.min(distance, whole) / whole;
  return [to[0] + (from[0] - to[0]) * part, to[1] + (from[1] - to[1]) * part];
}

const show = ([x, y]: Point) => `${+x.toFixed(1)} ${+y.toFixed(1)}`;

/** A path along the points with rounded corners. It stops short of each arrowhead. */
export function linePath(points: Point[], both = false): string {
  const p = [...points];
  const last = p.length - 1;
  p[last] = before(p[last - 1]!, p[last]!, HEAD - 1);
  if (both) p[0] = before(p[1]!, p[0]!, HEAD - 1);
  let path = `M${show(p[0]!)}`;
  for (let i = 1; i < last; i += 1) {
    const radius = Math.min(CORNER, length(p[i - 1]!, p[i]!) / 2, length(p[i]!, p[i + 1]!) / 2);
    path += `L${show(before(p[i - 1]!, p[i]!, radius))}Q${show(p[i]!)} ${show(before(p[i + 1]!, p[i]!, radius))}`;
  }
  return `${path}L${show(p[last]!)}`;
}

/** A filled triangle whose tip is at the end of the line. */
export function headPath(from: Point, tip: Point): string {
  const whole = length(from, tip) || 1;
  const [ux, uy] = [(tip[0] - from[0]) / whole, (tip[1] - from[1]) / whole];
  const base: Point = [tip[0] - ux * HEAD, tip[1] - uy * HEAD];
  const half = HEAD * 0.52;
  return `M${show(tip)}L${show([base[0] - uy * half, base[1] + ux * half])}L${show([base[0] + uy * half, base[1] - ux * half])}Z`;
}

/** Short pieces of a line where it crosses others at a right angle. They are drawn wide in the page colour, as a bridge. */
export function bridges(points: Point[], others: Point[][]): string {
  const HALF = 8;
  const inside = (value: number, a: number, b: number) => value > Math.min(a, b) + 3 && value < Math.max(a, b) - 3;
  let path = '';
  for (let i = 1; i < points.length; i += 1) {
    const [a, b] = [points[i - 1]!, points[i]!];
    for (const other of others) {
      for (let j = 1; j < other.length; j += 1) {
        const [c, d] = [other[j - 1]!, other[j]!];
        if (a[1] === b[1] && c[0] === d[0] && inside(c[0], a[0], b[0]) && inside(a[1], c[1], d[1])) path += `M${c[0] - HALF} ${a[1]}h${2 * HALF}`;
        if (a[0] === b[0] && c[1] === d[1] && inside(c[1], a[1], b[1]) && inside(a[0], c[0], d[0])) path += `M${a[0]} ${c[1] - HALF}v${2 * HALF}`;
      }
    }
  }
  return path;
}

/** True if a part of the line lies inside one of the boxes, and does not only touch its edge. */
export function runsInside(points: Point[], boxes: Rect[]): boolean {
  const EDGE = 2;
  return points.slice(1).some((to, i) => {
    const from = points[i]!;
    const pieces = Math.ceil(length(from, to) / 4);
    return Array.from({ length: pieces + 1 }, (_, piece) => before(from, to, (length(from, to) * piece) / pieces)).some(([x, y]) =>
      boxes.some((box) => x > box.x + EDGE && x < box.x + box.w - EDGE && y > box.y + EDGE && y < box.y + box.h - EDGE));
  });
}

/** Widths of Public Sans letters, as a share of the font size. Close enough to wrap and to size a chip. */
function letterWidth(letter: string): number {
  if (/[iljI.,:;'’|!]/.test(letter)) return 0.29;
  if (/[ftr()[\]\- ]/.test(letter)) return letter === ' ' ? 0.27 : 0.38;
  if (/[mwMW]/.test(letter)) return 0.86;
  if (/[A-Z&]/.test(letter)) return 0.68;
  if (/[0-9$]/.test(letter)) return 0.68;
  return 0.57;
}

export function textWidth(text: string, size: number, mono = false): number {
  if (mono) return text.length * size * 0.6;
  let sum = 0;
  for (const letter of text) sum += letterWidth(letter);
  return sum * size;
}

export function wrap(text: string, width: number, size: number, mono = false): string[] {
  const lines: string[] = [];
  let line = '';
  for (const word of text.split(' ')) {
    const longer = line ? `${line} ${word}` : word;
    if (line && textWidth(longer, size, mono) > width) {
      lines.push(line);
      line = word;
    } else line = longer;
  }
  return line ? [...lines, line] : lines;
}

/** Offsets for moving along a line at an even speed: [share of the way, point]. */
export function alongLine(points: Point[]): [number, Point][] {
  const steps = points.slice(1).map((point, i) => length(points[i]!, point));
  const whole = steps.reduce((sum, step) => sum + step, 0) || 1;
  let done = 0;
  return points.map((point, i) => {
    if (i > 0) done += steps[i - 1]!;
    return [Math.min(1, done / whole), point];
  });
}
