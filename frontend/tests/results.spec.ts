/** Results, Decisions, Glossary and About in use: labels beside scores, charts, keyboard, widths, no JavaScript. */
import { readFileSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { placeInWords, type Results } from '../src/lib/results';
import type { ScoreDetails } from '../src/lib/schemas';
import { outOfHundred, signTest } from '../src/lib/sign-test';
import { PAGES, read } from './pages';

const results: Results = JSON.parse(readFileSync('src/data/results.json', 'utf8'));
const details: ScoreDetails = JSON.parse(readFileSync('src/data/details/scores.json', 'utf8'));
const scoreOf = (id: string) => details.scores.find((entry) => entry.id === id)!;
const { configurations } = JSON.parse(readFileSync('src/data/configurations.json', 'utf8')) as { configurations: { name: string; needs: string | null }[] };
const measured = new Set(results.rows.map((row) => row.configuration));
const STEPS = 10;
const step = (page: Page, n: number) => expect(page.locator('.player-step')).toContainText(`Step ${n} of ${STEPS}`);
const open = (page: Page) => page.goto('results/', { waitUntil: 'networkidle' });
/** Brings a section into view and waits until its island answers: Astro then takes the `ssr` mark away. */
const live = async (page: Page, id: string) => {
  await page.locator(`${id} astro-island > *`).first().scrollIntoViewIfNeeded();
  await expect(page.locator(`${id} astro-island[ssr]`)).toHaveCount(0);
};

test('every score stands beside its label and its number of questions, for every choice', async ({ page }) => {
  await open(page);
  for (const button of await page.locator('.board-choice button').all()) {
    await button.click();
    const values = await page.locator('.plot-value').allInnerTexts();
    expect(values.length).toBe(results.rows.filter((row) => row.mode === 'search_only').length);
    for (const value of values) expect(value.replace(/\s+/g, ' ')).toMatch(/^\d\.\d\d provisional, 26 questions$/);
    for (const tip of await page.locator('.plot-tip').allTextContents()) expect(tip).toContain('provisional, 26 questions');
  }
  for (const cell of await page.locator('.answers td:has(strong)').allTextContents()) expect(cell).toMatch(/provisional, \d+ questions?$/);
  for (const cell of await page.locator('.score-tables td:has(strong)').allTextContents()) expect(cell).toMatch(/provisional, \d+ questions?$/);
  for (const cell of await page.locator('.working-value').allTextContents()) expect(cell).toContain('made up');
  await expect(page.locator('.learn .made-up')).toBeVisible();
});

test('the banner stays in view from the top to the end of the page', async ({ page }) => {
  await open(page);
  for (const id of ['scores', 'switchboard', 'whole-answers', 'learn', 'luck', 'run', 'to-come']) {
    await page.locator(`#${id}`).evaluate((section) => section.scrollIntoView({ block: 'start', behavior: 'instant' }));
    await expect(page.locator('.results-banner')).toBeInViewport({ ratio: 1 });
  }
});

test('no other page shows a score of the evaluation', () => {
  const scores = /\b(?:Recall@10|nDCG@10|MRR)\b[^<]{0,20}\b0\.\d\d\b/;
  for (const path of PAGES.filter((entry) => entry !== 'results/' && entry.endsWith('/'))) expect(read(`dist/${path}index.html`), path).not.toMatch(scores);
  expect(read('dist/index.html')).not.toMatch(scores);
});

test('all configurations are in the plot and in the switchboard, and the unmeasured ones say what they need', async ({ page }) => {
  await open(page);
  await expect(page.locator('.plot-row')).toHaveCount(configurations.length);
  await expect(page.locator('.switchboard tbody tr')).toHaveCount(configurations.length);
  await expect(page.locator('.switchboard tbody td.changed')).toHaveCount(configurations.length - 1);
  for (const { name, needs } of configurations) {
    const hatch = page.locator(`.plot-row[data-configuration="${name}"] .hatch`);
    if (measured.has(name)) await expect(hatch).toHaveCount(0);
    else await expect(hatch).toContainText(needs!);
  }
});

test('the plot and the strip show what the data says', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'MRR', exact: true }).click();
  await expect(page.locator('.plot h3')).toHaveText('MRR: only small_chunks passes the test for luck');
  const searched = results.rows.filter((row) => row.mode === 'search_only');
  const compared = [...new Set(searched.flatMap((row) => Object.keys(row.comparisons)))];
  expect(compared.length).toBeGreaterThanOrEqual(6);
  for (const score of compared) {
    const { name, says } = scoreOf(score);
    await page.getByRole('button', { name, exact: true }).first().click();
    await expect(page.locator('.board-says')).toContainText(says);
    const rows = searched.filter((row) => row.comparisons[score]);
    await expect(page.locator('.strip-row')).toHaveCount(rows.length);
    for (const row of rows) {
      const line = page.locator(`.strip-row[data-configuration="${row.configuration}"]`);
      const ids = (kind: string) => line.locator(`.square.${kind}`).evaluateAll((all) => all.map((square) => square.getAttribute('data-cell')!.split(' ')[1]));
      expect((await ids('won')).sort()).toEqual([...row.comparisons[score]!.better].sort());
      expect((await ids('lost')).sort()).toEqual([...row.comparisons[score]!.worse].sort());
      expect(await ids('tied')).toHaveLength(row.comparisons[score]!.same);
    }
  }
});

test('a pressed square says where the first right section stood, here and for the parent', async ({ page }) => {
  await open(page);
  expect(placeInWords({ own: 1, parent: 5 })).toBe('found at place 1, with the parent at place 5');
  expect(placeInWords({ own: null, parent: 3 })).toBe('not found, with the parent at place 3');
  expect(placeInWords({ own: 4, parent: null })).toBe('found at place 4, with the parent not found');
  for (const row of details.rows.filter((entry) => entry.questions && entry.compared_with)) {
    for (const { id, first_right_place: own, parent_first_right_place: parent } of row.questions!) {
      await page.locator(`[data-cell="${row.configuration} ${id}"]`).click();
      await expect(page.locator('.strip-detail')).toContainText(`${id}: `);
      await expect(page.locator('.strip-place')).toHaveText(`First right filing section: ${placeInWords({ own, parent })}.`);
    }
  }
});

test('whole answers: the count stands beside each share, and every score is explained by the export', async ({ page }) => {
  await open(page);
  for (const row of details.rows.filter((entry) => entry.counts)) {
    for (const [score, count] of Object.entries(row.counts!)) {
      const line = page.locator(`[data-chart="answers-${row.question_set}"] tr`, { has: page.getByRole('rowheader', { name: new RegExp(`^${scoreOf(score).name}`) }) });
      await expect(line).toContainText(scoreOf(score).says);
      await expect(line.locator(`td[data-label="${row.configuration}"]`)).toContainText(count.display + (count.of === 'questions' ? '' : ` ${count.of}`));
    }
  }
  await expect(page.locator('main')).not.toContainText('has not been written yet');
});

test('charts by keyboard: exact values, the question strip, the worked example, the sliders', async ({ page }) => {
  await open(page);
  const target = page.getByRole('button', { name: /^small_chunks, Recall@10/ });
  await target.focus();
  const tip = page.locator('.plot-row[data-configuration="small_chunks"] .plot-tip');
  await expect(tip).toBeVisible();
  await expect(tip).toContainText('0.6923');

  await expect(page.locator('.squares button[tabindex="0"]')).toHaveCount(1);
  await expect(page.locator('.strip-detail')).toContainText('won for');
  await page.locator('[data-cell="meaning_only F01"]').focus();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowRight');
  await expect(page.locator('.strip-detail')).toContainText('F02');
  await expect(page.locator('.strip-detail')).toContainText('keyword_any_words');

  await live(page, '#learn');
  const answer = page.locator('#learn').getByRole('button', { name: /^Answer in the first five/ });
  await answer.focus();
  await page.keyboard.press('Enter');
  await expect(answer).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('.places .outside')).toHaveCount(5);

  await live(page, '#luck');
  await page.getByRole('button', { name: '6 to 0' }).click();
  await expect(page.locator('[data-chart="sign-test"]')).toContainText('It counts as a difference');
  await page.getByLabel(/Questions won/).focus();
  await page.keyboard.press('ArrowLeft');
  await expect(page.locator('[data-chart="sign-test"] h3')).toContainText('5 won and 0 lost');
  await expect(page.locator('[data-chart="sign-test"]')).toContainText('within noise');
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
  await open(page);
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
        if (!own || !element.checkVisibility() || element.closest('.visually-hidden, .plot-tip, thead')) continue;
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
    await live(page, '#run');
    for (let n = 1; n <= STEPS; n += 1) {
      await step(page, n);
      await look(`step ${n}`);
      if (n < STEPS) await page.getByRole('button', { name: 'Next step' }).click();
    }
    await page.locator('details').evaluateAll((all) => all.forEach((entry) => { (entry as HTMLDetailsElement).open = true; }));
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
      if (path === 'results/') await page.getByRole('button', { name: 'MRR', exact: true }).click();
      await page.locator('main details').evaluateAll((all) => all.forEach((entry) => { (entry as HTMLDetailsElement).open = true; }));
      const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
      expect(violations.map(({ id, nodes }) => `${path} ${colorScheme} ${id}: ${nodes.slice(0, 3).map((node) => node.target.join(' ')).join(', ')}`)).toEqual([]);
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
  const { decisions } = JSON.parse(read('src/data/decisions.json')) as { decisions: { id: string; title: string; choice: string; turned_down: string | null; would_change: string | null }[] };
  for (const { id, title, choice, turned_down: down, would_change: change } of decisions) {
    const entry = page.locator(`#${id}`);
    await expect(entry.locator('.decision-choice')).toHaveText(title);
    for (const words of [choice, down ?? 'Not recorded yet', change ?? 'Not recorded yet']) expect(await entry.locator('dl').textContent()).toContain(words);
  }
  for (const entry of await page.locator('.decisions > li').all()) {
    await entry.locator('summary').click();
    await expect(entry.locator('dl')).toContainText('What would change it');
    await expect(entry.locator('dl a')).toHaveAttribute('href', /github\.com\/.+\/docs\//);
  }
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
  await expect(page.locator('.plot-row')).toHaveCount(configurations.length);
  for (const chart of ['scores', 'questions', 'switchboard', 'worked-example', 'sign-test']) await expect(page.locator(`[data-chart="${chart}"]`)).toBeVisible();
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
