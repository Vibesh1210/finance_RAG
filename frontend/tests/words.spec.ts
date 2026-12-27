/**
 * The limits for visible words. A page is read by looking: what it says in words must fit in one
 * view of the mind, and the rest stands in cell notes, in the steps of a picture, or in a fold.
 *
 * Counted in `main` on arrival at 1,440 px with the notes off. Not counted: the text inside pictures,
 * closed notes, closed folds, and text that only a screen reader reads. On a page with tabs the limit
 * holds for every tab.
 */
import { expect, test, type Page } from '@playwright/test';
import { FLOWS, inEveryTab, PAGES } from './pages';

const LIMITS: Record<string, number> = {
  '': 150,
  'flows/': 150,
  'map/': 120,
  'results/': 350,
  'ask/': 250,
  'decisions/': 250,
  'future/': 300,
  'practice/': 250,
  'about/': 200,
  ...Object.fromEntries(FLOWS.map((path) => [path, 180])),
};

/** Pages whose content is a list to look things up in, or a recorded reply. They have no limit. */
const WITHOUT_LIMIT = (path: string) => ['404.html', 'glossary/', 'practice/wall/'].includes(path) || /^ask\/.+/.test(path);

/** Still to be redone. The test fails when a page on this list fits its limit, so the list can only get shorter. */
const NOT_YET = new Set([
  'flows/', 'map/', 'ask/', 'decisions/', 'future/', 'practice/', 'about/',
  ...FLOWS.filter((path) => path !== 'flows/numbers/'),
]);

const visibleWords = (page: Page) => page.evaluate(() => {
  const walker = document.createTreeWalker(document.querySelector('main')!, NodeFilter.SHOW_TEXT);
  let words = 0;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const parent = node.parentElement!;
    if (parent.closest('svg, script, style, .visually-hidden')) continue;
    if (!parent.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true } as CheckVisibilityOptions)) continue;
    words += node.textContent!.match(/[\p{L}\p{N}][\p{L}\p{N}'’.,$%-]*/gu)?.length ?? 0;
  }
  return words;
});

test('every page has a word limit, or a reason to have none', () => {
  expect(PAGES.filter((path) => !(path in LIMITS) && !WITHOUT_LIMIT(path))).toEqual([]);
  expect([...NOT_YET].filter((path) => !(path in LIMITS))).toEqual([]);
});

test('no page shows more words than its limit, and no tab of a page does', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL, viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
  const problems: string[] = [];
  for (const [path, limit] of Object.entries(LIMITS)) {
    await page.goto(path, { waitUntil: 'networkidle' });
    // Tabs would only hide the words from this test, so each of them is opened and counted.
    const counted: [name: string, words: number][] = [];
    await inEveryTab(page, async (tab) => counted.push([`${path || '(home)'}${tab}`, await visibleWords(page)]));
    const late = NOT_YET.has(path);
    for (const [name, words] of counted) {
      console.log(`    ${name}: ${words} of ${limit}${late ? ', not yet done' : ''}`);
      if (!late && words > limit) problems.push(`${name} shows ${words} words, the limit is ${limit}`);
    }
    if (late && counted.every(([, words]) => words <= limit)) problems.push(`${path} fits its limit now: take it off the list NOT_YET`);
  }
  await page.close();
  expect(problems).toEqual([]);
});
