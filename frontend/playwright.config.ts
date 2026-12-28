import { defineConfig } from '@playwright/test';
import { BASE } from './site.config';

/** Another port lets two runs work at the same time. A run uses this port and the ones 100 and 200 above it, so choose for example 4722. */
const PORT = Number(process.env.SITE_PORT ?? 4322);
/** Live mode needs a development server of its own, and the tests start a fake API behind it. */
export const LIVE_PORT = Number(process.env.LIVE_PORT ?? PORT + 100);
export const FAKE_API_PORT = Number(process.env.FAKE_API_PORT ?? PORT + 200);

/** One worker on purpose: the laptop has 8 GB of memory. */
export default defineConfig({
  testDir: './tests',
  testIgnore: '**/shots/**',
  fullyParallel: false,
  workers: 1,
  // Some checks walk through every step of every flow. GitHub's machines are slower and get more time.
  timeout: process.env.CI ? 600_000 : 240_000,
  // On GitHub a failed test is also shown on the page of the pull request.
  reporter: process.env.CI ? [['list'], ['github']] : 'list',
  use: {
    baseURL: `http://127.0.0.1:${PORT}${BASE}`,
    // The installed Chrome, so that no browser has to be downloaded.
    channel: process.env.PLAYWRIGHT_CHANNEL ?? 'chrome',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
  webServer: [{
    // Serves dist/. Run `npm run build` first; `npm run verify` does both.
    // --ignore-lock keeps Astro in the foreground, also when an AI agent runs the tests.
    command: `npm run preview -- --port ${PORT} --ignore-lock`,
    url: `http://127.0.0.1:${PORT}${BASE}`,
    reuseExistingServer: false,
    timeout: 60_000,
  }, {
    command: `npm run live -- --port ${LIVE_PORT} --ignore-lock`,
    // A cache folder of its own, so that this server does not disturb `npm run dev` or a second test run.
    env: { RAG_API_URL: `http://127.0.0.1:${FAKE_API_PORT}`, VITE_CACHE_DIR: `node_modules/.vite-${LIVE_PORT}` },
    url: `http://127.0.0.1:${LIVE_PORT}${BASE}`,
    reuseExistingServer: false,
    timeout: 60_000,
  }],
});
