/** Pictures of the practice tools into SHOTS_DIR: the page, redraw mode, next step, the timer, the wall and its PDF. */
import { join } from 'node:path';
import { test, type Page } from '@playwright/test';
import { systemMap } from '../../src/scenes/system-map';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';

const boxes = (page: Page, state?: string) => page.locator(`.redraw-box${state ? `[data-state="${state}"]` : ''}:visible`);

/** Puts the labels in order into the boxes. `turn` moves them on by some places, which makes them wrong. */
async function place(page: Page, count: number, names: string[], wrongAt = -1) {
  for (let i = 0; i < count; i += 1) {
    const box = page.locator(`.redraw-box:visible`).nth(i);
    await box.click({ position: { x: 14, y: 12 } });
    const name = i === wrongAt ? names[names.length - 1]! : names[i]!;
    await page.locator('.redraw-label').filter({ hasText: name }).first().click();
  }
}

for (const width of [390, 1440]) {
  for (const colorScheme of ['light', 'dark'] as const) {
    test(`practice, ${width} ${colorScheme}`, async ({ browser, baseURL }) => {
      test.setTimeout(240_000);
      const page = await browser.newPage({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme, reducedMotion: 'reduce', hasTouch: width === 390 });
      const file = (name: string) => join(FOLDER, `practice-${name}-${width}-${colorScheme}.png`);

      // Redraw mode, on two flows and the map
      const cases: [string, string[], number][] = [
        ['flows/numbers/', ['Company', 'Period', 'Metric', 'Harmless', 'Calendar', 'Registry', 'Facts', 'Answer'], 5],
        ['flows/ingestion/', ['Our program', 'SEC', 'Raw files', 'Numbers', 'Text', 'Database'], 3],
        ['map/', systemMap.nodes.map((node) => node.name), 6],
      ];
      for (const [path, names, half] of cases) {
        const name = `redraw-${path.replace('flows/', '').replaceAll('/', '')}`;
        await page.goto(`${path}?practice=redraw`, { waitUntil: 'networkidle' });
        await boxes(page).first().waitFor();
        await page.screenshot({ path: file(`${name}-1-start`) });
        await boxes(page).nth(1).click({ position: { x: 14, y: 12 } });
        await page.waitForTimeout(100);
        await page.screenshot({ path: file(`${name}-2-list`) });
        await page.keyboard.press('Escape');
        await place(page, half, names, 1);
        await page.screenshot({ path: file(`${name}-3-half`) });
        await page.getByRole('button', { name: 'Check', exact: true }).click();
        await page.screenshot({ path: file(`${name}-4-checked`) });
        await page.getByRole('button', { name: 'Show all' }).click();
        await page.screenshot({ path: file(`${name}-5-done`) });
      }
      await page.goto('flows/text/', { waitUntil: 'networkidle' });
      await page.getByRole('button', { name: 'Hide labels' }).click();
      await boxes(page).nth(0).click();
      await boxes(page).nth(6).click({ position: { x: 14, y: 12 } });
      await page.screenshot({ path: file('reveal-text') });

      // Next step
      await page.goto('flows/numbers/?practice=next&step=2', { waitUntil: 'networkidle' });
      await page.locator('.next-choices button').first().waitFor();
      await page.screenshot({ path: file('next-1-question') });
      await page.locator('.next-choices button').first().click();
      await page.screenshot({ path: file('next-2-shown') });
      for (let i = 0; i < 6; i += 1) await page.locator('.next-choices button').first().click();
      await page.screenshot({ path: file('next-3-end') });

      // The page
      await page.goto('practice/', { waitUntil: 'networkidle' });
      await page.screenshot({ path: file('page-first-screen') });
      await page.locator('#questions').scrollIntoViewIfNeeded();
      await page.waitForLoadState('networkidle');
      const first = page.locator('[data-question]').nth(0);
      await first.locator('summary').click();
      await first.getByRole('button', { name: 'Knew it' }).click();
      const second = page.locator('[data-question]').nth(1);
      await second.locator('summary').click();
      await second.getByRole('button', { name: 'Again' }).click();
      await page.locator('#questions').screenshot({ path: file('check-yourself') });
      await page.locator('#pitch').scrollIntoViewIfNeeded();
      await page.waitForLoadState('networkidle');
      const pitch = page.locator('[data-pitch="short"]');
      await pitch.getByRole('button', { name: 'Start' }).click();
      await page.waitForTimeout(9500);
      await page.locator('#pitch').screenshot({ path: file('pitch') });
      await pitch.getByRole('button', { name: 'Show the full text' }).click();
      await pitch.screenshot({ path: file('pitch-text') });
      await page.screenshot({ path: file('page-whole'), fullPage: true });

      await page.goto('practice/wall/', { waitUntil: 'networkidle' });
      await page.screenshot({ path: file('wall'), fullPage: true });
      if (width === 1440) await page.pdf({ path: join(FOLDER, `practice-wall-${colorScheme}.pdf`), preferCSSPageSize: true });
      await page.close();
    });
  }
}
