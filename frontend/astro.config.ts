import preact from '@astrojs/preact';
import { defineConfig } from 'astro/config';
import { fileURLToPath } from 'node:url';
import { BASE, ORIGIN } from './site.config';

/**
 * Live mode of the Ask page (plan 5.6). `npm run live` sets PUBLIC_LIVE=1. RAG_API_URL is read here,
 * by the development server, and nowhere else: the browser only ever sees /api/ on its own address.
 */
const LIVE = process.env.PUBLIC_LIVE === '1';
const API = process.env.RAG_API_URL || 'http://127.0.0.1:8000';

/** Two development servers must not share this folder: one renames files while the other reads them. The browser tests set their own. */
const CACHE = process.env.VITE_CACHE_DIR;

/** Without PUBLIC_LIVE=1 an empty part takes the place of the live one, so no live code is in the bundle. */
const withoutLive = {
  name: 'without-live',
  enforce: 'pre' as const,
  resolveId: (source: string) => (source.endsWith('/ask/live/LiveAsk.tsx') ? fileURLToPath(new URL('./src/components/ask/NoLive.tsx', import.meta.url)) : null),
};

export default defineConfig({
  site: ORIGIN,
  base: BASE,
  output: 'static',
  // Live, the server must also take /api/query, which has no slash at its end.
  trailingSlash: LIVE ? 'ignore' : 'always',
  integrations: [preact()],
  devToolbar: { enabled: false },
  server: { port: 4321, host: '127.0.0.1' },
  vite: LIVE
    ? { ...(CACHE ? { cacheDir: CACHE } : {}), server: { proxy: { '/api/': { target: API, changeOrigin: true, rewrite: (path: string) => path.replace(/^\/api/, '') } } } }
    : { plugins: [withoutLive] },
});
