/**
 * The Results page grows without a change of code (plan, phase 5). The site is built twice from a
 * copy of the data in tests/made-up/copy: once with a made-up row, once without it and with
 * confirmed answer keys. src/data is only read.
 */
import { execFileSync } from 'node:child_process';
import { cpSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { expect, test, type Browser, type Page } from '@playwright/test';

const COPY = 'tests/made-up/copy';
const NAME = 'with_hyde';
const { row, made_up: madeUp } = JSON.parse(readFileSync('tests/made-up/row.json', 'utf8'));

type Data = { fixture?: true; answer_keys: string; rows: { configuration: string; answer_keys: string }[] };

/** Builds the site from the copy, after `change`, and returns the Results page without scripts or styles. */
async function build(browser: Browser, change: (data: Data) => void): Promise<Page> {
  const data: Data = JSON.parse(readFileSync(`${COPY}/results.json`, 'utf8'));
  data.fixture = true; // the footer then says that this is test data
  change(data);
  writeFileSync(`${COPY}/results.json`, JSON.stringify(data));
  execFileSync('node_modules/.bin/astro', ['build', '--outDir', 'artifacts/growth'], { env: { ...process.env, SITE_DATA_FOLDER: COPY }, stdio: 'pipe' });
  const page = await (await browser.newContext({ javaScriptEnabled: false })).newPage();
  await page.route('**/*', (route) => route.abort());
  await page.setContent(readFileSync('artifacts/growth/results/index.html', 'utf8'), { waitUntil: 'commit' });
  return page;
}

test.beforeAll(() => {
  rmSync(COPY, { recursive: true, force: true });
  cpSync('src/data', COPY, { recursive: true });
});
test.afterAll(() => rmSync(COPY, { recursive: true, force: true }));

test('a made-up row fills the hatched place, and without it the hatching is back', async ({ browser }) => {
  test.setTimeout(180_000);
  expect(madeUp).toBe(true);

  const grown = await build(browser, (data) => { data.rows.push(row); });
  const filled = grown.locator(`.plot-row[data-configuration="${NAME}"]`);
  await expect(filled.locator('.hatch')).toHaveCount(0);
  await expect(filled.locator('.plot-value')).toHaveText('0.81 provisional, 26 questions');
  await expect(filled.locator('.mark-better')).toHaveCount(1);
  await expect(grown.locator(`.strip-row[data-configuration="${NAME}"] .square.won`)).toHaveCount(7);
  await expect(grown.locator(`.switchboard tr[data-configuration="${NAME}"] .state`)).toHaveText('Measured');
  await expect(grown.getByText('12 of 17 configurations have a result.')).toHaveCount(1);
  await expect(grown.locator('.board-notes')).toContainText('with_hyde on Recall@10: 7 won, 0 lost');
  await expect(grown.locator('.score-tables caption', { hasText: 'made up score' })).toHaveCount(1); // a score nobody has described
  await expect(grown.locator('.results-banner')).toContainText('Provisional. The answer keys are drafts, and 26 questions are few.');
  await expect(grown.locator('[data-test-data]')).toHaveCount(1);

  const back = await build(browser, (data) => {
    data.rows = data.rows.filter((entry) => entry.configuration !== NAME);
    data.answer_keys = 'confirmed';
    for (const entry of data.rows) entry.answer_keys = 'confirmed';
  });
  const empty = back.locator(`.plot-row[data-configuration="${NAME}"]`);
  await expect(empty.locator('.hatch')).toHaveText('Not measured yet. Needs: An LLM with enough calls');
  await expect(empty.locator('.plot-value')).toHaveCount(0);
  await expect(back.locator(`.switchboard tr[data-configuration="${NAME}"] .state .hatch`)).toHaveCount(1);
  await expect(back.locator('.results-banner')).toHaveAttribute('data-state', 'confirmed');
  await expect(back.locator('.results-banner')).toContainText('Answer keys confirmed.');
  await expect(back.locator('.plot-row[data-configuration="today"] .plot-value')).toHaveText('0.67 26 questions');
});
