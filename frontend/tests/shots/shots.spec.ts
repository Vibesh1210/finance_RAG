/** Saves screenshots to SHOTS_DIR (default: artifacts/shots, ignored by git), for a person to look at. */
import { join } from 'node:path';
import { test } from '@playwright/test';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';
const PAGES = [
  { name: 'home', path: '' },
  { name: 'map', path: 'map/' },
  { name: 'numbers-first', path: 'flows/numbers/?step=1' },
  { name: 'numbers-middle', path: 'flows/numbers/?step=4' },
  { name: 'numbers-last', path: 'flows/numbers/?step=9' },
];
const RECORDINGS = { answered: 'aapl-net-sales-fy2025', passages: 'aapl-risks', 'asked-back': 'aapl-q3', refused: 'nvda-price' };

for (const width of [390, 1440]) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`${width} ${scheme}`, async ({ browser, baseURL }) => {
      test.setTimeout(120_000);
      const page = await browser.newPage({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
      const save = async (name: string, fullPage = false) => {
        await page.waitForTimeout(150); // the page follows the active boxes just after a step
        return page.screenshot({
        path: join(FOLDER, `${name}-${width}-${scheme}.png`), fullPage,
        // A bar that sticks to the window would lie across the middle of a full page.
        style: fullPage ? '.player-step, .player-controls, .map-result { position: static !important; }' : undefined,
        });
      };
      const open = (path: string) => page.goto(path, { waitUntil: 'networkidle' });

      for (const { name, path } of PAGES) {
        await open(path);
        await save(name, true);
      }
      await open('');
      await save('home-first-screen');
      for (const [i, name] of ['figure', 'text', 'no'].entries()) {
        await page.locator('.living-choice').nth(i).click();
        await save(`home-${name}`);
      }
      await page.getByRole('button', { name: 'Show notes' }).click();
      await save('home-notes', true);
      await page.getByRole('button', { name: 'Show notes' }).click();

      await open('map/');
      await page.getByRole('button', { name: /^Text lane/ }).click();
      await save('map-panel');
      await page.keyboard.press('Escape');
      await page.getByRole('button', { name: 'LLM', exact: true }).click();
      await save('map-broken-llm', true);
      await page.getByRole('button', { name: 'Database', exact: true }).click();
      await save('map-broken-database', true);
      await page.getByRole('button', { name: 'Who talks to it' }).click();
      await save('map-view-partners', true);

      // What a reader sees while stepping, without scrolling by hand.
      await open('flows/numbers/');
      for (let step = 2; step <= 9; step += 1) {
        await page.getByRole('button', { name: 'Next step' }).click();
        if (width === 390 || step === 5) await save(`numbers-screen-${step}`);
      }

      for (const [name, id] of Object.entries(RECORDINGS)) {
        await open(`ask/${id}/`);
        await page.locator('.reply').screenshot({ path: join(FOLDER, `recording-${name}-${width}-${scheme}.png`) });
      }
      await page.close();
    });
  }
}
