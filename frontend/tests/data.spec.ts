/** Data shapes and secrets. The build checks the folder in use; this also checks the export. */
import { existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { DETAIL_SCHEMAS, FILE_SCHEMAS, numbersItemsSchema, recordingIndexSchema, recordingSchema, storySchema, textItemsSchema } from '../src/lib/schemas';
import { withoutReviewed } from '../scripts/numbers-match';
import { mapPanels } from '../src/scenes/map-panels';
import { mapFailures, mapViews } from '../src/scenes/map-views';
import { DIST, filesIn, read } from './pages';

const EXPORT = 'src/data';
const RECORDINGS = 'public/recordings';
const json = (path: string) => JSON.parse(read(path));
const list = (folder: string) => (existsSync(folder) ? readdirSync(folder).filter((name) => name.endsWith('.json')) : []);

test('the exported data fits the Zod schemas', () => {
  test.skip(!existsSync(EXPORT), 'the export has not been written yet');
  const problems: string[] = [];
  const check = (path: string, schema: (typeof FILE_SCHEMAS)[string] | undefined) => {
    if (!schema) return problems.push(`${path}: no schema`);
    const result = schema.safeParse(json(path));
    for (const issue of result.error?.issues ?? []) problems.push(`${path}: ${issue.path.join('.')}: ${issue.message}`);
  };
  for (const name of list(EXPORT)) check(join(EXPORT, name), FILE_SCHEMAS[name]);
  for (const name of list(join(EXPORT, 'details'))) check(join(EXPORT, 'details', name), DETAIL_SCHEMAS[name]);
  for (const name of list(join(EXPORT, 'stories'))) check(join(EXPORT, 'stories', name), storySchema);
  for (const name of list(RECORDINGS)) check(join(RECORDINGS, name), name === 'index.json' ? recordingIndexSchema : recordingSchema);
  for (const [flow, schema] of [['numbers', numbersItemsSchema], ['text', textItemsSchema]] as const) {
    const path = join(EXPORT, 'stories', `${flow}.json`);
    if (!existsSync(path)) continue;
    for (const issue of schema.safeParse(json(path).items).error?.issues ?? []) problems.push(`${path}: items.${issue.path.join('.')}: ${issue.message}`);
  }
  expect(problems).toEqual([]);
});

test('no figure is typed into the texts of the map', () => {
  const texts = (value: unknown): string[] => (typeof value === 'string' ? [value] : value && typeof value === 'object' ? Object.values(value).flatMap(texts) : []);
  const typed = [
    ...Object.entries(mapPanels).flatMap(([id, { source, ...panel }]) => texts(panel).map((text) => `${id}: ${text}`)),
    ...[...mapViews, ...mapFailures].flatMap((state) => [state.result, ...texts(state.says)].map((text) => `${state.id}: ${text}`)),
  ].filter((text) => /\d/.test(withoutReviewed(text)));
  expect(typed).toEqual([]);
});

test('nothing private is in the built site', () => {
  const PRIVATE = {
    'a home folder': /\/Users\/|\/home\/\w/,
    'an e-mail address': /[\w.+-]+@[\w-]+\.(?:com|org|net|io|edu)\b/,
    'a database address': /postgres(?:ql)?:\/\//,
    'a private network address': /\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b/,
    'a key': /\b(?:AIza[\w-]{20,}|sk-[\w-]{16,}|AKIA[0-9A-Z]{12,}|gh[pousr]_\w{20,})/,
    'a password': /password/i,
  };
  const found = filesIn(DIST)
    .filter((path) => /\.(?:html|js|css|json|svg|xml|txt)$/.test(path))
    .flatMap((path) => Object.entries(PRIVATE).filter(([, pattern]) => pattern.test(read(path))).map(([what]) => `${path}: ${what}`));
  expect(found).toEqual([]);
});
