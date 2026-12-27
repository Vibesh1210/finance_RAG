/** The built pages, read from dist/, and helpers shared by the checks. */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import type { Page } from '@playwright/test';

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

/** The replay of a recording has as many steps as its trace shows, so they are counted in the built page. */
const replaySteps = (path: string) => (read(join(DIST, path, 'index.html')).match(/<details class="player-words-only">.*?<\/details>/s)?.[0].match(/<li\b/g) ?? []).length;

/** Looks at the page as it opens, and then at each of its other tabs. `tab` is empty, or the address of the tab. */
export async function inEveryTab(page: Page, look: (tab: string) => Promise<unknown>) {
  await look('');
  for (const tab of (await page.getByRole('tab').all()).slice(1)) {
    await tab.click();
    await page.waitForTimeout(150); // the parts of a tab start when they are seen
    await page.waitForLoadState('networkidle');
    await look((await tab.getAttribute('href'))!);
  }
}

/** Pages with a player among other things: the section it stands in, its number of steps, and the address of its tab if it has one. */
export const PLAYERS_INSIDE: Record<string, { section: string; steps: number; tab?: string }> = {
  'results/': { section: '#run', steps: 10, tab: '#run' },
  ...Object.fromEntries(PAGES.filter((path) => /^ask\/.+\/$/.test(path)).map((path) => [path, { section: '#map', steps: replaySteps(path) }])),
};
