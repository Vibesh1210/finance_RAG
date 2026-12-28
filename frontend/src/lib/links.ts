import { BASE, REPOSITORY } from '../../site.config';

/** An internal link with the base path: page('/map/') → /finance_RAG/map/ */
export const page = (path: string) => BASE + path.replace(/^\//, '');

/** A link to a file of the repository on GitHub, for "Where this comes from". */
export const repositoryFile = (path: string) => `${REPOSITORY}/blob/main/${path}`;

const day = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
const shortDay = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });

/** 2025-09-27 → 27 September 2025 */
export const longDate = (iso: string) => day.format(new Date(iso));
/** 2025-09-27 → 27 Sep 2025 */
export const shortDate = (iso: string) => shortDay.format(new Date(iso)).replace('Sept', 'Sep');
