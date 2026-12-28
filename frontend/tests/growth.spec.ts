/**
 * The Results page grows without a change of code (plan, phase 5). The site is built from a
 * copy of the data in tests/made-up/copy: once with a made-up row, once without it and with
 * confirmed answer keys. Two more builds carry the state of each question set. src/data is only read.
 */
import { execFileSync } from 'node:child_process';
import { cpSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { expect, test, type Browser, type Page } from '@playwright/test';

const COPY = 'tests/made-up/copy';
const { row, made_up: madeUp } = JSON.parse(readFileSync('tests/made-up/row.json', 'utf8'));
/** A configuration without a result. The real data must not have a row for it either: once it has one, choose another in row.json. */
const NAME: string = row.configuration;
const known: { name: string; plain_name: string; needs: string | null }[] = JSON.parse(readFileSync('src/data/configurations.json', 'utf8')).configurations;
const { plain_name: PLAIN, needs: NEEDS } = known.find((entry) => entry.name === NAME)!;
const MEASURED = known.filter((entry) => entry.needs === null).length;

type Row = { configuration: string; question_set: string; answer_keys: string; key_state?: string; judge?: string; judge_state?: string };
type Data = { fixture?: true; answer_keys: string; rows: Row[]; question_sets: { name: string; key_checks?: object }[] };

/** What today's default scored in the search alone, as the page shows it. The picture opens on a score where a change is more than luck. */
const todayOn = (score: string): string => (JSON.parse(readFileSync('src/data/results.json', 'utf8')) as { rows: (Row & { mode: string; scores: Record<string, { display: string }> })[] })
  .rows.find((entry) => entry.mode === 'search_only' && entry.configuration === 'today')!.scores[score]!.display;

/** A built page without scripts or styles. */
async function open(browser: Browser, path: string): Promise<Page> {
  const page = await (await browser.newContext({ javaScriptEnabled: false })).newPage();
  await page.route('**/*', (route) => route.abort());
  await page.setContent(readFileSync(`artifacts/growth/${path}index.html`, 'utf8'), { waitUntil: 'commit' });
  return page;
}

/** Builds the site from the copy, after `change`, and returns the Results page. */
async function build(browser: Browser, change: (data: Data) => void): Promise<Page> {
  const data: Data = JSON.parse(readFileSync(`${COPY}/results.json`, 'utf8'));
  data.fixture = true; // the footer then says that this is test data
  change(data);
  writeFileSync(`${COPY}/results.json`, JSON.stringify(data));
  execFileSync('node_modules/.bin/astro', ['build', '--outDir', 'artifacts/growth'], { env: { ...process.env, SITE_DATA_FOLDER: COPY }, stdio: 'pipe' });
  return open(browser, 'results/');
}

/** Gives every row the state of its set, as the export will write it. `answer_keys` stays as it is, so only `key_state` can decide. */
const withStates = (states: Record<string, string>) => (data: Data) => {
  for (const row of data.rows) Object.assign(row, { key_state: states[row.question_set] ?? 'draft', judge: '', judge_state: '' });
  for (const set of data.question_sets) {
    set.key_checks = { state: states[set.name] ?? 'draft', checks: [{ check: 'source', on: '2099-01-01', by: 'code', checked: 1, failed: 0, written_by: null, sample_of: null }] };
  }
};

test.beforeAll(() => {
  rmSync(COPY, { recursive: true, force: true });
  cpSync('src/data', COPY, { recursive: true });
});
test.afterAll(() => rmSync(COPY, { recursive: true, force: true }));

test('a made-up row fills the hatched place, and without it the hatching is back', async ({ browser }) => {
  test.setTimeout(180_000);
  expect(madeUp).toBe(true);
  expect(NEEDS, `${NAME} has a real result now`).not.toBeNull();

  const grown = await build(browser, (data) => { data.rows.push(row); });
  const filled = grown.locator(`.change-row[data-configuration="${NAME}"]`);
  await expect(grown.locator(`.hatch[data-configuration="${NAME}"]`)).toHaveCount(0);
  await expect(filled.locator('.change-value')).toHaveText('0.81 provisional, 26 questions');
  await expect(grown.locator('.changes h3')).toHaveText(`Recall@10: “${PLAIN}” is more than luck`);
  await expect(filled.locator('.mark-better')).toHaveCount(1);
  await expect(filled.locator('.square.won')).toHaveCount(7);
  await expect(grown.locator(`.switchboard tr[data-configuration="${NAME}"] .state`)).toHaveText('Measured');
  await expect(grown.getByText(`${MEASURED + 1} of ${known.length} configurations have a result.`)).toHaveCount(1);
  await expect(grown.locator('.board-answer')).toContainText(`“${PLAIN}”, better on Recall@10`);
  await expect(grown.locator(`#verdict-${NAME} strong`)).toHaveText(`${NAME}: 7 won, 0 lost, 19 tied`);
  await expect(grown.locator('.score-tables caption', { hasText: 'made up score' })).toHaveCount(1); // a score nobody has described
  await expect(grown.locator('.results-banner')).toContainText(/Provisional\. The answer keys were written .*With 26 questions, small differences cannot be told from luck\./);
  await expect(grown.locator('[data-test-data]')).toHaveCount(1);

  const back = await build(browser, (data) => {
    data.rows = data.rows.filter((entry) => entry.configuration !== NAME);
    data.answer_keys = 'confirmed';
    // An older export knows only `answer_keys`: without `key_state`, that field must still decide.
    for (const entry of data.rows) { entry.answer_keys = 'confirmed'; delete entry.key_state; }
  });
  await expect(back.locator(`.waiting .hatch[data-configuration="${NAME}"]`)).toHaveCount(1);
  await expect(back.locator(`#change-${NAME}`)).toContainText(`Not measured yet. Needs: ${NEEDS}`);
  await expect(back.locator(`.change-row[data-configuration="${NAME}"]`)).toHaveCount(0);
  await expect(back.locator(`.switchboard tr[data-configuration="${NAME}"] .state .hatch`)).toHaveCount(1);
  await expect(back.locator('.results-banner')).toHaveAttribute('data-state', 'confirmed');
  await expect(back.locator('.results-banner')).toContainText('Answer keys checked. The answer keys were written and checked by AI agents, and a person has read a sample.');
  await expect(back.locator('.changes h3')).toContainText('MRR: ');
  await expect(back.locator('.change-row[data-configuration="today"] .change-value')).toHaveText(`${todayOn('mrr')} 26 questions`);
});

test('a score is provisional exactly as long as its own question set is not confirmed', async ({ browser }) => {
  test.setTimeout(180_000);
  const cells = (page: Page, set: string) => page.locator(`[data-chart="answers"] td[data-set="${set}"]:has(strong)`).allTextContents();
  /** "17 of 18 provisional", or the number of questions behind the label. */
  const labelled = /\d of \d+ provisional$|provisional, \d+ questions?$/;

  const numbersDone = await build(browser, withStates({ golden_numbers: 'confirmed', golden_text: 'agent_checked', relationships: 'agent_checked' }));
  const banner = numbersDone.locator('.results-banner');
  await expect(banner).toHaveAttribute('data-state', 'part');
  await expect(banner).toContainText('Provisional, except “Questions about exact figures”. For the other sets: the answer keys were written and checked by AI agents, and no person has read a sample yet.');
  const done = await cells(numbersDone, 'golden_numbers');
  expect(done.length).toBeGreaterThan(0);
  for (const cell of done) expect(cell).not.toContain('provisional');
  for (const set of ['golden_text', 'relationships']) for (const cell of await cells(numbersDone, set)) expect(cell.trim()).toMatch(labelled);
  const values = await numbersDone.locator('.change-value').allTextContents();
  expect(values.length).toBeGreaterThan(0);
  for (const value of values) expect(value).toContain('provisional, 26 questions');
  await expect((await open(browser, 'flows/numbers/')).locator('main')).not.toContainText(/provisional/i);
  await expect((await open(browser, 'flows/text/')).locator('.versions-lead')).toContainText('no person has read a sample yet');

  const textDone = await build(browser, withStates({ golden_text: 'confirmed', golden_numbers: 'source_checked' }));
  await expect(textDone.locator('.results-banner')).toContainText('Provisional, except “Questions about the text of filings”. For the other sets: the answer keys were written by AI agents, and not all of them have passed their checks yet.');
  await expect(textDone.locator('.change-row[data-configuration="today"] .change-value')).toHaveText(`${todayOn('mrr')} 26 questions`);
  for (const cell of await textDone.locator('.score-tables td:has(strong)').allTextContents()) expect(cell).not.toContain('provisional');
  for (const cell of await cells(textDone, 'golden_numbers')) expect(cell.trim()).toMatch(labelled);
  expect(await textDone.locator('#run').innerHTML()).not.toMatch(/provisional, \d/);
  const versions = await (await open(browser, 'flows/text/')).locator('.versions-part .cell-note').allTextContents();
  expect(versions).toHaveLength(6);
  for (const note of versions) expect(note).not.toContain('provisional');
});

test('no page waits for the owner, says that a person confirmed a key, or names another judge than the agent', () => {
  const WRONG = /await\w*[^.]{0,20}\bowner|owner(?:'s|’s)? (?:has|have|confirm|approv|decides|check)|countersign|person (?:has )?confirmed|judge[^.]{0,40}Gemini|Gemini[^.]{0,40}judge/i;
  const found: string[] = [];
  for (const path of ['', 'about/', 'map/', 'practice/', 'flows/', 'flows/numbers/', 'flows/text/', 'flows/as-of/', 'flows/graph/', 'results/']) {
    // The meaning of a term comes from the exported glossary, which is written elsewhere.
    const html = readFileSync(`dist/${path}index.html`, 'utf8').replace(/<span[^>]*\bid="(?:step-)?term-[^>]*>.*?<\/span>/gs, '').replace(/&#39;/g, "'").replace(/&quot;meaning&quot;:\[0,&quot;.*?&quot;\]/g, '');
    const hit = WRONG.exec(html.replace(/<[^>]+>/g, ' '));
    if (hit) found.push(`${path || '(home)'}: ${hit[0]}`);
  }
  expect(found).toEqual([]);
});
