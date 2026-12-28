/** The cell notes: pointer, keyboard, phone, without JavaScript, and the switch "Show notes". */
import { expect, test, type Locator, type Page } from '@playwright/test';
import { inEveryTab } from './pages';

// The tests of this file need nothing from each other, so machines may share them (site.yml).
test.describe.configure({ mode: 'parallel' });

const FLOW = 'flows/numbers/';
/** The other flows: one step for each picture, with the least number of boxes that have a note there. */
const FLOW_PICTURES: [string, number][] = [
  ['flows/ingestion/', 6],
  ['flows/chunking/', 2], ['flows/chunking/?step=3', 4], ['flows/chunking/?step=4', 2], ['flows/chunking/?step=5', 2], ['flows/chunking/?step=6', 3], ['flows/chunking/?step=7', 2], ['flows/chunking/?step=8', 3],
  ['flows/router/', 1], ['flows/router/?step=2', 8],
  ['flows/text/', 2], ['flows/text/?step=2', 1], ['flows/text/?step=3', 2], ['flows/text/?step=8', 3], ['flows/text/?step=9', 1], ['flows/text/?step=11', 1], ['flows/text/?step=12', 1],
  ['flows/checking/', 2], ['flows/checking/?step=4', 1], ['flows/checking/?step=5', 3], ['flows/checking/?step=7', 1], ['flows/checking/?step=8', 1],
  ['flows/as-of/', 2], ['flows/as-of/?step=5', 5], ['flows/as-of/?step=7', 1], ['flows/as-of/?step=8', 1],
  ['flows/agent/', 5], ['flows/agent/?step=7', 5],
  ['flows/graph/', 4], ['flows/graph/?step=4', 3], ['flows/graph/?step=5', 3], ['flows/graph/?step=8', 3],
];
const OTHER_FLOWS = [...new Set(FLOW_PICTURES.map(([path]) => path.split('?')[0]!))];
const REDONE = ['', FLOW, 'results/', 'future/', 'map/', 'ask/', 'flows/', 'decisions/', 'practice/', 'about/', ...OTHER_FLOWS];
const openNotes = (page: Page) => page.locator('.cell-note:popover-open');
const noteOf = async (page: Page, trigger: Locator) => page.locator(`#${await trigger.getAttribute('popovertarget')}`);
const triggers = (page: Page) => page.locator('[data-note]:visible');

test('a note opens when the pointer rests on its box, stays for the way to the note, and closes after it', async ({ page }) => {
  await page.goto('', { waitUntil: 'networkidle' });
  const box = page.locator('.collection .note-press').first();
  const note = await noteOf(page, box);
  await box.hover();
  await expect(note).toBeVisible();
  await note.hover();
  await page.waitForTimeout(500);
  await expect(note).toBeVisible();
  await page.locator('h1').hover();
  await expect(note).toBeHidden();

  // A pointer that only passes by opens nothing.
  await box.hover();
  await page.mouse.move(0, 0);
  await page.waitForTimeout(400);
  await expect(openNotes(page)).toHaveCount(0);
});

test('a press keeps the note open, a press elsewhere or Escape closes it, and only one is open', async ({ page }) => {
  await page.goto('', { waitUntil: 'networkidle' });
  const [first, second] = [page.locator('.collection .note-press').nth(0), page.locator('.collection .note-press').nth(3)];
  await first.click();
  await expect(await noteOf(page, first)).toBeVisible();
  await second.hover();
  await expect(await noteOf(page, second)).toBeVisible();
  await expect(openNotes(page)).toHaveCount(1);
  await page.keyboard.press('Escape');
  await expect(openNotes(page)).toHaveCount(0);
  await page.waitForTimeout(400);
  await expect(openNotes(page)).toHaveCount(0); // it does not come back while the pointer rests there
  await first.click();
  await page.locator('h1').click();
  await expect(openNotes(page)).toHaveCount(0);
});

test('by keyboard: Enter and Space open a note, its link comes next, and it closes when the focus leaves', async ({ page }) => {
  await page.goto('', { waitUntil: 'networkidle' });
  const box = page.locator('.collection .note-press').nth(1);
  const note = await noteOf(page, box);
  await box.focus();
  await page.keyboard.press('Enter');
  await expect(note).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(note.getByRole('link')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(note).toBeHidden();
  await box.focus();
  await page.keyboard.press('Space');
  await expect(note).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(note).toBeHidden();
  await expect(box).toBeFocused();
});

for (const [name, width, height] of [['wide', 1440, 900], ['phone', 390, 844]] as const) {
  test(`${name}: no note covers its box, leaves the window, or holds more than 40 words`, async ({ browser, baseURL }) => {
    test.setTimeout(300_000);
    const page = await browser.newPage({ baseURL, viewport: { width, height }, reducedMotion: 'reduce', hasTouch: name === 'phone' });
    const problems: string[] = [];
    // The least number of boxes with a note that each picture has to show.
    for (const [path, least] of [['', 20], [FLOW, 9], [`${FLOW}?step=9`, 4], ['results/', 28], ['results/#whole-answers', 16], ['results/#learn', 1], ['results/#run', 9], ['future/', 25], ['ask/', 10], ['ask/#graph', 6], ['flows/', 9], ['decisions/', 14], ['practice/', 13], ['practice/#questions', 1], ['practice/#pitch', 2], ['practice/#wall', 1], ['about/', 20], ...FLOW_PICTURES] as const) {
      await page.goto(path, { waitUntil: 'networkidle' });
      const all = await triggers(page).all();
      expect(all.length, path).toBeGreaterThanOrEqual(least);
      for (const trigger of all) {
        await trigger.scrollIntoViewIfNeeded();
        await trigger.focus();
        await page.keyboard.press('Enter');
        const note = await noteOf(page, trigger);
        await expect(note).toBeVisible();
        const look = () => trigger.evaluate((box) => {
          const note = document.getElementById(box.getAttribute('popovertarget')!)!;
          const [a, b] = [box.getBoundingClientRect(), note.getBoundingClientRect()];
          const found: string[] = [];
          if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) found.push('covers its box');
          if (b.left < -1 || b.top < -1 || b.right > innerWidth + 1 || b.bottom > innerHeight + 1) found.push('leaves the window');
          const words = [...note.children].filter((child) => child.matches('span:not(.more)')).map((child) => child.textContent).join(' ').trim().split(/\s+/).length;
          // Too few words mean an empty note. The meaning of a term comes from the glossary, and "LLM" needs only three.
          if (words > 40 || words < (/^(step-)?term-/.test(note.id) ? 2 : 4)) found.push(`holds ${words} words`);
          if (note.querySelectorAll('a').length > 1) found.push('has more than one link');
          return found;
        });
        await expect.poll(async () => (await look()).length, { timeout: 1500 }).toBe(0).catch(() => {});
        const id = await trigger.getAttribute('popovertarget');
        problems.push(...(await look()).map((problem) => `${path || 'home'}: ${id} ${problem}`));
        await page.keyboard.press('Escape');
      }
    }
    expect(problems).toEqual([]);
    await page.close();
  });
}

test('map: pointing at a box shows its note beside it, and a press opens the panel instead', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1200 });
  await page.goto('map/', { waitUntil: 'networkidle' });
  const boxes = await page.locator('.for-wide .map-button').all();
  expect(boxes).toHaveLength(11);
  for (const box of boxes) {
    await box.hover();
    const note = await noteOf(page, box);
    await expect(note).toBeVisible();
    const [a, b] = [(await box.boundingBox())!, (await note.boundingBox())!];
    expect(Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x) > 1 && Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y) > 1, await box.innerText()).toBe(false);
    expect((await note.locator('> span').first().innerText()).split(/\s+/).length).toBeLessThanOrEqual(40);
    await box.click();
    await expect(page.locator('.map-panel')).toBeVisible();
    await expect(openNotes(page)).toHaveCount(0);
    // While the panel is open, the other boxes keep their notes to themselves.
    await page.mouse.move(700, 5);
    await page.keyboard.press('Escape');
    await expect(page.locator('.map-panel')).toHaveCount(0);
  }
  // Practising asks for the names, so no note gives one away.
  await page.getByRole('button', { name: 'Hide labels' }).click();
  await expect(page.locator('.redraw-box:visible').first()).toBeVisible();
  await expect(page.locator('.map .cell-note')).toHaveCount(0);
});

test('phone: a tap opens the note at the lower edge, above the bar of the player', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, reducedMotion: 'reduce' });
  await page.goto('', { waitUntil: 'networkidle' });
  await page.locator('.collection .note-press').first().tap();
  const lower = await openNotes(page).evaluate((note) => Math.round(innerHeight - note.getBoundingClientRect().bottom));
  expect(lower).toBe(0);
  await page.goto(`${FLOW}?step=2`, { waitUntil: 'networkidle' });
  await page.locator('.for-phone .note-press').nth(1).tap();
  await expect(openNotes(page)).toBeVisible();
  const [note, bar] = await page.evaluate(() => [document.querySelector('.cell-note:popover-open')!, document.querySelector('.player-step')!].map((element) => element.getBoundingClientRect()).map(({ top, bottom }) => ({ top, bottom })));
  expect(Math.abs(note!.bottom - bar!.top)).toBeLessThanOrEqual(1);
  await page.close();
});

test('an open note stops a picture that plays, and a new step closes it', async ({ page }) => {
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Play', exact: true }).click();
  const box = page.locator('.for-wide .note-press').first();
  await box.hover();
  await expect(openNotes(page)).toHaveCount(1);
  const shown = await page.locator('.player-step').innerText();
  await page.waitForTimeout(7500); // longer than any step stays
  expect(await page.locator('.player-step').innerText()).toBe(shown);
  await page.keyboard.press('Escape');
  await page.locator('.player').focus();
  await box.focus();
  await page.keyboard.press('Enter');
  await expect(openNotes(page)).toHaveCount(1);
  await page.keyboard.press('ArrowRight');
  await expect(openNotes(page)).toHaveCount(0);
});

test('without JavaScript a press opens a note, on HTML boxes, in pictures and in running text', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await context.newPage();
  for (const [path, selector] of [['', '.collection .note-press'], ['', '.for-wide .note-press'], [FLOW, '.for-wide .note-press'], ['about/', '.term'], ['results/', '.change-verdict .term'], ['future/', '.for-wide .future-button'], ['map/', '.for-wide .map-button'], ['decisions/', '.decisions .note-press'], ['practice/', '.practice-list .note-press'], ['about/', '.sheet .note-press']] as const) {
    await page.goto(path);
    const trigger = page.locator(selector).first();
    const note = await noteOf(page, trigger);
    await expect(note).toBeHidden();
    await trigger.click();
    await expect(note).toBeVisible();
  }
  await expect(page.locator('.notes-switch')).toBeHidden();
  await page.goto(FLOW);
  await page.getByText('All steps in words').click();
  await expect(page.locator('.other-notes').getByText('An honest miss')).toBeVisible();
  await context.close();
});

test('"Show notes" lays every note and every folded explanation open, and is remembered', async ({ page }) => {
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  const button = page.getByRole('button', { name: 'Show notes' });
  await expect(button).toHaveAttribute('aria-pressed', 'false');
  await button.click();
  await expect(button).toHaveAttribute('aria-pressed', 'true');
  for (const path of [FLOW, '', 'about/', 'results/', 'future/', 'map/', 'ask/', 'flows/', 'decisions/', 'practice/', ...OTHER_FLOWS]) {
    if (path !== FLOW) await page.goto(path, { waitUntil: 'networkidle' });
    await expect(button).toHaveAttribute('aria-pressed', 'true');
    await inEveryTab(page, async (tab) => {
      const all = page.locator(['results/', 'ask/', 'practice/'].includes(path) ? '.tab-panel[data-open] .cell-note' : '.cell-note');
      expect(await all.count(), `${path}${tab}`).toBeGreaterThan(0);
      for (const note of await all.all()) await expect(note).toBeVisible();
    });
    for (const fold of await page.locator('details[data-explains]').all()) await expect(fold).toHaveAttribute('open', '');
  }
  // The answers of "Check yourself" stay folded: the switch is for reading, not for giving them away.
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  await expect(page.locator('section', { has: page.getByRole('heading', { name: 'Check yourself' }) }).locator('details[open]')).toHaveCount(0);
  // Every box of every picture of the flow is explained, also those of a later act.
  const explained = [...await page.locator('.picture-notes .cell-note strong:visible').allTextContents(), ...await page.locator('.other-notes dt:visible').allTextContents()];
  expect(explained.length).toBe(13);
  expect(new Set(explained).size).toBe(13);
  expect(explained).toContain('An honest miss');
  // The data of the next step is open as well, and a press on a box points to its note.
  await page.getByRole('button', { name: 'Next step' }).click();
  await expect(page.locator('.panel')).toHaveAttribute('open', '');
  await page.locator('.for-wide .note-press').nth(1).click();
  await expect(page.locator('.cell-note[data-marked]')).toHaveCount(1);
  await expect(openNotes(page)).toHaveCount(0);
  await button.click();
  await expect(page.locator('.cell-note:visible')).toHaveCount(0);
  await page.reload({ waitUntil: 'networkidle' });
  await expect(page.locator('.cell-note:visible')).toHaveCount(0);
});

test('phone: with all notes shown the page keeps its width, and the words of the step stay above the controls', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, reducedMotion: 'reduce' });
  await page.goto('', { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Show notes' }).click();
  for (const path of REDONE) {
    await page.goto(path, { waitUntil: 'networkidle' });
    await inEveryTab(page, async (tab) => {
      await expect(page.locator('.cell-note:visible').first()).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${path}${tab}`).toBe(0);
      // A note in a narrow cell would be a column of single words. Notes in a sentence run on with it.
      const narrow = await page.locator('.cell-note:visible').evaluateAll((all) => all.filter((note) => getComputedStyle(note).display !== 'inline' && note.getBoundingClientRect().width < 180).map((note) => note.id));
      expect(narrow, `${path}${tab}`).toEqual([]);
    });
  }
  await page.goto(`${FLOW}?step=4`, { waitUntil: 'networkidle' });
  await expect(page.locator('#note-keys')).toBeHidden();
  const [words, controls] = await page.evaluate(() => ['.player-step', '.player-controls'].map((part) => document.querySelector(part)!.getBoundingClientRect()).map(({ top, height }) => ({ top, height })));
  expect(words!.height).toBeGreaterThan(40);
  expect(words!.top).toBeGreaterThanOrEqual(0);
  expect(words!.top).toBeLessThan(controls!.top);
  await expect(page.locator('.player-title')).toBeInViewport();
  await page.close();
});

test('the triangle can be seen: 3 to 1 against its box, and it is never the red of time', async ({ browser, baseURL }) => {
  for (const colorScheme of ['light', 'dark'] as const) {
    const page = await browser.newPage({ baseURL, colorScheme, reducedMotion: 'reduce' });
    // A flow shows one picture at a time, so each of its pictures is looked at. Both drawings have their own triangles.
    for (const [path, least] of [...REDONE.filter((path) => !OTHER_FLOWS.includes(path)).map((path) => [path, 6] as const), ...FLOW_PICTURES.map(([path, boxes]) => [path, 2 * boxes] as const)]) {
      await page.goto(path, { waitUntil: 'networkidle' });
      const marks = await page.evaluate(() => {
        const canvas = document.createElement('canvas').getContext('2d', { willReadFrequently: true })!;
        const light = (color: string) => {
          canvas.fillStyle = color;
          canvas.fillRect(0, 0, 1, 1);
          const [r, g, b] = [...canvas.getImageData(0, 0, 1, 1).data].slice(0, 3).map((part) => (part / 255 <= 0.04045 ? part / 255 / 12.92 : ((part / 255 + 0.055) / 1.055) ** 2.4));
          return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
        };
        const ratio = (a: string, b: string) => { const [x, y] = [light(a), light(b)]; return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
        const probe = document.createElement('i');
        document.body.append(probe);
        const read = (name: string) => { probe.style.color = `var(${name})`; return getComputedStyle(probe).color; };
        const [surface, sheet, red] = [read('--surface'), read('--page'), read('--time')];
        return [...document.querySelectorAll('.note-press')].map((box) => getComputedStyle(box, '::after').backgroundColor)
          .map((color) => ({ low: Math.min(ratio(color, surface), ratio(color, sheet)), red: color === red }));
      });
      expect(marks.length, path).toBeGreaterThanOrEqual(least);
      for (const mark of marks) { expect(mark.low).toBeGreaterThanOrEqual(3); expect(mark.red).toBe(false); }
    }
    await page.close();
  }
});
