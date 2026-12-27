/** What a reader sees at every step of every flow, and of the run on Results, while pressing "Next step", without scrolling by hand. */
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { FLOWS, PLAYERS_INSIDE } from '../pages';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';

for (const { width, height } of [{ width: 390, height: 844 }, { width: 1440, height: 900 }]) {
  for (const colorScheme of ['light', 'dark'] as const) {
    test(`every step: ${width} ${colorScheme}`, async ({ browser, baseURL }) => {
      const page = await browser.newPage({ baseURL, viewport: { width, height }, colorScheme, reducedMotion: 'reduce' });
      for (const path of [...FLOWS, 'results/']) {
        const inside = PLAYERS_INSIDE[path];
        const name = path.split('/')[1] || 'run';
        await page.goto(`${path}${inside?.tab ?? ''}`, { waitUntil: 'networkidle' });
        const steps = inside?.steps ?? await page.locator('.player-list li').count();
        await page.locator(inside?.section ?? '.player').evaluate((player) => player.scrollIntoView());
        for (let step = 1; step <= steps; step += 1) {
          if (step > 1) await page.getByRole('button', { name: 'Next step' }).click();
          await expect(page.locator('.player-step')).toContainText(`Step ${step} of`);
          await page.waitForTimeout(150); // the page follows the lit boxes just after a step
          await page.screenshot({ path: join(FOLDER, `step-${name}-${String(step).padStart(2, '0')}-${width}-${colorScheme}.png`) });
        }
      }
      await page.close();
    });
  }
}
