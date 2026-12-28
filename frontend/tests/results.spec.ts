/** Results, Decisions, Glossary and About in use: labels beside scores, charts, keyboard, widths, no JavaScript. */
import { readFileSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { waysNotTaken, type Decision } from '../src/lib/decisions';
import { firstScore, passes, placeInWords, searchGroups, type Configurations, type Results } from '../src/lib/results';
import type { ScoreDetails } from '../src/lib/schemas';
import { outOfHundred, signTest } from '../src/lib/sign-test';
import { inEveryTab, PAGES, read } from './pages';

const results: Results = JSON.parse(readFileSync('src/data/results.json', 'utf8'));
const details: ScoreDetails = JSON.parse(readFileSync('src/data/details/scores.json', 'utf8'));
const scoreOf = (id: string) => details.scores.find((entry) => entry.id === id)!;
const { configurations } = JSON.parse(readFileSync('src/data/configurations.json', 'utf8')) as { configurations: Configurations };
const measured = new Set(results.rows.map((row) => row.configuration));
const STEPS = 10;
const step = (page: Page, n: number) => expect(page.locator('.player-step')).toContainText(`Step ${n} of ${STEPS}`);
const open = (page: Page, tab = '') => page.goto(`results/${tab}`, { waitUntil: 'networkidle' });
/** Opens the tab of a section, brings the section into view and waits until its island answers: Astro then takes the `ssr` mark away. */
const live = async (page: Page, id: string) => {
  const tab = await page.locator(id).evaluate((section) => section.closest('.tab-panel')!.id);
  await page.locator(`#tab-${tab}`).click();
  await page.locator(`${id} astro-island > *`).first().scrollIntoViewIfNeeded();
  await expect(page.locator(`${id} astro-island[ssr]`)).toHaveCount(0);
};
const searched = results.rows.filter((row) => row.mode === 'search_only');
/** Every place of the page that a link can lead to, and the tab it stands in. */
const PLACES = { scores: 'scores', switchboard: 'scores', luck: 'scores', 'whole-answers': 'whole-answers', learn: 'learn', run: 'run', 'to-come': 'run' };

test('every score stands beside its label and its number of questions, for every choice', async ({ page }) => {
  await open(page);
  for (const button of await page.locator('.board-choice button').all()) {
    await button.click();
    const values = await page.locator('.change-value').allInnerTexts();
    expect(values.length).toBe(searched.length);
    for (const value of values) expect(value.replace(/\s+/g, ' ')).toMatch(/^\d\.\d\d provisional, 26 questions$/);
    const verdicts = await page.locator('[id^="verdict-"]').allTextContents();
    expect(verdicts.length).toBeGreaterThan(0);
    for (const verdict of verdicts) expect(verdict).toContain('provisional, 26 questions');
  }
  for (const cell of await page.locator('.score-tables td:has(strong)').allTextContents()) expect(cell).toMatch(/provisional, \d+ questions?$/);
  // "17 of 18 provisional" holds the number of questions itself. Where companies are counted, the questions are named.
  const answers = await page.locator('.answers td:has(strong)').allTextContents();
  expect(answers.length).toBeGreaterThan(15);
  for (const cell of answers) expect(cell.trim().replace(/\s+/g, ' ')).toMatch(/^\d+ of \d+ provisional$|^\d+ of \d+ companies \d\.\d\d on average, provisional, \d+ questions$|^0 provisional, \d+ questions$/);
  await page.locator('#tab-whole-answers').click();
  await expect(page.locator('.answers td', { hasText: 'provisional' })).toHaveCount(answers.length);
  for (const cell of await page.locator('.answers td', { hasText: 'provisional' }).all()) await expect(cell.getByText('provisional')).toBeVisible();
  for (const cell of await page.locator('.working-value').allTextContents()) expect(cell).toContain('made up');
  await page.locator('#tab-learn').click();
  await expect(page.locator('.learn .made-up')).toBeVisible();
});

test('every address opens its tab, and the banner stays in view', async ({ page }) => {
  for (const [id, tab] of Object.entries(PLACES)) {
    await page.goto('about:blank');
    await open(page, `#${id}`);
    await expect(page.getByRole('tab', { selected: true })).toHaveAttribute('id', `tab-${tab}`);
    await expect(page.locator('.tab-panel:visible')).toHaveCount(1);
    await expect(page.locator(`#${id}`)).toBeVisible();
    await expect(page.locator(`#${id}`)).toBeInViewport();
    await expect(page.locator('.results-banner')).toBeInViewport({ ratio: 1 });
  }
  await open(page, '#switchboard');
  await expect(page.locator('.switchboard table')).toBeVisible(); // the fold is open
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await expect(page.locator('.results-banner')).toBeInViewport({ ratio: 1 });
});

test('tabs: pointer, keyboard, address, and the way back', async ({ page }) => {
  await open(page);
  const shown = (id: string) => Promise.all([
    expect(page.getByRole('tab', { selected: true })).toHaveAttribute('id', `tab-${id}`),
    expect(page.getByRole('tabpanel')).toHaveAttribute('id', id),
  ]);
  await shown('scores');
  await expect(page.getByRole('tablist')).toHaveAccessibleName('Parts of this page');
  await expect(page.locator('[role="tab"][tabindex="0"]')).toHaveCount(1);
  await page.getByRole('tab', { name: 'Whole answers' }).click();
  await shown('whole-answers');
  await expect(page).toHaveURL(/results\/#whole-answers$/);
  await page.keyboard.press('ArrowRight');
  await shown('learn');
  await expect(page.getByRole('tab', { name: 'Learn the scores' })).toBeFocused();
  await page.keyboard.press('End');
  await shown('run');
  await expect(page).toHaveURL(/results\/#run$/);
  await page.keyboard.press('ArrowRight');
  await shown('scores');
  await page.keyboard.press('ArrowLeft');
  await shown('run');
  await page.keyboard.press('Home');
  await shown('scores');
  await page.goBack();
  await shown('scores');
  // A link inside a note leads into another tab.
  await page.locator('.change-row').nth(1).locator('.change-verdict .term').click();
  await page.locator('.cell-note:popover-open a').click();
  await expect(page.locator('#luck')).toBeInViewport();
  await page.locator('.changes h3 .term').click();
  await page.locator('.cell-note:popover-open a').click();
  await shown('learn');
});

test('in print, and before any script, every part stands below the other', async ({ page }) => {
  await open(page);
  await page.emulateMedia({ media: 'print' });
  for (const id of Object.values(PLACES)) await expect(page.locator(`#${id}`)).toBeVisible();
  await expect(page.locator('.tab-panel > h2')).toHaveCount(4);
  for (const title of await page.locator('.tab-panel > h2').all()) await expect(title).toBeVisible();
  await expect(page.locator('.tabs')).toBeHidden();
});

test('no other page shows a score of the evaluation', () => {
  const scores = /\b(?:Recall@10|nDCG@10|MRR)\b[^<]{0,20}\b0\.\d\d\b/;
  for (const path of PAGES.filter((entry) => entry !== 'results/' && entry.endsWith('/'))) expect(read(`dist/${path}index.html`), path).not.toMatch(scores);
  expect(read('dist/index.html')).not.toMatch(scores);
});

test('all configurations are in the picture and in the switchboard, and the unmeasured ones say what they need', async ({ page }) => {
  await open(page, '#switchboard');
  const names = await page.locator('.board [data-configuration]').evaluateAll((all) => all.map((entry) => entry.getAttribute('data-configuration')));
  expect(names.sort()).toEqual(configurations.map((entry) => entry.name).sort());
  await expect(page.locator('.switchboard tbody tr')).toHaveCount(configurations.length);
  await expect(page.locator('.switchboard tbody td.changed')).toHaveCount(configurations.length - 1);
  for (const { name, needs } of configurations) {
    const hatch = page.locator(`.waiting .hatch[data-configuration="${name}"]`);
    await expect(hatch).toHaveCount(measured.has(name) ? 0 : 1);
    if (!measured.has(name)) await expect(page.locator(`#change-${name}`)).toContainText(`Not measured yet. Needs: ${needs!}`);
  }
  await expect(page.getByRole('heading', { name: 'Not measured yet' }).first()).toBeVisible();
});

test('the picture shows what the data says, and only a change that passes the test for luck has colour', async ({ page }) => {
  await open(page);
  const plain = (row: (typeof searched)[number]) => `“${configurations.find((entry) => entry.name === row.configuration)!.plain_name}”`;
  const wins = (row: (typeof searched)[number], score: string) => !!row.comparisons[score] && passes({ ...row.comparisons[score]!, chance: row.comparisons[score]!.chance_by_luck });
  const winners = searched.filter((row) => Object.keys(row.comparisons).some((score) => wins(row, score)));
  expect(winners.length).toBeGreaterThan(0);
  const headline = page.locator('.board-answer');
  await expect(headline).toContainText(winners.length === 1 ? 'Only one change is more than luck: ' : `${winners.length} changes are more than luck: `);
  await expect(headline).toContainText(winners.length === 1 ? 'It has to win again' : 'They have to win again');
  for (const row of searched) await (winners.includes(row) ? expect(headline) : expect(headline).not).toContainText(plain(row));
  const onMrr = searched.filter((row) => wins(row, 'mrr'));
  await expect(page.locator('.changes h3')).toHaveText(`MRR: ${onMrr.length === 1 ? `${plain(onMrr[0]!)} is` : `${onMrr.length} changes are`} more than luck`);
  const compared = [...new Set(searched.flatMap((row) => Object.keys(row.comparisons)))];
  expect(compared.length).toBeGreaterThanOrEqual(6);
  const fills = { luck: new Set<string>(), more: new Set<string>() };
  for (const score of compared) {
    const { name, says } = scoreOf(score);
    await page.getByRole('button', { name, exact: true }).first().click();
    await expect(page.locator('#note-score')).toContainText(says);
    const rows = searched.filter((row) => row.comparisons[score]);
    await expect(page.locator('.change-row:has(.squares)')).toHaveCount(rows.length);
    for (const row of rows) {
      const line = page.locator(`.change-row[data-configuration="${row.configuration}"]`);
      const { better, worse, same, verdict, chance_by_luck: chance } = row.comparisons[score]!;
      const squares = await line.locator('.square').evaluateAll((all) => all.map((square) => ({ id: square.getAttribute('data-cell')!.split(' ')[1]!, how: square.classList[1]!, fill: getComputedStyle(square).backgroundColor })));
      const ids = (how: string) => squares.filter((square) => square.how === how).map((square) => square.id).sort();
      expect(ids('won')).toEqual([...better].sort());
      expect(ids('lost')).toEqual([...worse].sort());
      expect(ids('tied')).toHaveLength(same);
      expect(squares.map((square) => square.how)).toEqual([...worse.map(() => 'lost'), ...Array.from({ length: same }, () => 'tied'), ...better.map(() => 'won')]);
      const more = passes({ better, worse, same, verdict, chance });
      await expect(line.locator('.change-verdict > .term')).toHaveText(more ? (better.length > worse.length ? 'Better' : 'Worse') : better.length + worse.length ? 'Could be luck' : 'No difference');
      await expect(line.locator(more ? '.mark-better, .mark-worse' : '.mark-noise')).toHaveCount(1);
      for (const { how, fill } of squares) if (how === 'won') fills[more ? 'more' : 'luck'].add(fill);
      await expect(page.locator(`#verdict-${row.configuration}`)).toContainText(verdict);
    }
  }
  expect(fills.more.size).toBe(1);
  expect(fills.luck.size).toBe(1);
  expect([...fills.more]).not.toEqual([...fills.luck]);
});

test('a row whose partner is not the baseline names it in the picture, in its note and in the tables', async ({ page }) => {
  await open(page);
  const plain = (name: string) => configurations.find((entry) => entry.name === name)!.plain_name;
  const baseline = configurations.find((entry) => entry.based_on === null)!.name;
  const compared = searched.filter((row) => row.compared_with);
  expect(compared.some((row) => row.compared_with !== baseline)).toBe(true);
  await expect(page.locator('.change-against')).toHaveCount(compared.filter((row) => row.compared_with !== baseline).length);
  for (const { configuration, compared_with: partner } of compared) {
    const line = page.locator(`.change-row[data-configuration="${configuration}"] .change-against`);
    if (partner === baseline) await expect(line).toHaveCount(0);
    else {
      await expect(line).toHaveText(`against “${plain(partner!)}”`);
      await expect(line).toBeVisible();
    }
    await expect(page.locator(`#verdict-${configuration}`)).toContainText(`Compared with “${plain(partner!)}” (${partner})`);
  }
  const lines = page.locator('.score-tables tbody tr', { hasText: ' tied against ' });
  const names = await lines.locator('th .mono').allTextContents();
  expect(names.length).toBeGreaterThan(compared.length);
  for (const [i, line] of (await lines.all()).entries()) {
    const partner = searched.find((row) => row.configuration === names[i])!.compared_with!;
    await expect(line).toContainText(` tied against “${plain(partner)}” (${partner}): `);
  }
});

test('the picture opens on a score where a change is more than luck, with and without JavaScript', async ({ page, browser, baseURL }) => {
  const [group] = searchGroups(results, configurations, Object.fromEntries(details.scores.map((score) => [score.id, score])), details);
  const winsOn = (score: string) => searched.some((row) => row.comparisons[score] && passes({ ...row.comparisons[score]!, chance: 0 }));
  const first = group!.scores.find(winsOn)!;
  expect(firstScore(group!)).toBe(first);
  // Where every change could be luck, there is no such score, and the page opens on Recall@10.
  const noise = { ...group!, rows: group!.rows.map((row) => ({ ...row, comparisons: Object.fromEntries(Object.entries(row.comparisons).map(([score, entry]) => [score, { ...entry, verdict: 'within noise' }])) })) };
  expect(firstScore(noise)).toBe('recall_at_10');

  await open(page);
  await expect(page.locator('.board-choice [aria-pressed="true"]')).toHaveText(scoreOf(first).name);
  await expect(page.locator('.change-row:is(.better, .worse)')).not.toHaveCount(0);
  const plain = await browser.newPage({ baseURL, javaScriptEnabled: false });
  await plain.goto('results/');
  await expect(plain.locator('.changes h3')).toContainText(`${scoreOf(first).name}: `);
  await expect(plain.locator('.change-value').first()).toHaveText(await page.locator('.change-value').first().innerText());
  await plain.close();
});

test('a pressed square says where the first right section stood, here and for the parent, and marks its question in every row', async ({ page }) => {
  await open(page);
  expect(placeInWords({ own: 1, parent: 5 })).toBe('found at place 1, with the parent at place 5');
  expect(placeInWords({ own: null, parent: 3 })).toBe('not found, with the parent at place 3');
  expect(placeInWords({ own: 4, parent: null })).toBe('found at place 4, with the parent not found');
  for (const row of details.rows.filter((entry) => entry.questions && entry.compared_with)) {
    for (const { id, first_right_place: own, parent_first_right_place: parent } of row.questions!) {
      await page.locator(`[data-cell="${row.configuration} ${id}"]`).click();
      await expect(page.locator('.change-detail')).toContainText(`${id}, `);
      await expect(page.locator('.change-place')).toHaveText(`First right filing section: ${placeInWords({ own, parent })}.`);
    }
  }
  const marked = await page.locator('.square.same').evaluateAll((all) => all.map((square) => square.getAttribute('data-cell')!.split(' ')[1]));
  expect(marked.length).toBe(searched.filter((row) => row.comparisons.recall_at_10).length);
  expect(new Set(marked).size).toBe(1);
});

test('whole answers: the count stands beside each share, and every score is explained by the export', async ({ page }) => {
  await open(page, '#whole-answers');
  for (const row of details.rows.filter((entry) => entry.counts)) {
    for (const [score, count] of Object.entries(row.counts!)) {
      const line = page.locator(`.answers tr[data-score="${score}"]`);
      await expect(line.getByRole('rowheader')).toContainText(scoreOf(score).name);
      await expect(page.locator(`#checked-${score}`)).toContainText(scoreOf(score).says);
      const cell = line.locator(`td[data-set="${row.question_set}"][data-configurations~="${row.configuration}"]`);
      await expect(cell).toContainText(count.display + (count.of === 'questions' ? '' : ` ${count.of}`));
      const squares = cell.locator('.answer-squares i');
      if (await squares.count()) expect([await squares.count(), await cell.locator('i.right').count()]).toEqual([count.total, count.count]);
    }
  }
  await expect(page.locator('main')).not.toContainText('has not been written yet');
});

test('a kind of question that failed stands beside the others: every lane figure is in one row, and none is a total', async ({ page }) => {
  await open(page, '#whole-answers');
  const whole = results.rows.filter((row) => row.mode !== 'search_only' && row.scores.router_accuracy);
  const row = page.locator('.answers tr[data-score="router_accuracy"]');
  for (const { question_set: set, configuration } of whole) {
    const count = details.rows.find((entry) => entry.question_set === set && entry.configuration === configuration && entry.counts)!.counts!.router_accuracy!;
    const cell = row.locator(`td[data-set="${set}"][data-configurations~="${configuration}"]`);
    await expect(cell).toBeVisible();
    await expect(cell).toContainText(count.display);
  }
  // Suppliers and competitors all miss their lane by default, and that row is the first one a reader sees.
  await expect(row.locator('td[data-set="relationships"][data-configurations~="today"]')).toHaveClass(/missed/);
  await expect(row.locator('td[data-set="relationships"][data-configurations~="today"]')).toContainText('0 of 4');
  await expect(page.locator('.answers tbody tr').first()).toHaveAttribute('data-score', 'router_accuracy');
  const sets = await page.locator('.answers tbody td').evaluateAll((all) => all.map((cell) => cell.getAttribute('data-set')));
  expect(new Set(sets)).toEqual(new Set(whole.map((entry) => entry.question_set)));
});

test('charts by keyboard: exact values, the squares, the worked example, the sliders', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Recall@10', exact: true }).click();
  const verdict = page.locator('.change-row[data-configuration="small_chunks"] .change-verdict button');
  await verdict.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('#verdict-small_chunks')).toBeVisible();
  await expect(page.locator('#verdict-small_chunks')).toContainText('0.6923');
  await page.keyboard.press('Escape');

  await expect(page.locator('.squares button[tabindex="0"]')).toHaveCount(1);
  await page.locator('[data-cell="meaning_only F01"]').focus();
  await expect(page.locator('.change-detail')).toContainText('F01');
  await page.keyboard.press('ArrowDown');
  await expect(page.locator('[data-cell="keyword_any_words F01"]')).toBeFocused();
  await expect(page.locator('.change-detail')).toContainText('F01, tied for “Any word may match”');
  await page.keyboard.press('ArrowRight');
  await expect(page.locator('[data-cell="keyword_any_words F02"]')).toBeFocused();
  await expect(page.locator('.change-detail')).toContainText('F02');

  await live(page, '#learn');
  const answer = page.locator('#learn').getByRole('button', { name: /^Answer in the first five/ });
  await answer.focus();
  await page.keyboard.press('Enter');
  await expect(answer).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('.places .outside')).toHaveCount(5);
  await expect(page.locator('.looks')).toHaveText('Looks at the first 5');

  await live(page, '#luck');
  await page.getByRole('button', { name: '6 to 0' }).click();
  await expect(page.locator('[data-chart="sign-test"]')).toContainText('more than luck');
  await page.getByRole('slider', { name: /^Won/ }).focus();
  await page.keyboard.press('ArrowLeft');
  await expect(page.locator('[data-chart="sign-test"] h3')).toContainText('5 won and 0 lost');
  await expect(page.locator('[data-chart="sign-test"]')).toContainText('could be luck');
});

test('the toy agrees with the evaluation program, and with the table of the high-level design', () => {
  for (const row of results.rows) {
    for (const { better, worse, chance_by_luck: chance } of Object.values(row.comparisons)) expect(signTest(better.length, worse.length).chance).toBeCloseTo(chance, 3);
  }
  expect(outOfHundred(signTest(6, 0).chance)).toBe('3.1 of 100 tries');
  expect(outOfHundred(signTest(5, 2).chance)).toBe('45 of 100 tries');
  expect(signTest(0, 0).chance).toBe(1);
});

test('one run: ten steps, and the questions sort themselves', async ({ page }) => {
  await open(page, '#run');
  await live(page, '#run');
  const next = page.getByRole('button', { name: 'Next step' });
  for (let n = 1; n < STEPS; n += 1) { await step(page, n); await next.click(); }
  await step(page, STEPS);
  expect(new URL(page.url()).search).toBe('');
});

for (const width of [360, 390, 768, 1440]) {
  test(`${width} px: charts and the run are readable, nothing scrolls sideways`, async ({ browser, baseURL }) => {
    test.setTimeout(120_000);
    const page = await browser.newPage({ baseURL, reducedMotion: 'reduce', viewport: { width, height: 844 } });
    await open(page);
    const problems: string[] = [];
    const look = async (where: string) => problems.push(...(await page.evaluate(() => {
      const found: string[] = [];
      const root = document.documentElement;
      if (root.scrollWidth > root.clientWidth) found.push(`scrolls sideways: ${root.scrollWidth}`);
      for (const element of document.querySelectorAll<HTMLElement>('.chart *')) {
        const own = [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.textContent!.trim());
        if (!own || !element.checkVisibility() || element.closest('.visually-hidden')) continue;
        if (parseFloat(getComputedStyle(element).fontSize) < 12) found.push(`small text: ${element.textContent}`);
        const box = element.getBoundingClientRect();
        if (box.left < -1 || box.right > root.clientWidth + 1) found.push(`outside the page: ${element.textContent}`);
      }
      for (const svg of document.querySelectorAll<SVGSVGElement>('.player svg.scene')) {
        if (!svg.checkVisibility()) continue;
        const seen = (element: Element) => element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true } as CheckVisibilityOptions);
        const texts = [...svg.querySelectorAll('text')].filter(seen).map((text) => ({ text, box: text.getBoundingClientRect() }));
        for (const { text, box } of texts) {
          const frame = text.closest('.node, .token')!.querySelector('.shape, .chip')!.getBoundingClientRect();
          if (box.left < frame.left - 1 || box.right > frame.right + 1 || box.top < frame.top - 1 || box.bottom > frame.bottom + 1) found.push(`"${text.textContent}" leaves its box`);
          if (parseFloat(getComputedStyle(text).fontSize) * text.getScreenCTM()!.a < 11.95) found.push(`"${text.textContent}" is too small`);
        }
        const chips = [...svg.querySelectorAll('.token')].filter(seen).map((token) => ({ name: token.textContent, box: token.querySelector('.chip')!.getBoundingClientRect() }));
        const cross = (a: DOMRect, b: DOMRect) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
        chips.forEach((chip, i) => {
          for (const other of chips.slice(i + 1)) if (cross(chip.box, other.box)) found.push(`"${chip.name}" covers "${other.name}"`);
          for (const { text, box } of texts) if (!text.closest('.token') && cross(chip.box, box)) found.push(`"${chip.name}" covers "${text.textContent}"`);
        });
      }
      return found;
    })).map((problem) => `${where}: ${problem}`));
    for (const button of await page.locator('.board-choice button').all()) { await button.click(); await look(await button.innerText()); }
    await inEveryTab(page, (tab) => look(tab || 'first tab'));
    await live(page, '#run');
    for (let n = 1; n <= STEPS; n += 1) {
      await step(page, n);
      await look(`step ${n}`);
      if (n < STEPS) await page.getByRole('button', { name: 'Next step' }).click();
    }
    await page.locator('details:not(.nav-menu)').evaluateAll((all) => all.forEach((entry) => { (entry as HTMLDetailsElement).open = true; }));
    await page.locator('#tab-scores').click();
    await look('all tables open');
    expect(problems).toEqual([]);
    await page.close();
  });
}

test('axe: the board on a phone, with another score and all tables open', async ({ browser, baseURL }) => {
  for (const colorScheme of ['light', 'dark'] as const) {
    const context = await browser.newContext({ baseURL, colorScheme, reducedMotion: 'reduce', viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    for (const path of ['results/', 'decisions/']) {
      await page.goto(path, { waitUntil: 'networkidle' });
      // Another score than the first one, and also one with a coloured row.
      if (path === 'results/') await page.getByRole('button', { name: 'nDCG@10', exact: true }).click();
      await page.locator('main details').evaluateAll((all) => all.forEach((entry) => { (entry as HTMLDetailsElement).open = true; }));
      await inEveryTab(page, async (tab) => {
        const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
        expect(violations.map(({ id, nodes }) => `${path}${tab} ${colorScheme} ${id}: ${nodes.slice(0, 3).map((node) => node.target.join(' ')).join(', ')}`)).toEqual([]);
      });
    }
    await context.close();
  }
});

test('decisions: the filter, the record of each one, and what is not recorded', async ({ page }) => {
  await page.goto('decisions/');
  const all = await page.locator('.decisions > li').count();
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  const left = page.locator('.decisions > li:not([hidden])');
  expect(await left.count()).toBeLessThan(all);
  await expect(left.first()).toHaveAttribute('data-group', 'search');
  await expect(page.locator('[data-filter-count]')).toContainText(`of ${all} decisions`);
  await page.getByRole('button', { name: 'All', exact: true }).click();
  await expect(left).toHaveCount(all);
  const { decisions } = JSON.parse(read('src/data/decisions.json')) as { decisions: { id: string; title: string; choice: string; reason: string; turned_down: string | null; would_change: string | null }[] };
  for (const { id, title, choice, reason, turned_down: down, would_change: change } of decisions) {
    const entry = page.locator(`#${id}`);
    await expect(entry.locator('.decision-choice')).toHaveText(title);
    for (const words of [choice, down ?? 'Not recorded yet', change ?? 'Not recorded yet']) expect(await entry.locator('dl').textContent()).toContain(words);
    // The fork: the reason is in the note, and each dashed way is a piece of what the record says was turned down.
    await expect(page.locator(`#note-${id} strong`)).toHaveText(reason);
    await expect(page.locator(`#note-${id} a`)).toHaveAttribute('href', /github\.com\/.+\/docs\//);
    const ways = await entry.locator('.way').allTextContents();
    expect(ways.length, id).toBeGreaterThan(0);
    for (const way of ways) for (const piece of way.split(', ')) expect((down ?? 'Not recorded yet').toLowerCase()).toContain(piece.toLowerCase());
  }
  for (const entry of await page.locator('.decisions > li').all()) {
    await entry.locator('summary').click();
    await expect(entry.locator('dl')).toContainText('What would change it');
    await expect(entry.locator('dl a')).toHaveAttribute('href', /github\.com\/.+\/docs\//);
  }
});

test('decisions: a new one shows its whole text, and a short form that the record no longer holds stops the build', () => {
  const { decisions } = JSON.parse(read('src/data/decisions.json')) as { decisions: Decision[] };
  const router = decisions.find(({ id }) => id === 'decision-6')!;
  expect(waysNotTaken({ ...router, id: 'decision-99' })).toEqual([{ name: router.turned_down }]);
  expect(waysNotTaken({ ...router, turned_down: null })).toEqual([]);
  expect(() => waysNotTaken({ ...router, turned_down: 'An LLM as the router.' })).toThrow('built as an option');
});

test('decisions: a link to one decision opens its record, and every decision record can be reached', async ({ page }) => {
  const { adrs, decisions } = JSON.parse(read('src/data/decisions.json')) as { adrs: { path: string }[]; decisions: { id: string }[] };
  const last = decisions.at(-1)!.id;
  await page.goto(`decisions/#${last}`);
  await expect(page.locator(`#${last} dl`)).toBeVisible();
  await expect(page.locator(`#${last}`)).toBeInViewport();
  await expect(page.locator('.decisions dl:visible')).toHaveCount(1);
  // An open record says what the note says, so pointing at it opens nothing.
  await page.locator(`#${last} dl`).hover();
  await page.waitForTimeout(400);
  await expect(page.locator(`#note-${last}`)).toBeHidden();
  await page.getByText('All decision records').click();
  await expect(page.locator('.records a:visible')).toHaveCount(adrs.length);
  for (const { path } of adrs) await expect(page.locator(`.records a[href$="/${path}"]`)).toHaveCount(1);
});

test('glossary: a reference is a link, and no entry points to "this document" or to a bare number', async ({ page }) => {
  const { terms } = JSON.parse(read('src/data/details/glossary.json')) as { terms: { id: string; parts: { text: string; target: { path: string } | null }[] }[] };
  await page.goto('glossary/');
  for (const { id, parts } of terms) {
    const meaning = page.locator(`[id="${id}"] dd`);
    expect(await meaning.textContent()).toContain(parts.map((part) => part.text).join(''));
    for (const { text, target } of parts) if (target) await expect(meaning.getByRole('link', { name: text })).toHaveAttribute('href', new RegExp(`/${target.path.replace(/[.#]/g, '\\$&')}$`));
    const unlinked = await meaning.evaluate((element) => [...element.childNodes].filter((node) => node.nodeType === Node.TEXT_NODE).map((node) => node.textContent).join(' '));
    expect(unlinked, id).not.toMatch(/this document|\b\d+\.\d+\b|section \d/i);
  }
});

test('glossary: search without a server, and a term leads to its place', async ({ page }) => {
  await page.goto('glossary/');
  await page.getByLabel('Find a term').fill('sign');
  await expect(page.locator('#sign-test')).toBeVisible();
  await expect(page.locator('#as-of-date')).toBeHidden();
  await page.getByLabel('Find a term').fill('zzz');
  await expect(page.getByText('No term fits')).toBeVisible();

  await page.goto('results/');
  await page.getByRole('button', { name: 'sign test' }).click();
  await page.locator('#term-sign-test a').click();
  await expect(page).toHaveURL(/\/glossary\/#sign-test$/);
  await expect(page.locator('#sign-test')).toBeInViewport();
});

test('without JavaScript: the charts, their tables, all decisions and all terms are there', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto('results/');
  await expect(page.locator('.board [data-configuration]')).toHaveCount(configurations.length);
  await page.getByText('What was changed', { exact: true }).click();
  for (const chart of ['scores', 'switchboard', 'answers', 'worked-example', 'sign-test']) await expect(page.locator(`[data-chart="${chart}"]`)).toBeVisible();
  for (const title of await page.locator('.tab-panel > h2').all()) await expect(title).toBeVisible();
  await page.getByRole('link', { name: 'How a run works' }).click();
  await expect(page.locator('#run')).toBeInViewport();
  await expect(page.locator('#run svg.scene[data-shape="wide"]')).toBeVisible();
  await page.getByText('All scores as tables').click();
  await expect(page.locator('.score-tables table').nth(1)).toContainText('Won: F03, F06');
  await expect(page.locator('.board-choice.js-only')).toBeHidden();
  await page.goto('decisions/');
  await expect(page.locator('.filter')).toBeHidden();
  await expect(page.locator('.decisions > li').last()).toBeVisible();
  await page.goto('glossary/');
  await expect(page.locator('.glossary-search')).toBeHidden();
  await expect(page.locator('#trace')).toBeVisible();
  await context.close();
});

test('the four pages can be reached from the home page', async ({ page }) => {
  await page.goto('');
  for (const path of ['results/', 'decisions/', 'glossary/', 'about/']) await expect(page.locator(`a[href$="/${path}"]`).first()).toBeAttached();
});
