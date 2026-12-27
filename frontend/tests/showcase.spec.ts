/** The living picture and the evidence on the home page, the map in use, the player on a phone, and the display of recorded replies. */
import { expect, test, type Page } from '@playwright/test';
import { readFileSync, readdirSync } from 'node:fs';
import { passagesOf, readAnswer, readCitation, traceRows, type Reply } from '../src/lib/recording';
import { mapPanels } from '../src/scenes/map-panels';
import { mapFailures } from '../src/scenes/map-views';
import { systemMap } from '../src/scenes/system-map';
import { FLOWS, PLAYERS_INSIDE } from './pages';

const step = (page: Page, text: string) => expect(page.locator('.player-step')).toContainText(text);

test.describe('home', () => {
  const RECORDINGS = ['aapl-net-sales-fy2025', 'aapl-risks-written', 'jpm-margin'].map((id): Reply => JSON.parse(readFileSync(`public/recordings/${id}.json`, 'utf8')));
  const answer = (page: Page) => page.locator('.living .for-wide [data-node="answer"] .answer-in');
  const asked = (page: Page) => page.locator('.living .for-wide [data-node="question"] text');
  const typed = async (page: Page) => (await asked(page).allTextContents()).join(' ');

  test('the living picture waits until it is seen, plays the three questions once, and rests on an answer', async ({ page }) => {
    await page.clock.install();
    await page.setViewportSize({ width: 1440, height: 300 }); // the picture is below the window
    await page.goto('', { waitUntil: 'networkidle' });
    await page.clock.runFor(4000);
    await expect(page.getByRole('button', { name: 'Play again' })).toBeAttached();
    await page.setViewportSize({ width: 1440, height: 900 });
    await expect(async () => {
      await page.clock.runFor(100);
      await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible({ timeout: 200 });
    }).toPass();
    const before = await page.evaluate(() => window.scrollY);
    const seen = new Set<string>();
    for (let i = 0; i < 120; i += 1) {
      await page.clock.runFor(400);
      if ((await answer(page).getAttribute('class')) === 'answer-in') seen.add(await typed(page));
    }
    expect([...seen]).toEqual(RECORDINGS.map((reply) => reply.request.question));
    await expect(page.getByRole('button', { name: 'Play again' })).toBeVisible();
    expect(await typed(page)).toBe(RECORDINGS[0]!.request.question);
    await expect(answer(page)).toContainText('$416,161');
    expect(await page.evaluate(() => window.scrollY)).toBe(before);
    expect(new URL(page.url()).search).toBe('');
  });

  test('it can be paused, each question can be played, and with reduced motion nothing moves', async ({ browser, page, baseURL }) => {
    await page.goto('', { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: 'Pause' }).click();
    const shown = await page.locator('.living .for-wide svg').textContent();
    await page.waitForTimeout(3000);
    expect(await page.locator('.living .for-wide svg').textContent()).toBe(shown);

    const question = RECORDINGS[2]!.request.question;
    await page.getByRole('button', { name: question }).click();
    await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
    await expect.poll(() => typed(page), { timeout: 8000 }).toBe(question);
    await expect(answer(page)).toHaveClass('answer-in', { timeout: 8000 });

    const calm = await browser.newPage({ baseURL, reducedMotion: 'reduce' });
    await calm.goto('', { waitUntil: 'networkidle' });
    for (const reply of [RECORDINGS[0]!, RECORDINGS[1]!, RECORDINGS[2]!]) {
      await calm.getByRole('button', { name: reply.request.question }).click();
      expect(await typed(calm)).toBe(reply.request.question);
      await expect(answer(calm)).toHaveClass('answer-in');
      expect(await calm.evaluate(() => document.getAnimations().filter((animation) => animation.playState === 'running').length)).toBe(0);
    }
    await calm.close();
  });

  test('what the picture shows are the recorded replies, with source and date', async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL, reducedMotion: 'reduce' });
    await page.goto('', { waitUntil: 'networkidle' });
    const flat = (text: string) => text.replace(/[^\p{L}\p{N}$,]+/gu, ' ').trim().toLowerCase();
    for (const reply of RECORDINGS) {
      await page.getByRole('button', { name: reply.request.question }).click();
      const said = (await page.locator('.living .for-wide [data-node="answer"] :is(.big, .said)').allTextContents()).join(' ');
      expect(flat(reply.response.text)).toContain(flat(said).replace(/ could you specify$/, ''));
      // What is left out of a sentence is shown by an ellipsis, and never holds a condition that belongs to the part shown.
      if (said.endsWith('…')) expect(reply.response.text.slice(reply.response.text.indexOf(said.slice(0, -2)) + said.length - 2)).toMatch(/^, which can lead to .* if suppliers fail/);
      const [citation] = reply.response.citations;
      if (!citation) { await expect(answer(page)).toContainText('no source'); continue; }
      const { accession } = readCitation(citation);
      await expect(answer(page)).toContainText(accession);
      const day = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(reply.filings![accession]!.public_at));
      await expect(answer(page)).toContainText(`public since ${day}`);
    }
    await page.close();
  });

  test('the squares of the evidence are the counts of the measured runs', async ({ page }) => {
    const details = JSON.parse(readFileSync('src/data/details/scores.json', 'utf8')).rows as { configuration: string; question_set: string; counts?: Record<string, { count: number; total: number }>; questions?: { first_right_place: number | null }[] }[];
    const row = (configuration: string, set: string, has: 'counts' | 'questions') => details.find((entry) => entry.configuration === configuration && entry.question_set === set && entry[has])!;
    const exact = row('today', 'golden_numbers', 'counts').counts!.exact_match!;
    const places = row('today', 'golden_text', 'questions').questions!;
    const { refusal_correct: refused, clarify_correct: asked } = row('passages_only', 'golden_text', 'counts').counts!;
    await page.goto('');
    const shown = await page.locator('.evidence-row').evaluateAll((rows) => rows.map((entry) => [entry.querySelectorAll('.right').length, entry.querySelectorAll('i').length, entry.querySelector('strong')!.textContent]));
    const expected = [[exact.count, exact.total], [places.filter(({ first_right_place: place }) => place !== null && place <= 10).length, places.length], [refused!.count + asked!.count, refused!.total + asked!.total]];
    expect(shown).toEqual(expected.map(([right, of]) => [right, of, `${right} of ${of}`]));
  });

  test('no line says that the figures are test data', async ({ page }) => {
    await page.goto('');
    await expect(page.locator('[data-test-data]')).toHaveCount(0);
  });
});

test('the list of flows and the map lead to every flow, and home leads to both', async ({ page }) => {
  expect(FLOWS).toEqual(['agent', 'as-of', 'checking', 'chunking', 'graph', 'ingestion', 'numbers', 'router', 'text'].map((flow) => `flows/${flow}/`));
  await page.goto('');
  for (const path of ['flows', 'map']) await expect(page.locator(`main a[href$="/${path}/"]`)).toHaveCount(1);
  for (const path of ['flows/', 'map/']) {
    await page.goto(path);
    for (const flow of FLOWS) expect(await page.locator(`main a[href$="/${flow}"]`).count(), `${path} to ${flow}`).toBeGreaterThan(0);
  }
  await page.goto('map/', { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: /^Text lane/ }).click();
  await expect(page.getByRole('dialog', { name: 'Text lane' }).locator('a[href*="/flows/"]')).toHaveCount(2);
});

test.describe('map', () => {
  for (const [shape, width] of [['wide', 1440], ['phone', 390]] as const) {
    test(`every box opens its panel by mouse and by keyboard, ${shape}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.goto('map/', { waitUntil: 'networkidle' });
      for (const node of systemMap.nodes) {
        const button = page.locator(`.for-${shape} .map-button`, { hasText: node.name });
        const panel = page.getByRole('dialog', { name: node.name });
        await button.click();
        await expect(panel).toContainText(mapPanels[node.id]!.does);
        await expect(panel).toContainText('Goes in');
        await expect(panel).toContainText('Why it is built this way');
        await expect(panel.getByRole('link').last()).toHaveAttribute('href', /docs\/hld\.md#/);
        await panel.getByRole('button', { name: 'Close' }).click();
        await expect(panel).toBeHidden();
        await expect(button).toBeFocused();
        await page.keyboard.press('Enter');
        await expect(panel).toBeVisible();
        await page.keyboard.press('Escape');
        await expect(button).toBeFocused();
      }
    });
  }

  test('every box is connected in both drawings', () => {
    for (const node of systemMap.nodes) expect(systemMap.lines.some((line) => !line.onlyActive && (line.from === node.id || line.to === node.id)), node.name).toBe(true);
    const joins = (a: string, b: string) => systemMap.lines.some((line) => line.from === a && line.to === b);
    expect(joins('router', 'graph') && joins('graph', 'database')).toBe(true);
    for (const layout of [systemMap.wide, systemMap.phone]) {
      for (const line of systemMap.lines) {
        const points = layout.lines[line.id]!;
        for (const [id, [x, y]] of [[line.from, points[0]!], [line.to, points.at(-1)!]] as const) {
          const box = layout.boxes[id]!;
          const onEdge = x >= box.x && x <= box.x + box.w && y >= box.y && y <= box.y + box.h;
          expect(onEdge, `${line.id} touches ${id}`).toBe(true);
        }
      }
    }
  });

  test('break something: each part says what still works, and a second press repairs it', async ({ page }) => {
    await page.goto('map/', { waitUntil: 'networkidle' });
    const drawing = page.locator('.map .for-wide');
    for (const failure of mapFailures) {
      const button = page.getByRole('button', { name: failure.label, exact: true });
      await button.focus();
      await page.keyboard.press('Enter');
      await expect(button).toHaveAttribute('aria-pressed', 'true');
      await expect(page.locator('.map-result')).toContainText(failure.result);
      await expect(drawing.locator('.node.stopped')).toHaveCount(failure.stopped?.length ?? 0);
      await expect(drawing.locator('.part-stopped')).toHaveCount(Object.values(failure.stoppedParts ?? {}).flat().length);
    }
    await expect(page.locator('.for-wide .map-button', { hasText: 'Numbers lane' })).toContainText('Stopped');
    await page.getByRole('button', { name: 'Database', exact: true }).click();
    await expect(drawing.locator('.node.stopped')).toHaveCount(0);
    await page.getByRole('button', { name: 'LLM', exact: true }).click();
    await expect(page.locator('.map-result')).toContainText('Exact figures still work. Text questions return the best passages, with sources.');
    await page.locator('.map-result a').click();
    await expect(page).toHaveURL(/\/ask\/aapl-risks\/$/);
    await expect(page.locator('.reply-outcome')).toContainText('Answered');
  });
});

for (const height of [844, 664]) {
  test(`phone, ${height} px high: picture, words and controls are usable together at every step`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({ baseURL, viewport: { width: 390, height }, reducedMotion: 'reduce', hasTouch: true });
    const problems: string[] = [];
    for (const path of [...FLOWS, ...Object.keys(PLAYERS_INSIDE)]) {
      const inside = PLAYERS_INSIDE[path];
      await page.goto(`${path}${inside?.tab ?? ''}`, { waitUntil: 'networkidle' });
      const steps = inside?.steps ?? await page.locator('.player-list li').count();
      if (inside) await page.locator(inside.section).evaluate((section) => section.scrollIntoView());
      const next = page.getByRole('button', { name: 'Next step' });
      for (let i = 2; i <= steps; i += 1) {
        await next.click();
        await step(page, `Step ${i} of ${steps}`);
        const look = () => page.evaluate(({ where }) => {
          const bar = document.querySelector('.player-step')!.getBoundingClientRect();
          const controls = document.querySelector('.player-controls')!.getBoundingClientRect();
          const found: string[] = [];
          if (bar.top < 0 || controls.bottom > innerHeight + 1 || bar.bottom > controls.top + 1) found.push(`${where}: words or controls are out of view`);
          const lit = [...document.querySelectorAll('.for-phone .act:not(.away) > .node.active')].map((node) => node.querySelector('.shape')!.getBoundingClientRect());
          const [top, bottom] = [Math.min(...lit.map((box) => box.top)), Math.max(...lit.map((box) => box.bottom))];
          // If the lit part is taller than the free space, the box where the step ends must be visible.
          const free = bar.top;
          // A banner that stays at the upper edge covers the top.
          const roof = Math.max(0, document.querySelector('[data-top-bar]')?.getBoundingClientRect().bottom ?? 0);
          const last = lit.some((box) => box.top >= roof && box.bottom <= free);
          // A single box that is taller than the free space must fill it, from its own top.
          const fills = lit.some((box) => box.height > free - roof - 24 && box.top >= roof && box.top <= roof + 24);
          const slider = document.querySelector('.date-slider')?.getBoundingClientRect();
          if (slider && slider.bottom > free) found.push(`${where}: the bar hides the slider`);
          if (!(top >= roof && bottom <= free) && !(bottom - top > free - roof - 24 && (last || fills))) found.push(`${where}: the bar hides the active part (${Math.round(top)} to ${Math.round(bottom)}, free ${Math.round(roof)} to ${Math.round(free)})`);
          return found;
        }, { where: `${path} step ${i}` });
        // The page follows just after the step is drawn, so it gets a moment.
        await expect.poll(async () => (await look()).length, { timeout: 1500 }).toBe(0).catch(() => {});
        problems.push(...await look());
      }
    }
    expect(problems).toEqual([]);
    await page.close();
  });
}

test('phone: no room stands empty around the bar, and stepping moves nothing above it', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL, viewport: { width: 390, height: 844 }, reducedMotion: 'reduce', hasTouch: true });
  const problems: string[] = [];
  for (const path of FLOWS) {
    await page.goto(path, { waitUntil: 'networkidle' });
    const steps = await page.locator('.player-list ol li').count();
    // The bar keeps its place between the data and the list. A reader who scrolls there must find it filled.
    const look = () => page.evaluate(() => {
      const box = (part: string) => document.querySelector(part)!.getBoundingClientRect();
      const [from, picture] = [scrollY, box('.player-picture').top + scrollY];
      document.querySelector('.player-list')!.scrollIntoView({ block: 'end', behavior: 'instant' });
      const above = [...document.querySelector('.player-more')!.children].at(-1)?.getBoundingClientRect().bottom ?? box('.player-more').top;
      const rooms = [box('.player-step').top - above, box('.player-list').top - box('.player-controls').bottom];
      scrollTo({ top: from, behavior: 'instant' });
      return { picture, rooms };
    });
    const first = await look();
    for (let i = 1; i <= steps; i += 1) {
      if (i > 1) await page.getByRole('button', { name: 'Next step' }).click();
      await step(page, `Step ${i} of ${steps}`);
      const { picture, rooms } = await look();
      if (Math.max(...rooms) > 40) problems.push(`${path} step ${i}: ${rooms.map(Math.round).join(' and ')} px stand empty`);
      if (Math.abs(picture - first.picture) > 1) problems.push(`${path} step ${i}: the picture moved by ${Math.round(picture - first.picture)} px`);
    }
  }
  expect(problems).toEqual([]);
  await page.close();
});

test.describe('recorded replies', () => {
  test('each outcome is shown as a result, with its lane, date and trace', async ({ page }) => {
    const EXPECTED = [
      ['aapl-net-sales-fy2025', 'answered', 'Answered', 'Numbers lane'],
      ['aapl-risks', 'answered', 'Answered', 'Text lane'],
      ['aapl-before', 'abstained', 'No answer', 'Numbers lane'],
      ['aapl-q3', 'clarify', 'Asked back', 'Ended at the router'],
      ['nvda-price', 'refused', 'Refused', 'Ended at the router'],
    ] as const;
    for (const [id, status, word, lane] of EXPECTED) {
      await page.goto(`ask/${id}/`);
      const reply = page.locator('.reply');
      await expect(reply).toHaveAttribute('data-outcome', status);
      await expect(reply.locator('.reply-outcome strong')).toHaveText(word);
      await expect(reply.locator('.reply-facts')).toContainText(lane);
      await expect(reply.locator('.reply-facts .stamp')).toBeVisible();
      await expect(reply.locator('.reply-trace li').first()).toContainText('Router');
      await expect(reply.locator('[role="alert"]')).toHaveCount(0);
    }
    await page.goto('ask/aapl-net-sales-fy2025/');
    const exact = page.locator('.reply');
    await expect(exact.locator('.reply-text')).toContainText('$416,161 million');
    await expect(exact.locator('.reply-sources a')).toHaveAttribute('href', /^https:\/\/www\.sec\.gov\/Archives\//);
    await exact.locator('.reply-ref').click();
    await expect(exact.locator('.reply-sources li').first()).toBeInViewport();
    await page.goto('ask/aapl-risks/');
    const passages = page.locator('.reply');
    await expect(passages.locator('.reply-result .reply-passage')).toHaveCount(3);
    await passages.locator('.reply-result summary').first().click();
    await expect(passages.locator('.reply-result details[open] blockquote')).toBeVisible();
  });

  const all = readdirSync('public/recordings').filter((name) => name !== 'index.json').map((name): Reply => JSON.parse(readFileSync(`public/recordings/${name}`, 'utf8')));

  test('all recordings can be read: every citation, passage and stage', () => {
    expect(all.length).toBeGreaterThanOrEqual(22);
    for (const reply of all) {
      for (const raw of reply.response.citations) expect(reply.filings![readCitation(raw).accession], `${reply.id}: ${raw}`).toBeDefined();
      const answer = readAnswer(reply.response);
      for (const quote of answer.quoted) expect(quote.source, reply.id).toBeGreaterThanOrEqual(0);
      const shown = answer.pieces.map((piece) => ('text' in piece ? piece.text : '')).join('');
      expect(shown, reply.id).not.toMatch(/\[\d{10}-/);
      const { rows, total } = traceRows(reply);
      expect(total, reply.id).not.toBeNull();
      for (const row of rows) expect(`${row.name} ${row.what.join(' ')}`, reply.id).not.toMatch(/undefined|null|NaN|\[object/);
      if (Object.keys(reply.passages!).length) expect(passagesOf(reply).length, reply.id).toBe(Object.keys(reply.passages!).length);
    }
  });

  test('a live reply without filings, passages or trace is read without a failure', () => {
    for (const reply of all) {
      const { trace, ...response } = reply.response;
      const live: Reply = { request: reply.request, response };
      expect(traceRows(live)).toEqual({ rows: [], total: null });
      expect(passagesOf(live)).toEqual([]);
      expect(readAnswer(live.response).pieces.length).toBeGreaterThan(0);
      expect(passagesOf({ ...live, response: { ...response, trace } })).toEqual([]);
    }
  });
});
