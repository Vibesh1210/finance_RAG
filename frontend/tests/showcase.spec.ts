/** The home replay, the map in use, the player on a phone, and the display of recorded replies. */
import { expect, test, type Page } from '@playwright/test';
import { readFileSync, readdirSync } from 'node:fs';
import { passagesOf, readAnswer, readCitation, traceRows, type Reply } from '../src/lib/recording';
import { mapPanels } from '../src/scenes/map-panels';
import { mapFailures } from '../src/scenes/map-views';
import { systemMap } from '../src/scenes/system-map';
import { FLOWS, PLAYERS_INSIDE } from './pages';

const step = (page: Page, text: string) => expect(page.locator('.player-step')).toContainText(text);

test.describe('home', () => {
  test('the replay waits until it is seen, plays once to the end, and does not move the page', async ({ page }) => {
    await page.clock.install();
    await page.setViewportSize({ width: 1440, height: 700 });
    await page.goto('', { waitUntil: 'networkidle' });
    await page.clock.runFor(3000);
    await expect(page.locator('.player-step')).not.toBeInViewport();
    await page.locator('.player-picture').evaluate((picture) => picture.scrollIntoView({ block: 'start', behavior: 'instant' }));
    await page.waitForLoadState('networkidle');
    await expect(async () => {
      await page.clock.runFor(100);
      await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible({ timeout: 200 });
    }).toPass();
    const before = await page.evaluate(() => window.scrollY);
    for (let i = 0; i < 45; i += 1) await page.clock.runFor(1000);
    await step(page, 'Step 5 of 5');
    await expect(page.getByRole('button', { name: 'Play again' })).toBeVisible();
    expect(await page.evaluate(() => window.scrollY)).toBe(before);
    expect(new URL(page.url()).search).toBe('');
  });

  test('it can be paused, and with reduced motion it does not start', async ({ browser, page, baseURL }) => {
    await page.goto('', { waitUntil: 'networkidle' });
    await page.getByRole('link', { name: 'Watch a question' }).click();
    await page.getByRole('button', { name: 'Pause' }).click();
    const shown = await page.locator('.player-step').innerText();
    await page.waitForTimeout(6500);
    expect(await page.locator('.player-step').innerText()).toBe(shown);

    const calm = await browser.newPage({ baseURL, reducedMotion: 'reduce' });
    await calm.goto('');
    await calm.getByRole('link', { name: 'Watch a question' }).click();
    await calm.waitForTimeout(2000);
    await step(calm, 'Step 1 of 5');
    await expect(calm.getByRole('button', { name: 'Play', exact: true })).toBeVisible();
    await calm.close();
  });

  test('the answer of the replay is the recorded one', async ({ page }) => {
    const recorded: Reply = JSON.parse(readFileSync('public/recordings/aapl-net-sales-fy2025.json', 'utf8'));
    await page.goto('');
    await page.locator('#watch').scrollIntoViewIfNeeded();
    const next = page.getByRole('button', { name: 'Next step' });
    for (let i = 2; i <= 5; i += 1) { await next.click(); await step(page, `Step ${i} of 5`); }
    const value = await page.locator('.for-wide [data-token="value"]').textContent();
    expect(recorded.response.text).toContain(value!);
  });

  test('no line says that the figures are test data', async ({ page }) => {
    await page.goto('');
    await expect(page.locator('[data-test-data]')).toHaveCount(0);
  });
});

test('home, the list of flows and the map lead to every flow', async ({ page }) => {
  expect(FLOWS).toEqual(['agent', 'as-of', 'checking', 'chunking', 'graph', 'ingestion', 'numbers', 'router', 'text'].map((flow) => `flows/${flow}/`));
  for (const path of ['', 'flows/', 'map/']) {
    await page.goto(path);
    for (const flow of FLOWS) expect(await page.locator(`main a[href$="/${flow}"]`).count(), `${path || 'home'} to ${flow}`).toBeGreaterThan(0);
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
      await page.goto(path, { waitUntil: 'networkidle' });
      const inside = PLAYERS_INSIDE[path];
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
        }, { where: `${path || 'home'} step ${i}` });
        // The page follows just after the step is drawn, so it gets a moment.
        await expect.poll(async () => (await look()).length, { timeout: 1500 }).toBe(0).catch(() => {});
        problems.push(...await look());
      }
    }
    expect(problems).toEqual([]);
    await page.close();
  });
}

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
