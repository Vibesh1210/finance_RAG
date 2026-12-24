import preact from '@astrojs/preact';
import { defineConfig } from 'astro/config';
import { BASE, ORIGIN } from './site.config';

export default defineConfig({
  site: ORIGIN,
  base: BASE,
  output: 'static',
  trailingSlash: 'always',
  integrations: [preact()],
  devToolbar: { enabled: false },
  server: { port: 4321, host: '127.0.0.1' },
});
