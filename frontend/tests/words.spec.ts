/**
 * The limits for visible words. A page is read by looking: what it says in words must fit in one
 * view of the mind, and the rest stands in cell notes, in the steps of a picture, or in a fold.
 *
 * Counted in `main` on arrival at 1,440 px with the notes off. Not counted: the text inside pictures,
 * closed notes, closed folds, and text that only a screen reader reads. On a page with tabs the limit
 * holds for every tab.
 *
 * The rows of the picture on Results are counted apart. Each measured change adds one row of labels, and
 * the label "provisional, 26 questions" has to stand beside each score. So the text around the picture
 * has a limit that does not grow, and a row has a limit of its own.
 */
import { expect, test, type Page } from '@playwright/test';
import { FLOWS, inEveryTab, PAGES } from './pages';

const LIMITS: Record<string, number> = {
  '': 150,
  'flows/': 150,
  'map/': 120,
  'results/': 275,
  'ask/': 250,
  'decisions/': 250,
  'future/': 300,
  'practice/': 250,
  'about/': 200,
  ...Object.fromEntries(FLOWS.map((path) => [path, 180])),
};

/** Pages whose content is a list to look things up in, or a recorded reply. They have no limit. */
const WITHOUT_LIMIT = (path: string) => ['404.html', 'glossary/', 'practice/wall/'].includes(path) || /^ask\/.+/.test(path);

const ROWS = '.change-rows';
const WORDS_IN_A_ROW = 14;

const visibleWords = (page: Page) => page.evaluate((rows) => {
  const walker = document.createTreeWalker(document.querySelector('main')!, NodeFilter.SHOW_TEXT);
  let words = 0;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const parent = node.parentElement!;
    if (parent.closest(`svg, script, style, .visually-hidden, ${rows}`)) continue;
    if (!parent.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true } as CheckVisibilityOptions)) continue;
    words += node.textContent!.match(/[\p{L}\p{N}][\p{L}\p{N}'’.,$%-]*/gu)?.length ?? 0;
  }
  return words;
}, ROWS);

test('a row of the picture on Results holds labels, not sentences', async ({ page }) => {
  await page.goto('results/', { waitUntil: 'networkidle' });
  const rows = await page.locator(`${ROWS} > li`).allInnerTexts();
  expect(rows.length).toBeGreaterThan(5);
  // The signs in the squares are no words. A row that is compared with another row than the baseline names it, and may be longer.
  const words = rows.map((row) => row.match(/[\p{L}\p{N}][\p{L}\p{N}'’.,$%-]*/gu)!.length);
  expect(words.reduce((sum, count) => sum + count, 0) / rows.length).toBeLessThanOrEqual(WORDS_IN_A_ROW);
  expect(Math.max(...words)).toBeLessThanOrEqual(1.5 * WORDS_IN_A_ROW);
});

test('every page has a word limit, or a reason to have none', () => {
  expect(PAGES.filter((path) => !(path in LIMITS) && !WITHOUT_LIMIT(path))).toEqual([]);
});

test('no page shows more words than its limit, and no tab of a page does', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL, viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
  const problems: string[] = [];
  for (const [path, limit] of Object.entries(LIMITS)) {
    await page.goto(path, { waitUntil: 'networkidle' });
    // Tabs would only hide the words from this test, so each of them is opened and counted.
    const counted: [name: string, words: number][] = [];
    await inEveryTab(page, async (tab) => counted.push([`${path || '(home)'}${tab}`, await visibleWords(page)]));
    for (const [name, words] of counted) {
      console.log(`    ${name}: ${words} of ${limit}`);
      if (words > limit) problems.push(`${name} shows ${words} words, the limit is ${limit}`);
    }
  }
  await page.close();
  expect(problems).toEqual([]);
});
