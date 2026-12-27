/**
 * Turns future.json into what the Future page shows. All words of a card come from the data;
 * this file only names the six fields, finds the box on the map, and builds the link to a source.
 */
import { repositoryFile } from './links';
import type { Lane, NodeId } from './scene';

type Quoted = { text: string; source: string };
type FieldKey = 'one_breath' | 'today' | 'next' | 'why_not_yet' | 'brings_it_in' | 'room_left';
export type FutureData = {
  groups: { id: string; title: string }[];
  cards: ({ id: string; group: string; title: string; part?: string | null } & Record<FieldKey, Quoted>)[];
};

/** The one repeated form of a card (plan 2.7), in the order in which it is spoken. */
export const FIELDS: { key: FieldKey; label: string }[] = [
  { key: 'one_breath', label: 'Say it in one breath' },
  { key: 'today', label: 'Today' },
  { key: 'next', label: 'Next' },
  { key: 'why_not_yet', label: 'Why not yet' },
  { key: 'brings_it_in', label: 'What would bring it in' },
  { key: 'room_left', label: 'The room already left' },
];

/** The names of the HLD drawing, and the box of the system map that each one is. */
const BOX_OF: Record<string, NodeId> = {
  'WAYS IN': 'ways-in',
  CONFIGURATION: 'configuration',
  ROUTER: 'router',
  'TRACE WRITER': 'trace',
  'NUMBERS LANE': 'numbers',
  'AGENT LANE': 'agent',
  'GRAPH LANE': 'graph',
  'TEXT LANE': 'text',
  'MODEL GATEWAY': 'gateway',
  'PostgreSQL 16 + pgvector': 'database',
};

export type Source = { label: string; href: string };
export type FutureField = { key: FieldKey; label: string; text: string; source?: Source };
export type FutureCard = {
  id: string;
  title: string;
  group: string;
  groupTitle: string;
  /** The box it plugs into. Missing if the card belongs to no box of the map. */
  box?: { id: NodeId; name: string; lane?: Lane };
  /** The data says that today's design has no room for it. */
  noRoom: boolean;
  fields: FutureField[];
};

/** "docs/hld.md#211-gaps" → 21.1. The sections of the HLD run from 1 to 24, so two digits are read as one section if they can be. */
function sectionOf(anchor: string): string {
  const digits = /^\d+/.exec(anchor)?.[0];
  if (!digits) return '';
  const chapter = digits.slice(0, Number(digits.slice(0, 2)) <= 24 ? 2 : 1);
  const rest = digits.slice(chapter.length);
  return ` ${chapter}${rest && `.${rest}`}`;
}

export function sourceOf(source: string): Source {
  const [path = '', anchor = ''] = source.split('#');
  const name = path.split('/').at(-1)!.replace('.md', '');
  const label = path === 'docs/hld.md' ? `High-level design${sectionOf(anchor)}`
    : path.startsWith('docs/lld/') ? `Low-level design: ${name.replaceAll('_', ' ').replace('api and mcp', 'API and MCP')}`
    : path.startsWith('docs/adr/') ? `Decision ${name.split('-').slice(0, 2).join('-')}`
    : path === 'docs/status.md' ? 'Status page'
    : path.startsWith('docs/plans/') ? `Plan ${name.split('_')[0]}`
    : path.endsWith('showcase_site_plan.md') ? `Website plan${sectionOf(anchor)}`
    : name;
  return { label, href: repositoryFile(source) };
}

export function futureCards(data: FutureData, nodes: { id: NodeId; name: string; lane?: Lane }[]): FutureCard[] {
  return data.cards.map((card) => {
    const id = card.part ? BOX_OF[card.part] : undefined;
    const node = nodes.find((entry) => entry.id === id);
    if (card.part && !node) throw new Error(`future.json, card "${card.id}": the map has no box for "${card.part}"`);
    const group = data.groups.find((entry) => entry.id === card.group);
    if (!group) throw new Error(`future.json, card "${card.id}": unknown group "${card.group}"`);
    return {
      id: card.id,
      title: card.title,
      group: card.group,
      groupTitle: group.title,
      box: node && { id: node.id, name: node.name, lane: node.lane },
      noRoom: /^none\b/i.test(card.room_left?.text ?? ''),
      fields: FIELDS.map(({ key, label }) => {
        const field: Quoted | undefined = card[key];
        return { key, label, text: field?.text || 'Not written yet.', source: field?.source ? sourceOf(field.source) : undefined };
      }),
    };
  });
}

/** In words, where a card stands on the map. */
export const placeOf = ({ box, noRoom }: Pick<FutureCard, 'box' | 'noRoom'>) =>
  !box ? 'Belongs to no box of the map' : noRoom ? `No room in today's design. Would change: ${box.name}` : `Plugs into: ${box.name}`;

const MAX_WORDS = 40;
const wordsOf = (text: string) => text.split(/\s+/).length;
/** What stands in every note besides the two texts of the card. */
export const WHY = 'Why not yet:';
export const NO_ROOM = "No room in today's design.";

/**
 * The note of an outline: what the part is, and why it waits. Only whole sentences are taken, so none loses
 * its condition. If they do not all fit, the first ones stand here and the card has the rest.
 */
export function noteOf(card: FutureCard): { what: string; why: string } {
  const text = (key: FieldKey) => card.fields.find((field) => field.key === key)!.text;
  const what = text('one_breath');
  const sentences = text('why_not_yet').split(/(?<=[.!?])\s+/);
  const free = MAX_WORDS - wordsOf(`${what} ${WHY}`) - (card.noRoom ? wordsOf(NO_ROOM) : 0);
  while (sentences.length && wordsOf(sentences.join(' ')) > free) sentences.pop();
  if (!sentences.length) throw new Error(`future.json, card "${card.id}": "${what}" leaves no room in a note of ${MAX_WORDS} words for the reason`);
  return { what, why: sentences.join(' ') };
}

/** Reads "About 1.8 million" or "About 7 GB" as a number, to draw two amounts to scale. */
export function amount(text: string): number {
  const number = Number(/[\d.,]+/.exec(text)?.[0].replaceAll(',', ''));
  const unit = /million/.test(text) ? 1e6 : /\bGB\b/.test(text) ? 1e3 : 1;
  if (!(number > 0)) throw new Error(`future.json, scale: no amount in "${text}"`);
  return number * unit;
}
