/** Pictures of Results, Decisions, Glossary and About, whole and chart by chart, into SHOTS_DIR. */
import { join } from 'node:path';
import { test } from '@playwright/test';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';
/** Each picture of Results, by its tab. */
const CHARTS = [['scores', 'scores'], ['scores', 'sign-test'], ['whole-answers', 'answers'], ['learn', 'worked-example']] as const;

for (const width of [390, 1440]) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`pages a, ${width} ${scheme}`, async ({ browser, baseURL }) => {
      test.setTimeout(180_000);
      const page = await browser.newPage({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
      const file = (name: string) => join(FOLDER, `${name}-${width}-${scheme}.png`);
      for (const name of ['decisions', 'glossary', 'about']) {
        await page.goto(`${name}/`, { waitUntil: 'networkidle' });
        if (name === 'decisions') await page.locator('.decisions summary').first().click();
        await page.screenshot({ path: file(name), fullPage: true });
      }
      await page.goto('results/', { waitUntil: 'networkidle' });
      await page.screenshot({ path: file('results-first-screen') });
      await page.screenshot({ path: file('results'), fullPage: true, style: '.results-banner, .player-step, .player-controls { position: static !important; }' });

      await page.getByRole('button', { name: 'MRR', exact: true }).click();
      for (const [tab, chart] of CHARTS) {
        await page.locator(`#tab-${tab}`).click();
        const figure = page.locator(`[data-chart="${chart}"]`);
        await figure.scrollIntoViewIfNeeded();
        await page.waitForLoadState('networkidle');
        await figure.screenshot({ path: file(`chart-${chart}`), style: '.results-banner { position: static !important; }' });
      }
      await page.locator('#tab-scores').click();
      await page.locator('[data-cell="with_rerank F03"]').click();
      await page.locator('.change-rows').evaluate((rows) => rows.scrollIntoView({ block: 'end' }));
      await page.screenshot({ path: file('results-square') });
      await page.locator('.change-row[data-configuration="small_chunks"] .change-verdict .term').click();
      await page.screenshot({ path: file('results-focus') });

      await page.keyboard.press('Escape');
      await page.locator('#tab-run').click();
      const next = page.getByRole('button', { name: 'Next step' });
      await next.waitFor();
      for (let step = 1; step <= 10; step += 1) {
        if ([1, 3, 6, 7, 8, 9, 10].includes(step)) {
          await page.waitForTimeout(150);
          await page.locator('.player').screenshot({ path: file(`run-step-${step}`), style: '.results-banner, .player-step, .player-controls { position: static !important; }' });
        }
        if (step < 10) await next.click();
      }
      await page.close();
    });
  }
}
