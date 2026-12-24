/**
 * How far the answer keys behind a score have been checked (docs/adr/ADR-0032). Three checks, in this
 * order: code, a second AI agent, and a sample read by a person. A score is provisional exactly as long
 * as its question set is not `confirmed`. Every label and every sentence about answer keys comes from here.
 * Used by pages and islands: keep it free of other imports.
 */
export const KEY_STATES = ['draft', 'source_checked', 'agent_checked', 'confirmed'] as const;
export type KeyState = (typeof KEY_STATES)[number];

/** A result row. Older exports know only `answer_keys`. */
export type Keyed = { key_state?: KeyState; answer_keys: 'draft' | 'confirmed' };

export const keyState = (row: Keyed): KeyState => row.key_state ?? row.answer_keys;
export const isProvisional = (row: Keyed) => keyState(row) !== 'confirmed';
/** Without any row nothing is proven, so it counts as provisional. */
export const anyProvisional = (rows: Keyed[]) => rows.length === 0 || rows.some(isProvisional);

/** The site never says that a person confirmed a key: a person reads a sample. */
const IN_WORDS: Record<KeyState, string> = {
  draft: 'The answer keys were written by AI agents and are not checked yet',
  source_checked: 'The answer keys were written by AI agents. Code has compared them with their sources, and no second reader has checked them yet',
  agent_checked: 'The answer keys were written and checked by AI agents, and no person has read a sample yet',
  confirmed: 'The answer keys were written and checked by AI agents, and a person has read a sample',
};
const MIXED = 'The answer keys were written by AI agents, and not all of them have passed their checks yet';

/** One sentence, without its full stop. */
export function keysInWords(rows: Keyed[]): string {
  const states = new Set(rows.map(keyState));
  return states.size > 1 ? MIXED : IN_WORDS[[...states][0] ?? 'draft'];
}
