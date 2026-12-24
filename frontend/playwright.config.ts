import { defineConfig } from '@playwright/test';
import { BASE } from './site.config';

/** Another port lets two copies of the repository run their checks at the same time. */
const PORT = Number(process.env.SITE_PORT ?? 4322);

/** One worker on purpose: the laptop has 8 GB of memory. */
export default defineConfig({
  testDir: './tests',
  testIgnore: '**/shots/**',
  fullyParallel: false,
  workers: 1,
  // Some checks walk through every step of every flow.
  timeout: 240_000,
  reporter: 'list',
  use: {
    baseURL: `http://127.0.0.1:${PORT}${BASE}`,
    // The installed Chrome, so that no browser has to be downloaded.
    channel: process.env.PLAYWRIGHT_CHANNEL ?? 'chrome',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
  webServer: {
    // Serves dist/. Run `npm run build` first; `npm run verify` does both.
    // --ignore-lock keeps Astro in the foreground, also when an AI agent runs the tests.
    command: `npm run preview -- --port ${PORT} --ignore-lock`,
    url: `http://127.0.0.1:${PORT}${BASE}`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
