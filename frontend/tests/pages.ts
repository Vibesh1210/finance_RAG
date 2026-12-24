/** The built pages, read from dist/, and helpers shared by the checks. */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

export const DIST = 'dist';

export function filesIn(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const path = join(folder, entry.name);
    return entry.isDirectory() ? filesIn(path) : [path];
  });
}

export const size = (path: string) => statSync(path).size;
export const read = (path: string) => readFileSync(path, 'utf8');

/** Addresses relative to the base: '', 'map/', 'flows/numbers/', '404.html' */
export const PAGES = filesIn(DIST)
  .filter((path) => path.endsWith('.html'))
  .map((path) => relative(DIST, path).replace(/index\.html$/, ''))
  .sort();

/** The flow pages: every folder below flows/. */
export const FLOWS = PAGES.filter((path) => /^flows\/.+\/$/.test(path));

/** Pages with a player among other things: the section it stands in, and its number of steps. */
export const PLAYERS_INSIDE: Record<string, { section: string; steps: number }> = {
  '': { section: '#watch', steps: 5 },
  'results/': { section: '#run', steps: 10 },
};
