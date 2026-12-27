/** The ingestion, chunking and router flows: storyboard, real values, and what the pictures must show. */
import { expect, test, type Page } from '@playwright/test';
import { chunkingItemsSchema, ingestionItemsSchema, routerItemsSchema } from '../src/lib/schemas';
import { read } from './pages';

const story = (name: string) => JSON.parse(read(`src/data/stories/${name}.json`));
const [ingestion, chunking, router] = ['ingestion', 'chunking', 'router'].map(story);
const picture = (page: Page) => page.locator('.for-wide svg.scene');
const box = (page: Page, id: string) => picture(page).locator(`[data-node="${id}"]`);
const token = (page: Page, id: string) => picture(page).locator(`[data-token="${id}"]`);
const open = (page: Page, flow: string, step: number) => page.goto(`flows/${flow}/?step=${step}`, { waitUntil: 'networkidle' });
const running = (page: Page) => page.evaluate(() => document.getAnimations().filter((animation) => animation.playState === 'running').length);

test('the items of the three stories fit their schemas', () => {
  ingestionItemsSchema.parse(ingestion.items);
  chunkingItemsSchema.parse(chunking.items);
  routerItemsSchema.parse(router.items);
});

const PAGES = [
  { flow: 'ingestion', remember: 'One filing, one stamp, two tracks.' },
  { flow: 'chunking', remember: 'Cut inside the section, overlap the edges, keep the stamp.' },
  { flow: 'router', remember: 'Fall until something catches you. The dangerous questions are caught first.' },
];
for (const { flow, remember } of PAGES) {
  test(`${flow}: eight steps, the line to remember, hidden answers, sources and the origin of the data`, async ({ page }) => {
    await page.goto(`flows/${flow}/`);
    await expect(page.locator('.player-list li')).toHaveCount(8);
    for (const text of await page.locator('.player-list li p').allTextContents()) expect(text.length, text).toBeLessThanOrEqual(160);
    await expect(page.locator('.remember')).toHaveText(remember);
    await expect(page.locator('.player-recording')).toContainText(story(flow).export_code_version);
    const questions = page.locator('section', { has: page.getByRole('heading', { name: 'Check yourself' }) }).locator('details');
    expect(await questions.count()).toBeGreaterThanOrEqual(3);
    for (const question of await questions.all()) await expect(question).not.toHaveAttribute('open');
    for (const { url } of Object.values(story(flow).filings) as { url: string }[]) await expect(page.locator(`a[href="${url}"]`)).toHaveCount(1);
  });

  test(`${flow}: reduced motion changes every step at once`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL, reducedMotion: 'reduce' });
    await open(page, flow, 1);
    for (let step = 2; step <= 8; step += 1) {
      await page.getByRole('button', { name: 'Next step' }).click();
      await expect(page.locator('.player-step')).toContainText(`Step ${step} of`);
      expect(await running(page)).toBe(0);
    }
    await page.close();
  });

  test(`${flow}: on a phone the words of every step can be read, clear of picture and controls`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL, reducedMotion: 'reduce', viewport: { width: 390, height: 844 } });
    for (let step = 1; step <= 8; step += 1) {
      await open(page, flow, step);
      const seen = await page.evaluate(() => {
        const words = document.querySelector('.player-text')!;
        for (let top = 0; top < document.body.scrollHeight; top += 20) {
          window.scrollTo(0, top);
          const rect = words.getBoundingClientRect();
          const at = (y: number) => words.contains(document.elementFromPoint(rect.left + 20, y));
          if (at(rect.top + 6) && at(rect.bottom - 6)) return true;
        }
        return false;
      });
      expect(seen, `step ${step}`).toBe(true);
    }
    await page.close();
  });
}

test('ingestion: the stamp stays on the filing and ends on both tracks', async ({ page }) => {
  await open(page, 'ingestion', 2);
  await expect(token(page, 'stamp')).toHaveCount(0);
  for (let step = 3; step <= 8; step += 1) {
    await open(page, 'ingestion', step);
    await expect(token(page, 'stamp')).toContainText(ingestion.values.public_day);
  }
  for (const id of ['facts-stamp', 'text-stamp']) await expect(token(page, id)).toContainText(ingestion.values.public_day);
  await expect(token(page, 'numbers')).toContainText(ingestion.values.facts_from_filing);
  await expect(token(page, 'sentences')).toContainText(ingestion.values.chunks_from_filing);
});

test('ingestion: the kept sections are lit, the statements are not, and every section is in the bar', async ({ page }) => {
  await open(page, 'ingestion', 7);
  const sections = ingestion.items.sections as { section: string; kept: boolean }[];
  const kept = sections.filter((section) => section.kept).map((section) => section.section);
  await expect(picture(page).locator('.token[data-token^="kept-"]')).toHaveText(kept);
  await expect(token(page, 'statements')).toContainText('Item 8');
  await expect(picture(page).locator('.act:not(.away) .tile.kept')).toHaveCount(kept.length);
  await expect(picture(page).locator('.act:not(.away) .tile.left-out')).toHaveCount(sections.length - kept.length);
});

test('chunking: the shared paragraphs stand at the same height in both chunks, and the block that does not fit crosses the limit', async ({ page }) => {
  await open(page, 'chunking', 2);
  const ghost = (await box(page, 'ghost').locator('.shape').boundingBox())!;
  const limit = (await picture(page).locator('.act:not(.away) .tile.limit').boundingBox())!;
  expect(ghost.y).toBeLessThan(limit.y);
  expect(ghost.y + ghost.height).toBeGreaterThan(limit.y);
  await open(page, 'chunking', 3);
  await expect(picture(page).locator('.token[data-token$="-again"]')).toHaveCount(3);
  await page.waitForTimeout(900); // until the copies have arrived
  for (const letter of ['B', 'C']) {
    const [one, two] = [await token(page, letter).boundingBox(), await token(page, `${letter}-again`).boundingBox()];
    expect(Math.abs(one!.y - two!.y)).toBeLessThan(1);
    expect(two!.x).toBeGreaterThan(one!.x);
  }
});

test('chunking: the real sentence stands in both chunks, and all chunks of the section are drawn', async ({ page }) => {
  await open(page, 'chunking', 4);
  const letters = (text: string) => text.replace(/\s/g, '');
  for (const id of ['same-first', 'same-second']) {
    expect(letters((await box(page, id).textContent())!)).toContain(letters(chunking.values.shared_sentence));
  }
  await open(page, 'chunking', 5);
  await expect(picture(page).locator('.act:not(.away) .tile.chunk')).toHaveCount(chunking.items.chunks.length);
  await expect(picture(page).locator('.act:not(.away) .tile.marked')).toHaveCount(2);
});

test('chunking: every number of the vector has one square, on the right side of zero', async ({ page }) => {
  await open(page, 'chunking', 7);
  const squares = async (side: string) => (await picture(page).locator(`.act:not(.away) .tile.fills.${side}`)
    .evaluateAll((all) => all.map((path) => path.getAttribute('d')).join(''))).match(/M/g)!.length;
  const values = chunking.items.vector.values as number[];
  expect(await squares('below')).toBe(values.filter((value) => value < 0).length);
  expect(await squares('above')).toBe(values.filter((value) => value >= 0).length);
});

test('router: each question is caught by the test that the router chose, and stays there', async ({ page }) => {
  const questions = router.items.questions as { question: string; agent_on: { test: number }; agent_off: { test: number } }[];
  for (const [i, { question, agent_on: { test: number } }] of questions.entries()) {
    await open(page, 'router', i + 2);
    const letters = (text: string) => text.replace(/\s/g, '');
    expect(letters((await box(page, 'question').textContent())!)).toBe(letters(question));
    await expect(box(page, `test-${number}`)).toContainText('yes');
    for (let earlier = 1; earlier < number; earlier += 1) await expect(box(page, `test-${earlier}`)).toContainText('no');
    await expect(picture(page).locator('.act.muted')).toHaveCount(router.items.tests.length - number);
    await expect(picture(page).locator('.token')).toHaveCount(i + 1);
    await expect(picture(page).locator('.token.solid')).toHaveAttribute('data-token', `caught-${number}`);
  }
});

test('router: every question leads to its recorded reply, and the panel says what happens with the agent off', async ({ page }) => {
  for (const [i, { question, recording }] of (router.items.questions as { question: string; recording: string }[]).entries()) {
    await open(page, 'router', i + 2);
    const address = new RegExp(`/ask/${recording}/$`);
    await page.locator('.panel summary').click();
    await expect(page.locator('.panel').getByRole('link', { name: 'Open the recorded reply' })).toHaveAttribute('href', address);
    await expect(page.locator('.flow-folds a', { hasText: question })).toHaveAttribute('href', address);
  }
  await page.locator('.panel').getByRole('link', { name: 'Open the recorded reply' }).click();
  await expect(page.locator('h1')).toHaveText(router.items.questions.at(-1).question);
  await open(page, 'router', 4);
  await expect(page.locator('.panel')).toContainText('Agent off');
  await expect(page.locator('.panel')).toContainText('Numbers lane');
  // The story says why the iPhone question names a year. The note on the test that catches it tells the reader.
  expect(router.missing[0].what).toContain('iPhone');
  const { question, agent_on: { test: number } } = (router.items.questions as { question: string; agent_on: { test: number } }[]).find((entry) => entry.question.includes('iPhone'))!;
  await expect(page.locator(`#note-router-test-${number}`)).toContainText(`With “${question.match(/in fiscal \d{4}/)![0]}” it reaches this test`);
});
