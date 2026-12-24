/**
 * What the panel of each map box says. Every box has `does` and a link to the HLD.
 * The router and the numbers lane are filled as examples; the next phase fills the rest by
 * adding `how`, `choice` and `code`. No digits in these texts: figures come from data.
 */
import { page, repositoryFile } from '../lib/links';

export type MapPanel = {
  /** What it is for, in one or two sentences. Also the text version of the map. */
  does: string;
  how?: string[];
  choice?: string;
  code?: string[];
  flow?: { label: string; href: string };
  source: { label: string; href: string };
};

const hld = (section: string, anchor: string) => ({ label: `High-level design, section ${section}`, href: repositoryFile(`docs/hld.md#${anchor}`) });

export const mapPanels: Record<string, MapPanel> = {
  'ways-in': {
    does: 'All ways in lead to one function. It takes a question, an as-of date and the name of a configuration, and returns a status, a text and its sources.',
    source: hld('7', '7-architecture-overview'),
  },
  configuration: {
    does: 'A configuration names one version for each stage, so one technique can be switched on and measured by itself.',
    source: hld('8.9', '89-configuration'),
  },
  router: {
    does: 'It reads the question and picks the lane. It also finds the companies named, which later limits every search to those companies.',
    how: [
      'It uses ordered rules: patterns of words, tried one after the other. The first rule that fits decides.',
      'Questions out of scope are refused first, because refusing is a correct result.',
      'A product such as the iPhone goes to the text lane. The company total would be a right number for the wrong question.',
    ],
    choice: 'Rules, with a model as an option. Rules cost nothing, take no time, and every decision can be read. Their weakness is wording that nobody foresaw.',
    code: ['query/ask.py', 'query/router.py'],
    source: hld('8.2', '82-router'),
  },
  trace: {
    does: 'What happens in every part is written as one line when the answer is ready, also when an error stops the question.',
    source: hld('8.10', '810-tracing'),
  },
  numbers: {
    does: 'It answers a question about a reported figure with the exact figure and its filing. No model takes part at any point.',
    how: [
      'Every word of the question is accounted for. One unknown word is enough to hold back the figure.',
      'The dates of the period come from a calendar table, and the tag comes from a reviewed list.',
      'The newest version of the fact that was public on the as-of date is put into a fixed sentence by code.',
    ],
    choice: 'Fixed lookups instead of a model that writes the database query. A query that is slightly wrong still returns a figure.',
    code: ['query/numbers.py', 'query/metrics.py'],
    flow: { label: 'Watch the numbers lane work', href: page('/flows/numbers/') },
    source: hld('8.3', '83-numbers-lane'),
  },
  agent: {
    does: 'For questions with several steps. An LLM plans, and our code runs the tools, does the sums and checks the answer. It is off by default.',
    source: hld('8.5', '85-agent-lane'),
  },
  graph: {
    does: 'It answers who supplies or competes with whom, with the sentence from the filing as proof. It is off by default.',
    source: hld('8.7', '87-graphrag-example'),
  },
  text: {
    does: 'It answers from the words of the filings in six stages. Each stage can be exchanged without touching the others.',
    source: hld('8.4', '84-text-lane'),
  },
  gateway: {
    does: 'All contact with models goes through this one place. The rest of the code does not know which model answers, or where it runs.',
    source: hld('8.8', '88-model-gateway'),
  },
  database: {
    does: 'It holds everything that is searched. Answering only reads from it, and the as-of date is part of every query.',
    source: hld('10', '10-data-design'),
  },
  loading: {
    does: 'Filings come from the public archive of the SEC and are kept as raw files. From there, tagged figures become facts and text becomes chunks.',
    source: hld('8.12', '812-indexing-pipeline'),
  },
};
