/**
 * The states of the map (plan 2.2): four ways to look at it, and four parts that can break.
 * `says` takes the place of the short line in a box, so the consequence stands where the part is.
 * Sources: HLD 7, 9.5, 15.1 and 6 for the views; the table in HLD 17 for the failures.
 */
import { page } from '../lib/links';
import type { NodeId, Picture } from '../lib/scene';

export type MapState = Omit<Picture, 'tokens'> & {
  id: string;
  /** On the button. */
  label: string;
  /** What the reader should see, in one or two sentences. */
  result: string;
  link?: { label: string; href: string };
};

export const mapViews: MapState[] = [
  {
    id: 'question', label: 'One question',
    result: 'A question goes to one lane and comes back with a source. Only the lanes that need a model go through the gateway.',
    active: ['ways-in', 'router', 'numbers', 'agent', 'graph', 'text', 'gateway', 'database'],
    lines: ['ways-router', 'router-numbers', 'router-agent', 'router-graph', 'router-text', 'agent-gateway', 'text-gateway', 'numbers-database', 'graph-database', 'text-database'],
  },
  {
    id: 'loading', label: 'Loading',
    result: 'Before any question, filings become facts and chunks. The embedder turns each chunk into a vector.',
    active: ['loading', 'database', 'gateway'], lines: ['facts-database', 'chunks-database'],
    says: {
      gateway: 'The embedder gives every chunk its vector.',
      database: 'Stores facts, chunks and vectors, each with the moment it became public.',
    },
  },
  {
    id: 'places', label: 'Where it runs',
    result: 'Everything runs on one laptop. There is no cloud deployment. Only Gemini is outside, and only if it is chosen.',
    active: [], lines: [],
    says: {
      'ways-in': 'Browser, script or MCP application, same laptop',
      configuration: 'A file kept with the code',
      router: 'Our Python process',
      trace: 'Files on the laptop',
      numbers: 'Our Python process',
      agent: 'Our Python process',
      graph: 'Our Python process',
      text: 'Our Python process',
      gateway: 'Our Python process. The LLM is outside, if chosen.',
      database: 'In Docker, a closed package on the same laptop. Open to this machine only.',
      loading: 'Files on the laptop',
    },
  },
  {
    id: 'partners', label: 'Who talks to it',
    result: 'People and programs ask. The SEC archive is used only while loading, never while answering.',
    active: ['ways-in', 'gateway', 'loading', 'trace'], lines: [],
    says: {
      'ways-in': 'A person, a program, another LLM application, the owner',
      gateway: 'Gemini, if chosen. No model server is connected.',
      loading: 'From the SEC archive',
      trace: 'For the owner and the evaluation',
    },
  },
];

const works = 'Works as before.';

export const mapFailures: MapState[] = [
  {
    id: 'llm', label: 'LLM',
    result: 'Exact figures still work. Text questions return the best passages, with sources.',
    link: { label: 'See a real reply without an LLM', href: page('/ask/recorded/#aapl-risks') },
    active: ['numbers', 'graph', 'database'], lines: ['router-numbers', 'router-graph', 'numbers-database', 'graph-database'],
    stopped: ['agent'], stoppedParts: { text: ['generate', 'check'] },
    says: {
      numbers: works,
      agent: 'Stopped. Its questions go to the text lane.',
      graph: works,
      text: 'Shows passages, writes nothing',
      gateway: 'The LLM does not answer. The embedder still works.',
    },
  },
  {
    id: 'reranker', label: 'Reranker',
    result: 'The visitor still gets an answer. Passages keep the order of the search, and the trace says so.',
    active: ['numbers', 'graph', 'database'], lines: ['router-numbers', 'router-graph', 'numbers-database', 'graph-database'],
    stoppedParts: { text: ['rerank'] },
    says: {
      numbers: works, graph: works,
      agent: 'Its searches keep the order they had.',
      text: 'Keeps the order of the search',
      gateway: 'The reranker does not answer. It is off by default.',
    },
  },
  {
    id: 'embedder', label: 'Embedder',
    result: 'Exact figures still work. A text question gets an error that names the missing model. A weaker search would look normal and be much worse.',
    active: ['numbers', 'graph', 'database'], lines: ['router-numbers', 'router-graph', 'numbers-database', 'graph-database'],
    stopped: ['text'], stoppedParts: { text: ['search'] },
    says: {
      numbers: works, graph: works,
      agent: 'Exact figures only. It cannot search.',
      text: 'Stopped. It cannot search.',
      gateway: 'The embedder does not answer.',
    },
  },
  {
    id: 'database', label: 'Database',
    result: 'Nothing can be answered. The visitor gets a service error, never a guess.',
    active: [], lines: [],
    stopped: ['numbers', 'agent', 'graph', 'text', 'database'],
    says: {
      numbers: 'Stopped. There is no fact to read.',
      agent: 'Stopped. Its tools have no data.',
      graph: 'Stopped. No links.',
      text: 'Stopped. No chunks to read.',
      database: 'Does not answer.',
    },
  },
];

/** The words of a state for readers without the picture: "Numbers lane: Works as before." */
export const inWords = (state: MapState, nameOf: (id: NodeId) => string): string[] =>
  Object.entries(state.says ?? {}).map(([id, says]) => `${nameOf(id)}: ${says}`);
