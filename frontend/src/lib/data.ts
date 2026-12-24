/**
 * Reads and checks the data files at build time. Never import this from an island (.tsx):
 * it uses the file system. Pages read data here and hand islands only what they need.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import type { z } from 'zod';
import { DATA_FOLDER, RECORDINGS_FOLDER } from '../../site.config';
import { FILE_SCHEMAS, glossarySchema, recordingIndexSchema, recordingSchema, storySchema, type Glossary, type Recording, type Story } from './schemas';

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

export const terms = new Map(glossaryTerms().map((entry) => [entry.id, entry]));

function glossaryTerms(): Glossary['terms'] {
  return glossarySchema.parse(dataFile('glossary')).terms;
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
