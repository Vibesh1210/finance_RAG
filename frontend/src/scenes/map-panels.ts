/**
 * What the panel of each map box says, from HLD sections 7, 8 and 11. The same texts stand below
 * the map as "The map in words". No figures in these texts. Names that hold a digit, such as
 * bge-m3 or 10-K, must be on the reviewed list in scripts/numbers-match.ts.
 */
import { page, repositoryFile } from '../lib/links';
import type { NodeId } from '../lib/scene';

export type MapPanel = {
  /** What it is for, in one or two sentences. */
  does: string;
  in?: string;
  out?: string;
  how?: string[];
  /** The technology and the models it uses. */
  uses?: string;
  /** Why it is built this way, in one or two sentences. */
  choice?: string;
  /** The tables of the database box. */
  tables?: { name: string; holds: string }[];
  code?: string[];
  flow?: { label: string; href: string };
  /** Filled by withFlows(): links to the flows that exist. */
  flows?: { label: string; href: string }[];
  source: { label: string; href: string };
};

const hld = (section: string, anchor: string) => ({ label: `High-level design: ${section}`, href: repositoryFile(`docs/hld.md#${anchor}`) });

export const mapPanels: Record<NodeId, MapPanel> = {
  'ways-in': {
    does: 'Every way in leads to one function in our code. A person, a program, another LLM application and the evaluation all ask the same way.',
    in: 'A question, an as-of date and the name of a configuration',
    out: 'A status, a text and its sources',
    how: [
      'The web API checks the request, calls the function and formats the reply. It holds no logic of its own.',
      'The MCP server offers the tools of the agent to other LLM applications.',
      'A refusal is a normal reply and not an error.',
    ],
    uses: 'Python, FastAPI, and MCP, a standard for offering tools to LLM applications',
    choice: 'With one entrance, the API, the evaluation and the tests all run the same code.',
    code: ['query/ask.py', 'serve/'],
    source: hld('API', '81-api'),
  },
  configuration: {
    does: 'A configuration names one version for each stage, so one technique can be switched on and measured by itself.',
    in: 'A name, such as "today" or "with_rerank"',
    out: 'One version for every stage',
    how: [
      'Every configuration names its parent and changes exactly one thing. A test enforces this.',
      'Addresses, limits and keys are kept apart from it, in settings that are never published.',
    ],
    uses: 'One YAML file, kept with the code',
    choice: 'If a score moves, there is one possible cause.',
    code: ['configurations.py', 'settings.py'],
    source: hld('Configuration', '89-configuration'),
  },
  router: {
    does: 'It reads the question and picks the lane. It also finds the companies named, which later limits every search to those companies.',
    in: 'The question and the as-of date',
    out: 'A lane and the companies, or a refusal, or a question back',
    how: [
      'Patterns of words are tried one after the other. The first rule that fits decides.',
      'Questions out of scope are refused first, because refusing is a correct result.',
      'A product such as the iPhone goes to the text lane. The company total would be a right number for the wrong question.',
    ],
    uses: 'Ordered rules in Python. An LLM as router is an option, off by default',
    choice: 'Rules cost nothing, take almost no time, and every decision can be read. Their weakness is wording that nobody foresaw.',
    code: ['query/ask.py', 'query/router.py'],
    source: hld('Router', '82-router'),
  },
  trace: {
    does: 'When an answer is wrong, the trace shows where it went wrong. It is written for every question, also when an error stops it.',
    in: 'What each part did, and how long it took',
    out: 'One line of JSON for each question',
    how: [
      'It holds the lane and the reason, each stage, each exact figure with its lookup, each call to a model and each check.',
      'It also names the configuration, the models and the version of the code. Keys are never recorded.',
    ],
    uses: 'Plain files, one for each day',
    choice: 'Answering logs in to the database with a role that can only read. Writing traces there would break that rule.',
    code: ['trace.py'],
    source: hld('Tracing', '810-tracing'),
  },
  numbers: {
    does: 'It answers a question about a reported figure with the exact figure and its filing. No model takes part at any point.',
    in: 'The question, the companies and the as-of date',
    out: 'The exact figure with its filing, or the reason why there is none',
    how: [
      'Every word of the question is accounted for. One unknown word is enough to hold back the figure.',
      'The dates of the period come from a calendar table, and the tag comes from a reviewed list.',
      'The newest version of the fact that was public on the as-of date is put into a fixed sentence by code.',
    ],
    uses: 'Fixed SQL lookups. No model',
    choice: 'A model that writes its own database query can be slightly wrong and still return a figure. Fixed lookups cannot.',
    code: ['query/numbers.py', 'query/metrics.py'],
    source: hld('Numbers lane', '83-numbers-lane'),
  },
  agent: {
    does: 'It is for questions with several steps, such as growth. An LLM chooses the next step; our code runs it and checks the result. It is off by default.',
    in: 'A question from the router, or from the numbers lane when a calculation is needed',
    out: 'An answer in which every figure names its source, or no answer',
    how: [
      'Its tools look up a figure, a series or a comparison, search the filings, and calculate.',
      'The LLM cannot hand a number to a calculation. It can only name results that a tool returned.',
      'Our code adds the as-of date and refuses an action that names a date itself.',
      'The steps are limited. A draft that fails the check gets one more try, then the lane gives no answer.',
    ],
    uses: 'An LLM that can write JSON. Gemma is preferred, and Gemini was used in the recorded trials',
    choice: 'Our own loop instead of a framework: each check stands where it is needed, and the loop can be tested with scripted replies.',
    code: ['agent/'],
    source: hld('Agent lane', '85-agent-lane'),
  },
  graph: {
    does: 'It answers who supplies whom and who competes with whom, with the sentence from the filing as proof. It is a small example, off by default.',
    in: 'A question about suppliers or competitors',
    out: 'Names, the quoted sentences, and their filings',
    how: [
      'While building, an LLM proposed links between companies. Code kept a link only if its sentence stands in the filing word for word.',
      'While answering, code finds the companies and follows the links. No LLM is used.',
      'Only links that were public on the as-of date are visible.',
    ],
    uses: 'Two PostgreSQL tables. No model when answering',
    choice: 'With so few links, a separate graph database would add work and no benefit.',
    code: ['graph/'],
    source: hld('GraphRAG example', '87-graphrag-example'),
  },
  text: {
    does: 'It answers from the words of the filings in six stages. Each stage can be exchanged without touching the others.',
    in: 'The question, the companies and the as-of date',
    out: 'A checked answer that cites its passages, or the best passages themselves',
    how: [
      'Rewrite can word the question in other ways. It is off by default.',
      'Search looks by meaning and by words, and combines both lists by position.',
      'Rerank reads question and passage together and orders them again. It is off by default.',
      'Context decides which passages the LLM gets to read.',
      'Generate writes from these passages only, and names one after each statement.',
      'Check compares every figure and citation with the passages. A wrong draft is never shown.',
    ],
    uses: 'bge-m3 for search by meaning, bge-reranker-v2-m3 for reranking, an LLM for writing',
    choice: 'An instruction to a model is a request. A check by code is a guarantee, within known limits.',
    code: ['query/stages/'],
    source: hld('Text lane', '84-text-lane'),
  },
  gateway: {
    does: 'All contact with models goes through this one place. The rest of the code does not know which model answers, or where it runs.',
    in: 'A text, a question with passages, or a prompt',
    out: 'A vector, scores, or a written text',
    how: [
      'The settings decide where each model runs: in our own process, or on a server.',
      'Every failure has a type, such as unreachable or too slow. The caller decides what to do.',
      'A text that is too long is an error. It is never cut in silence.',
      'A Gemini key alone never makes Gemini the writer, because texts would leave our machines unnoticed.',
    ],
    uses: 'bge-m3 as embedder and bge-reranker-v2-m3 as reranker, both in our process. The LLM is reached over HTTP: Gemma is preferred but not hosted yet, and Gemini can be selected',
    choice: 'The laptop has too little memory for three models. Behind one door, a model can move to a server without a change elsewhere.',
    code: ['models/'],
    source: hld('Model gateway', '88-model-gateway'),
  },
  database: {
    does: 'It holds everything that is searched. Answering only reads from it, and the as-of date is part of every query.',
    in: 'Fixed queries, each with the as-of date',
    out: 'Only rows that were public by that date',
    how: [
      'Facts are never changed. A correction is a new row that points to the old one.',
      'The database itself refuses an update of a fact.',
    ],
    tables: [
      { name: 'documents', holds: 'One row for each filing, with the moment it became public' },
      { name: 'facts', holds: 'Exact tagged figures, each from one filing' },
      { name: 'fiscal_calendars', holds: 'First and last day of every period of a company' },
      { name: 'metric_mappings', holds: 'Which tag a company uses for a metric' },
      { name: 'chunk tables', holds: 'The filings cut into pieces, with vectors. One table for each way of cutting' },
      { name: 'graph_nodes, graph_links', holds: 'Companies and links, each with its quote and filing' },
    ],
    uses: 'PostgreSQL 16 with pgvector, the extension for vectors',
    choice: 'Facts, dates and vectors must agree with each other. In one database, one query combines closeness, date and company.',
    code: ['store/'],
    source: hld('Data design', '10-data-design'),
  },
  loading: {
    does: 'It fetches the filings once and prepares them. Tagged figures become facts, and text becomes chunks that can be searched.',
    in: 'Annual reports (10-K), quarterly reports (10-Q) and announcements (8-K) from the public archive of the SEC',
    out: 'Facts with tags and dates, and chunks with vectors',
    how: [
      'The raw files stay on disk, so every table can be built again without asking the SEC.',
      'Our client says who it is and stays below the permitted rate.',
      'Text is cut into chunks that overlap a little, so that a sentence at the border is not lost.',
      'The embedder turns each chunk into a vector.',
    ],
    uses: 'Python, SEC EDGAR, and bge-m3 for the vectors',
    choice: 'Figures and text part ways here: code can look up a tagged figure exactly, so no model has to find it in a text.',
    code: ['ingest/'],
    source: hld('Indexing pipeline', '812-indexing-pipeline'),
  },
};

/** Which flows explain a box. A flow is linked as soon as it stands in src/lib/flows.ts. */
const FLOWS_OF: Record<NodeId, string[]> = {
  router: ['router'],
  numbers: ['numbers'],
  agent: ['agent'],
  graph: ['graph'],
  text: ['text', 'checking'],
  database: ['as-of'],
  loading: ['ingestion', 'chunking'],
};

export function withFlows(panels: Record<NodeId, MapPanel>, flows: { slug: string; title: string }[]): Record<NodeId, MapPanel> {
  return Object.fromEntries(Object.entries(panels).map(([id, panel]) => {
    const links = (FLOWS_OF[id] ?? []).flatMap((slug) => flows.filter((flow) => flow.slug === slug));
    return [id, { ...panel, flows: links.map((flow) => ({ label: `Watch: ${flow.title}`, href: page(`/flows/${flow.slug}/`) })) }];
  }));
}
