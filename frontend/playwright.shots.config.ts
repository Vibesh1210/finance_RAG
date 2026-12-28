import { defineConfig } from '@playwright/test';
import base from './playwright.config';

/** `npm run shots`: pictures for a person to look at. Not part of `npm run verify`. */
export default defineConfig({ ...base, testDir: './tests/shots', testIgnore: [] });
