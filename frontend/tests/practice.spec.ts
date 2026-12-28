/** The practice tools: redraw by touch, keyboard and mouse, next step, questions, pitch timer, memory wall, progress. */
import { readFileSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { story } from '../src/lib/data';
import { flows } from '../src/lib/flows';
import { QUESTIONS } from '../src/lib/questions';
import { nextChoices, redrawPictures } from '../src/lib/redraw';
import { resolveScene, type Scene } from '../src/lib/scene';
import { evaluationItemsSchema, evaluationRun } from '../src/scenes/evaluation-run';
import { systemMap } from '../src/scenes/system-map';
import { inEveryTab } from './pages';

const evaluation = story('evaluation-run');
const run = evaluationRun(evaluation, evaluationItemsSchema.parse(evaluation.items));

/** Every picture that can be redrawn: the map, the nine flows and the evaluation run. */
const ALL: { path: string; hash: string; scene: Scene }[] = [
  { path: 'map/', hash: '', scene: systemMap },
  ...flows.map((flow) => ({ path: `flows/${flow.slug}/`, hash: '', scene: flow.scene })),
  { path: 'results/', hash: '#run', scene: resolveScene(run.scene, run.values) },
];
const QUESTION_COUNT = Object.values(QUESTIONS).flat().length;
const PITCHES: { pitches: { id: string; seconds: number; parts: { words: string; text: string }[] }[] } = JSON.parse(readFileSync('src/practice/pitches.json', 'utf8'));

const nameOf = (scene: Scene, id: string) => scene.nodes.find((node) => node.id === id)!.name;
const box = (page: Page, id: string) => page.locator(`.redraw-box[data-box="${id}"]:visible`);
const label = (page: Page, name: string) => page.locator('.redraw-label:visible:not(.used)').getByText(name, { exact: true }).first();
const open = async (page: Page, { path, hash }: { path: string; hash: string }, tool: 'redraw' | 'next') => {
  await page.goto(`${path}?practice=${tool}${hash}`, { waitUntil: 'networkidle' });
  await page.locator(tool === 'redraw' ? '.redraw-box:visible' : '.next-choices button').first().waitFor();
};
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const kept = (page: Page) => page.evaluate(() => JSON.parse(localStorage.getItem('practice') ?? 'null'));

test('there are eleven pictures, and each asks for at least three labels', () => {
  expect(ALL).toHaveLength(11);
  for (const { scene } of ALL) {
    const pictures = redrawPictures(scene);
    expect(pictures.length, scene.id).toBeGreaterThan(0);
    for (const picture of pictures) expect(picture.asked.length, `${scene.id}/${picture.id}`).toBeGreaterThanOrEqual(3);
  }
});

for (const entry of ALL) {
  const { path, scene } = entry;

  test(`redraw by touch on a phone: ${path}`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL, viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, reducedMotion: 'reduce' });
    await open(page, entry, 'redraw');
    const pictures = redrawPictures(scene);
    for (const [i, picture] of pictures.entries()) {
      for (const id of picture.asked) {
        await box(page, id).tap({ position: { x: 12, y: 10 } });
        await expect(page.locator('.redraw-help')).toContainText(`Which label belongs in box ${picture.asked.indexOf(id) + 1}?`);
        // The list never covers the box that it asks about.
        const covered = () => page.evaluate((which) => {
          const asked = [...document.querySelectorAll(`[data-box="${which}"]`)].find((element) => element.getClientRects().length)!.getBoundingClientRect();
          const bar = document.querySelector('.redraw-panel')!.getBoundingClientRect();
          return asked.top < bar.top && asked.top + Math.min(asked.height, 60) > 0;
        }, id);
        await expect.poll(covered, { message: `${picture.id}, ${id}: the box is in view` }).toBe(true);
        await label(page, nameOf(scene, id)).tap();
      }
      const clipped = await page.locator('.redraw-box:visible .redraw-put').evaluateAll((all) => all.filter((element) => {
        const [inner, outer] = [element.getBoundingClientRect(), element.parentElement!.getBoundingClientRect()];
        return inner.bottom > outer.bottom + 1 || inner.right > outer.right + 1;
      }).map((element) => element.textContent));
      expect(clipped, `${picture.id}: placed labels fit`).toEqual([]);
      expect(await sideways(page)).toBeLessThanOrEqual(0);
      await page.getByRole('button', { name: 'Check', exact: true }).tap();
      await expect(page.locator('.redraw-help')).toContainText('Every label is in its place.');
      expect((await kept(page)).redraw[`${scene.id}/${picture.id}`]).toEqual({ right: picture.asked.length, of: picture.asked.length });
      if (i < pictures.length - 1) {
        await page.getByRole('button', { name: 'Next picture' }).tap();
        await expect(page.locator('.redraw-count')).toHaveText(`Picture ${i + 2} of ${pictures.length}`);
      }
    }
    await page.getByRole('button', { name: 'Finish' }).tap();
    await expect(page.locator('.redraw-box')).toHaveCount(0);
    expect(new URL(page.url()).searchParams.has('practice')).toBe(false);
    await page.close();
  });

  test(`redraw by keyboard: ${path}`, async ({ page }) => {
    await open(page, entry, 'redraw');
    const [picture] = redrawPictures(scene);
    await box(page, picture!.asked[0]!).focus();
    for (const [i, id] of picture!.asked.entries()) {
      // After each label the focus stands on the next empty box.
      await expect(box(page, id)).toBeFocused();
      await expect(box(page, id)).toHaveAccessibleName(`Box ${i + 1}, empty`);
      await page.keyboard.press('Enter');
      await expect(page.locator('.redraw-label').first()).toBeFocused();
      const wanted = label(page, nameOf(scene, id));
      for (let turn = 0; turn < 30 && !(await wanted.evaluate((element) => element.closest('button') === document.activeElement)); turn += 1) await page.keyboard.press('ArrowDown');
      await page.keyboard.press('Enter');
    }
    const check = page.getByRole('button', { name: 'Check', exact: true });
    for (let i = 0; i < 60 && !(await check.evaluate((button) => button === document.activeElement)); i += 1) await page.keyboard.press('Tab');
    await expect(check).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.locator('.redraw-help')).toContainText('Every label is in its place.');
    await expect(page.getByRole('heading', { name: 'Redraw it from memory' })).toBeFocused();
  });

  if (scene.steps.length) {
    test(`next step: ${path}`, async ({ page }) => {
      await open(page, entry, 'next');
      const { steps } = scene;
      for (let i = 1; i < steps.length; i += 1) {
        await expect(page.locator('.player-title')).toHaveText(steps[i - 1]!.title);
        const choices = page.locator('.next-choices button');
        await expect(choices).toHaveCount(3);
        const words = await choices.allInnerTexts();
        expect(new Set(words).size).toBe(3);
        for (const word of words) expect(steps.map((step) => step.title)).toContain(word);
        await choices.getByText(steps[i]!.title, { exact: true }).click();
        await expect(page.locator('.player-step')).toContainText(`Step ${i + 1} of ${steps.length}`);
        await expect(page.locator('.next-said')).toContainText('Yes.');
        await expect(page.locator('.next-ask')).toBeFocused();
      }
      await expect(page.locator('.next-step')).toContainText('You knew every step.');
      expect((await kept(page)).next[scene.id]).toEqual({ right: steps.length - 1, of: steps.length - 1 });
      await page.getByRole('button', { name: 'Finish' }).click();
      await expect(page.getByRole('button', { name: 'Next step' })).toBeVisible();
    });
  }
}

test('three choices: the right title and two others, for every step and many mixes', () => {
  for (const { scene: { steps } } of ALL.filter((entry) => entry.scene.steps.length)) {
    const places = new Set<number>();
    for (let seed = 0; seed < 20; seed += 1) for (let i = 0; i < steps.length - 1; i += 1) {
      const choices = nextChoices(steps, i, seed);
      expect(new Set(choices).size).toBe(3);
      expect(choices).toContain(steps[i + 1]!.title);
      expect(choices).not.toContain(steps[i]!.title);
      places.add(choices.indexOf(steps[i + 1]!.title));
    }
    expect(places.size).toBe(3);
  }
});

test('a wrong next step is said, the flow goes on, and the end names it', async ({ page }) => {
  await open(page, ALL.find((entry) => entry.scene.id === 'numbers')!, 'next');
  const { steps } = ALL.find((entry) => entry.scene.id === 'numbers')!.scene;
  await page.locator('.next-choices button').filter({ hasNotText: steps[1]!.title }).first().click();
  await expect(page.locator('.next-said')).toContainText('Not that one.');
  await expect(page.locator('.player-title')).toHaveText(steps[1]!.title);
  await page.keyboard.press('ArrowRight'); // the arrows would give the answer away
  await expect(page.locator('.player-title')).toHaveText(steps[1]!.title);
  for (let i = 2; i < steps.length; i += 1) await page.locator('.next-choices').getByText(steps[i]!.title, { exact: true }).click();
  await expect(page.locator('.next-step')).toContainText(`Look again at: ${steps[1]!.title}.`);
  await page.getByRole('button', { name: 'Once more' }).click();
  await expect(page.locator('.player-title')).toHaveText(steps[0]!.title);
  await page.getByRole('button', { name: 'Stop asking' }).click();
  await expect(page.locator('.next-step')).toHaveCount(0);
});

test('"Hide labels" opens redraw mode on every flow, on Results and on the map; a press reveals', async ({ page }) => {
  for (const { path, hash } of ALL) {
    await page.goto(`${path}${hash}`, { waitUntil: 'networkidle' });
    const button = page.getByRole('button', { name: 'Hide labels' });
    await button.scrollIntoViewIfNeeded();
    await page.waitForLoadState('networkidle');
    await button.click();
    await expect(button).toHaveAttribute('aria-pressed', 'true');
    const first = page.locator('.redraw-box:visible').first();
    await expect(first).toHaveAccessibleName('Box 1, hidden');
    await first.click({ position: { x: 12, y: 10 } });
    await expect(first).toHaveAccessibleName(/^Box 1: \S/);
    await page.getByRole('button', { name: 'Show all' }).click();
    await expect(page.locator('.redraw-help')).toContainText('This is the whole picture.');
    await button.click();
    await expect(page.locator('.redraw-panel')).toHaveCount(0);
  }
  expect((await kept(page))?.redraw ?? {}).toEqual({}); // revealing is not a try
});

test('labels can be dragged; the check tells right from wrong, and a wrong one can be moved', async ({ page }) => {
  await open(page, ALL.find((entry) => entry.scene.id === 'numbers')!, 'redraw');
  const drag = async (name: string, to: string) => {
    const from = (await label(page, name).boundingBox())!;
    const into = (await box(page, to).boundingBox())!;
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
    await page.mouse.down();
    await page.mouse.move(into.x + into.width / 2, into.y + into.height / 2, { steps: 6 });
    await expect(page.locator('.redraw-ghost')).toHaveText(name);
    await expect(box(page, to)).toHaveClass(/over/);
    await page.mouse.up();
    await expect(page.locator('.redraw-ghost')).toHaveCount(0);
  };
  await drag('Company', 'tray-company');
  await drag('Metric', 'tray-period');
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(box(page, 'tray-company')).toHaveAccessibleName('Box 1: Company, right');
  await expect(box(page, 'tray-period')).toHaveAccessibleName('Box 2: Metric, not right');
  await expect(page.locator('.redraw-said')).toContainText('Not right yet: box 2.');
  // The other order works too: first the label, then the box.
  await label(page, 'Period').click();
  await box(page, 'tray-period').click();
  await page.locator('.redraw-label').getByText('Metric').click();
  await box(page, 'tray-metric').click();
  await page.getByRole('button', { name: 'Check', exact: true }).click();
  await expect(page.locator('.redraw-said')).toContainText('Right so far: 3 of 8.');
  // What is remembered is the first check, not the later ones.
  expect(Object.values((await kept(page)).redraw)).toEqual([{ right: 1, of: 8 }]);
});

test('check yourself: all questions by flow, hidden answers, marks, and the list of what is left', async ({ page }) => {
  await page.goto('practice/#questions', { waitUntil: 'networkidle' });
  const questions = page.locator('[data-question]');
  await expect(questions).toHaveCount(QUESTION_COUNT);
  const groups = page.locator('.check-group');
  await expect(groups).toHaveCount(Object.keys(QUESTIONS).length);
  await expect(page.locator('[data-question]:visible')).toHaveCount(0); // one line for each flow
  for (const [i, { length }] of Object.values(QUESTIONS).entries()) await expect(groups.nth(i).locator('.check-dot')).toHaveCount(length);
  await groups.first().locator('summary').first().click();
  expect(Object.keys(QUESTIONS).sort()).toEqual(['whole', ...ALL.slice(1).map((entry) => entry.scene.id)].sort());
  const [first, second] = [questions.nth(0), questions.nth(1)];
  await expect(first.locator('p').first()).toBeHidden();
  await first.locator('summary').focus();
  await page.keyboard.press('Enter');
  await expect(first.locator('p').first()).toBeVisible();
  await first.getByRole('button', { name: 'Knew it' }).click();
  await second.locator('summary').click();
  await second.getByRole('button', { name: 'Again' }).click();
  await expect(first.locator('.check-mark')).toHaveText('knew it');
  await expect(groups.first().locator('.check-dot').nth(0)).toHaveAttribute('data-mark', 'knew');
  await expect(groups.first().locator('.check-dot').nth(1)).toHaveAttribute('data-mark', 'again');
  await expect(groups.first().locator('.check-dots')).toContainText('You knew 1 of');
  await page.getByRole('button', { name: 'Marked “again”' }).click();
  await expect(questions).toHaveCount(1);
  await expect(questions).toBeVisible(); // a list that was asked for is open
  await page.getByRole('button', { name: 'Not marked yet' }).click();
  await expect(questions).toHaveCount(QUESTION_COUNT - 2);
});

test('progress survives a reload, stays in the browser, and is forgotten on request', async ({ page }) => {
  const sent: string[] = [];
  page.on('request', (request) => { if (request.method() !== 'GET') sent.push(request.url()); });
  await page.goto('practice/#questions', { waitUntil: 'networkidle' });
  const first = page.locator('[data-question]').first();
  await page.locator('.check-group summary').first().click();
  await first.locator('summary').click();
  await first.getByRole('button', { name: 'Knew it' }).click();
  await page.evaluate(() => { const now = JSON.parse(localStorage.getItem('practice')!); now.redraw = { 'system-map/whole': { right: 9, of: 11 } }; localStorage.setItem('practice', JSON.stringify(now)); });
  await page.reload({ waitUntil: 'networkidle' });
  await expect(page.locator('.check-mark')).toHaveText('knew it');
  await expect(page.locator('.practice-list li').first()).toContainText('9 of 11 labels right at the first check');
  await expect(page.locator('.start-over')).toContainText('Your marks stay in this browser. Nothing is sent anywhere.');
  await page.getByRole('button', { name: 'Forget my progress' }).click();
  await page.getByRole('button', { name: 'Keep them' }).click();
  expect(await kept(page)).not.toBeNull();
  await page.getByRole('button', { name: 'Forget my progress' }).click();
  await page.getByRole('button', { name: /^Yes, forget/ }).click();
  await expect(page.locator('.forget')).toContainText('Your progress is forgotten.');
  await expect(page.locator('.check-mark')).toHaveCount(0);
  expect(await kept(page)).toBeNull();
  await page.reload({ waitUntil: 'networkidle' });
  await expect(page.locator('.practice-list li').first()).not.toContainText('Last time');
  // A damaged entry does no harm.
  await page.evaluate(() => localStorage.setItem('practice', '{"check":'));
  await page.reload({ waitUntil: 'networkidle' });
  await expect(page.locator('[data-question]')).toHaveCount(QUESTION_COUNT);
  expect(sent).toEqual([]);
});

test('pitch: key words first, the text on request, a timer that pauses and says when the time is up', async ({ page }) => {
  await page.clock.install();
  await page.goto('practice/#pitch', { waitUntil: 'networkidle' });
  await page.clock.runFor(500);
  await expect(page.locator('#pitch')).toContainText('An AI agent wrote these texts');
  await expect(page.locator('[data-pitch]')).toHaveCount(PITCHES.pitches.length);
  const pitch = page.locator('[data-pitch="short"]');
  await expect(pitch.locator('.pitch-words').first()).toBeVisible();
  await expect(pitch.locator('.pitch-text').first()).toBeHidden();
  const clock = pitch.getByRole('timer');
  await expect(clock).toHaveText('0:30');
  await pitch.getByRole('button', { name: 'Start' }).click();
  await page.clock.runFor(10_400);
  await expect(clock).toHaveText('0:20');
  await expect(pitch.locator('li[aria-current="step"]')).toHaveCount(1);
  await pitch.getByRole('button', { name: 'Pause' }).click();
  await page.clock.runFor(5000);
  await expect(clock).toHaveText('0:20');
  await pitch.getByRole('button', { name: 'Go on' }).click();
  await page.clock.runFor(24_000);
  await expect(clock).toHaveText('0:04 over');
  await expect(pitch).toContainText('The time is up. Finish your sentence.');
  await pitch.getByRole('button', { name: 'Done' }).click();
  await page.clock.runFor(500);
  await expect(pitch).toContainText('Your last try took 0:34.');
  await pitch.getByRole('button', { name: 'Show the full text' }).click();
  await expect(pitch.locator('.pitch-text').first()).toBeVisible();
});

test('the Practice page: a picture without words for every exercise, a tab for every tool, and its address', async ({ page }) => {
  await page.goto('practice/', { waitUntil: 'networkidle' });
  const pictures = page.locator('.practice-list li');
  await expect(pictures).toHaveCount(ALL.length);
  await expect(pictures.locator('svg.scene:visible')).toHaveCount(ALL.length);
  await expect(pictures.locator('svg.scene text:visible')).toHaveCount(0); // the words would give the exercise away
  for (const [i, { scene }] of ALL.entries()) await expect(pictures.nth(i).locator('.cell-note')).toContainText(scene.remember);
  for (const [tab, inside] of [['#questions', '.check-group'], ['#pitch', '.pitch'], ['#wall', '.wall-lines']] as const) {
    await page.goto(`practice/${tab}`, { waitUntil: 'networkidle' });
    await expect(page.locator(inside).first()).toBeVisible();
    await expect(pictures.first()).toBeHidden();
  }
});

test('the pitch texts type no figure', () => {
  for (const { parts } of PITCHES.pitches) for (const part of parts) expect(`${part.words} ${part.text}`.replace(/\{[^}]*\}/g, '')).not.toMatch(/\d/);
});

test('memory wall: a picture and its line for every flow and the map, and six light sheets of A4', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL, colorScheme: 'dark' });
  await page.goto('practice/wall/', { waitUntil: 'networkidle' });
  await expect(page.locator('[data-wall]')).toHaveCount(ALL.length);
  for (const { scene } of ALL) {
    const entry = page.locator(`[data-wall="${scene.id}"]`);
    await expect(entry.locator('h2')).toHaveText(scene.remember);
    await expect(entry.locator('svg.scene:visible')).toHaveCount(1);
  }
  await page.emulateMedia({ media: 'print' });
  await expect(page.locator('.site-header')).toBeHidden();
  await expect(page.locator('.wall-print')).toBeHidden();
  expect(await page.evaluate(() => getComputedStyle(document.querySelector('.node .shape')!).fill)).toBe('rgb(255, 255, 255)');
  await page.emulateMedia({ media: null });
  const pdf = (await page.pdf({ preferCSSPageSize: true })).toString('latin1');
  expect(pdf.match(/\/Type\s*\/Page\b(?!s)/g)).toHaveLength(Math.ceil(ALL.length / 2));
  const [, width, height] = /\/MediaBox\s*\[0 0 ([\d.]+) ([\d.]+)\]/.exec(pdf)!;
  expect(Math.round(Number(width))).toBe(595);
  expect(Math.round(Number(height))).toBe(842);
  await page.close();
});

for (const width of [360, 390, 768, 1440]) test(`the tools at ${width} px: no sideways scroll, and axe finds nothing serious`, async ({ browser, baseURL }) => {
  const problems: string[] = [];
  for (const colorScheme of ['light', 'dark'] as const) {
    const context = await browser.newContext({ baseURL, colorScheme, reducedMotion: 'reduce', viewport: { width, height: 844 } });
    const page = await context.newPage();
    const look = async (where: string) => {
      if (await sideways(page) > 0) problems.push(`${where}, ${width}: scrolls sideways`);
      if (width === 768 || width === 360) return;
      const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
      for (const { id, impact, nodes } of violations) if (impact === 'serious' || impact === 'critical') problems.push(`${where}, ${width} ${colorScheme}: ${id}: ${nodes.map((node) => node.target.join(' ')).join(', ')}`);
    };
    for (const entry of ALL.filter(({ scene }) => ['system-map', 'numbers', 'router', 'evaluation-run'].includes(scene.id))) {
      const [picture] = redrawPictures(entry.scene);
      await open(page, entry, 'redraw');
      await box(page, picture!.asked[0]!).click({ position: { x: 12, y: 10 } });
      await look(`${entry.path} list`);
      await label(page, nameOf(entry.scene, picture!.asked[1]!)).click();
      await page.getByRole('button', { name: 'Check', exact: true }).click();
      await look(`${entry.path} checked`);
      if (!entry.scene.steps.length) continue;
      await open(page, entry, 'next');
      await page.locator('.next-choices button').first().click();
      await look(`${entry.path} next step`);
    }
    await page.goto('practice/', { waitUntil: 'networkidle' });
    await inEveryTab(page, async (tab) => {
      if (tab === '#questions') {
        await page.locator('.check-group summary').first().click();
        await page.locator('[data-question] summary').first().click();
        await page.getByRole('button', { name: 'Again', exact: true }).first().click();
      }
      if (tab === '#pitch') for (let i = 0; i < PITCHES.pitches.length; i += 1) await page.getByRole('button', { name: 'Show the full text' }).first().click();
      await look(`practice${tab}`);
    });
    await context.close();
  }
  expect(problems).toEqual([]);
});

test('without JavaScript: the questions, the lines to remember, the pitch texts and the wall are plain content', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto('practice/');
  await expect(page.locator('[data-question]')).toHaveCount(QUESTION_COUNT);
  for (const part of await page.locator('.tab-panel > h2').all()) await expect(part).toBeVisible();
  await page.locator('.check-group summary').first().click();
  await page.locator('[data-question] summary').first().click();
  await expect(page.locator('[data-question] p').first()).toBeVisible();
  for (const { scene } of ALL) await expect(page.locator('.wall-lines')).toContainText(scene.remember);
  for (const text of await page.locator('.pitch-text').all()) await expect(text).toBeVisible();
  for (const only of ['.pitch-timer', '.check-filter', '.forget', '.practice-doors']) await expect(page.locator(only).first()).toBeHidden();
  await page.goto('practice/wall/');
  await expect(page.locator('.wall svg.scene:visible')).toHaveCount(ALL.length);
  await context.close();
});

test('Practice is in the navigation and on the home page, and leads to every tool', async ({ page }) => {
  await page.goto('');
  await expect(page.locator('main a[href$="/practice/"]')).toHaveCount(1);
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Practice' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Practice');
  await expect(page.locator('a[href*="practice=redraw"]')).toHaveCount(ALL.length);
  await expect(page.locator('a[href*="practice=next"]')).toHaveCount(ALL.length - 1);
  await page.getByRole('tab', { name: 'Memory wall' }).click();
  await page.getByRole('link', { name: 'Open the wall' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Memory wall');
});
