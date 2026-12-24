/**
 * The list of flows that exist. The index page and the links read it. To add a flow, add its
 * scene to src/scenes, an entry here, and a page in src/pages/flows. See docs/design_notes.md.
 */
import { numbersFlow } from '../scenes/numbers';
import { checkingFlow } from '../scenes/checking';
import { checkingItemsSchema } from '../scenes/checking-items';
import { textFlow } from '../scenes/text';
import { textFlowItemsSchema, textRecording, versionsSchema } from '../scenes/text-items';
import { dataFile, story, terms } from './data';
import { longDate } from './links';
import { checkScene, resolveScene, type Panel, type Scene } from './scene';
import { numbersItemsSchema, type Story } from './schemas';

export type Flow = { slug: string; title: string; claim: string; scene: Scene; panels: Record<string, Panel>; story: Story; recordedOn: string | null; /** The step shown as the still picture of the flow, counted from 0. */ still?: number };

type Built = { scene: Scene; panels: Record<string, Panel>; values: Story['values'] };

/** Checks a scene against its story and fills in the values. A mistake stops the build. */
function flow(slug: string, title: string, claim: string, from: Story, { scene, panels, values }: Built): Flow {
  checkScene(scene, panels, values);
  return { slug, title, claim, scene: resolveScene(scene, values), panels, story: from, recordedOn: from.recorded_at && longDate(from.recorded_at) };
}

const numbers = story('numbers');

const text = story('text');
const textItems = textFlowItemsSchema.parse(text.items);
const textParts = textFlow(text, {
  items: textItems,
  written: textRecording(dataFile(`recordings/${textItems.written.recording}`)),
  withoutLlm: textRecording(dataFile('recordings/aapl-risks')),
  versions: versionsSchema.parse(dataFile('configurations')).configurations,
});
checkScene(textParts.offScene, textParts.panels, textParts.values);
/** The last step of the text flow when no LLM is used. */
export const textOffStep = resolveScene(textParts.offScene, textParts.values).steps.at(-1)!;

const checking = story('checking');

export const flows: Flow[] = [
  flow(
    'numbers',
    'How an exact figure is found',
    'A question about a reported number is answered by lookups in tables. No model takes part.',
    numbers,
    numbersFlow(numbers, numbersItemsSchema.parse(numbers.items)),
  ),
  {
    ...flow(
      'text',
      'How the right passages are found',
      'A question about words is answered from filing text: two searches, one list, a second reading, then a checked draft.',
      text,
      textParts,
    ),
    still: 7,
  },
  flow(
    'checking',
    'Why a draft is not an answer',
    'Code compares every citation and every figure of a draft with its source. A draft that fails twice is thrown away.',
    checking,
    checkingFlow(checking, checkingItemsSchema.parse(checking.items)),
  ),
];

export function flowBySlug(slug: string): Flow {
  const found = flows.find((entry) => entry.slug === slug);
  if (!found) throw new Error(`There is no flow "${slug}"`);
  return found;
}

/** The glossary entries that the steps of a flow point to, for the player. */
export function termsOf(scene: Scene): Record<string, { term: string; meaning: string }> {
  const wanted = scene.steps.flatMap((step) => (step.term ? [step.term] : []));
  return Object.fromEntries(wanted.map((id) => {
    const entry = terms.get(id);
    if (!entry) throw new Error(`Scene "${scene.id}": the glossary has no term "${id}"`);
    return [id, { term: entry.term, meaning: entry.meaning }];
  }));
}
