/**
 * Live mode: every row of the table in plan 5.6, against a fake API that this file starts.
 * The development server of `npm run live` passes /api/* on to it. The real backend is never used.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { FAKE_API_PORT, LIVE_PORT } from '../playwright.config';
import { BASE } from '../site.config';
import { OUTCOMES } from '../src/lib/recording';
import { error, HEALTHY, recorded, reply, startFakeApi, type FakeApi } from './fake-api';

let api: FakeApi;
test.use({ actionTimeout: 10_000, baseURL: `http://127.0.0.1:${LIVE_PORT}${BASE}` });

test.beforeAll(async ({ browser }) => {
  api = await startFakeApi(FAKE_API_PORT);
  // The development server prepares its modules at the first visit and may then load the page again.
  const page = await browser.newPage();
  await page.goto(`http://127.0.0.1:${LIVE_PORT}${BASE}ask/`);
  await page.getByRole('button', { name: 'Ask the system' }).waitFor({ timeout: 60_000 });
  await page.waitForTimeout(2000);
  await page.close();
});
test.beforeEach(() => Object.assign(api, { answer: reply('aapl-net-sales-fy2025'), health: HEALTHY, asked: [], hungUp: 0 }));
test.afterAll(() => api.stop());

const QUESTION = "What was Apple's total net sales for fiscal year 2025?";
async function open(page: Page) {
  await page.goto('ask/');
  await expect(page.getByRole('button', { name: 'Ask the system' })).toBeVisible();
}
async function ask(page: Page, question = QUESTION, asOf = '2026-03-01') {
  await page.getByRole('textbox', { name: 'Your question' }).fill(question);
  await page.getByLabel('As of', { exact: true }).fill(asOf);
  await page.getByRole('button', { name: 'Ask the system' }).click();
}

test('health fails: the page says so, shows recorded answers, and can look again', async ({ page }) => {
  api.health = error(500, 'internal_error', 'unexpected error; see the server log');
  await page.goto('ask/');
  await expect(page.getByText('The system is not running here. Showing recorded answers.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Ask the system' })).toHaveCount(0);
  await page.getByRole('textbox', { name: 'Find a recorded question' }).fill('tesla');
  await expect(page.locator('.ask-entry')).toHaveCount(1);
  await page.locator('.ask-entry').click();
  await expect(page.locator('.reply-outcome')).toContainText('Refused');
  await page.goBack();
  await expect(page.getByRole('button', { name: 'Look again' })).toBeVisible();
  api.health = HEALTHY;
  await page.getByRole('button', { name: 'Look again' }).click();
  await expect(page.getByRole('button', { name: 'Ask the system' })).toBeVisible();
});

test('health says nothing for 3 seconds: the same as not running', async ({ page }) => {
  api.health = 'silence';
  await page.goto('ask/');
  await expect(page.getByText('Looking for the system on this laptop.')).toBeVisible();
  await expect(page.getByText('The system is not running here. Showing recorded answers.')).toBeVisible({ timeout: 4500 });
});

test('the health check names what is there and what is missing', async ({ page }) => {
  api.health = { status: 200, body: { database: false, models: [{ role: 'embedder', name: 'BAAI/bge-m3', ok: false, detail: 'run `uv sync --group embed`' }, { role: 'llm', name: 'gemma', ok: true, detail: '' }] } };
  await open(page);
  await expect(page.locator('.live-parts li')).toHaveText(['Missing Database, cannot be reached', 'Missing Embedder BAAI/bge-m3, run `uv sync --group embed`', 'Ready LLM gemma']);
});

test('the question goes out with its date, the trace is asked for, a configuration only if chosen', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Ask the system' }).click();
  expect(api.asked).toEqual([]); // the date and the question are required
  await ask(page);
  await expect(page.locator('.reply')).toBeVisible();
  await page.getByLabel('Configuration').selectOption('with_graph');
  await page.getByRole('button', { name: 'Ask the system' }).click();
  await expect.poll(() => api.asked.length).toBe(2);
  expect(api.asked).toEqual([
    { question: QUESTION, as_of: '2026-03-01', include_trace: true },
    { question: QUESTION, as_of: '2026-03-01', include_trace: true, configuration: 'with_graph' },
  ]);
});

for (const [id, status] of [['aapl-risks-written', 'answered'], ['aapl-before', 'abstained'], ['aapl-q3', 'clarify'], ['nvda-price', 'refused']] as const) {
  test(`200 "${status}" is shown as a result, with the display of the recordings`, async ({ page }) => {
    api.answer = reply(id);
    const { request, response } = recorded(id);
    await open(page);
    await ask(page, request.question, request.as_of);
    const shown = page.locator('.reply');
    await expect(shown).toHaveAttribute('data-outcome', status);
    await expect(shown.locator('.reply-outcome strong')).toHaveText(OUTCOMES[status].word);
    await expect(shown.locator('.reply-mode')).toContainText('Live, code');
    await expect(page.locator('[role="alert"]')).toHaveCount(0);
    await expect(page.locator('.live-result')).toBeFocused();
    await expect(shown.locator('.trace-step').first()).toContainText('Router');
    await expect(shown.locator('.reply-sources > li')).toHaveCount(response.citations.length);
    await expect(shown.locator('.reply-sources a')).toHaveCount(0); // a live reply has no links to its filings
    await expect(shown.getByText('The texts of the passages are not included in a live reply.')).toHaveCount(status === 'answered' ? 1 : 0);
    await shown.getByRole('link', { name: 'Play this on the map' }).click();
    await expect(page.locator('.player-picture')).toBeInViewport();
    await expect(page.locator('.player-recording')).toHaveText('A live reply. The playback is slowed down.');
  });
}

test('a live reply without a trace still shows its text', async ({ page }) => {
  api.answer = { status: 200, body: { ...recorded('aapl-q3').response, trace: null } };
  await open(page);
  await ask(page);
  await expect(page.locator('.reply-text')).toContainText('ambiguous');
  await expect(page.locator('.trace-step')).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Play this on the map' })).toHaveCount(0);
});

test('a failed check in a live trace is readable', async ({ page }) => {
  const { response } = recorded('aapl-risks-written');
  const trace = structuredClone(response.trace!) as { stages: { stage: string; output: Record<string, unknown> }[] };
  trace.stages.find((stage) => stage.stage === 'check')!.output = { ok: false, numbers_checked: 1, numbers_excused: [], failures: [{ kind: 'number', detail: '[left out]' }] };
  api.answer = { status: 200, body: { ...response, trace } };
  await open(page);
  await ask(page);
  await expect(page.locator('.reply-trace')).toContainText('number: [left out]');
  await expect(page.locator('.reply-trace')).not.toContainText('[object');
});

for (const [status, kind, detail] of [
  [400, 'bad_configuration', 'unknown configuration; valid names: today, with_agent'],
  [413, 'request_too_large', 'the request body may be at most 65536 bytes'],
  [422, 'invalid_request', 'question: must not be empty'],
] as const) {
  test(`${status}: the words of the API stand beside the question field`, async ({ page }) => {
    api.answer = error(status, kind, detail);
    await open(page);
    await ask(page);
    const field = page.getByRole('textbox', { name: 'Your question' });
    await expect(page.locator('.live-question')).toContainText(detail);
    await expect(field).toHaveAttribute('aria-invalid', 'true');
    await expect(field).toBeFocused();
    await expect(field).toHaveValue(QUESTION);
    await expect(page.locator('.reply')).toHaveCount(0);
  });
}

for (const [kind, detail] of [
  ['model_unavailable', 'the model BAAI/bge-m3 is not available (not configured, or its server cannot be reached)'],
  ['database_unavailable', 'the database cannot be reached'],
  ['not_ready', 'the chunk set small has no vectors yet'],
] as const) {
  test(`503 ${kind}: what is missing, in the words of the API, and the nearest recording`, async ({ page }) => {
    api.answer = error(503, kind, detail);
    await open(page);
    await ask(page, 'Which risks does Microsoft see in artificial intelligence?');
    await expect(page.locator('.live-result')).toContainText(`The system says: ${detail}`);
    await expect(page.locator('.live-result a')).toHaveAttribute('href', `${BASE}ask/msft-ai-risks/`);
    api.answer = reply('msft-ai-risks');
    await page.getByRole('button', { name: 'Ask again' }).click();
    await expect(page.locator('.reply')).toBeVisible();
  });
}

test('500, or no API behind the server: said plainly, with the nearest recording', async ({ page }) => {
  await open(page);
  api.answer = error(500, 'internal_error', 'unexpected error; see the server log');
  await ask(page);
  await expect(page.locator('.live-result')).toContainText('The system gave no reply that can be shown.');
  await expect(page.locator('.live-result')).toContainText('unexpected error; see the server log');
  await expect(page.locator('.live-result a')).toHaveAttribute('href', `${BASE}ask/aapl-net-sales-fy2025/`);
  api.answer = { status: 200, body: { hello: 'world' } };
  await page.getByRole('button', { name: 'Ask again' }).click();
  await expect.poll(() => api.asked.length).toBe(2);
  await expect(page.locator('.live-result')).toContainText('The system gave no reply that can be shown.');
});

test('a slow text question: the model is loading, and after 180 seconds there is no answer', async ({ page }) => {
  await page.clock.install();
  await open(page);
  api.answer = 'silence';
  await ask(page, 'What risks did Apple disclose about its supply chain?');
  await expect(page.getByText('The system is working on it.')).toBeVisible();
  for (let i = 0; i < 6; i += 1) await page.clock.runFor(1000);
  await expect(page.getByText('The model that reads text is loading. This can take a minute.')).toBeVisible();
  for (let i = 0; i < 17; i += 1) await page.clock.runFor(10_000);
  await expect(page.getByText('No answer after 180 seconds')).toHaveCount(0);
  await page.clock.runFor(5000);
  await expect(page.getByText('No answer after 180 seconds')).toBeVisible();
  await expect(page.locator('.live-result a')).toHaveAttribute('href', `${BASE}ask/aapl-risks/`);
  await expect.poll(() => api.hungUp).toBe(1);

  // Once a text question has been answered, the model is loaded and the page does not say it again.
  api.answer = reply('aapl-risks');
  await page.getByRole('button', { name: 'Ask again' }).click();
  await expect(page.locator('.reply')).toBeVisible();
  api.answer = 'silence';
  await page.getByRole('button', { name: 'Ask the system' }).click();
  await expect(page.getByText('The system is working on it.')).toBeVisible();
  for (let i = 0; i < 6; i += 1) await page.clock.runFor(1000);
  await expect(page.getByText('The model that reads text is loading.')).toHaveCount(0);
});

test('cancel ends the call and gives the field back', async ({ page }) => {
  await open(page);
  api.answer = 'silence';
  await ask(page);
  await expect.poll(() => api.asked.length).toBe(1);
  await page.getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByText('Cancelled.')).toBeVisible();
  await expect.poll(() => api.hungUp).toBe(1);
  await expect(page.getByRole('textbox', { name: 'Your question' })).toBeFocused();
  await expect(page.locator('.reply')).toHaveCount(0);
  expect(api.asked).toHaveLength(1);
});

test('the browser talks to one address, and never learns the one of the API', async ({ page, baseURL }) => {
  const seen = new Set<string>();
  page.on('request', (request) => { if (!request.url().startsWith('data:')) seen.add(new URL(request.url()).origin); });
  await open(page);
  await ask(page);
  await expect(page.locator('.reply')).toBeVisible();
  expect([...seen]).toEqual([new URL(baseURL!).origin]);
  expect(await page.content()).not.toContain(String(FAKE_API_PORT));
});

test('live mode has no serious accessibility problem and does not scroll sideways', async ({ browser, baseURL }) => {
  const serious: string[] = [];
  for (const colorScheme of ['light', 'dark'] as const) {
    const context = await browser.newContext({ baseURL, colorScheme, reducedMotion: 'reduce' });
    const page = await context.newPage();
    const look = async (where: string) => {
      const { violations } = await new AxeBuilder({ page }).analyze();
      serious.push(...violations.filter(({ impact }) => impact === 'serious' || impact === 'critical').map(({ id, nodes }) => `${where} ${colorScheme}: ${id}: ${nodes.map((node) => node.target.join(' ')).join(', ')}`));
      for (const width of [360, 390, 768, 1440]) {
        await page.setViewportSize({ width, height: 844 });
        const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (over > 0) serious.push(`${where} ${width} px: scrolls sideways by ${over}`);
      }
    };
    await open(page);
    await look('form');
    api.answer = reply('aapl-risks-written');
    await ask(page);
    await expect(page.locator('.reply')).toBeVisible();
    await look('reply');
    api.answer = error(422, 'invalid_request', 'question: String should have at most 2000 characters');
    await page.getByRole('button', { name: 'Ask the system' }).click();
    await expect(page.locator('.live-invalid')).toBeVisible();
    await look('invalid');
    api.answer = error(503, 'database_unavailable', 'the database cannot be reached');
    await page.getByRole('button', { name: 'Ask the system' }).click();
    await expect(page.locator('.live-result [role="alert"]')).toBeVisible();
    await look('missing');
    await context.close();
  }
  expect(serious).toEqual([]);
});
