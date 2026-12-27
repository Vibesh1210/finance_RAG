/** The Future page: the map and its notes, six filled fields on each card, "not built" in view, the pitch, the address per card. */
import { join } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { DATA_FOLDER } from '../site.config';
import { sourceOf } from '../src/lib/future';
import { read } from './pages';

type Field = { text: string; source: string };
type Card = { id: string; group: string; title: string; part: string | null } & Record<string, unknown>;
const data = JSON.parse(read(join(DATA_FOLDER, 'future.json'))) as {
  cards: Card[];
  groups: { id: string; title: string }[];
  scale: { label: string; sizes: { what: string; today: string; later: string }[]; strains: { order: number; strain: string; change: string }[] };
};
const KEYS = ['one_breath', 'today', 'next', 'why_not_yet', 'brings_it_in', 'room_left'];
const [first, second] = data.cards as [Card, Card];
const last = data.cards.at(-1)!;
const textOf = (card: Card, key: string) => (card[key] as Field).text;

/** Written again here, apart from src/lib/future.ts, so that a wrong entry there is found. */
const BOXES: Record<string, string> = {
  'WAYS IN': 'ways-in', CONFIGURATION: 'configuration', 'TRACE WRITER': 'trace', 'NUMBERS LANE': 'numbers', 'GRAPH LANE': 'graph',
  'TEXT LANE': 'text', 'MODEL GATEWAY': 'gateway', 'PostgreSQL 16 + pgvector': 'database',
};
const open = (page: Page, address = 'future/') => page.goto(address, { waitUntil: 'networkidle' });
const lit = (page: Page, shape: string) => page.locator(`.future-map svg.scene[data-shape="${shape}"] .node.active`)
  .evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-node')));

const cardOf = (page: Page, id: string) => page.locator(`.future-card[data-card="${id}"]`);
const unfold = (page: Page) => page.locator('.future-card').evaluateAll((all) => all.forEach((fold) => { (fold as HTMLDetailsElement).open = true; }));

test('each card opens to six filled fields, each with a link to its source, and says that it is not built', async ({ page }) => {
  await open(page);
  await expect(page.locator('.future-card')).toHaveCount(data.cards.length);
  await expect(page.locator('.page-head .unbuilt')).toBeInViewport();
  for (const card of data.cards) {
    const article = cardOf(page, card.id);
    await expect(article.locator('summary')).toHaveText(card.title);
    await expect(article.locator('dl')).toBeHidden();
    await article.locator('summary').click();
    await expect(article.locator('.unbuilt')).toBeVisible();
    await expect(article.locator('[data-field]')).toHaveCount(KEYS.length);
    for (const key of KEYS) {
      const { text, source } = card[key] as Field;
      expect(text.trim(), `${card.id}.${key}`).not.toBe('');
      const field = article.locator(`[data-field="${key}"]`);
      await expect(field).toContainText(text);
      await expect(field.locator('a.future-source')).toHaveAttribute('href', new RegExp(`/${source.replace(/[.#]/g, '\\$&')}$`));
    }
  }
  await expect(page.locator('main')).not.toContainText('Not written yet');
});

test('a card without room in the design says so', async ({ page }) => {
  await open(page);
  const without = data.cards.filter((card) => /^None\b/.test(textOf(card, 'room_left'))).map((card) => card.id);
  expect(without).toEqual(['streaming', 'follow-up']);
  const marked = await page.locator('.future-card', { hasText: "No room in today's design." }).evaluateAll((all) => all.map((card) => (card as HTMLElement).dataset.card));
  expect(marked).toEqual(without);
  await expect(page.locator('.future-map .for-wide .no-room')).toHaveCount(without.length);
});

test('sources are named after their section', () => {
  const name = (source: string) => sourceOf(source).label;
  expect(name('docs/hld.md#211-gaps-in-what-is-built')).toBe('High-level design 21.1');
  expect(name('docs/hld.md#810-tracing')).toBe('High-level design 8.10');
  expect(name('docs/hld.md#1115-software-that-serves-the-models')).toBe('High-level design 11.15');
  expect(name('docs/hld.md#54-environment')).toBe('High-level design 5.4');
  expect(name('docs/hld.md#18-scalability')).toBe('High-level design 18');
  expect(name('docs/adr/ADR-0013-segment-sql-deferred.md')).toBe('Decision ADR-0013');
});

test('the note of an outline says what the part is and why it waits, in whole sentences, and leads to the card', async ({ page }) => {
  await open(page);
  for (const card of data.cards) {
    const note = page.locator(`#note-future-${card.id}`);
    await expect(note).toContainText(textOf(card, 'one_breath'));
    const why = (await note.locator('.note-why').textContent())!.replace('Why not yet: ', '').replace(" No room in today's design.", '');
    expect(textOf(card, 'why_not_yet').startsWith(why), `${card.id}: ${why}`).toBe(true);
    expect(why, card.id).toMatch(/[.!?]$/);
    expect((await note.textContent())!.includes("No room in today's design."), card.id).toBe(/^None\b/.test(textOf(card, 'room_left')));
    await expect(note.locator('a')).toHaveAttribute('href', `#${card.id}`);
  }
  await page.locator(`.for-wide [popovertarget="note-future-${first.id}"]`).click();
  await page.locator(`#note-future-${first.id} a`).click();
  await expect(cardOf(page, first.id)).toHaveAttribute('open', '');
  await expect(cardOf(page, first.id).locator('summary')).toBeInViewport();
  // The address alone opens the card too.
  await open(page, 'map/');
  await open(page, `future/#${last.id}`);
  await expect(cardOf(page, last.id)).toHaveAttribute('open', '');
  await expect(cardOf(page, last.id).locator('summary')).toBeInViewport();
});

for (const [shape, width] of [['wide', 1440], ['phone', 390]] as const) {
  test(`${shape}: choosing a card lights the box it plugs into, draws its outline, and opens its note`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL, viewport: { width, height: 844 }, reducedMotion: 'reduce' });
    await open(page);
    expect(await lit(page, shape)).toEqual([]);
    await unfold(page);
    for (const card of data.cards) {
      const link = page.locator(`#${card.id} [data-show-part]`);
      await link.click();
      await expect(page.locator('.future-map .cell-note:popover-open')).toHaveAttribute('id', `note-future-${card.id}`);
      // The note opens at once, and the picture is drawn right after it. Its box and its outline come together.
      await expect(page.locator(`svg.future-parts[data-shape="${shape}"] .chosen`)).toHaveAttribute('data-part', card.id);
      expect(await lit(page, shape), card.id).toEqual(card.part ? [BOXES[card.part]] : []);
      const button = page.locator(`.for-${shape} [popovertarget="note-future-${card.id}"]`);
      await expect(button).toBeInViewport();
      await expect(button).toBeFocused();
    }
    await page.keyboard.press('Escape');
    await expect(page.locator('.future-part.chosen')).toHaveCount(0);
    expect(await lit(page, shape)).toEqual([]);
    await page.locator(`.for-${shape} .future-button`).first().click();
    await expect(page.locator(`#note-future-${first.id}`)).toBeVisible();
    await expect(page.locator(`svg.future-parts[data-shape="${shape}"] .chosen`)).toHaveAttribute('data-part', first.id);
    await page.close();
  });
}

test('the outlines keep clear of the boxes, the lines and each other, and their names fit', async ({ browser, baseURL }) => {
  const problems: string[] = [];
  for (const width of [360, 390, 768, 1010, 1440]) {
    const page = await browser.newPage({ baseURL, viewport: { width, height: 844 }, reducedMotion: 'reduce' });
    await open(page);
    await page.evaluate(() => document.fonts.ready);
    await unfold(page);
    // The chosen name is bold, so it is the widest.
    for (const id of [null, ...data.cards.map((card) => card.id)]) {
      if (id) await page.locator(`#${id} [data-show-part]`).click();
      problems.push(...(await page.evaluate(() => {
        const found: string[] = [];
        const cross = (a: DOMRect, b: DOMRect) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
        const svg = [...document.querySelectorAll<SVGSVGElement>('svg.future-parts')].find((entry) => entry.getClientRects().length)!;
        const map = svg.parentElement!.querySelector('svg.scene')!;
        const parts = [...svg.querySelectorAll('.future-part')].map((part) => ({ id: part.getAttribute('data-part'), part, box: part.querySelector('.frame')!.getBoundingClientRect() }));
        const boxes = [...map.querySelectorAll('.node')].map((node) => ({ id: node.getAttribute('data-node'), box: node.querySelector('.shape')!.getBoundingClientRect() }));
        const points = [...map.querySelectorAll<SVGPathElement>('.link .rest')].flatMap((line) => {
          const matrix = line.getScreenCTM()!;
          return Array.from({ length: Math.ceil(line.getTotalLength() / 4) }, (_, i) => line.getPointAtLength(i * 4).matrixTransform(matrix));
        });
        parts.forEach(({ id, part, box }, i) => {
          for (const other of [...parts.slice(i + 1), ...boxes]) if (cross(box, other.box)) found.push(`${id} lies over ${other.id}`);
          if (points.some(({ x, y }) => x > box.left && x < box.right && y > box.top && y < box.bottom)) found.push(`a line crosses ${id}`);
          for (const text of part.querySelectorAll('text')) {
            const words = text.getBoundingClientRect();
            const size = parseFloat(getComputedStyle(text).fontSize) * text.getScreenCTM()!.a;
            if (size < 11.95) found.push(`"${text.textContent}" is shown at ${size.toFixed(1)} px`);
            if (words.left < box.left + 1 || words.right > box.right - 1 || words.top < box.top - 1 || words.bottom > box.bottom + 1) found.push(`"${text.textContent}" leaves its outline`);
          }
        });
        return found;
      })).map((problem) => `${width} px, ${id ?? 'nothing'} chosen: ${problem}`));
    }
    await page.close();
  }
  expect([...new Set(problems)]).toEqual([]);
});

test('the pitch works by keyboard: one breath first, five fields one by one, then the next card', async ({ page }) => {
  await open(page);
  const start = page.getByRole('link', { name: 'Start the pitch' });
  await start.focus();
  await page.keyboard.press('Enter');
  const pitch = page.locator('dialog.pitch');
  await expect(pitch).toBeVisible();
  await expect(pitch.locator('.unbuilt')).toBeVisible();
  await expect(pitch.locator('.pitch-breath')).toHaveText(textOf(first, 'one_breath'));
  await expect(pitch.locator('dl .shown')).toHaveCount(0);
  for (const [i, key] of KEYS.slice(1).entries()) {
    await expect(pitch).not.toContainText(textOf(first, key));
    await page.keyboard.press(['ArrowDown', 'Space', 'PageDown'][i % 3]!);
    await expect(pitch.locator('dl .shown')).toHaveCount(i + 1);
    await expect(pitch.locator(`[data-field="${key}"]`)).toContainText(textOf(first, key));
  }
  await expect(pitch.locator('.node.active')).toHaveAttribute('data-node', BOXES[first.part!]!);
  await page.keyboard.press('ArrowUp');
  await expect(pitch.locator('dl .shown')).toHaveCount(4);

  await page.keyboard.press('ArrowRight');
  await expect(pitch.locator('h2')).toContainText(second.title);
  await expect(pitch.locator('dl .shown')).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`\\?card=${second.id}$`));
  await page.keyboard.press('ArrowLeft');
  await expect(pitch.locator('h2')).toContainText(first.title);
  await page.keyboard.press('ArrowLeft'); // there is none before the first
  await expect(pitch.locator('h2')).toContainText(first.title);

  await page.keyboard.press('Escape');
  await expect(pitch).toHaveCount(0);
  await expect(page).not.toHaveURL(/card=/);
  await expect(start).toBeFocused();
});

test('the pitch works by touch on a phone, and every control is large enough', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const page = await context.newPage();
  await open(page);
  await page.getByRole('link', { name: 'Start the pitch' }).tap();
  const pitch = page.locator('dialog.pitch');
  const main = pitch.locator('.pitch-controls .strong');
  for (const key of KEYS.slice(1)) {
    await main.tap();
    await expect(pitch.locator(`[data-field="${key}"] dd`)).toBeInViewport({ ratio: 1 });
  }
  await expect(pitch.locator('.unbuilt')).toBeInViewport({ ratio: 1 }); // also when the card has scrolled
  for (const button of await pitch.locator('button').all()) expect((await button.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  await main.tap();
  await expect(pitch.locator('h2')).toContainText(second.title);
  await pitch.getByRole('button', { name: 'Previous' }).tap();
  await expect(pitch.locator('h2')).toContainText(first.title);
  await pitch.getByRole('button', { name: 'Close the pitch' }).tap();
  await expect(pitch).toHaveCount(0);
  await context.close();
});

test('each card has its own address, for the pitch and on the page', async ({ page }) => {
  for (const card of data.cards) {
    await open(page, `future/?card=${card.id}`);
    await expect(page.locator('dialog.pitch h2')).toContainText(card.title);
  }
  await expect(page.locator('dialog.pitch').getByRole('button', { name: 'Next' })).toHaveAttribute('aria-disabled', 'true');
  await page.keyboard.press('Escape');
  await expect(cardOf(page, last.id).locator('summary')).toBeFocused();
  await open(page, 'future/?card=no-such-card');
  await expect(page.locator('dialog.pitch')).toHaveCount(0);
});

test('axe finds no serious problem with a part chosen and in the pitch, and nothing scrolls sideways', async ({ browser, baseURL }) => {
  const problems: string[] = [];
  for (const colorScheme of ['light', 'dark'] as const) {
    for (const width of [360, 390, 768, 1440]) {
      const context = await browser.newContext({ baseURL, colorScheme, reducedMotion: 'reduce', viewport: { width, height: 844 } });
      const page = await context.newPage();
      const look = async (where: string) => {
        const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']).analyze();
        problems.push(...violations.filter(({ impact }) => impact === 'serious' || impact === 'critical').map(({ id, nodes }) => `${where} ${width} ${colorScheme}: ${id}: ${nodes.map((node) => node.target.join(' ')).join(', ')}`));
        const wide = await page.evaluate(() => [document.documentElement, ...document.querySelectorAll('.pitch, .pitch-body')].some((element) => element.scrollWidth > element.clientWidth));
        if (wide) problems.push(`${where} ${width} ${colorScheme}: scrolls sideways`);
      };
      await open(page);
      await unfold(page);
      await page.locator('#streaming [data-show-part]').click();
      await look('a part chosen, all cards open');
      await open(page, 'future/?card=missing-rows');
      await look('pitch, first');
      for (let i = 0; i < 5; i += 1) await page.keyboard.press('ArrowDown');
      await look('pitch, last');
      await context.close();
    }
  }
  expect(problems).toEqual([]);
});

test('what would strain first stands on the page in its order, and its notes say what would change', async ({ page }) => {
  await open(page);
  const strains = [...data.scale.strains].sort((a, b) => a.order - b.order);
  await expect(page.locator('.strains li')).toHaveText(strains.map(({ strain }) => new RegExp(`^\\s*${strain}`)));
  for (const { order, change } of strains) await expect(page.locator(`#note-strain-${order}`)).toContainText(change.slice(1));
  // An estimate never stands without its label, and every amount of today and later is on the page.
  await expect(page.locator('.scale .unbuilt')).toHaveText(data.scale.label);
  await expect(page.locator('.scale figcaption')).toContainText('(estimate)');
  const amounts = (await page.locator('.scale figure').textContent())!.toLowerCase();
  for (const { what, today, later } of data.scale.sizes) for (const part of [what, today, later]) expect(amounts).toContain(part.toLowerCase());
});

test('without JavaScript every card opens, a press on an outline opens its note, and a link opens its card', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto('future/');
  for (const card of data.cards) {
    await cardOf(page, card.id).locator('summary').click();
    for (const key of KEYS) await expect(page.locator(`#${card.id} [data-field="${key}"]`)).toBeVisible();
  }
  await expect(page.locator('.page-head .unbuilt')).toBeVisible();
  await expect(page.locator('.for-wide .future-part')).toHaveCount(data.cards.length);
  await expect(page.locator('.js-only:visible')).toHaveCount(0);
  await page.goto('future/');
  await page.locator('.for-wide .future-button').first().click();
  const note = page.locator(`#note-future-${first.id}`);
  await expect(note).toBeVisible();
  await note.locator('a').click();
  await expect(page.locator(`#${first.id} dl`)).toBeVisible();
  await context.close();
});

test('the home page leads here', async ({ page }) => {
  await page.goto('');
  await page.locator('.door-grid').getByRole('link', { name: 'Future' }).click();
  await expect(page.locator('h1')).toHaveText('What comes next');
  await expect(page.locator('.nav-row [aria-current]')).toHaveText('Future');
});
