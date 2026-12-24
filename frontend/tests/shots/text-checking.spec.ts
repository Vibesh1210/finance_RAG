/** Pictures of the text and checking flows: chosen steps in full, and every step as a phone shows it. */
import { join } from 'node:path';
import { test } from '@playwright/test';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';
const FLOWS = [
  { name: 'text', full: [1, 4, 7, 8, 9, 10, 13], steps: 13 },
  { name: 'checking', full: [1, 4, 6, 9], steps: 9 },
];

for (const width of [390, 1440]) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`${width} ${scheme}: text and checking`, async ({ browser, baseURL }) => {
      test.setTimeout(180_000);
      const page = await browser.newPage({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
      for (const flow of FLOWS) {
        for (const step of flow.full) {
          await page.goto(`flows/${flow.name}/?step=${step}`, { waitUntil: 'networkidle' });
          await page.screenshot({ path: join(FOLDER, `${flow.name}-${step}-${width}-${scheme}.png`), fullPage: true });
        }
        if (scheme === 'dark') continue;
        for (let step = 1; step <= flow.steps; step += 1) {
          await page.goto(`flows/${flow.name}/?step=${step}`, { waitUntil: 'networkidle' });
          await page.locator('.player-main').evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY));
          await page.screenshot({ path: join(FOLDER, `view-${flow.name}-${step}-${width}.png`) });
        }
      }
      if (scheme === 'light') {
        await page.goto('flows/text/', { waitUntil: 'networkidle' });
        await page.getByRole('switch', { name: 'LLM off' }).click();
        await page.locator('.player-main').evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY));
        await page.screenshot({ path: join(FOLDER, `view-text-llm-off-${width}.png`) });
      }
      await page.close();
    });
  }
}
