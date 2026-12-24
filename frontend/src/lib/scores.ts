/**
 * How a score is shown. What it is called and what it counts comes from the export
 * (details/scores.json, read by data.ts) and is handed in, so that no sentence about a score is typed here.
 * Used by pages and islands: keep it free of other imports.
 */
export type ScoreTexts = Record<string, { name: string; /** What is counted, for example "filing sections". */ of: string; says: string }>;
export type ScoreText = ScoreTexts[string] & {
  /** `share` runs from none to all and gets a picture. `count` must be zero and is shown as a number. */
  kind: 'share' | 'count';
};

const COUNTS = ['answers_in_no_chunk', 'lookahead_leaks'];

export const words = (key: string) => key.replaceAll('_', ' ');

/** A score that the export does not describe yet is still shown, under its own name. */
export function scoreText(key: string, texts: ScoreTexts, display = ''): ScoreText {
  const known = texts[key];
  if (known) return { ...known, kind: COUNTS.includes(key) ? 'count' : 'share' };
  return { name: words(key), of: '', kind: display.includes('.') ? 'share' : 'count', says: 'This score is new. Its explanation has not been written yet.' };
}

/** Shares in the order of the export, then the counts that must be zero, then new scores by name. */
export const byScoreOrder = (texts: ScoreTexts) => {
  const known = Object.keys(texts);
  const order = [...known.filter((key) => !COUNTS.includes(key)), ...known.filter((key) => COUNTS.includes(key))];
  const place = (key: string) => (order.includes(key) ? order.indexOf(key) : order.length);
  return (a: string, b: string) => place(a) - place(b) || a.localeCompare(b);
};
