/** Pictures of the Ask page: recorded mode, and each state of live mode with the fake API. */
import { join } from 'node:path';
import { test, type Page } from '@playwright/test';
import { FAKE_API_PORT, LIVE_PORT } from '../../playwright.config';
import { BASE } from '../../site.config';
import { error, HEALTHY, recorded, reply, startFakeApi } from '../fake-api';

const FOLDER = process.env.SHOTS_DIR ?? 'artifacts/shots';
const LIVE = `http://127.0.0.1:${LIVE_PORT}${BASE}ask/`;
const REPLIES = {
  numbers: 'aapl-net-sales-fy2025', subtraction: 'cat-q4-2024', passages: 'aapl-risks', written: 'aapl-risks-written', agent: 'nvda-growth',
  graph: 'nvda-suppliers', label: 'cost-named-text', 'asked-back': 'aapl-q3', refused: 'tsla', 'no-answer': 'aapl-before', 'no-link': 'cost-suppliers', 'not-covered': 'xom-cvx', 'after-report': 'jnj-q2-2024',
};

for (const width of [390, 1440]) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`ask, ${width} ${scheme}`, async ({ browser, baseURL }) => {
      const context = await browser.newContext({ baseURL, viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
      const page = await context.newPage();
      const save = async (name: string, fullPage = false) => {
        await page.waitForTimeout(150);
        await page.screenshot({
          path: join(FOLDER, `ask-${name}-${width}-${scheme}.png`), fullPage,
          style: fullPage ? '.player-step, .player-controls { position: static !important; }' : undefined,
        });
      };
      const open = (path: string) => page.goto(path, { waitUntil: 'networkidle' });

      await open('ask/');
      await save('picker');
      await save('picker-whole', true);
      await page.getByRole('textbox').fill('How much did Apple spend on research in 2023?');
      await page.keyboard.press('Enter');
      await save('unknown');
      for (const [name, id] of Object.entries(REPLIES)) {
        await open(`ask/${id}/`);
        await save(name, true);
      }
      await open('ask/aapl-risks/');
      const search = page.locator('.trace-step').nth(2);
      await search.locator('summary').first().click();
      await search.scrollIntoViewIfNeeded();
      await save('trace-open');
      await search.getByText('JSON of this step').click();
      await search.locator('.reply-raw').scrollIntoViewIfNeeded();
      await save('trace-json');
      for (const id of ['aapl-risks-written', 'nvda-growth']) {
        await open(`ask/${id}/`);
        await page.getByRole('link', { name: 'Play this on the map' }).click();
        const steps = await page.locator('.player-words-only li').count();
        for (let step = 1; step <= steps; step += 1) {
          if (step > 1) await page.getByRole('button', { name: 'Next step' }).click();
          if (scheme === 'light' || step === 4) await save(`map-${id}-${step}`);
        }
      }
      await context.close();
    });
  }
}

test('ask live, all states', async ({ browser }) => {
  const api = await startFakeApi(FAKE_API_PORT);
  for (const width of [390, 1440]) {
    for (const colorScheme of ['light', 'dark'] as const) {
      const page: Page = await browser.newPage({ viewport: { width, height: width === 390 ? 844 : 900 }, colorScheme, reducedMotion: 'reduce' });
      const save = async (name: string, fullPage = false) => {
        await page.waitForTimeout(150);
        await page.screenshot({ path: join(FOLDER, `live-${name}-${width}-${colorScheme}.png`), fullPage, style: fullPage ? '.player-step, .player-controls { position: static !important; }' : undefined });
      };
      api.health = error(500, 'internal_error', '');
      await page.goto(LIVE);
      await page.getByText('The system is not running here').waitFor();
      await save('not-running');
      api.health = HEALTHY;
      await page.clock.install();
      await page.goto(LIVE);
      await page.getByRole('button', { name: 'Ask the system' }).waitFor();
      await save('form');
      await page.getByRole('textbox', { name: 'Your question' }).fill(recorded('aapl-risks-written').request.question);
      await page.getByLabel('As of', { exact: true }).fill('2026-03-01');
      const ask = () => page.getByRole('button', { name: 'Ask the system' }).click();
      api.answer = error(422, 'invalid_request', 'question: String should have at most 2000 characters');
      await ask();
      await page.locator('.live-invalid').waitFor();
      await save('invalid');
      api.answer = error(503, 'model_unavailable', 'the model BAAI/bge-m3 is not available (not configured, or its server cannot be reached)');
      await ask();
      await page.getByText('A part of the system is missing.').waitFor();
      await save('missing');
      api.answer = 'silence';
      await ask();
      for (let i = 0; i < 6; i += 1) await page.clock.runFor(1000);
      await page.getByText('The model that reads text is loading').waitFor();
      await save('loading');
      for (let i = 0; i < 18; i += 1) await page.clock.runFor(10_000);
      await page.getByText('No answer after').waitFor();
      await save('timeout');
      for (const id of ['aapl-risks-written', 'tsla']) {
        api.answer = reply(id);
        await ask();
        await page.locator('.reply').waitFor();
        await save(`reply-${id}`, true);
      }
      await page.close();
    }
  }
  await api.stop();
});
