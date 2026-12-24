/** Checks of every page: links, typed figures, weight, widths, labels, accessibility, no JavaScript. */
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { BASE } from '../site.config';
import { DIST, filesIn, FLOWS, PAGES, size } from './pages';

const SCHEMES = ['light', 'dark'] as const;
const WIDTHS = [360, 390, 768, 1440];
const KB = 1024;

test('internal links, anchors and step links lead somewhere', async ({ page, baseURL }) => {
  const origin = new URL(baseURL!).origin;
  const anchors = new Map<string, { ids: string[]; steps: number }>();
  const links: { from: string; href: string }[] = [];
  for (const path of PAGES) {
    await page.goto(path);
    anchors.set(BASE + path, await page.evaluate(() => ({
      ids: [...document.querySelectorAll('[id]')].map((element) => element.id),
      steps: document.querySelectorAll('.player-list li').length,
    })));
    const hrefs = await page.$$eval('a[href], link[href]', (all) => all.map((element) => element.getAttribute('href')!));
    links.push(...hrefs.map((href) => ({ from: BASE + path, href })));
  }
  const broken: string[] = [];
  for (const { from, href } of links) {
    const url = new URL(href, origin + from);
    const say = (why: string) => broken.push(`${from}: ${href}: ${why}`);
    if (url.origin !== origin) {
      if (url.protocol !== 'https:') say('an outside link must use https');
      continue; // the form is checked, the address is never called
    }
    if (!url.pathname.startsWith(BASE)) { say('the base path is missing'); continue; }
    const local = join(DIST, url.pathname.slice(BASE.length));
    if (!existsSync(url.pathname.endsWith('/') ? join(local, 'index.html') : local)) { say('no such file'); continue; }
    const target = anchors.get(url.pathname);
    if (url.hash && !target?.ids.includes(url.hash.slice(1))) say('no such anchor');
    const step = url.searchParams.get('step');
    if (step !== null && !(Number(step) >= 1 && Number(step) <= (target?.steps ?? 0))) say('no such step');
  }
  expect(broken).toEqual([]);
});

test('no figure is typed into page text', async ({ page }) => {
  /** Reviewed exceptions. Add a line only for a digit that is not a figure. */
  const ALLOWED: RegExp[] = [];
  const typed: string[] = [];
  for (const path of PAGES) {
    await page.goto(path);
    const texts = await page.evaluate(() => {
      const found: string[] = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const parent = walker.currentNode.parentElement!;
        // data-fact: read from the export. data-story: filled from a story, checked by checkScene().
        if (!parent.closest('[data-fact], [data-story], script, style') && /\d/.test(walker.currentNode.textContent!)) found.push(walker.currentNode.textContent!.trim());
      }
      return found;
    });
    typed.push(...texts.filter((text) => !ALLOWED.some((pattern) => pattern.test(text))).map((text) => `${path}: ${text}`));
  }
  expect(typed).toEqual([]);
});

test('weight: 70 KB of script, 300 KB for the first view, 5 MB in all', async ({ browser, baseURL }) => {
  for (const path of PAGES) {
    // A new context for each page: a first visit, with nothing in the cache.
    const page = await browser.newPage({ baseURL });
    let script = 0;
    let all = 0;
    const bodies: Promise<void>[] = [];
    const count = (response: import('@playwright/test').Response) => {
      if (response.status() >= 300) return; // a redirect has no body
      bodies.push(response.body().then((body) => {
        const isFont = response.url().endsWith('.woff2');
        const weight = isFont ? body.length : gzipSync(body).length;
        all += weight;
        if (response.request().resourceType() === 'script') script += weight;
      }));
    };
    page.on('response', count);
    await page.goto(path, { waitUntil: 'networkidle' });
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight)); // islands that load when seen
    await page.waitForLoadState('networkidle');
    await Promise.all(bodies);
    await page.close();
    console.log(`    ${path || '(home)'}: script ${(script / KB).toFixed(1)} KB, first view ${(all / KB).toFixed(1)} KB`);
    expect(script, `${path}: script`).toBeLessThanOrEqual(70 * KB);
    expect(all, `${path}: first view`).toBeLessThanOrEqual(300 * KB);
  }
  const whole = filesIn(DIST).reduce((sum, file) => sum + size(file), 0);
  console.log(`    whole site: ${(whole / KB).toFixed(0)} KB`);
  expect(whole).toBeLessThanOrEqual(5 * KB * KB);
});

test('every page is complete without any outside address, and the console stays quiet', async ({ page, baseURL }) => {
  const outside: string[] = [];
  const errors: string[] = [];
  await page.route('**/*', (route) => {
    const url = route.request().url();
    if (url.startsWith(new URL(baseURL!).origin) || url.startsWith('data:')) return route.continue();
    outside.push(url);
    return route.abort();
  });
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });
  page.on('pageerror', (error) => errors.push(error.message));
  for (const path of PAGES) {
    await page.goto(path, { waitUntil: 'networkidle' });
    await expect(page.locator('h1')).toBeVisible();
  }
  expect(outside).toEqual([]);
  expect(errors).toEqual([]);
});

/** Problems of the pictures on a page: sideways scroll, small labels, labels outside their box, chips that overlap. */
const lookFor = (page: Page) => page.evaluate(() => {
  const problems: string[] = [];
  const root = document.documentElement;
  if (root.scrollWidth > root.clientWidth) problems.push(`scrolls sideways: ${root.scrollWidth} > ${root.clientWidth}`);
  const seen = (element: Element) => (element as HTMLElement).checkVisibility({ checkOpacity: true, checkVisibilityCSS: true } as CheckVisibilityOptions);
  const inside = (a: DOMRect, b: DOMRect, slack: number) => a.left >= b.left - slack && a.right <= b.right + slack && a.top >= b.top - slack && a.bottom <= b.bottom + slack;
  const cross = (a: DOMRect, b: DOMRect) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
  for (const svg of document.querySelectorAll<SVGSVGElement>('svg.scene')) {
    if (!seen(svg)) continue;
    const texts = [...svg.querySelectorAll<SVGTextElement>('text')].filter(seen);
    for (const text of texts) {
      const shown = parseFloat(getComputedStyle(text).fontSize) * text.getScreenCTM()!.a;
      if (shown < 11.95) problems.push(`"${text.textContent}" is shown at ${shown.toFixed(1)} px`);
      const frame = text.closest('.node, .token')!.querySelector('.shape, .chip')!.getBoundingClientRect();
      if (!inside(text.getBoundingClientRect(), frame, 1)) problems.push(`"${text.textContent}" leaves its box`);
    }
    // A lens is an empty frame that lies around another chip on purpose.
    const chips = [...svg.querySelectorAll('.token:not(.lens)')].filter(seen).map((token) => ({ name: token.textContent, box: token.querySelector('.chip')!.getBoundingClientRect() }));
    chips.forEach((chip, i) => {
      for (const other of chips.slice(i + 1)) if (cross(chip.box, other.box)) problems.push(`"${chip.name}" covers "${other.name}"`);
      for (const text of texts) if (!text.closest('.token') && cross(chip.box, text.getBoundingClientRect())) problems.push(`"${chip.name}" covers the text "${text.textContent}"`);
    });
  }
  return problems;
});

for (const width of WIDTHS) {
  test(`${width} px: no sideways scroll, readable labels, nothing overlaps`, async ({ browser, baseURL }) => {
    const problems: string[] = [];
    for (const colorScheme of SCHEMES) {
      const page = await browser.newPage({ baseURL, colorScheme, reducedMotion: 'reduce', viewport: { width, height: 844 } });
      for (const path of PAGES) {
        await page.goto(path, { waitUntil: 'load' });
        await page.evaluate(() => document.fonts.ready);
        problems.push(...(await lookFor(page)).map((problem) => `${path} ${colorScheme}: ${problem}`));
        if (!FLOWS.includes(path)) continue;
        const steps = await page.locator('.player-list li').count();
        for (let step = 1; step <= steps; step += 1) {
          await page.goto(`${path}?step=${step}`);
          await expect(page.locator('.player-step')).toContainText(`Step ${step} of ${steps}`);
          problems.push(...(await lookFor(page)).map((problem) => `${path} step ${step} ${colorScheme}: ${problem}`));
        }
      }
      await page.close();
    }
    expect(problems).toEqual([]);
  });
}

test('axe finds no serious problem', async ({ browser, baseURL }) => {
  const serious: string[] = [];
  for (const colorScheme of SCHEMES) {
    const context = await browser.newContext({ baseURL, colorScheme, reducedMotion: 'reduce' });
    const page = await context.newPage();
    const scan = async (where: string) => {
      const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']).analyze();
      for (const { id, impact, nodes } of violations) {
        const line = `${where} ${colorScheme}: ${id} (${impact}): ${nodes.map((node) => node.target.join(' ')).join(', ')}`;
        if (impact === 'serious' || impact === 'critical') serious.push(line);
        else console.log(`    note: ${line}`);
      }
    };
    for (const path of PAGES) {
      await page.goto(path, { waitUntil: 'networkidle' });
      await scan(path || '(home)');
    }
    await page.goto('map/', { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: 'Numbers lane' }).click();
    await scan('map/ with a panel');
    for (const path of FLOWS) {
      const steps = (await page.goto(path), await page.locator('.player-list li').count());
      await page.goto(`${path}?step=${steps}`, { waitUntil: 'networkidle' });
      await scan(`${path} last step`);
    }
    await context.close();
  }
  expect(serious).toEqual([]);
});

test('without JavaScript every flow shows a still picture and its steps, and the map its words', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await context.newPage();
  for (const path of FLOWS) {
    await page.goto(path);
    await expect(page.locator('.player svg.scene[data-shape="wide"]')).toBeVisible();
    expect(await page.locator('.player-list li').count()).toBeGreaterThan(1);
    for (const step of await page.locator('.player-list li').all()) await expect(step).toBeVisible();
    await expect(page.locator('.player-controls')).toBeHidden();
  }
  for (const path of ['', 'map/']) {
    await page.goto(path);
    await expect(page.locator('.map svg.scene[data-shape="wide"]')).toBeVisible();
    await expect(page.locator('.map-button').first()).toBeHidden();
  }
  await expect(page.locator('.map-words')).toBeVisible();
  await context.close();
});
