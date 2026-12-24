/**
 * The "numbers match" check of plan section 7. It reads the built HTML and fails on
 * - a <Fact> whose text is not the value in the exported data,
 * - a digit in recorded content (data-story) that no data file holds,
 * - any other digit in a text, title or label, unless it is on the reviewed list below.
 *
 * Run it after a build: `node scripts/numbers-match.ts`. `npm run verify` runs it as a test.
 */
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { DATA_FOLDER, RECORDINGS_FOLDER } from '../site.config.ts';

/** Reviewed on 24 December 2026: names that contain a digit. Never add a figure here. */
export const REVIEWED: { text: RegExp; why: string }[] = [
  { text: /\bbge-(?:reranker-v2-)?m3\b/g, why: 'names of models' },
  { text: /\bPostgreSQL 16\b/g, why: 'name of the database with its version' },
  { text: /\b(?:10-K|10-Q|8-K)\b/g, why: 'names of SEC forms' },
  { text: /\b(?:Recall|nDCG)@10\b/g, why: 'names of scores' },
  { text: /\bVibesh1210\b/g, why: 'name of the GitHub account' },
];
export const withoutReviewed = (text: string) => REVIEWED.reduce((rest, { text: name }) => rest.replace(name, ''), text);

const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);
/** Attributes that a visitor reads or hears. */
const SPOKEN = new Set(['aria-label', 'title', 'alt', 'placeholder', 'content']);
const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
const decode = (text: string) => text
  .replace(/&#(x?)([0-9a-f]+);/gi, (_, hex: string, code: string) => String.fromCodePoint(parseInt(code, hex ? 16 : 10)))
  .replace(/&(\w+);/g, (whole, name: string) => ENTITIES[name] ?? whole);

export type Found = { text: string; fact?: string; story: boolean };

/** Every text of a page, with the <Fact> or the recorded part it stands in. */
export function textsOf(html: string): Found[] {
  const found: Found[] = [];
  const open: { tag: string; fact?: string; story: boolean }[] = [];
  const body = html.replace(/<!--[\s\S]*?-->/g, '').replace(/<(script|style)\b[\s\S]*?<\/\1>/gi, '');
  for (const [, closing, name, attributes = '', text] of body.matchAll(/<(\/?)([a-zA-Z][\w-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>|([^<]+)/g)) {
    const around = open.at(-1);
    if (text !== undefined) {
      if (text.trim()) found.push({ text: decode(text).trim(), fact: around?.fact, story: around?.story ?? false });
      continue;
    }
    const tag = name!.toLowerCase();
    if (closing) {
      const at = open.findLastIndex((entry) => entry.tag === tag);
      if (at >= 0) open.length = at;
      continue;
    }
    const values = new Map([...attributes.matchAll(/([\w:-]+)(?:="([^"]*)"|='([^']*)')?/g)].map((match) => [match[1]!, match[2] ?? match[3] ?? '']));
    const here = { tag, fact: values.get('data-fact') ?? around?.fact, story: values.has('data-story') || (around?.story ?? false) };
    const technical = tag === 'meta' && values.get('name') !== 'description';
    for (const [key, value] of values) if (SPOKEN.has(key) && !technical) found.push({ text: decode(value), story: here.story });
    if (!VOID.has(tag) && !attributes.endsWith('/')) open.push(here);
  }
  return found;
}

const files = (folder: string, ending: string): string[] => readdirSync(folder, { withFileTypes: true }).flatMap((entry) =>
  (entry.isDirectory() ? files(join(folder, entry.name), ending) : entry.name.endsWith(ending) ? [join(folder, entry.name)] : []));

const DIGITS = /\d[\d,.:]*/g;
const plain = (number: string) => number.replace(/[,.:]+$/, '').replaceAll(',', '');

/** Invented figures for teaching. The pages label them as made up (tests/results.spec.ts). */
const MADE_UP_FOLDER = 'src/made-up';

/** Every number that the data files hold, in all forms in which the pages may show it. */
function knownNumbers(): Set<string> {
  const known = new Set<string>();
  const add = (value: unknown): void => {
    if (typeof value === 'number') {
      known.add(String(value));
      known.add(String(Math.round(value)));
      known.add((value / 1000).toFixed(1)); // milliseconds shown as seconds
      known.add(String(+value.toFixed(1)));
      known.add((value * 100).toFixed(1)); // a ratio shown in percent
    } else if (typeof value === 'string') {
      for (const [number] of value.matchAll(DIGITS)) known.add(plain(number));
      if (/^\d+\.\d+$/.test(value)) known.add((Number(value) * 100).toFixed(1));
      for (const [, year, month, day] of value.matchAll(/(\d{4})-(\d{2})-(\d{2})/g)) [year!, String(Number(month)), String(Number(day))].forEach((part) => known.add(part));
    } else if (Array.isArray(value)) {
      known.add(String(value.length)); // "20 chunks found"
      value.forEach(add);
    } else if (value && typeof value === 'object') {
      const { value: score, n, chance_by_luck: chance } = value as Record<string, unknown>;
      if (typeof score === 'number' && typeof n === 'number') known.add(String(+score.toFixed(4))); // a score, exact enough to compare
      if (typeof chance === 'number') known.add(String(Math.round(chance * 100))); // a chance in whole percent
      Object.values(value).forEach(add);
    }
  };
  for (const folder of [DATA_FOLDER, RECORDINGS_FOLDER, MADE_UP_FOLDER]) for (const path of files(folder, '.json')) if (!path.includes('schemas')) add(JSON.parse(readFileSync(path, 'utf8')));
  return known;
}

/** The value behind a <Fact>, looked up again and apart from src/lib/data.ts. */
function factValue(address: string): string | undefined {
  const [file, ...path] = address.split('.');
  let value: any = JSON.parse(readFileSync(join(DATA_FOLDER, `${file}.json`), 'utf8'));
  for (const key of path) value = Array.isArray(value) ? value.find((entry) => [entry.id, entry.name, entry.ticker, entry.configuration].includes(key)) : value?.[key];
  return typeof value === 'number' ? value.toLocaleString('en-US', { maximumFractionDigits: 4 }) : value;
}

export function problemsOf(html: string, known: Set<string>): string[] {
  const problems: string[] = [];
  for (const { text, fact, story } of textsOf(html)) {
    if (fact) {
      if (factValue(fact) !== text) problems.push(`<Fact id="${fact}"> shows "${text}", the data says "${factValue(fact)}"`);
      continue;
    }
    if (story) {
      // Steps and sources are counted by the page itself; such small numbers are not figures.
      const strange = [...text.matchAll(DIGITS)].map(([number]) => plain(number)).filter((number) => !(Number(number) < 30) && !known.has(number) && !number.split(/[.:]/).every((part) => known.has(part)));
      if (strange.length) problems.push(`recorded content with a number that no data file holds: ${strange.join(', ')} in "${text.slice(0, 90)}"`);
      continue;
    }
    if (/\d/.test(withoutReviewed(text))) problems.push(`typed: "${text.slice(0, 120)}"`);
  }
  return problems;
}

export function checkSite(dist = 'dist'): string[] {
  const known = knownNumbers();
  return files(dist, '.html').flatMap((path) => problemsOf(readFileSync(path, 'utf8'), known).map((problem) => `${path}: ${problem}`));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const problems = checkSite();
  console.log(problems.length ? problems.join('\n') : 'Every number on the pages comes from the data.');
  process.exitCode = problems.length ? 1 : 0;
}
