/** The text flow and the checking flow: real values, chunks that keep their identity, movement, the switch. */
import { expect, test, type Page } from '@playwright/test';
import { checkingItemsSchema } from '../src/scenes/checking-items';
import { textFlowItemsSchema, textRecording } from '../src/scenes/text-items';
import { read } from './pages';

const json = (path: string) => JSON.parse(read(path));
const story = json('src/data/stories/text.json');
const items = textFlowItemsSchema.parse(story.items);
const checking = json('src/data/stories/checking.json');
const refused = checkingItemsSchema.parse(checking.items);

const FLOWS = [{ path: 'flows/text/', steps: 13 }, { path: 'flows/checking/', steps: 9 }];
const at = (page: Page, step: number, of: number) => expect(page.locator('.player-step')).toContainText(`Step ${step} of ${of}`);
const moving = (page: Page) => page.evaluate(() => document.getAnimations().filter((animation) => animation.playState === 'running').length);

/** The chunk numbers of one list, from top to bottom, as they stand in the picture. */
const listed = (page: Page, list: string, shape = 'wide') => page.locator(`.player svg[data-shape="${shape}"] .token[data-token^="${list}-"]:not(.copy)`).evaluateAll((chips) => chips
  .map((chip) => ({ y: new DOMMatrix(getComputedStyle(chip).transform).f, id: Number(chip.getAttribute('data-token')!.split('-')[1]) }))
  .sort((a, b) => a.y - b.y).map((chip) => chip.id));

test('text: every list stands in the order of the recorded ranks', async ({ page }) => {
  const order = (field: 'dense_rank' | 'keyword_rank' | 'fused_rank' | 'rerank_rank', ids: number[]) => items.chunks
    .filter((chunk) => ids.includes(chunk.chunk_id)).sort((a, b) => a[field]! - b[field]!).map((chunk) => chunk.chunk_id);
  await page.goto('flows/text/?step=8', { waitUntil: 'networkidle' });
  for (const [list, field] of [['m', 'dense_rank'], ['w', 'keyword_rank'], ['f', 'fused_rank']] as const) {
    for (const shape of ['wide', 'phone']) {
      const ids = await listed(page, list, shape);
      expect(ids).toHaveLength(10);
      expect(ids).toEqual(order(field, ids));
    }
  }
  expect((await listed(page, 'm')).sort()).toEqual((await listed(page, 'f')).sort());
  expect((await listed(page, 'w')).sort()).toEqual((await listed(page, 'f')).sort());
  const winner = items.chunks.find((chunk) => chunk.fused_rank === 1)!;
  await expect(page.locator('.player svg[data-shape="wide"] [data-token="sum"]')).toHaveText(winner.fusion!);

  await page.goto('flows/text/?step=10', { waitUntil: 'networkidle' });
  const after = await listed(page, 'r');
  expect(after.slice(0, 8)).toEqual(items.chunks.filter((chunk) => chunk.rerank_rank! <= 8 && chunk.rerank_rank).sort((a, b) => a.rerank_rank! - b.rerank_rank!).map((chunk) => chunk.chunk_id));
  expect(after).toEqual(order('rerank_rank', after));

  await page.goto('flows/text/?step=11', { waitUntil: 'networkidle' });
  expect(await listed(page, 'c')).toEqual(items.passages.map((passage) => passage.chunk_id));
});

test('the styles of one flow do not reach into another', async ({ page }) => {
  const style = (selector: string, name: 'stroke' | 'strokeWidth') => page.locator(`.player svg[data-shape="wide"] ${selector}`).first().evaluate((element, key) => getComputedStyle(element)[key], name);
  await page.goto('flows/text/?step=10', { waitUntil: 'networkidle' });
  expect(await style('[data-node="after"] .shape', 'stroke')).not.toBe('none'); // the graph flow has a box "after" without a frame
  await page.goto('flows/graph/', { waitUntil: 'networkidle' });
  expect(await style('[data-node="after"] .shape', 'stroke')).toBe('none');
  await page.goto('flows/as-of/', { waitUntil: 'networkidle' });
  expect(await style('text.tick', 'stroke')).toBe('none'); // the ruler of the text flow has ticks that are lines
});

test('text: the labels of the written answer belong to the passages of its own run', async ({ page }) => {
  const own = textRecording(json(`public/recordings/${items.written.recording}.json`)).passages;
  await page.goto('flows/text/?step=13', { waitUntil: 'networkidle' });
  expect(await listed(page, 'p')).toEqual(own.map((passage) => passage.chunk));
  const chips = await page.locator('.player svg[data-shape="wide"] .token[data-token^="source-"]:not(.copy)').allTextContents();
  const cited = own.filter((passage) => items.written.cited.includes(passage.label));
  for (const passage of cited) expect(chips.some((chip) => chip.includes(passage.label) && chip.includes(passage.accession)), passage.label).toBe(true);
  await expect(page.locator('.runs-label')).toHaveText(story.label);
});

test('text: chips of the fused list arrive from both lists and end in the complete picture', async ({ page }) => {
  const picture = () => page.locator('.player .for-wide .token').evaluateAll((all) => all.map((token) => `${token.getAttribute('data-token')} ${getComputedStyle(token).transform} ${getComputedStyle(token).opacity} ${token.textContent}`).sort());
  await page.goto('flows/text/?step=8', { waitUntil: 'networkidle' });
  const expected = await picture();
  await page.goto('flows/text/?step=7', { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Next step' }).click();
  const starts = await page.evaluate(() => document.getAnimations().flatMap((animation) => {
    const effect = animation.effect as KeyframeEffect;
    const name = effect.target?.getAttribute('data-token');
    const first = effect.getKeyframes()[0];
    return name?.startsWith('f-151') && first && 'transform' in first && effect.target!.closest('.for-wide') ? [`${name}: ${first.transform}`] : [];
  }));
  expect(new Set(starts).size).toBe(2);
  await expect.poll(() => moving(page)).toBe(0);
  expect(await picture()).toEqual(expected);
  await page.locator('.player').focus();
  for (const key of ['ArrowRight', 'ArrowRight', 'ArrowLeft', 'ArrowLeft', 'ArrowLeft', 'ArrowRight']) await page.keyboard.press(key);
  await expect.poll(() => moving(page)).toBe(0);
  expect(await picture()).toEqual(expected);
});

test('text: the switch "LLM off" ends the flow with the best three passages', async ({ page }) => {
  await page.goto('flows/text/', { waitUntil: 'networkidle' });
  const control = page.getByRole('switch', { name: 'LLM off' });
  await control.focus();
  await page.keyboard.press('Space');
  await expect(control).toHaveAttribute('aria-checked', 'true');
  await at(page, 12, 12);
  const best = textRecording(json('public/recordings/aapl-risks.json'));
  expect(await listed(page, 'best')).toEqual(expect.arrayContaining(best.passages.slice(0, 3).map((passage) => passage.chunk)));
  await expect(page.locator('.panel')).toContainText(best.reason!);
  await control.click();
  await at(page, 12, 13);
});

test('checking: the refused drafts, the message and the gap are those of the story', async ({ page }) => {
  await page.goto('flows/checking/?step=7', { waitUntil: 'networkidle' });
  const written = (node: string) => page.locator(`.player svg[data-shape="wide"] [data-node="${node}"] .prose-line`).allTextContents().then((lines) => lines.join(' '));
  for (const [i, node] of ['first-try', 'second-try'].entries()) {
    expect(await written(node)).toContain(refused.refused[i]!.draft);
    for (const failure of refused.refused[i]!.failures) expect(await written(node)).toContain(failure.detail.split(':')[0]);
  }
  await expect(page.locator('.panel-caption')).toHaveText(checking.label);
  // The sentence of the story: its opening as the title of the step, the rest as its text.
  const [title, text] = await Promise.all(['.player-title', '.player-text'].map((part) => page.locator(part).textContent()));
  expect(`${title}. ${text}`).toBe(checking.values.refused_sentence);
  await page.goto('flows/checking/?step=6', { waitUntil: 'networkidle' });
  expect(await written('reader')).toBe(refused.shown_instead.text);
  for (const gap of checking.missing) await expect(page.locator('main')).toContainText(gap.why);
});

for (const { path, steps } of FLOWS) {
  test(`${path}: plays to the end, and with reduced motion nothing moves`, async ({ page, browser, baseURL }) => {
    await page.clock.install();
    await page.goto(path, { waitUntil: 'networkidle' });
    await page.clock.runFor(500);
    await page.getByRole('button', { name: 'Play', exact: true }).click();
    for (let i = 0; i < 120; i += 1) await page.clock.runFor(1000);
    await at(page, steps, steps);
    await expect(page.getByRole('button', { name: 'Play again' })).toBeVisible();

    const still = await browser.newPage({ baseURL, reducedMotion: 'reduce' });
    await still.goto(path, { waitUntil: 'networkidle' });
    for (let step = 2; step <= steps; step += 1) {
      await still.getByRole('button', { name: 'Next step' }).click();
      await at(still, step, steps);
      expect(await moving(still)).toBe(0);
    }
    await still.close();
  });

  test(`${path}: on a phone the bar of controls leaves the picture and the step text free`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL, reducedMotion: 'reduce', viewport: { width: 390, height: 844 } });
    for (let step = 1; step <= steps; step += 1) {
      await page.goto(`${path}?step=${step}`, { waitUntil: 'networkidle' });
      await at(page, step, steps);
      const gap = await page.evaluate(() => {
        const main = document.querySelector('.player-main')!;
        window.scrollTo(0, main.getBoundingClientRect().top + window.scrollY);
        return document.querySelector('.player-controls')!.getBoundingClientRect().top - document.querySelector('.player-text')!.getBoundingClientRect().bottom;
      });
      expect(gap, `step ${step}`).toBeGreaterThanOrEqual(0);
    }
    await page.close();
  });
}
