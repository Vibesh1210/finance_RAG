/**
 * "Play this on the map" (plan 2.5): the way of one reply over the system map, built from its trace.
 * It uses the map, the boxes and the player that the home replay uses. The steps of a recording are
 * written while the site is built, those of a live reply in the browser, so nothing here reads a file.
 */
import { shortDate } from '../lib/links';
import { laneOf, list, passagesHandedOn, readCitation, record, type Outcome, type Reply } from '../lib/recording';
import { checkScene, resolveScene, type Lane, type Layout, type Point, type Scene, type Step, type Token } from '../lib/scene';
import { systemMap } from './system-map';

const back = (points: Point[]): Point[] => [...points].reverse();
const LANES: Lane[] = ['numbers', 'text', 'agent', 'graph'];

/** Ways that only tokens use. `turn` is the corner inside the numbers lane, from the database to the agent. */
function withWaysBack(layout: Layout, turn: Point, spots: Record<string, Point>): Layout {
  const line = (id: string) => layout.lines[id]!;
  const home = back(line('ways-router'));
  return {
    ...layout, spots,
    lines: {
      ...layout.lines,
      'router-ways': home,
      ...Object.fromEntries(LANES.map((lane) => [`${lane}-ways`, [...back(line(`router-${lane}`)), ...home]])),
      'database-numbers': back(line('numbers-database')),
      'database-text': back(line('text-database')),
      'database-graph': back(line('graph-database')),
      'gateway-text': back(line('text-gateway')),
      'gateway-agent': back(line('agent-gateway')),
      'database-agent': [...back(line('numbers-database')), turn, ...line('numbers-agent')],
    },
  };
}

const wide = withWaysBack(systemMap.wide, [165, 330], {
  'at-ways': [806, 52], 'answer-ways': [782, 52], 'at-router': [655, 172],
  'at-numbers': [165, 362], 'at-agent': [500, 356], 'at-graph': [665, 367], 'at-text': [1086, 303],
  'at-gateway': [900, 480], 'at-database': [680, 600], 'stamp-database': [850, 600],
});
const phone = withWaysBack(systemMap.phone, [178, 360], {
  'at-ways': [300, 25], 'answer-ways': [264, 25], 'at-router': [290, 256],
  'at-numbers': [178, 385], 'at-agent': [238, 497], 'at-graph': [246, 558], 'at-text': [250, 646],
  'at-gateway': [240, 812], 'at-database': [92, 1007], 'stamp-database': [262, 1007],
});
const hidden = Object.keys(wide.lines).filter((id) => !(id in systemMap.wide.lines))
  .map((id) => ({ id, from: id.split('-')[0] === 'ways' ? 'ways-in' : id.split('-')[0]!, to: id.split('-')[1] === 'ways' ? 'ways-in' : id.split('-')[1]!, onlyActive: true }));

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`;
const words = (value: unknown) => String(value ?? '').replaceAll('_', ' ');

const ENDS: Record<Outcome, { title: string; text: string; token: string }> = {
  answered: { title: 'The answer goes back', text: 'It names its sources. The trace keeps every step.', token: 'answer' },
  abstained: { title: 'An honest “no answer” goes back', text: 'The sources do not support an answer, and the reply says so. The trace keeps every step.', token: 'no answer' },
  clarify: { title: 'A question goes back', text: 'The system asks for the missing detail instead of guessing. The trace keeps every step.', token: 'question back' },
  refused: { title: 'A refusal goes back', text: 'The question is out of scope, and the reply says why. The trace keeps every step.', token: 'refusal' },
};

/** What differs from reply to reply. The page hands over only this; the map itself is in the script. */
export type Replay = {
  lane?: Lane;
  /** Lanes that are off by default and were on for this reply. */
  on: string[];
  steps: Step[];
};

const question = (at: string, via?: string): Token => ({ id: 'ask', at, label: 'question', tone: 'lane', via });

export const replayScene = ({ lane, on, steps }: Replay): Scene => ({
  ...systemMap, id: 'ask', lane, wide, phone, steps,
  nodes: systemMap.nodes.map((node) => (on.includes(node.id) ? { ...node, off: false } : node)),
  lines: [...systemMap.lines, ...hidden],
  opening: { active: ['ways-in'], lines: [], tokens: [question('at-ways')] },
});

/** The filings behind a result: its own, and those of the figures it is calculated from. A figure names one `citation`, other results a list. */
function filingsBehind(result: Record<string, unknown>): string[] {
  const own = [result.citation, ...(Array.isArray(result.citations) ? result.citations : [])].filter(Boolean);
  return [
    ...own.map((citation) => (typeof citation === 'string' ? readCitation(citation).accession : String(record(citation).accession))),
    ...list(result.inputs).flatMap(filingsBehind),
  ];
}

/** Null if the reply came without a trace: then there is nothing to replay. */
export function askReplay({ request, response }: Reply): Replay | null {
  const trace = response.trace;
  if (!trace) return null;
  const routing = record(trace.routing);
  const chosen = laneOf(String(routing.route));
  const lane = laneOf(response.route);
  const stages = list(trace.stages);
  const numbers = list(trace.numbers);
  const agentSteps = list(trace.agent_steps);
  const last = (name: string) => stages.findLast((stage) => stage.stage === name && stage.version !== 'off');
  const values: Record<string, string> = { as_of: shortDate(request.as_of), reason: String(routing.reason) };

  const ask = question;
  const found = (at: string, label: string, via?: string): Token => ({ id: 'value', at, label, tone: 'solid', via });
  const stamp: Token = { id: 'as-of', at: 'stamp-database', label: 'as of {values.as_of}', tone: 'time', mono: true };
  const steps: Step[] = [];
  const add = (step: Step) => steps.push(step);

  add({
    id: 'ask', title: 'A question comes in',
    text: 'It carries an as-of date. Nothing published after {values.as_of} may be used.',
    active: ['ways-in', 'router'], lines: ['ways-router'], tokens: [ask('at-router', 'ways-router')], source: 'HLD 7',
  });

  if (!chosen) {
    add({
      id: 'router-ends', title: 'The router ends it here',
      text: 'No lane takes this question. The reason of the router: {values.reason}.',
      active: ['router'], lines: [], tokens: [ask('at-router')], source: 'HLD 8.2',
    });
  } else {
    add({
      id: 'lane', title: `The router picks the ${chosen.name.toLowerCase()}`,
      text: 'Its reason: {values.reason}.',
      active: ['router', chosen.lane], lines: [`router-${chosen.lane}`], tokens: [ask(`at-${chosen.lane}`, `router-${chosen.lane}`)], source: 'HLD 8.2',
    });
  }

  if (chosen && lane && chosen.lane !== lane.lane) {
    add({
      id: 'handed-over', title: `The ${lane.name.toLowerCase()} takes over`,
      text: `The ${chosen.name.toLowerCase()} could not answer. The system does less, and the reply says so.`,
      active: ['router', lane.lane], lines: [`router-${lane.lane}`], muted: [chosen.lane], tokens: [ask(`at-${lane.lane}`, `router-${lane.lane}`)], source: 'HLD 17',
    });
  }

  if (lane?.lane === 'numbers') {
    add({
      id: 'lookup', title: 'Code looks it up',
      text: 'It looks for a filed figure that fits the company, the period and the as-of date. No model is involved.',
      active: ['numbers', 'database'], lines: ['numbers-database'], tokens: [ask('at-database', 'numbers-database'), stamp], source: 'HLD 8.3',
    });
    if (numbers.length === 0) {
      add({
        id: 'nothing', title: 'Nothing fits',
        text: 'No filing that was public on {values.as_of} gives this figure. The lane does not estimate one.',
        active: ['database', 'numbers'], lines: ['numbers-database'], tokens: [ask('at-numbers', 'database-numbers'), stamp], source: 'HLD 8.3',
      });
    } else {
      // The figure in the token is the one in the answer, so the picture and the text agree.
      const figure = response.text.match(/\$[\d.,]+ (?:million|billion)/)?.[0];
      values.figure = numbers.length === 1 && figure ? figure : plural(numbers.length, 'figure');
      values.sources = plural(new Set(numbers.flatMap((entry) => filingsBehind(record(entry.result)))).size, 'source');
      const calculated = numbers.some((entry) => record(entry.result).computation);
      add({
        id: 'found', title: calculated ? 'Code calculates from filed figures' : numbers.length === 1 ? 'One figure fits' : 'The figures fit',
        text: calculated ? 'Nobody filed this figure. Code calculates it, with {values.sources} behind it.' : 'It comes back with the ID of its filing: {values.sources}. Code writes the sentence.',
        active: ['database', 'numbers'], lines: ['numbers-database'], tokens: [{ ...found('at-numbers', '{values.figure}', 'database-numbers'), mono: true }, stamp], source: 'HLD 8.3',
      });
    }
  }

  if (lane?.lane === 'text') textSteps();
  if (lane?.lane === 'agent') agentLaneSteps();

  if (lane?.lane === 'graph') {
    const links = last('graph') ? record(last('graph')!.output).links : [];
    values.links = plural(Array.isArray(links) ? links.length : 0, 'link');
    add({
      id: 'links', title: 'Code reads the stored links',
      text: 'A link says who names whom as supplier, customer or competitor. No model is involved.',
      active: ['graph', 'database'], lines: ['graph-database'], tokens: [ask('at-database', 'graph-database'), stamp], source: 'HLD 8.7',
    });
    add({
      id: 'quotes', title: 'Each link brings its quote',
      text: '{values.links} came back. Each has the sentence of the filing that says it.',
      active: ['database', 'graph'], lines: ['graph-database'], tokens: [found('at-graph', '{values.links}', 'database-graph'), stamp], source: 'HLD 8.7',
    });
  }

  const end = ENDS[response.status];
  add({
    id: 'end', title: end.title, text: end.text,
    active: ['ways-in', 'trace'], lines: ['ways-router', 'router-trace'],
    tokens: [found('answer-ways', end.token, lane ? `${lane.lane}-ways` : 'router-ways')], source: 'HLD 7',
  });

  function textSteps() {
    const [rewrite, search, rerank, written] = ['rewrite', 'search', 'rerank', 'generate'].map(last);
    if (rewrite) {
      add({
        id: 'rewrite', title: 'A model rewords the question', text: 'The search then has more than one wording to work with.',
        active: ['text', 'gateway'], lines: ['text-gateway'], tokens: [ask('at-gateway', 'text-gateway')], source: 'HLD 8.4',
      });
    }
    if (search) {
      const byMeaning = String(search.version).includes('meaning');
      const byWords = String(search.version) !== 'meaning';
      values.chunks = plural(list(record(search.output).candidates).length, 'chunk');
      values.passages = plural(passagesHandedOn(response).length, 'passage');
      add({
        id: 'search', title: 'It searches the filings',
        text: `The search goes ${[byMeaning && 'by meaning', byWords && 'by words'].filter(Boolean).join(' and ')}. Only text that was public on {values.as_of} takes part.`,
        active: ['text', ...(byMeaning ? ['gateway'] : []), 'database'], lines: [...(byMeaning ? ['text-gateway'] : []), 'text-database'],
        tokens: [ask('at-database', 'text-database'), stamp], source: 'HLD 8.4',
      });
      add({
        id: 'passages', title: 'The best passages come back',
        text: '{values.chunks} found, {values.passages} handed on. Each keeps the ID of its filing.',
        active: ['database', 'text'], lines: ['text-database'], tokens: [found('at-text', '{values.passages}', 'database-text'), stamp], source: 'HLD 8.4',
      });
    }
    if (rerank && !rerank.error) {
      add({
        id: 'rerank', title: 'A second model puts them in order', text: 'The reranker reads each passage together with the question.',
        active: ['text', 'gateway'], lines: ['text-gateway'], tokens: [found('at-gateway', 'passages', 'text-gateway')], source: 'HLD 8.4',
      });
    }
    if (!written) return;
    if (written.error || written.version === 'passages') {
      const unavailable = stages.some((stage) => stage.stage === 'generate' && String(stage.error).startsWith('ModelUnavailable'));
      add({
        id: 'as-they-stand', title: 'Nothing is written',
        text: `${unavailable ? 'No LLM was available. So the' : 'The'} best passages are shown as they stand, with their sources.`,
        active: ['text'], lines: [], tokens: [found('at-text', '{values.passages}')], source: 'HLD 17',
      });
      return;
    }
    add({
      id: 'write', title: 'An LLM writes a draft', text: 'It may use only these passages, and it must name the ones it used.',
      active: ['text', 'gateway'], lines: ['text-gateway'], tokens: [found('at-gateway', 'passages', 'text-gateway')], source: 'HLD 8.4',
    });
    draftIsChecked(record(last('check')?.output), 'text');
  }

  function agentLaneSteps() {
    const results = agentSteps.flatMap((step) => list(step.results));
    const tools = [...new Set(agentSteps.map((step) => String(step.action)).filter((action) => action !== 'finish' && action !== 'null'))];
    values.results = plural(results.length, 'result');
    values.tools = tools.map(words).join(', ');
    const searched = tools.includes('search_filings');
    add({
      id: 'plan', title: 'An LLM plans the work', text: 'It chooses a tool, reads the result, and chooses again. It never calculates.',
      active: ['agent', 'gateway'], lines: ['agent-gateway'], tokens: [ask('at-gateway', 'agent-gateway')], source: 'HLD 8.6',
    });
    if (tools.length) {
      add({
        id: 'tools', title: 'Our code runs the tools', text: 'Used here: {values.tools}. {values.results} came back, each with its source.',
        active: ['numbers', ...(searched ? ['text'] : []), 'database', 'agent'], lines: ['numbers-agent', 'numbers-database', ...(searched ? ['agent-text', 'text-database'] : [])],
        tokens: [found('at-agent', '{values.results}', 'database-agent'), stamp], source: 'HLD 8.6',
      });
    }
    if (!agentSteps.some((step) => step.action === 'finish')) return;
    add({
      id: 'write', title: 'The LLM hands in a draft', text: 'It may use only the results of the tools.',
      active: ['agent', 'gateway'], lines: ['agent-gateway'], tokens: [found('at-gateway', 'results', 'agent-gateway')], source: 'HLD 8.6',
    });
    draftIsChecked(list(trace!.checks).at(-1), 'agent');
  }

  function draftIsChecked(check: Record<string, unknown> | undefined, where: 'text' | 'agent') {
    if (typeof check?.ok !== 'boolean') return;
    const figures = Number(check.numbers_checked ?? 0);
    values.checked = plural(figures, 'figure');
    add({
      id: 'check', title: check.ok ? 'Code checks the draft' : 'The draft does not pass',
      text: check.ok ? `${figures ? 'It compared {values.checked} with the sources' : 'It found no figure to compare'}, and it checked what the draft cites. The draft passed.` : 'Code compared it with the sources. A draft that fails is never shown.',
      active: ['gateway', where], lines: [`${where}-gateway`], tokens: [found(`at-${where}`, 'draft', `gateway-${where}`)], source: 'HLD 8.4',
    });
  }

  const configuration = record(trace.configuration);
  const replay: Replay = { lane: lane?.lane, on: systemMap.nodes.filter((node) => node.off && configuration[node.id] === true).map((node) => node.id), steps };
  // Stops the build on a mistake. In the browser a live reply with an unusually long text still plays.
  if (typeof window === 'undefined') checkScene(replayScene(replay), {}, values);
  return { ...replay, steps: resolveScene(replayScene(replay), values).steps };
}
