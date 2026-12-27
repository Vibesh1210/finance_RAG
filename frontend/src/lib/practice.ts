/**
 * What the pages of Practice show, put together at build time: the pictures of all flows, all
 * questions and the pitch texts, with their figures filled in. Never import this from an island.
 */
import { z } from 'zod';
import kept from '../practice/pitches.json';
import { evaluationItemsSchema, evaluationRun } from '../scenes/evaluation-run';
import { systemMap } from '../scenes/system-map';
import { fact, measuredRows, story } from './data';
import { flows } from './flows';
import { keysInWords } from './key-state';
import { page, repositoryFile } from './links';
import { pieces, QUESTIONS, type QuestionGroup } from './questions';
import { redrawPictures } from './redraw';
import { checkScene, resolveScene, type Picture, type Scene } from './scene';

const filled = (text: string) => pieces(text).map((piece) => ('fact' in piece ? fact(piece.fact) : piece.text)).join('');

const evaluation = story('evaluation-run');
const run = evaluationRun(evaluation, evaluationItemsSchema.parse(evaluation.items));
checkScene(run.scene, run.panels, run.values);

export type PracticePicture = {
  id: string;
  title: string;
  remember: string;
  /** The page on which the picture is explained. */
  href: string;
  redraw: string;
  /** The ids under which the redrawn pictures are remembered. */
  pictures: string[];
  /** Missing for the map, which has no steps. */
  next?: string;
  scene: Scene;
  /** The key step, as a still. */
  still: Picture;
};

/** The step that holds most of the picture to remember. Without an entry it is the still of the list of flows. */
// The evaluation run stops before its score: only Results shows scores.
const KEY_STEP: Record<string, string> = {
  ingestion: 'store', chunking: 'overlap', router: 'exact', numbers: 'sentence', checking: 'nothing', agent: 'sum', graph: 'quote', 'evaluation-run': 'compare',
};

function practice(scene: Scene, title: string, path: string, still: number | undefined, anchor = ''): PracticePicture {
  const key = KEY_STEP[scene.id];
  const step = key ? scene.steps.find((entry) => entry.id === key) : scene.steps[still ?? 3];
  if (!step) throw new Error(`Practice: the scene "${scene.id}" has no step "${key}"`);
  return {
    id: scene.id, title, remember: scene.remember, scene, still: step, href: page(path) + anchor,
    redraw: `${page(path)}?practice=redraw${anchor}`, next: `${page(path)}?practice=next${anchor}`,
    pictures: redrawPictures(scene).map((picture) => `${scene.id}/${picture.id}`),
  };
}

export const practicePictures: PracticePicture[] = [
  {
    id: systemMap.id, title: 'The map of the whole system', remember: systemMap.remember, scene: systemMap, still: { active: [], lines: [], tokens: [] },
    href: page('/map/'), redraw: `${page('/map/')}?practice=redraw`, pictures: redrawPictures(systemMap).map((picture) => `${systemMap.id}/${picture.id}`),
  },
  ...flows.map((flow) => practice(flow.scene, flow.title, `/flows/${flow.slug}/`, flow.still)),
  practice(resolveScene(run.scene, run.values), 'One evaluation run', '/results/', undefined, '#run'),
];

const titles: Record<string, string> = { whole: 'The whole system', ...Object.fromEntries(practicePictures.map((picture) => [picture.id, picture.title])) };

export const questionGroups: (QuestionGroup & { href: string })[] = Object.entries(QUESTIONS).map(([id, questions]) => {
  const title = titles[id];
  if (!title) throw new Error(`Practice: the questions "${id}" belong to no flow`);
  return {
    id, title, href: practicePictures.find((picture) => picture.id === id)?.href ?? page('/map/'),
    questions: questions.map((question) => ({ ...question, ask: filled(question.ask), answer: filled(question.answer) })),
  };
});
const ids = questionGroups.flatMap((group) => group.questions.map((question) => question.id));
if (new Set(ids).size !== ids.length) throw new Error('Practice: two questions have the same id');

const text = z.string().min(1);
const pitchesSchema = z.strictObject({
  note: text,
  pitches: z.array(z.strictObject({
    id: text, title: text, when: text, seconds: z.number().int().positive(),
    parts: z.array(z.strictObject({ words: text, text, source: z.string().startsWith('docs/hld.md#') })).min(1),
  })),
});
/** A calm speaker says about this many words in a second. */
const WORDS_PER_SECOND = 2.6;

const checked = pitchesSchema.parse(kept);
const keys = keysInWords(measuredRows());
export type Pitch = { id: string; title: string; when: string; seconds: number; parts: { words: string; text: string; source: string }[] };
export const pitches: Pitch[] = checked.pitches.map((pitch) => {
  const parts = pitch.parts.map((part) => ({ words: filled(part.words), text: filled(part.text).replace('{keys}', keys), source: repositoryFile(part.source) }));
  const count = parts.reduce((sum, part) => sum + part.text.split(/\s+/).length, 0);
  if (count > pitch.seconds * WORDS_PER_SECOND) throw new Error(`Pitch "${pitch.id}" has ${count} words, too many for ${pitch.seconds} seconds`);
  if (pitch.parts.some((part) => /\d/.test(`${part.words} ${part.text}`.replace(/\{[^}]*\}/g, '')))) throw new Error(`Pitch "${pitch.id}": a figure is typed`);
  return { ...pitch, parts };
});
