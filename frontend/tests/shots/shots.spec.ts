/** Saves full-page screenshots to SHOTS_DIR (default: artifacts/shots, ignored by git). */
import { join } from 'node:path';
import { test } from '@playwright/test';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';
const VIEWS = [
  { name: 'home', path: '' },
  { name: 'map', path: 'map/' },
  { name: 'numbers-first', path: 'flows/numbers/?step=1' },
  { name: 'numbers-middle', path: 'flows/numbers/?step=4' },
  { name: 'numbers-sentence', path: 'flows/numbers/?step=6' },
  { name: 'numbers-last', path: 'flows/numbers/?step=8' },
];

for (const width of [390, 1440]) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`${width} ${scheme}`, async ({ browser, baseURL }) => {
      const page = await browser.newPage({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
      for (const view of VIEWS) {
        await page.goto(view.path, { waitUntil: 'networkidle' });
        await page.screenshot({ path: join(FOLDER, `${view.name}-${width}-${scheme}.png`), fullPage: true });
      }
      await page.goto('map/', { waitUntil: 'networkidle' });
      await page.getByRole('button', { name: 'Router', exact: true }).click();
      await page.screenshot({ path: join(FOLDER, `map-panel-${width}-${scheme}.png`) });
      await page.close();
    });
  }
}
