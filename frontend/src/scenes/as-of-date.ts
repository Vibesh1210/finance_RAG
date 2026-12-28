/**
 * The as-of picture for any date. Pure, and without data files, so that the browser can use it
 * while the reader moves the line. The build uses the same functions for its fixed steps.
 */
import { shortDate } from '../lib/links';
import type { Point, Scene, Step } from '../lib/scene';

export const DAY = 86_400_000;

export type Track = { x: number; w: number };

export type Drag = {
  /** The step in which the date can be moved. */
  step: string;
  from: string;
  to: string;
  tracks: { wide: Track; phone: Track };
  /** Which version counts from which moment on, in the order of time. `box` is its card. */
  versions: { from: string; box: string; display: string }[];
  /** What is said before the first version. */
  nothing: string;
  stops: { as_of: string; label: string }[];
};

export const share = (moment: string, from: string, to: string) => (Date.parse(moment) - Date.parse(from)) / (Date.parse(to) - Date.parse(from));

/** The as-of line on a track, and its stamp, which keeps clear of the edges of the picture. */
export const LINE = 'as-of-line-moved';
export const STAMP = 'as-of-stamp-moved';
const HALF_STAMP = 78;
export function placeOf(moment: string, from: string, to: string, track: Track, y: number): { line: Point; stamp: Point } {
  const x = track.x + share(moment, from, to) * track.w;
  const [low, high] = [track.x + HALF_STAMP - 4, track.x + track.w - HALF_STAMP + 4];
  return { line: [x, y], stamp: [Math.max(low, Math.min(high, x)), y] };
}

/** A version counts if it was public by the first moment of the date, in universal time. */
export function shownOn(drag: Drag, date: string): { index: number; display: string } {
  const index = drag.versions.filter((version) => Date.parse(version.from) <= Date.parse(date)).length - 1;
  return { index, display: drag.versions[index]?.display ?? drag.nothing };
}

/** What the cards and the answer say on a date. */
export function cardsOn(drag: Drag, date: string): Pick<Step, 'notes' | 'muted' | 'active'> {
  const { index, display } = shownOn(drag, date);
  const state = (i: number) => (i === index ? 'counts' : i < index ? 'replaced' : 'not public yet');
  return {
    active: [...drag.versions.flatMap((version, i) => (i === index ? [version.box] : [])), 'answer'],
    muted: drag.versions.flatMap((version, i) => (i === index ? [] : [version.box])),
    notes: { ...Object.fromEntries(drag.versions.map((version, i) => [version.box, [version.display, state(i)]])), answer: [display] },
  };
}

/** The whole scene, with the date moved in its one step. */
export function withDate(scene: Scene, drag: Drag, date: string): Scene {
  const layout = (shape: 'wide' | 'phone') => {
    const place = placeOf(date, drag.from, drag.to, drag.tracks[shape], scene[shape].spots![STAMP]![1]);
    return { ...scene[shape], spots: { ...scene[shape].spots, [LINE]: place.line, [STAMP]: place.stamp } };
  };
  const steps = scene.steps.map((step) => {
    if (step.id !== drag.step) return step;
    const cards = cardsOn(drag, date);
    return {
      ...step, ...cards, notes: { ...step.notes, ...cards.notes },
      tokens: step.tokens.map((token) => (token.id === 'as-of' ? { ...token, label: `as of ${shortDate(date)}` } : token)),
    };
  });
  return { ...scene, wide: layout('wide'), phone: layout('phone'), steps };
}
