/** The as-of, agent and graph flows: storyboard, labels, gaps in the data, and the date that can be moved. */
import { expect, test, type Page } from '@playwright/test';
import { agentItemsSchema, asOfItemsSchema, graphItemsSchema } from '../src/lib/schemas';
import { read } from './pages';

const story = (name: string) => JSON.parse(read(`src/data/stories/${name}.json`));
const [asOf, agent, graph] = ['as-of', 'agent', 'graph'].map(story);
const picture = (page: Page) => page.locator('.for-wide svg.scene');
const box = (page: Page, id: string) => picture(page).locator(`[data-node="${id}"]`);
const open = (page: Page, flow: string, step: number) => page.goto(`flows/${flow}/?step=${step}`, { waitUntil: 'networkidle' });
const running = (page: Page) => page.evaluate(() => document.getAnimations().filter((animation) => animation.playState === 'running').length);

test('the items of the three stories fit their schemas', () => {
  asOfItemsSchema.parse(asOf.items);
  agentItemsSchema.parse(agent.items);
  graphItemsSchema.parse(graph.items);
});

const PAGES = [
  { flow: 'as-of', remember: 'What it is about, when it was known. The red line decides what you may see.' },
  { flow: 'agent', remember: 'The model points, the code fetches, the code counts, the code checks.' },
  { flow: 'graph', remember: 'A line between two names, with a sentence hanging on it.' },
];
for (const { flow, remember } of PAGES) {
  test(`${flow}: eight steps, the line to remember, hidden answers, sources and the label of the story`, async ({ page }) => {
    await page.goto(`flows/${flow}/`);
    await expect(page.locator('.player-list li')).toHaveCount(8);
    for (const text of await page.locator('.player-list li p').allTextContents()) expect(text.length, text).toBeLessThanOrEqual(160);
    await expect(page.locator('.remember')).toHaveText(remember);
    if (flow === 'as-of') {
      // Exception: the exported label waits for the owner, and nothing does (25 December 2026). The page says instead who checked the figures.
      await expect(page.locator('main')).not.toContainText('Awaiting');
      await expect(page.getByText('A second agent has not checked them yet.')).toHaveCount(asOf.items.countersigned ? 0 : 1);
    } else {
      await expect(page.locator('.flow-trust')).toBeVisible();
      await expect(page.locator('.flow-trust')).toHaveText(story(flow).label);
    }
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
        // A reader scrolls until the words are free. Is there such a place?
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

test('as-of: each date shows its own version', async ({ page }) => {
  for (const [step, stop, counts, other] of [[4, 1, 'first', 'second'], [5, 2, 'second', 'first']] as const) {
    await open(page, 'as-of', step);
    await expect(box(page, 'answer')).toContainText(asOf.items.stops[stop].display);
    await expect(box(page, counts)).toContainText('counts');
    await expect(picture(page).locator('.act.muted [data-node]')).toHaveAttribute('data-node', other);
  }
});

test('as-of: the date moves by keys, by button and by dragging, and the step stays', async ({ page }) => {
  await open(page, 'as-of', 6);
  const answer = box(page, 'answer');
  const slider = page.getByRole('slider', { name: 'As-of date' });
  await expect(answer).toContainText(asOf.items.stops[0].display);

  // The first report came out during a day, so it counts from the next day on.
  const published = new Date(asOf.items.figures[0].public_at);
  const days = Math.floor((published.getTime() - Date.parse(asOf.items.stops[0].as_of)) / 86_400_000);
  await slider.focus();
  for (let i = 0; i < days; i += 1) await page.keyboard.press('ArrowRight');
  await expect(answer).toContainText(asOf.items.stops[0].display);
  await page.keyboard.press('ArrowRight');
  await expect(answer).toContainText(asOf.items.figures[0].display);
  await expect(slider).toHaveAttribute('aria-valuetext', new RegExp(asOf.items.figures[0].display.replace('$', '\\$')));
  await expect(page.locator('.player-step')).toContainText('Step 6 of');

  await page.locator('.date-stops button').nth(2).click();
  await expect(answer).toContainText(asOf.items.stops[2].display);

  await page.waitForTimeout(900); // until the line has arrived
  const stamp = (await picture(page).locator('[data-token="as-of"]').boundingBox())!;
  const frame = (await picture(page).boundingBox())!;
  await page.mouse.move(stamp.x + stamp.width / 2, stamp.y + stamp.height / 2);
  await page.mouse.down();
  await page.mouse.move(frame.x + 60, stamp.y + 10, { steps: 5 });
  await page.mouse.up();
  await expect(answer).toContainText(asOf.items.stops[0].display);

  await page.getByRole('button', { name: 'Previous step' }).click();
  await expect(answer).toContainText(asOf.items.stops[2].display);
  await expect(slider).toHaveCount(0);
});

test('as-of: the page says that the first example cannot be asked', async ({ page }) => {
  await open(page, 'as-of', 1);
  await expect(page.locator('.player-recording')).toContainText('not a recorded question');
  await open(page, 'as-of', 4);
  await expect(page.locator('#note-as-of-first')).toContainText(asOf.missing[0].why);
  await open(page, 'as-of', 7);
  await expect(page.locator('.player-recording')).toContainText(asOf.run_id);
});

test('as-of: the question that can be asked has both replies, and the revision its reason', async ({ page }) => {
  await open(page, 'as-of', 3);
  await expect(page.locator('.player-text')).toHaveText(asOf.values.reason_sentence);
  const folds = page.locator('.flow-folds');
  await expect(folds).toContainText(asOf.items.reason.quote);
  for (const { recording } of asOf.items.askable) await expect(folds.locator(`a[href$="/ask/${recording}/"]`)).toHaveCount(1);
});

test('graph: a question without a stored link leads to its reply, and the lane answers without a model', async ({ page }) => {
  await open(page, 'graph', 1);
  const folds = page.locator('.flow-folds');
  await expect(folds).toContainText(graph.items.no_link.answer);
  await expect(folds).toContainText(graph.items.without_embedder.answer.split('\n')[0]);
  await folds.getByText('If no link is stored').click();
  await folds.getByRole('link', { name: 'Open the recorded reply' }).click();
  await expect(page.locator('h1')).toHaveText(graph.items.no_link.question);
});

test('agent: the lamps count the steps, the date is a stamp, and every figure leads to a result', async ({ page }) => {
  const lit = [0, 1, 1, 1, 2, 2, 3, 3];
  for (const [i, count] of lit.entries()) {
    await open(page, 'agent', i + 1);
    await expect(picture(page).locator('.token[data-token^="lamp-"]')).toHaveCount(Number(agent.values.max_steps));
    await expect(picture(page).locator('.token.solid[data-token^="lamp-"]')).toHaveCount(count);
  }
  await expect(picture(page).locator('[data-token^="said-"]')).toHaveCount(Number(agent.values.figures_checked));
  for (const result of agent.items.results) await expect(picture(page).locator(`[data-token="${result.id}"]`)).toContainText(result.display);
});

test('graph: every stored company and link is drawn, and the refused link is not invented', async ({ page }) => {
  await open(page, 'graph', 3);
  await expect(box(page, 'refused')).toContainText('not recorded yet');
  await open(page, 'graph', 4);
  await expect(picture(page).locator('.web-point')).toHaveCount(graph.items.nodes.length);
  const paths = await picture(page).locator('.web-links').evaluateAll((all) => all.map((path) => path.getAttribute('d')).join(''));
  expect(paths.match(/M/g)).toHaveLength(graph.items.links.length);
  await open(page, 'graph', 5);
  await expect(picture(page).locator('.act:not(.away) [data-node^="supplier-"].active')).toHaveCount(Number(graph.values.supplier_count));
});
