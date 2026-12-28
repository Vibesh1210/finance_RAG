/** The player and the map in use: keyboard, links, playing, reduced motion, theme. */
import { expect, test, type Page } from '@playwright/test';

const FLOW = 'flows/numbers/';
const LAST = 9;
const at = (page: Page, step: number) => expect(page.locator('.player-step')).toContainText(`Step ${step} of ${LAST}`);
const moving = (page: Page) => page.evaluate(() => document.getAnimations().filter((animation) => animation.playState === 'running').length);

test('keyboard only: tab to the controls and go through the flow', async ({ page }) => {
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  const next = page.getByRole('button', { name: 'Next step' });
  for (let i = 0; i < 30 && !(await next.evaluate((button) => button === document.activeElement)); i += 1) await page.keyboard.press('Tab');
  await expect(next).toBeFocused();
  for (let step = 2; step <= LAST; step += 1) {
    await page.keyboard.press(step % 2 ? 'Enter' : 'ArrowRight');
    await at(page, step);
  }
  expect(new URL(page.url()).searchParams.get('step')).toBe(String(LAST));
  await page.keyboard.press('ArrowRight');
  await at(page, LAST);
  await page.keyboard.press('ArrowLeft');
  await at(page, LAST - 1);
  await page.keyboard.press('l');
  await expect(page.getByRole('button', { name: 'Hide labels' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('.for-wide .node .name').first()).toBeHidden();
  await page.keyboard.press('r');
  await at(page, 1);
  await expect(page.getByRole('button', { name: 'Pause' })).toBeVisible();
  await next.evaluate((button) => button.blur());
  await page.locator('.player').focus();
  await page.keyboard.press('Space');
  await expect(page.getByRole('button', { name: 'Play', exact: true })).toBeVisible();
});

test('a step can be linked, and the step list leads to it', async ({ page }) => {
  await page.goto(`${FLOW}?step=5`);
  await at(page, 5);
  await page.getByText('All steps in words').click();
  await page.locator('.player-list a').nth(2).click();
  await at(page, 3);
  expect(new URL(page.url()).searchParams.get('step')).toBe('3');
  await page.goto(`${FLOW}?step=99`);
  await at(page, 1);
});

test('it plays to the end, stops there, and can be replayed', async ({ page }) => {
  await page.clock.install();
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  await page.clock.runFor(500);
  await page.getByRole('button', { name: 'Play', exact: true }).click();
  const seen = new Set<string>();
  for (let i = 0; i < 90; i += 1) {
    await page.clock.runFor(1000);
    seen.add(await page.locator('.player-step p').first().innerText());
  }
  expect([...seen]).toEqual(Array.from({ length: LAST }, (_, i) => `Step ${i + 1} of ${LAST}`));
  await page.getByRole('button', { name: 'Play again' }).click();
  await at(page, 1);
});

test('stepping back and forth quickly always ends in the complete picture', async ({ page }) => {
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  await page.locator('.player').focus();
  const places = () => page.locator('.for-wide .token').evaluateAll((all) => all.map((token) => `${token.getAttribute('data-token')} ${getComputedStyle(token).transform} ${token.textContent}`));
  await page.goto(`${FLOW}?step=5`, { waitUntil: 'networkidle' });
  const expected = await places();
  await page.locator('.player').focus();
  for (const key of ['ArrowRight', 'ArrowLeft', 'ArrowLeft', 'ArrowLeft', 'ArrowRight', 'ArrowRight']) await page.keyboard.press(key);
  await at(page, 5);
  await expect.poll(() => moving(page)).toBe(0);
  expect((await places()).sort()).toEqual(expected.sort());
});

test('nothing plays by itself, and with motion allowed a step does move', async ({ page }) => {
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  await page.waitForTimeout(1500);
  await at(page, 1);
  expect(await moving(page)).toBe(0);
  // Listens for the start: on a busy machine the movement can be over before a look at it.
  const started = page.evaluate(() => new Promise<boolean>((done) => {
    document.addEventListener('transitionrun', (event) => { if ((event.target as Element).closest('.scene')) done(true); });
    document.documentElement.dataset.listening = '';
  }));
  await expect(page.locator('html')).toHaveAttribute('data-listening');
  await page.getByRole('button', { name: 'Next step' }).click();
  expect(await started).toBe(true);
});

test('a token that already stands in its place does not travel again', async ({ page }) => {
  await page.goto(`${FLOW}?step=4`, { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Next step' }).click();
  const travelling = await page.evaluate(() => document.getAnimations()
    .map((animation) => (animation.effect as KeyframeEffect))
    .filter((effect) => effect.getKeyframes().some((frame) => 'transform' in frame))
    .map((effect) => effect.target!.getAttribute('data-token')));
  expect([...new Set(travelling)].sort()).toEqual(['filing', 'value']);
});

test('reduced motion: steps change at once and nothing moves', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL, reducedMotion: 'reduce' });
  await page.goto(FLOW, { waitUntil: 'networkidle' });
  for (let step = 2; step <= LAST; step += 1) {
    await page.getByRole('button', { name: 'Next step' }).click();
    await at(page, step);
    expect(await moving(page)).toBe(0);
  }
  await page.waitForTimeout(1500);
  await at(page, LAST);
  await page.close();
});

test('map: a box opens its panel by keyboard, Escape closes it and returns the focus', async ({ page }) => {
  await page.goto('map/', { waitUntil: 'networkidle' });
  const router = page.getByRole('button', { name: 'Router', exact: true });
  await router.focus();
  await page.keyboard.press('Enter');
  const panel = page.getByRole('dialog', { name: 'Router' });
  await expect(panel).toBeVisible();
  await expect(panel.getByRole('heading', { name: 'Router' })).toBeFocused();
  await expect(router).toHaveAttribute('aria-expanded', 'true');
  await page.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await expect(router).toBeFocused();
});

test('a term explains itself where it stands', async ({ page }) => {
  await page.goto('flows/as-of/?step=4');
  const meaning = page.locator('#step-term-as-of-date');
  await page.locator('[popovertarget="step-term-as-of-date"]').click();
  await expect(meaning).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(meaning).toBeHidden();
});

test('the theme follows the system, can be switched, and is remembered', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, colorScheme: 'dark' });
  const page = await context.newPage();
  const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await page.goto('');
  expect(await background()).toBe('rgb(16, 23, 30)');
  await page.getByRole('button', { name: 'Switch between light and dark' }).click();
  expect(await background()).toBe('rgb(243, 245, 247)');
  await page.goto('map/');
  expect(await background()).toBe('rgb(243, 245, 247)');
  expect(await context.cookies()).toEqual([]);
  await context.close();
});
