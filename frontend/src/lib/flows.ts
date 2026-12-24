/**
 * The list of flows that exist. The index page and the links read it. To add a flow, add its
 * scene to src/scenes, an entry here, and a page in src/pages/flows. See docs/design_notes.md.
 */
import { numbersFlow } from '../scenes/numbers';
import { story, terms } from './data';
import { longDate } from './links';
import { checkScene, resolveScene, type Panel, type Scene } from './scene';
import { numbersItemsSchema, type Story } from './schemas';

export type Flow = { slug: string; title: string; claim: string; scene: Scene; panels: Record<string, Panel>; story: Story; recordedOn: string | null };

type Built = { scene: Scene; panels: Record<string, Panel>; values: Story['values'] };

/** Checks a scene against its story and fills in the values. A mistake stops the build. */
function flow(slug: string, title: string, claim: string, from: Story, { scene, panels, values }: Built): Flow {
  checkScene(scene, panels, values);
  return { slug, title, claim, scene: resolveScene(scene, values), panels, story: from, recordedOn: from.recorded_at && longDate(from.recorded_at) };
}

const numbers = story('numbers');

export const flows: Flow[] = [
  flow(
    'numbers',
    'How an exact figure is found',
    'A question about a reported number is answered by lookups in tables. No model takes part.',
    numbers,
    numbersFlow(numbers, numbersItemsSchema.parse(numbers.items)),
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
