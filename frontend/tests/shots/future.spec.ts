/** Pictures of the Future page for a person to look at. Saved to SHOTS_DIR (default: artifacts/shots). */
import { join } from 'node:path';
import { test } from '@playwright/test';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';
const GROUPS = ['next', 'others', 'data', 'scale'];

for (const width of [390, 1440]) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`future ${width} ${scheme}`, async ({ browser, baseURL }) => {
      const page = await browser.newPage({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
      const file = (name: string) => join(FOLDER, `future-${name}-${width}-${scheme}.png`);
      const save = async (name: string) => {
        await page.waitForTimeout(250); // the page goes to the chosen part just after the click
        return page.screenshot({ path: file(name) });
      };

      await page.goto('future/', { waitUntil: 'networkidle' });
      await save('top');
      await page.locator('#future-map').screenshot({ path: file('map') });
      for (const [name, id] of [['chosen', 'hosted-llm'], ['no-room', 'streaming']]) {
        await page.locator(`[data-card="${id}"] > summary`).click();
        await page.locator(`#${id} [data-show-part]`).click();
        await save(`map-${name}`);
      }
      await page.locator('#strains').screenshot({ path: file('strains') });
      for (const group of GROUPS) {
        await page.locator(`section[aria-labelledby="group-${group}"]`).screenshot({ path: file(`group-${group}`) });
      }
      const changes = page.locator('details', { hasText: 'What would change the design' });
      await changes.locator('summary').click();
      await changes.screenshot({ path: file('changes') });

      await page.goto('future/?card=hosted-llm', { waitUntil: 'networkidle' });
      await save('pitch-first');
      for (let i = 0; i < 5; i += 1) await page.keyboard.press('ArrowDown');
      await save('pitch-last');
      await page.close();
    });
  }
}
