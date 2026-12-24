/**
 * The settings of the site. Read by Astro, by the pages and by the tests.
 *
 * To switch from the test data to the real export, change DATA_FOLDER to 'src/data'
 * and RECORDINGS_FOLDER to 'public/recordings'. Nothing else has to change.
 */
export const DATA_FOLDER: string = globalThis.process?.env?.SITE_DATA_FOLDER ?? 'src/data'; // the variable is for tests/growth.spec.ts
export const RECORDINGS_FOLDER: string = 'public/recordings';

/** GitHub Pages serves the site below the name of the repository. */
export const BASE = '/finance_RAG/';
export const ORIGIN = 'https://vibesh1210.github.io';

export const SITE_NAME = 'Filings Q&A';
export const REPOSITORY = 'https://github.com/Vibesh1210/finance_RAG';

/**
 * The top navigation, in the order of the plan (section 2). A page is listed once it exists,
 * so a visitor never meets a dead link: set `built` to true in the change that adds the page.
 */
export const NAVIGATION: { label: string; path: string; built: boolean }[] = [
  { label: 'Map', path: '/map/', built: true },
  { label: 'Flows', path: '/flows/', built: true },
  { label: 'Results', path: '/results/', built: true },
  { label: 'Ask', path: '/ask/', built: false },
  { label: 'Decisions', path: '/decisions/', built: true },
  { label: 'Future', path: '/future/', built: false },
  { label: 'Practice', path: '/practice/', built: false },
];
