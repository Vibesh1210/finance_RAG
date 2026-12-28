/**
 * Drawings that a box of a flow can hold besides plain notes: a stage name, a ranked list, a
 * ruler, a budget bar, and running text with marked words. `NodeArt.tsx` draws them. What is
 * written in them comes from the step's `notes`, so checkScene() also checks it.
 */
import type { Point, Rect } from './scene';

type Shape = 'wide' | 'phone';

/** Where the rows of a list stand inside its box. */
export type RowGrid = {
  /** From the top of the box to the middle of the first row. */
  first: number;
  /** From one row to the next. */
  step: number;
  /** From the left edge of the box (or column) to the left edge of the chip. */
  chipLeft: number;
  /** Rows are filled column by column when this is set. */
  perColumn?: number;
  columnWidth?: number;
  /** A remark at the right end of a row. Left out where there is no room for it. */
  remarks?: boolean;
};

export type NodeArt =
  /** The name of a stage. Notes: the version in use. */
  | { kind: 'stage' }
  /** Notes: a line below the name (may be empty), then one entry per row: "place|remark", or a plain text. */
  | { kind: 'rows'; grid: Record<Shape, RowGrid> }
  /** `marks` are shares of the way, 0 to 1. The `named` ones have a chip and a line to it. */
  | { kind: 'ruler'; marks: number[]; named: number[] }
  /** `parts` are shares of the whole bar. Notes: one line below it. */
  | { kind: 'budget'; parts: number[]; followed: number }
  /** Notes: paragraphs. [[words]] are marked as good, [[!words]] as refused. */
  | { kind: 'prose'; first: Record<Shape, number>; size?: number; /** How many paragraphs there is room for. */ limit?: Record<Shape, number> };

/** The middle of the chip in row `i`. */
export function rowSpot(box: Rect, grid: RowGrid, i: number, chipWidth: number): Point {
  const column = grid.perColumn ? Math.floor(i / grid.perColumn) : 0;
  const row = grid.perColumn ? i % grid.perColumn : i;
  return [box.x + column * (grid.columnWidth ?? 0) + grid.chipLeft + chipWidth / 2, box.y + grid.first + row * grid.step];
}

/** Room for the question on the left of the ruler, and for the letters on its right. */
const RULER = { wide: { from: 176, to: 24, axis: 200, chips: 84 }, phone: { from: 88, to: 26, axis: 46, chips: 172 } };

/** The ruler lies on the wide drawing and stands on the phone drawing. */
export function rulerPoint(box: Rect, shape: Shape, share: number): Point {
  const { from, to, axis } = RULER[shape];
  return shape === 'wide'
    ? [box.x + from + share * (box.w - from - to), box.y + axis]
    : [box.x + axis, box.y + from + share * (box.h - from - to)];
}

/** Chips on the ruler stand in an even row, because the real distances are too close for labels. */
export function rulerChip(box: Rect, shape: Shape, i: number, count: number): Point {
  const { from, to, chips } = RULER[shape];
  const at = (i + 0.5) / count;
  return shape === 'wide' ? [box.x + from + at * (box.w - from - to), box.y + chips] : [box.x + chips, box.y + 40 + at * (box.h - 46)];
}
