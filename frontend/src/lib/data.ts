/**
 * Reads and checks the data files at build time. Never import this from an island (.tsx):
 * it uses the file system. Pages read data here and hand islands only what they need.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import type { z } from 'zod';
import { DATA_FOLDER, RECORDINGS_FOLDER } from '../../site.config';
import {
  DETAIL_SCHEMAS, FILE_SCHEMAS, glossaryDetailsSchema, glossarySchema, recordingIndexSchema, recordingSchema, resultsSchema, scoreDetailsSchema, storySchema,
  type Glossary, type GlossaryPart, type Recording, type ScoreDetails, type Story,
} from './schemas';
import type { ScoreTexts } from './scores';

const problems: string[] = [];

function read(path: string, schema: z.ZodType): unknown {
  const parsed = schema.safeParse(JSON.parse(readFileSync(path, 'utf8')));
  if (parsed.success) return parsed.data;
  for (const issue of parsed.error.issues) problems.push(`${path}: ${issue.path.join('.') || '(file)'}: ${issue.message}`);
  return undefined;
}

const jsonFiles = (folder: string) => (existsSync(folder) ? readdirSync(folder).filter((name) => name.endsWith('.json')) : []);

function readAll(): Map<string, unknown> {
  const files = new Map<string, unknown>();
  const data = resolve(process.cwd(), DATA_FOLDER);
  if (!existsSync(data)) throw new Error(`The data folder ${data} does not exist. Run npm from the frontend folder.`);
  for (const name of jsonFiles(data)) {
    const schema = FILE_SCHEMAS[name];
    if (schema) files.set(name.replace('.json', ''), read(join(data, name), schema));
    else problems.push(`${name}: no schema is known for this file`);
  }
  for (const name of jsonFiles(join(data, 'stories'))) {
    files.set(`stories/${name.replace('.json', '')}`, read(join(data, 'stories', name), storySchema));
  }
  for (const name of jsonFiles(join(data, 'details'))) {
    const schema = DETAIL_SCHEMAS[name];
    if (schema) files.set(`details/${name.replace('.json', '')}`, read(join(data, 'details', name), schema));
    else problems.push(`details/${name}: no schema is known for this file`);
  }
  const recordings = resolve(process.cwd(), RECORDINGS_FOLDER);
  for (const name of jsonFiles(recordings)) {
    files.set(`recordings/${name.replace('.json', '')}`, read(join(recordings, name), name === 'index.json' ? recordingIndexSchema : recordingSchema));
  }
  if (problems.length) throw new Error(`Data files do not fit their schemas:\n- ${problems.join('\n- ')}`);
  return files;
}

const files = readAll();

/** True while the site is built from src/fixtures. The footer then says so. */
export const usesTestData = [...files.values()].some((file) => (file as { fixture?: boolean }).fixture === true);

export function dataFile(name: string): Record<string, unknown> {
  const file = files.get(name);
  if (!file) throw new Error(`There is no data file "${name}" in ${DATA_FOLDER}`);
  return file as Record<string, unknown>;
}

export const story = (flow: string) => dataFile(`stories/${flow}`) as Story;

export const recording = (id: string) => dataFile(`recordings/${id}`) as Recording;

/** The folder src/fixtures has no details; the pages then show what the older files hold. */
const detailFile = (name: string) => (files.has(`details/${name}`) ? dataFile(`details/${name}`) : undefined);

/** The measured rows, of one question set or of all. The labels beside scores follow their answer keys (key-state.ts). */
export const measuredRows = (set?: string) => resultsSchema.parse(dataFile('results')).rows.filter((row) => row.status === 'complete' && (!set || row.question_set === set));

/** Places and counts behind the scores, by run. */
export const scoreDetails: ScoreDetails | undefined = detailFile('scores') && scoreDetailsSchema.parse(detailFile('scores'));

/** What each score is called and what it counts. An island gets the ones it needs as a prop. */
export const scoreTexts: ScoreTexts = Object.fromEntries((scoreDetails?.scores ?? []).map(({ id, name, of, says }) => [id, { name, of, says }]));

/** All terms of the glossary, by id. The meaning also comes in parts, of which some are links. */
export const terms = new Map(glossaryTerms().map((entry) => [entry.id, entry]));

function glossaryTerms(): (Glossary['terms'][number] & { parts: GlossaryPart[] })[] {
  const details = detailFile('glossary');
  const partsOf = new Map(details ? glossaryDetailsSchema.parse(details).terms.map((entry) => [entry.id, entry.parts]) : []);
  return glossarySchema.parse(dataFile('glossary')).terms.map((entry) => {
    const parts = partsOf.get(entry.id) ?? [{ text: entry.meaning, target: null }];
    // Read in one piece, the parts name their target in words, so the sentence also stands without the link.
    return { ...entry, parts, meaning: parts.map((part) => part.text).join('') };
  });
}

const numbers = new Intl.NumberFormat('en-US', { maximumFractionDigits: 4 });

/**
 * Looks a figure up by its address, for example `corpus.counts.facts`,
 * `corpus.chunk_sets.standard.chunks` or `stories/numbers.values.answer`.
 * A step into a list goes by the entry's id, name, ticker or configuration.
 */
export function fact(address: string): string {
  const [file, ...path] = address.split('.');
  let value: unknown = dataFile(file!);
  for (const key of path) {
    value = Array.isArray(value)
      ? value.find((entry) => [entry?.id, entry?.name, entry?.ticker, entry?.configuration].includes(key))
      : (value as Record<string, unknown> | null | undefined)?.[key];
  }
  if (typeof value === 'number') return numbers.format(value);
  if (typeof value === 'string' && value) return value;
  throw new Error(`<Fact id="${address}">: no such figure in the data`);
}
