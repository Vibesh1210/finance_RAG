/** The Ask page in recorded mode: every recording, the filter, unknown questions, the trace, the map. */
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { answerStart, filterQuestions, nearestQuestions, usualDate, type Question } from '../src/lib/ask';
import { shortDate } from '../src/lib/links';
import { OUTCOMES, readAnswer, readCitation, traceRows } from '../src/lib/recording';
import { askReplay, replayScene } from '../src/scenes/ask';
import { recorded } from './fake-api';
import { DIST, filesIn, PAGES, read } from './pages';

const index = JSON.parse(readFileSync('public/recordings/index.json', 'utf8')) as { groups: { id: string; title: string }[]; recordings: { id: string; group: string; question: string; teaches: string; recorded: boolean }[] };
const ids = index.recordings.filter((entry) => entry.recorded).map((entry) => entry.id);
const questions = index.recordings.map((entry): Question => ({ ...entry, as_of: '', status: 'answered', answer: '', href: '' }));

const open = (page: Page, path = 'ask/') => page.goto(path, { waitUntil: 'networkidle' });
const box = (page: Page) => page.getByRole('textbox', { name: 'Your question' });

test('every recording has its own page, with outcome, date, code, sources and trace from its file', async ({ page }) => {
  expect(ids.length).toBeGreaterThanOrEqual(22);
  expect(PAGES.filter((path) => path.startsWith('ask/')).sort()).toEqual(['ask/', ...ids.map((id) => `ask/${id}/`)].sort());
  for (const id of ids) {
    const file = recorded(id);
    await page.goto(`ask/${id}/`);
    await expect(page.locator('h1')).toHaveText(file.request.question);
    await expect(page.locator('.reply-mode')).toContainText('Recorded on');
    await expect(page.locator('.reply-mode')).toContainText(`code ${file.code_version}`);
    await expect(page.locator('.reply')).toHaveAttribute('data-outcome', file.response.status);
    await expect(page.locator('.reply-outcome strong')).toHaveText(OUTCOMES[file.response.status].word);
    await expect(page.locator('[role="alert"]')).toHaveCount(0);
    if (file.label) await expect(page.locator('.reply-label')).toHaveText(file.label);
    await expect(page.locator('.reply-sources > li')).toHaveCount(file.response.citations.length);
    for (const [i, raw] of file.response.citations.entries()) {
      const filing = file.filings![readCitation(raw).accession]!;
      const source = page.locator('.reply-sources > li').nth(i);
      await expect(source).toContainText(filing.company);
      await expect(source.getByRole('link')).toHaveAttribute('href', filing.url);
    }
    await expect(page.locator('.trace-step')).toHaveCount(traceRows(file).rows.length);
    const shown = await page.locator('.reply-text').textContent();
    for (const piece of readAnswer(file.response).pieces) if ('text' in piece) expect(shown).toContain(piece.text);
  }
});

const noteFor = (page: Page, id: string) => page.locator(`#note-reply-${id}`);

test('the picker has a tab for every kind of question, with every recording, and leads to it', async ({ page }) => {
  await open(page);
  const usual = usualDate(ids.map((id) => ({ ...questions.find((entry) => entry.id === id)!, as_of: recorded(id).request.as_of })));
  for (const group of index.groups) {
    await page.getByRole('tab', { name: group.title, exact: true }).click();
    const section = page.locator('.ask-group:visible');
    await expect(section).toHaveCount(1);
    await expect(section.getByRole('heading')).toHaveText(group.title);
    const members = index.recordings.filter((entry) => entry.group === group.id && entry.recorded);
    await expect(section.locator('.ask-entry')).toHaveCount(members.length);
    for (const [i, entry] of members.entries()) {
      const { request, response } = recorded(entry.id);
      const row = section.locator(`a[href$="/ask/${entry.id}/"]`);
      await expect(row).toBeVisible();
      await expect(row).toContainText(entry.teaches);
      await expect(row).toContainText(OUTCOMES[response.status].word);
      // A question that was asked twice in a row stands there once. Whoever hears the page hears it with each reply.
      await expect(row).toContainText(request.question);
      await expect(row.locator('.visually-hidden')).toHaveCount(members[i - 1] && recorded(members[i - 1]!.id).request.question === request.question ? 1 : 0);
      // An as-of date that differs from the one named above stands in the row.
      if (request.as_of === usual) await expect(row.locator('.stamp')).toHaveCount(0);
      else await expect(row.locator('.stamp')).toHaveText(`as of ${shortDate(request.as_of)}`);
      await expect(noteFor(page, entry.id)).toContainText(answerStart(response));
    }
  }
  await open(page, 'map/');
  await open(page, 'ask/#graph');
  await expect(page.getByRole('tab', { selected: true })).toHaveText('Who names whom');
});

test('the start of an answer ends with a whole statement, so that it keeps its condition, its "not" and its date', () => {
  const tidy = (text: string) => text.replace(/\s+/g, ' ').replace(/ ([.,;])/g, '$1').trim();
  for (const id of ids) {
    const { response } = recorded(id);
    const { pieces, quoted } = readAnswer(response);
    const written = pieces.map((piece) => ('text' in piece ? piece.text : '')).join(' ');
    const lines = written.split('\n').map(tidy).filter(Boolean);
    const whole = tidy(`${lines.join(' ')} ${quoted[0]?.text ?? ''}`);
    const start = answerStart(response);
    expect(start.split(' ').length, id).toBeLessThanOrEqual(40);
    const taken = start.replace(/ …$/, '');
    expect(whole.startsWith(taken), `${id}: ${start}`).toBe(true);
    if (taken === start) expect(taken, id).toBe(whole);
    // It stops at the end of a sentence, or of a line that the system wrote.
    else expect(/[.!?:][”"]?$/.test(taken) || lines.some((_, i) => lines.slice(0, i + 1).join(' ') === taken), `${id}: ${start}`).toBe(true);
  }
});

test('the box filters, and a question that is recorded opens', async ({ page }) => {
  await open(page);
  await box(page).fill('nvidia revenue');
  await expect(page.locator('.ask-entry')).toHaveCount(2);
  for (const entry of await page.locator('.ask-entry').all()) await expect(entry).toBeVisible(); // of every kind, not only of the open tab
  await expect(page.getByRole('tab')).toHaveCount(0);
  await expect(page.locator('.ask-unknown')).toHaveCount(0);
  await page.getByRole('button', { name: 'Clear' }).click();
  await expect(page.locator('.ask-entry')).toHaveCount(ids.length);
  await box(page).fill("what was apple's q3 2024 revenue");
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/ask\/aapl-q3\/$/);
});

test('an unknown question offers three recorded ones and no answer', async ({ page }) => {
  const requests: string[] = [];
  await open(page);
  page.on('request', (request) => requests.push(request.url()));
  for (const typed of ['How much did Apple spend on research in 2023?', 'zebra crossing']) {
    await box(page).fill(typed);
    await page.getByRole('button', { name: 'Find the answer' }).click();
    const unknown = page.locator('.ask-unknown');
    await expect(unknown).toContainText('This copy replays recorded questions. The nearest ones are:');
    await expect(unknown.locator('.ask-entry')).toHaveCount(3);
    await expect(page.locator('.ask-group:visible')).toHaveCount(0);
    await expect(page.locator('.reply')).toHaveCount(0);
  }
  await expect(page.locator('.ask-unknown')).toContainText('None of them shares a word');
  // Also when some recordings hold the words but none is this question.
  await box(page).fill('apple');
  await expect(page.locator('.ask-unknown')).toHaveCount(0);
  await page.keyboard.press('Enter');
  await expect(page.locator('.ask-unknown .ask-entry')).toHaveCount(3);
  expect(requests).toEqual([]);
});

test('nearest means the most shared words, each wording once', () => {
  const near = (typed: string) => nearestQuestions(typed, questions).questions.map((entry) => entry.id);
  expect(near('What is the net revenue of JPMorgan?')[0]).toBe('jpm-revenue');
  expect(near('Which suppliers does NVIDIA have?')[0]).toBe('nvda-suppliers');
  const risks = nearestQuestions('risks of the supply chain at Apple', questions).questions.map((entry) => entry.question);
  expect(new Set(risks).size).toBe(3);
  expect(nearestQuestions('zzz', questions)).toMatchObject({ shared: false });
  expect(filterQuestions('', questions)).toHaveLength(questions.length);
});

test('the trace opens to its details and then to the JSON', async ({ page }) => {
  await open(page, 'ask/aapl-risks/');
  const search = page.locator('.trace-step', { has: page.locator('.trace-name', { hasText: /^Search$/ }) });
  await expect(search.locator('.trace-more')).toBeHidden();
  await search.locator('summary').first().click();
  await expect(search.locator('.trace-half')).toHaveCount(2);
  await expect(search.locator('.reply-raw')).toBeHidden();
  await search.getByText('JSON of this step').click();
  const shown = JSON.parse((await search.locator('.reply-raw').textContent())!);
  expect(shown).toEqual((recorded('aapl-risks').response.trace!.stages as { stage: string }[]).find((stage) => stage.stage === 'search'));
  await expect(page.getByRole('link', { name: 'Open the raw record' })).toHaveAttribute('href', /\/recordings\/aapl-risks\.json$/);
});

test('cited passages come first and are open, the others wait in a fold-out', async ({ page }) => {
  await open(page, 'ask/aapl-risks-written/');
  const passages = page.locator('.reply > section', { has: page.getByRole('heading', { name: 'Passages', exact: true }) });
  await expect(passages.locator('> .reply-passage').first()).toContainText('cited');
  await expect(passages.locator('details .reply-passage').first()).toBeHidden();
});

test('"Play this on the map" plays the lane of this reply to its end', async ({ page }) => {
  await page.clock.install();
  await open(page, 'ask/nvda-suppliers/');
  await page.clock.runFor(1000);
  await expect(page.locator('.player-step')).toContainText('Step 1 of');
  await expect(page.getByRole('button', { name: 'Play', exact: true })).toBeAttached();
  await page.getByRole('link', { name: 'Play this on the map' }).click();
  await expect(async () => {
    await page.clock.runFor(100);
    await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible({ timeout: 200 });
  }).toPass();
  await expect(page.locator('.player-picture')).toBeInViewport();
  for (let i = 0; i < 60; i += 1) await page.clock.runFor(1000);
  await expect(page.locator('.player-title')).toHaveText('The answer goes back');
  await expect(page.locator('.for-wide [data-node="graph"] .off')).toHaveCount(0);
  await expect(page.locator('.for-wide [data-node="agent"] .off')).toHaveCount(1);
});

test('each replay lights the lane that the trace names, and ends as the reply ended', () => {
  const LANE: Record<string, string> = { metric: 'numbers', narrative: 'text', hybrid: 'text', agent: 'agent', graph: 'graph' };
  for (const id of ids) {
    const reply = recorded(id);
    const scene = replayScene(askReplay(reply)!);
    const lit = new Set(scene.steps.flatMap((step) => step.active));
    const lane = LANE[reply.response.route];
    if (lane) expect(lit.has(lane), id).toBe(true);
    else for (const other of Object.values(LANE)) expect(lit.has(other), `${id}: ${other}`).toBe(false);
    const wroteWithLlm = Boolean((reply.response.trace!.llm_calls as unknown[]).length);
    expect(scene.steps.some((step) => step.id === 'write'), id).toBe(wroteWithLlm);
    expect(scene.steps.at(-1)!.active, id).toEqual(['ways-in', 'trace']);
  }
  expect(askReplay({ ...recorded('tsla'), response: { ...recorded('tsla').response, trace: null } })).toBeNull();
});

test('the replay of a figure counts the filings that the reply cites', async ({ page }) => {
  const shown: Record<string, string> = {};
  for (const id of ids) {
    const reply = recorded(id);
    const found = replayScene(askReplay(reply)!).steps.find((step) => step.id === 'found');
    if (!found) continue;
    shown[id] = found.text;
    const cited = reply.response.citations.length;
    expect(found.text, id).toContain(`${cited} source${cited === 1 ? '' : 's'}`);
  }
  expect(Object.keys(shown)).toEqual(expect.arrayContaining(['aapl-net-sales-fy2025', 'aapl-msft', 'cat-q4-2024']));
  await open(page, 'ask/aapl-net-sales-fy2025/');
  await page.locator('.player-words-only summary').click();
  await expect(page.locator('.player-words-only li', { hasText: 'One figure fits' })).toContainText('It comes back with the ID of its filing: 1 source.');
});

test('keyboard only: from the box to a reply, its trace and the map', async ({ page }) => {
  await open(page);
  const tabTo = async (target: ReturnType<Page['locator']>) => {
    for (let i = 0; i < 60 && !(await target.evaluate((element) => element === document.activeElement)); i += 1) await page.keyboard.press('Tab');
    await expect(target).toBeFocused();
  };
  await tabTo(box(page));
  await page.keyboard.type('caterpillar fourth');
  await expect(page.locator('.ask-entry')).toHaveCount(1);
  await tabTo(page.locator('.ask-entry'));
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/ask\/cat-q4-2024\/$/);
  await page.waitForLoadState('networkidle');
  await tabTo(page.locator('.trace-step summary').first());
  await page.keyboard.press('Enter');
  await expect(page.locator('.trace-step').first()).toHaveAttribute('open', '');
  await tabTo(page.getByRole('button', { name: 'Next step' }));
  await page.keyboard.press('Enter');
  await expect(page.locator('.player-step')).toContainText('Step 2 of');
});

test('without JavaScript the questions and their answers can be read', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto('ask/');
  await expect(page.locator('.ask-form')).toBeHidden();
  await expect(page.locator('.ask-entry')).toHaveCount(ids.length);
  for (const entry of await page.locator('.ask-entry').all()) await expect(entry).toBeVisible();
  await page.locator('[popovertarget="note-reply-aapl-net-sales-fy2025"]').click();
  await expect(noteFor(page, 'aapl-net-sales-fy2025')).toBeVisible();
  await expect(noteFor(page, 'aapl-net-sales-fy2025')).toContainText('$416,161 million');
  await page.keyboard.press('Escape');
  await page.locator('a[href$="/ask/aapl-net-sales-fy2025/"]').click();
  await expect(page.locator('.reply-text')).toContainText('$416,161 million');
  await page.locator('.trace-step summary').first().click();
  await expect(page.locator('.trace-more').first()).toBeVisible();
  await page.locator('.player-words-only summary').click();
  await expect(page.locator('.player-words-only li').last()).toContainText('The answer goes back');
  await context.close();
});

test('the public build holds no live code, and its pages connect only to their own address', () => {
  // Words that stand in the live part. Each must be in the source, or this check would prove nothing.
  const LIVE = ['/api/', 'include_trace', 'is not running here', 'Ask the system', 'live-form', 'model that reads text is loading'];
  const source = ['src/components/ask/live/LiveAsk.tsx', 'src/components/ask/live/api.ts', 'src/styles/live.css'].map(read).join('\n');
  for (const word of LIVE) expect(source, word).toContain(word);
  const built = filesIn(DIST).filter((path) => /\.(?:html|js|css|json|svg|txt|map)$/.test(path));
  const found = built.flatMap((path) => [...LIVE, 'RAG_API_URL', 'PUBLIC_LIVE', '127.0.0.1'].filter((word) => read(path).includes(word)).map((word) => `${path}: ${word}`));
  expect(found).toEqual([]);

  for (const path of built.filter((name) => name.endsWith('.html'))) {
    const policy = read(path).match(/Content-Security-Policy" content="([^"]*)"/)?.[1]?.replaceAll('&#39;', "'") ?? '';
    expect(policy, path).toContain("default-src 'self'");
    expect(policy, path).toContain("connect-src 'self';");
    expect(policy, path).not.toMatch(/https?:|\*/);
  }
  expect(read('src/lib/data.ts') + read('site.config.ts')).not.toContain('RAG_API_URL');
});
