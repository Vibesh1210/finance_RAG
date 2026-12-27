/**
 * The list of flows that exist. The index page and the links read it. To add a flow, add its
 * scene to src/scenes, an entry here, and a page in src/pages/flows. See docs/design_notes.md.
 */
import { agentFlow } from '../scenes/agent';
import { asOfFlow } from '../scenes/as-of';
import { chunkingFlow } from '../scenes/chunking';
import { graphFlow } from '../scenes/graph';
import { ingestionFlow } from '../scenes/ingestion';
import { numbersFlow } from '../scenes/numbers';
import { routerFlow } from '../scenes/router';
import { checkingFlow } from '../scenes/checking';
import { checkingItemsSchema } from '../scenes/checking-items';
import { textFlow } from '../scenes/text';
import { textFlowItemsSchema, textRecording, versionsSchema } from '../scenes/text-items';
import { dataFile, recording, story, terms } from './data';
import { longDate } from './links';
import { checkScene, resolveScene, type Panel, type Scene } from './scene';
import {
  agentItemsSchema, asOfItemsSchema, chunkingItemsSchema, corpusSchema, graphItemsSchema, ingestionItemsSchema, numbersItemsSchema,
  recordedInputsSchema, routerItemsSchema, type Story,
} from './schemas';

export type Flow = {
  slug: string; title: string;
  /** One short line for the list of flows. */
  short: string;
  /** One or two sentences: the lead of the page, and the note in the list. */
  claim: string; scene: Scene; panels: Record<string, Panel>; story: Story; recordedOn: string | null;
  /** The step shown as the still picture of the flow, counted from 0. */
  still?: number;
};

type Built = { scene: Scene; panels: Record<string, Panel>; values: Story['values'] };

/** Checks a scene against its story and fills in the values. A mistake stops the build. */
function flow(slug: string, title: string, short: string, claim: string, from: Story, { scene, panels, values }: Built, still?: number): Flow {
  checkScene(scene, panels, values);
  return { slug, title, short, claim, scene: resolveScene(scene, values), panels, story: from, recordedOn: from.recorded_at && longDate(from.recorded_at), still };
}

const ingestion = story('ingestion');
const chunking = story('chunking');
const router = story('router');
const numbers = story('numbers');
const numbersItems = numbersItemsSchema.parse(numbers.items);
const [cashFlow] = recordedInputsSchema.parse(recording('aapl-cash-q3').response.trace).numbers[0]!.result.inputs;
/** Real rows that do not fit the question, so that the picture can show what a lookup leaves out. */
const otherRows = {
  years: corpusSchema.parse(dataFile('corpus')).companies.find((company) => company.ticker === numbersItems.calendar.ticker)!.fiscal_years,
  otherTag: { name: cashFlow!.metric_key.replaceAll('_', ' '), value: Number(cashFlow!.value), until: cashFlow!.period_end },
};
const agent = story('agent');
const graph = story('graph');
const asOf = story('as-of');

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
    'ingestion',
    'How a filing becomes facts and text',
    'Numbers go one way, sentences another.',
    'One annual report is downloaded once. Its tagged numbers go one way, its sentences go another.',
    ingestion,
    ingestionFlow(ingestion, ingestionItemsSchema.parse(ingestion.items)),
  ),
  flow(
    'chunking',
    'How a section becomes searchable',
    'Cut into pieces that repeat their edges.',
    'A long text is cut into pieces that repeat their edges. A model turns each piece into a list of numbers.',
    chunking,
    chunkingFlow(chunking, chunkingItemsSchema.parse(chunking.items)),
    2,
  ),
  flow(
    'router',
    'How a question finds its way',
    'The first test that fits decides.',
    'Every question falls through the same tests, in the same order. The first test that fits decides.',
    router,
    routerFlow(router, routerItemsSchema.parse(router.items)),
  ),
  flow(
    'numbers',
    'How an exact figure is found',
    'Lookups in tables, and no model.',
    'A question about a reported number is answered by lookups in tables. No model takes part.',
    numbers,
    numbersFlow(numbers, numbersItems, otherRows),
  ),
  flow(
    'text',
    'How the right passages are found',
    'Two searches become one list.',
    'A question about words is answered from filing text: two searches, one list, a second reading, then a checked draft.',
    text,
    textParts,
    7,
  ),
  flow(
    'checking',
    'Why a draft is not an answer',
    'Code compares every figure with its source.',
    'Code compares every citation and every figure of a draft with its source. A draft that fails twice is thrown away.',
    checking,
    checkingFlow(checking, checkingItemsSchema.parse(checking.items)),
    5,
  ),
  flow(
    'as-of',
    'How an answer stays free of hindsight',
    'Only what was public on the date counts.',
    'Every figure and every passage has two dates: what it is about, and when it became public.',
    asOf,
    asOfFlow(asOf, asOfItemsSchema.parse(asOf.items)),
  ),
  flow(
    'agent',
    'How an agent is kept on a short lead',
    'A model plans. Code does the rest.',
    'A question with several steps is planned by a language model. Code does everything that must be right.',
    agent,
    agentFlow(agent, agentItemsSchema.parse(agent.items)),
  ),
  flow(
    'graph',
    'How a link between companies is proved',
    'Every link carries its sentence.',
    'Who supplies whom, and who competes with whom, is answered from stored links. Each link carries its sentence.',
    graph,
    graphFlow(graph, graphItemsSchema.parse(graph.items)),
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
