/**
 * Turns a recorded or a live reply of POST /query into things that can be shown. Pure functions,
 * safe in an island. A live reply has no `filings` and no `passages`, and its trace may be missing,
 * so everything here accepts gaps and says nothing it does not know.
 */
import type { Lane } from './scene';

export type Outcome = 'answered' | 'abstained' | 'clarify' | 'refused';
export type Filing = { ticker: string; company: string; form: string; public_at: string; url: string };
export type Passage = { text: string; accession: string; section: string };
type Loose = Record<string, unknown>;

export type Reply = {
  /** The name of the file in public/recordings. A live reply has none. */
  id?: string;
  request: { question: string; as_of: string; configuration: string };
  response: {
    status: Outcome; route: string; text: string; citations: string[]; reason: string | null;
    trace_id?: string; trace?: Loose | null;
  };
  filings?: Record<string, Filing>;
  passages?: Record<string, Passage>;
  recorded_at?: string | null;
  code_version?: string | null;
  llm?: string | null;
  label?: string | null;
  notes?: string[];
};

export const OUTCOMES: Record<Outcome, { word: string; meaning: string }> = {
  answered: { word: 'Answered', meaning: 'An answer with its sources.' },
  abstained: { word: 'No answer', meaning: 'The question is in scope, but the sources do not support an answer.' },
  clarify: { word: 'Asked back', meaning: 'A detail is missing, and the system asks for it instead of guessing.' },
  refused: { word: 'Refused', meaning: 'The question is out of scope. Saying so is the correct result.' },
};

const LANES: Record<string, { lane: Lane; name: string }> = {
  metric: { lane: 'numbers', name: 'Numbers lane' },
  narrative: { lane: 'text', name: 'Text lane' },
  hybrid: { lane: 'text', name: 'Text lane' },
  agent: { lane: 'agent', name: 'Agent lane' },
  graph: { lane: 'graph', name: 'Graph lane' },
};
/** Null when the router itself ended the question. */
export const laneOf = (route: string) => LANES[route] ?? null;

const REASONS: Record<string, string> = {
  no_llm: 'No LLM was available, so the system shows the best passages.',
  agent_unavailable: 'The agent lane was not available, so the text lane took the question.',
  no_data_as_of: 'On the as-of date, no filing with this figure was public.',
  step_budget: 'The agent used all its steps before it had an answer.',
  groundedness_not_checked: 'The second check, by an LLM, did not reply. The check by code passed.',
  needs_calculation: 'The question needs a calculation that only the agent lane can order.',
};
/** The reason in plain words. An unknown reason is shown as the system wrote it. */
export function reasonInWords({ text, reason }: Reply['response']): string[] {
  if (!reason || text.includes(reason)) return [];
  const codes = reason.split('; ');
  return codes.every((code) => code in REASONS) ? codes.map((code) => REASONS[code]!) : [reason];
}

const FORMS: Record<string, string> = { '10-K': 'annual report', '10-Q': 'quarterly report', '8-K': 'announcement' };
/** "10-K" → "annual report (10-K)" */
export const formInWords = (form: string) => (FORMS[form] ? `${FORMS[form]} (${form})` : form);

export type Citation = { raw: string; accession: string; place: string };
const CITATION = /\[(\d{10}-\d{2}-\d{6})((?: · [^\]·]+)*)\]/g;

/** "[0000320193-25-000079 · FY2025 · as-of 2026-03-01]" → filing number and place. */
export function readCitation(raw: string): Citation {
  const [match] = raw.matchAll(CITATION);
  if (!match) return { raw, accession: '', place: raw.replace(/^\[|\]$/g, '') };
  const place = match[2]!.split(' · ').filter((part) => part && !part.startsWith('as-of')).join(', ');
  return { raw, accession: match[1]!, place };
}

const DISCLAIMER = /\s*This is sourced information for decision support, not investment advice\.\s*$/;
const NEW_PASSAGE = /\n\n(?=\[\d{10}-\d{2}-\d{6} · )/;

export type Piece = { text: string } | { source: number };
/** The text cut into plain pieces and references to the list of sources. */
function pieces(text: string, citations: string[]): Piece[] {
  const found: Piece[] = [];
  let at = 0;
  for (const match of text.matchAll(CITATION)) {
    const source = citations.indexOf(match[0]);
    if (source < 0) continue; // not in the list: leave it as it stands
    found.push({ text: text.slice(at, match.index) }, { source });
    at = match.index + match[0].length;
  }
  return [...found, { text: text.slice(at) }].filter((piece) => 'source' in piece || piece.text);
}

export type Answer = {
  pieces: Piece[];
  /** Passages that stand in the text itself, when nothing was written. */
  quoted: { source: number; citation: Citation; text: string }[];
  disclaimer: boolean;
};
export function readAnswer({ text, citations }: Reply['response']): Answer {
  const [first = '', ...rest] = text.replace(DISCLAIMER, '').split(NEW_PASSAGE);
  return {
    pieces: pieces(first, citations),
    quoted: rest.map((part) => {
      const raw = part.slice(0, part.indexOf(']') + 1);
      return { source: citations.indexOf(raw), citation: readCitation(raw), text: part.slice(raw.length).trim() };
    }),
    disclaimer: DISCLAIMER.test(text),
  };
}

export const list = (value: unknown): Loose[] => (Array.isArray(value) ? value.filter((entry): entry is Loose => typeof entry === 'object' && entry !== null) : []);
export const record = (value: unknown): Loose => (typeof value === 'object' && value !== null && !Array.isArray(value) ? value as Loose : {});
const words = (value: unknown) => String(value ?? '').replaceAll('_', ' ');

/** What the context stage handed to the writer, as IDs. A live reply has these too, without the texts. */
export const passagesHandedOn = (response: Reply['response']) =>
  list(record(list(response.trace?.stages).findLast((stage) => stage.stage === 'context')?.output).passages);

export type UsedPassage = Passage & { key: string; cited: boolean };
/** The passages handed to the writer, cited ones first. Empty for a live reply: it has only their numbers. */
export function passagesOf(reply: Reply): UsedPassage[] {
  const texts = reply.passages ?? {};
  const stages = list(reply.response.trace?.stages);
  const cited = new Set(stages.filter((stage) => stage.stage === 'generate').flatMap((stage) => record(stage.output).cited as string[] ?? []));
  const chosen = passagesHandedOn(reply.response).flatMap((entry) =>
    [entry.parent_id, ...(Array.isArray(entry.chunk_ids) ? entry.chunk_ids : [])]
      .map(String).filter((key) => key in texts).slice(0, 1)
      .map((key) => ({ ...texts[key]!, key, cited: cited.has(String(entry.passage_id)) })));
  return [...chosen.filter((entry) => entry.cited), ...chosen.filter((entry) => !entry.cited)];
}

/** A part of the trace in two halves, if it has them: what went in and what came out. */
export function halvesOf(raw: unknown): { title: string; fields: { name: string; value: string }[] }[] {
  const part = record(raw);
  const halves = 'output' in part ? [['Went in', part.input], ['Came out', part.output]]
    : 'result' in part ? [['Went in', record(part.query).parameters], ['Came out', part.result]]
      : [['Recorded', part]];
  return halves.map(([title, value]) => ({ title: String(title), fields: fieldsOf(value) })).filter(({ fields }) => fields.length > 0);
}

export type TraceRow = {
  name: string;
  what: string[];
  ms: number | null;
  skipped?: boolean;
  /** This part of the trace, exactly as it was recorded. */
  raw: unknown;
};

/** The fields of a part of the trace for reading: single values as they are, longer lists as a count. */
export function fieldsOf(part: unknown): { name: string; value: string }[] {
  return Object.entries(record(part)).flatMap(([key, value]) => {
    if (value === null || value === undefined || value === '') return [];
    const short = Array.isArray(value) && value.length <= 6 && value.every((entry) => typeof entry !== 'object');
    if (Array.isArray(value) && value.length === 0) return [{ name: words(key), value: 'none' }];
    // Numbers in a list are IDs of the database. Without the word, one of them would look like a count.
    const ids = Array.isArray(value) && value.every((entry) => typeof entry === 'number') ? (value.length === 1 ? 'ID ' : 'IDs ') : '';
    if (Array.isArray(value)) return [{ name: words(key), value: short ? ids + value.join(', ') : plural(value.length, 'entry') }];
    if (typeof value === 'object') return [];
    return [{ name: words(key), value: typeof value === 'boolean' ? (value ? 'yes' : 'no') : String(value) }];
  });
}

const amount = new Intl.NumberFormat('en-US');
function resultInWords(value: unknown, unit: unknown): string {
  const number = Number(value);
  if (value === null || value === undefined || !Number.isFinite(number)) return 'no value';
  if (unit === 'USD') return `${amount.format(number)} dollars`;
  if (unit === 'ratio') return `${(number * 100).toFixed(1)} percent`;
  return `${amount.format(number)} ${words(unit)}`.trim();
}
const failed = (error: unknown) => (String(error).startsWith('ModelUnavailable') ? 'No LLM was available.' : `Failed: ${String(error)}`);
const milliseconds = (value: unknown) => (typeof value === 'number' ? value : null);
const plural = (count: number, word: string) => `${amount.format(count)} ${count === 1 ? word : word === 'entry' ? 'entries' : `${word}s`}`;
/** A failure of the check: its kind, and what the API lets us see of it. */
const failureInWords = (failure: unknown) => (typeof failure === 'object' && failure ? [record(failure).kind, record(failure).detail].filter(Boolean).map(words).join(': ') : String(failure));

function stageRow(stage: Loose): TraceRow {
  const [name, version, output] = [String(stage.stage), String(stage.version), record(stage.output)];
  const row = (title: string, ...what: string[]): TraceRow => ({ name: title, what, ms: version === 'off' ? null : milliseconds(stage.ms), skipped: version === 'off', raw: stage });
  if (stage.error) return row(name === 'generate' ? 'Generate' : words(name), failed(stage.error));
  switch (name) {
    case 'rewrite': return row('Rewrite', version === 'off' ? 'Off. The question is searched as it was asked.' : `Searched with ${plural(list(output.queries).length, 'wording')} (${words(version)}).`);
    case 'search': {
      const by = version.split('+').map((part) => (part === 'meaning' ? 'by meaning' : `by words (${words(part)})`)).join(' and ');
      return row('Search', `${plural(list(output.candidates).length, 'chunk')} found, ${by}.`);
    }
    case 'rerank': return row('Rerank', version === 'off' ? 'Off. The order of the search stays.' : `Ordered again by ${words(version)}.`);
    case 'context': return row('Context', `${plural(list(output.passages).length, 'passage')} handed on.`);
    case 'generate': {
      const cited = Array.isArray(output.cited) ? output.cited.length : 0;
      if (output.no_answer) return row('Generate', 'The LLM found no answer in the passages.');
      return row('Generate', version === 'passages' ? `Shows the ${plural(cited, 'best passage')} instead of a written answer.` : `An LLM wrote a draft that cites ${plural(cited, 'passage')}.`);
    }
    case 'check': {
      const failures = Array.isArray(output.failures) ? output.failures.map(failureInWords) : [];
      return row('Check', output.ok ? `Passed. ${plural(Number(output.numbers_checked ?? 0), 'figure')} compared with the sources.` : 'Not passed.', ...failures);
    }
    case 'graph': return row('Links', `${plural(Array.isArray(output.links) ? output.links.length : 0, 'link')} found, each with its quote.`);
    default: return row(words(name), words(version));
  }
}

function numberRow(entry: Loose): TraceRow {
  const result = record(entry.result);
  const parameters = record(record(entry.query).parameters);
  const asked = Object.entries(parameters).map(([key, value]) => `${words(key)} ${String(value)}`).join(', ');
  return {
    name: 'Exact lookup', ms: null, raw: entry,
    what: [
      `Asked for: ${asked}.`,
      `Found: ${resultInWords(result.value, result.unit)}.`,
      ...(result.computation ? [`Calculated by code: ${String(result.computation)}.`] : []),
      ...(result.caveat ? [`With a warning: ${String(result.caveat)}.`] : []),
    ],
  };
}

function agentRow(step: Loose): TraceRow {
  const [action, results] = [String(step.action ?? 'unreadable reply'), list(step.results)];
  // The API may replace the arguments by a note, because they hold unchecked text of the LLM.
  const details = typeof step.arguments === 'object' && step.arguments
    ? Object.entries(step.arguments).map(([key, value]) => `${words(key)}: ${Array.isArray(value) ? value.join(', ') : String(value)}`).join('; ') : '';
  return {
    name: `Agent: ${words(action)}`, ms: milliseconds(step.ms), raw: step,
    what: [
      ...(details ? [`${details}.`] : []),
      ...results.map((result) => `${String(result.id)}: ${String(result.label)} = ${resultInWords(result.value, result.unit)}.`),
      ...(step.error ? [failed(step.error)] : []),
      ...(action === 'finish' ? ['The LLM hands in its draft.'] : []),
    ],
  };
}

/** The trace as a list of stages in the order of the work. Empty if the reply came without a trace. */
export function traceRows({ response }: Reply): { rows: TraceRow[]; total: number | null } {
  const trace = response.trace;
  if (!trace) return { rows: [], total: null };
  const routing = record(trace.routing);
  const named = laneOf(String(routing.route));
  const tickers = Array.isArray(routing.tickers) ? routing.tickers.join(', ') : '';
  const steps = list(trace.agent_steps);
  const rows: TraceRow[] = [
    {
      name: 'Router', ms: milliseconds(routing.ms), raw: trace.routing,
      what: [
        `${named ? `Chose the ${named.name.toLowerCase()}` : 'Ended the question here'}. Its reason: ${String(routing.reason)}.`,
        ...(tickers ? [`Companies found: ${tickers}.`] : []),
      ],
    },
    // The figures an agent looked up stand in its steps already.
    ...(steps.length ? steps.map(agentRow) : list(trace.numbers).map(numberRow)),
    ...list(trace.stages).map(stageRow),
    ...(steps.length ? list(trace.checks).map((check): TraceRow => ({ ...stageRow({ stage: 'check', version: 'agent', output: check, ms: null }), raw: check })) : []),
  ];
  return { rows, total: milliseconds(trace.total_ms) };
}

/** 1885.5 → "1.9 s", 229.2 → "229 ms", 0.1 → "0.1 ms" */
export function timeInWords(ms: number): string {
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)} s`;
  return `${ms >= 10 ? Math.round(ms) : +ms.toFixed(1)} ms`;
}
