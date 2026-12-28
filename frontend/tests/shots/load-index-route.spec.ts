/**
 * Pictures of the ingestion, chunking and router flows. ALL_STEPS=1 also saves the drawing of every step.
 * `-view` is what a phone of 390 by 844 shows, with the control bar over the page.
 */
import { join } from 'node:path';
import { expect, test } from '@playwright/test';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';
const FLOWS = [
  { name: 'ingestion', shown: [1, 5, 8] },
  { name: 'chunking', shown: [1, 3, 4, 7, 8] },
  { name: 'router', shown: [1, 4, 8] },
];

for (const width of [390, 1440]) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`load, index, route: ${width} ${scheme}`, async ({ browser, baseURL }) => {
      test.setTimeout(180_000);
      const page = await browser.newPage({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
      for (const { name, shown } of FLOWS) {
        for (let step = 1; step <= 8; step += 1) {
          const wanted = shown.includes(step);
          if (!wanted && !process.env.ALL_STEPS) continue;
          await page.goto(`flows/${name}/?step=${step}`, { waitUntil: 'networkidle' });
          await expect(page.locator('.player-step')).toContainText(`Step ${step} of`);
          const file = (kind: string) => join(FOLDER, `${name}-${step}-${width}-${scheme}${kind}.png`);
          if (process.env.ALL_STEPS) await page.locator('.drawing').screenshot({ path: file('-drawing') });
          if (!wanted) continue;
          await page.screenshot({ path: file(''), fullPage: true });
          if (width === 1440) continue;
          await page.locator('.player').evaluate((player) => player.scrollIntoView());
          await page.screenshot({ path: file('-view') });
        }
      }
      await page.close();
    });
  }
}
