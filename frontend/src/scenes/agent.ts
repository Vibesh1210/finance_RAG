/**
 * The agent flow (storyboard 3.6): plan, call, check. In act "loop" a request goes from the LLM
 * to a tool and its result to the shelf. In act "check" code compares the final sentence with the
 * shelf. The question, the step lamps and the shelf stay in both. Values: stories/agent.json.
 */
import type { AgentItems, Story } from '../lib/schemas';
import { page } from '../lib/links';
import type { Layout, Panel, Point, Scene, Step, Token } from '../lib/scene';

const LOOP = 'loop';
const CHECK = 'check';
const LAMP = 26;

type Lamps = { first: number; y: number; pitch: number };

const wide: Layout = {
  width: 760,
  height: 484,
  boxes: {
    question: { x: 8, y: 4, w: 744, h: 42 },
    loop: { x: 8, y: 66, w: 744, h: 46 },
    llm: { x: 8, y: 138, w: 190, h: 160 },
    request: { x: 244, y: 138, w: 272, h: 160 },
    tools: { x: 562, y: 138, w: 190, h: 220 },
    results: { x: 8, y: 390, w: 744, h: 86 },
    sentence: { x: 8, y: 138, w: 744, h: 122 },
    check: { x: 8, y: 284, w: 744, h: 58 },
  },
  lines: {
    'question-loop': [[380, 46], [380, 66]],
    'loop-llm': [[103, 112], [103, 138]],
    'loop-request': [[380, 112], [380, 138]],
    'llm-request': [[198, 212], [244, 212]],
    'request-tools': [[516, 212], [562, 212]],
    'tools-results': [[657, 358], [657, 390]],
    'sentence-check': [[380, 260], [380, 284]],
    'year-result': [[133, 328], [133, 396]],
    'before-result': [[228, 328], [228, 396]],
    'now-result': [[392, 328], [392, 396]],
    'change-result': [[620, 328], [620, 396]],
    'first-change': [[195, 426], [195, 454], [620, 454], [620, 426]],
    'second-change': [[392, 426], [392, 454], [620, 454], [620, 426]],
  },
  spots: {
    'date-loop': [330, 89], 'date-request': [335, 274],
    r1: [195, 411], r2: [392, 411], r3: [620, 411],
    'said-year': [133, 313], 'said-before': [228, 313], 'said-now': [392, 313], 'said-change': [620, 313],
    filing: [114, 238],
  },
};

const phone: Layout = {
  width: 360,
  height: 680,
  // Side by side on a small shelf, so with less air around the words.
  tokenSizes: { r1: [162, 30], r2: [172, 30] },
  boxes: {
    question: { x: 4, y: 4, w: 352, h: 72 },
    loop: { x: 4, y: 94, w: 352, h: 74 },
    llm: { x: 4, y: 186, w: 300, h: 42 },
    request: { x: 4, y: 248, w: 352, h: 130 },
    tools: { x: 4, y: 398, w: 352, h: 126 },
    results: { x: 4, y: 544, w: 352, h: 132 },
    sentence: { x: 4, y: 186, w: 352, h: 166 },
    check: { x: 4, y: 372, w: 352, h: 112 },
  },
  lines: {
    'question-loop': [[180, 76], [180, 94]],
    'loop-llm': [[154, 168], [154, 186]],
    'loop-request': [[330, 168], [330, 248]],
    'llm-request': [[154, 228], [154, 248]],
    'request-tools': [[180, 378], [180, 398]],
    'tools-results': [[180, 524], [180, 544]],
    'sentence-check': [[180, 352], [180, 372]],
    'year-result': [[90, 473], [90, 591]],
    'before-result': [[130, 435], [130, 591]],
    'now-result': [[265, 473], [265, 591]],
    'change-result': [[175, 435], [175, 637]],
    'first-change': [[90, 621], [90, 652], [128, 652]],
    'second-change': [[265, 621], [265, 652], [222, 652]],
  },
  spots: {
    'date-loop': [96, 144], 'date-request': [266, 344],
    r1: [90, 606], r2: [265, 606], r3: [175, 652],
    'said-year': [90, 458], 'said-before': [76, 420], 'said-now': [265, 458], 'said-change': [186, 420],
    filing: [110, 329],
  },
};

/** The five tools inside their frame, in one column or two. */
function withTools(layout: Layout, tools: string[], columns: number, height: number, pitch: number, lamps: Lamps, count: number): Layout {
  const frame = layout.boxes.tools!;
  const width = (frame.w - 16 - 8 * (columns - 1)) / columns;
  const top = frame.y + 34;
  const boxes = Object.fromEntries(tools.map((tool, i) => [
    `tool-${tool}`,
    { x: frame.x + 8 + (i % columns) * (width + 8), y: top + Math.floor(i / columns) * pitch, w: width, h: height },
  ]));
  const numbers = Array.from({ length: count }, (_, i) => i);
  const spots: Record<string, Point> = Object.fromEntries(numbers.map((i) => [`lamp-${i + 1}`, [lamps.first + i * lamps.pitch, lamps.y]]));
  return {
    ...layout,
    boxes: { ...layout.boxes, ...boxes },
    spots: { ...layout.spots, ...spots },
    tokenSizes: { ...layout.tokenSizes, ...Object.fromEntries(numbers.map((i) => [`lamp-${i + 1}`, [LAMP, LAMP]])) },
  };
}

export function agentFlow(story: Story, items: AgentItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const [series, sum, finish] = items.steps as [AgentItems['steps'][number], AgentItems['steps'][number], AgentItems['steps'][number]];
  const draft = String(finish.arguments.answer);
  const lampCount = Number(story.values.max_steps);

  // The figures of the sentence are all its numbers, except those that already stand in the question.
  const figures = (draft.replace(/\[[^\]]*\]/g, '').match(/\$[\d.,]+ \w+|[\d.,]*\d%?/g) ?? []).filter((found) => !story.question!.includes(found));
  if (String(figures.length) !== story.values.figures_checked) throw new Error(`stories/agent: ${figures.length} figures found in the sentence, ${story.values.figures_checked} were checked`);
  const [change, before, year, now] = figures as [string, string, string, string];
  if (!change.endsWith('%') || !before.startsWith('$') || !now.startsWith('$')) throw new Error('stories/agent: the sentence is built differently, so the picture needs other chips');

  /** One line for the action and one for each argument. */
  const asked = (step: AgentItems['steps'][number]) => [
    `action: ${step.action}`,
    ...Object.entries(step.arguments).map(([name, given]) => `${name}: ${Array.isArray(given) ? given.join(', ') : given}`),
  ];
  const lines = (name: string, texts: string[]): Record<string, string> => Object.fromEntries(texts.map((text, i) => [`${name}_${i + 1}`, text]));
  const filing = Object.keys(story.filings)[0]!;
  const values: Story['values'] = {
    ...story.values,
    ...lines('series', asked(series)),
    ...lines('sum', asked(sum)),
    ...lines('lamp', Array.from({ length: lampCount }, (_, i) => String(i + 1))),
    ...lines('result', items.results.map((result) => `${result.id} ${result.display}`)),
    ...lines('name', items.results.map((result) => result.id)),
    draft,
    final: draft.replace(/ ?\[[^\]]*\]/g, ''),
    change, before, year, now, filing,
    change_words: items.results[2]!.display.replace('%', ' percent'),
  };

  const lamps = (lit: number): Token[] => Array.from({ length: lampCount }, (_, i) => ({
    id: `lamp-${i + 1}`, at: `lamp-${i + 1}`, label: `{values.lamp_${i + 1}}`, tone: i < lit ? 'solid' as const : 'plain' as const,
  }));
  const date = (at: string): Token => ({ id: 'as-of', at, label: 'as of {values.as_of}', tone: 'time', mono: true, via: 'loop-request' });
  const result = (nth: 1 | 2 | 3, tone: Token['tone'] = 'lane'): Token => ({ id: `r${nth}`, at: `r${nth}`, label: `{values.result_${nth}}`, tone, mono: true, via: 'tools-results' });
  const looked = [result(1), result(2)];
  const said: Token[] = [
    { id: 'said-change', at: 'said-change', label: '{values.change}', tone: 'solid', via: 'sentence-check' },
    { id: 'said-before', at: 'said-before', label: '{values.before}', tone: 'solid', via: 'sentence-check' },
    { id: 'said-year', at: 'said-year', label: '{values.year}', tone: 'solid', via: 'sentence-check' },
    { id: 'said-now', at: 'said-now', label: '{values.now}', tone: 'solid', via: 'sentence-check' },
  ];
  const question = { question: ['{values.question}'] };
  const seriesAsked = { request: asked(series).map((_, i) => `{values.series_${i + 1}}`) };
  const sumAsked = { request: asked(sum).map((_, i) => `{values.sum_${i + 1}}`) };
  const ties = ['first-change', 'second-change'];
  const compared = ['change-result', 'before-result', 'year-result', 'now-result'];

  const steps: Step[] = [
    {
      id: 'question', act: LOOP, title: 'A model with a budget of steps',
      text: 'An agent is an LLM that picks the next step itself. It gets {values.max_steps} steps, no more.',
      active: ['question', 'loop'], lines: ['question-loop'], tokens: [...lamps(0), date('date-loop')], notes: { ...question, llm: ['picks the next step'] },
      panel: { kind: 'table', ref: 'budget' }, term: 'agent', source: 'HLD 8.5',
    },
    {
      id: 'ask', act: LOOP, title: 'The LLM asks',
      text: 'The LLM asks for a tool. It does not get to run anything.',
      active: ['llm', 'request'], lines: ['loop-llm', 'llm-request'], tokens: [...lamps(1), date('date-loop')], notes: { ...question, ...seriesAsked, llm: ['asks for a tool'] },
      panel: { kind: 'json', ref: 'series' }, term: 'llm', source: 'LLD agent_lane, 1',
    },
    {
      id: 'date', act: LOOP, title: 'Code adds the date',
      text: 'Code adds the date. A request that names a date itself is refused.',
      active: ['loop', 'request'], lines: ['loop-request'], tokens: [...lamps(1), date('date-request')], notes: { ...question, ...seriesAsked },
      panel: { kind: 'json', ref: 'series' }, term: 'as-of-date', source: 'LLD agent_lane, 3',
    },
    {
      id: 'results', act: LOOP, title: 'The tool answers with names',
      text: 'Two years are loaded, so two figures come back, named {values.name_1} and {values.name_2}.',
      active: [`tool-${series.action}`, 'results'], lines: ['request-tools', 'tools-results'],
      tokens: [...lamps(1), date('date-request'), ...looked], notes: { ...question, ...seriesAsked },
      panel: { kind: 'table', ref: 'looked' }, source: 'LLD agent_lane, 1',
    },
    {
      id: 'names', act: LOOP, title: 'A calculation with names only',
      text: 'It may ask for a calculation, but only with names. It cannot type in a number.',
      active: ['llm', 'request'], lines: ['loop-llm', 'llm-request'],
      tokens: [...lamps(2), date('date-loop'), ...looked], notes: { ...question, ...sumAsked, llm: ['asks to calculate'] },
      panel: { kind: 'json', ref: 'sum' }, source: 'LLD agent_lane, 3',
    },
    {
      id: 'sum', act: LOOP, title: 'Code does the arithmetic',
      text: 'Code does the arithmetic: {values.name_3} is {values.change_words}.',
      active: [`tool-${sum.action}`, 'results'], lines: ['request-tools', 'tools-results', ...ties],
      tokens: [...lamps(2), date('date-loop'), ...looked, result(3, 'solid')], notes: { ...question, ...sumAsked },
      panel: { kind: 'table', ref: 'computed' }, source: 'LLD agent_lane, 2',
    },
    {
      id: 'check', act: CHECK, title: 'Every figure is compared',
      text: 'The LLM writes the sentence. Code compares each figure with the result it cites.',
      active: ['check', 'results'], lines: ['sentence-check', ...compared, ...ties],
      tokens: [...lamps(3), ...said, ...looked, result(3)], notes: { ...question, sentence: ['{values.draft}'] },
      panel: { kind: 'json', ref: 'finish' }, term: 'grounded', source: 'LLD agent_lane, 5',
    },
    {
      id: 'answer', act: CHECK, title: 'The answer, with its source',
      text: '{values.figures_checked} figures checked, all supported. {values.steps_used} of {values.max_steps} steps used.',
      active: ['sentence'], lines: [...compared, ...ties],
      tokens: [...lamps(3), ...said, ...looked, result(3), { id: 'filing', at: 'filing', label: '{values.filing}', mono: true }],
      notes: { ...question, sentence: ['{values.final}'] },
      panel: { kind: 'table', ref: 'answer' }, term: 'accession-number', source: 'LLD agent_lane, 5',
    },
  ];

  const pretty = (reply: string) => JSON.stringify(JSON.parse(reply), null, 1).replace(/\n +/g, '\n  ');
  const panels: Record<string, Panel> = {
    budget: {
      kind: 'table', caption: 'What the loop holds', rows: [
        { label: 'Steps', value: `${values.max_steps} at most` },
        { label: 'Tools', value: items.tools.join(', ') },
        { label: 'LLM', value: values.llm! },
        { label: 'As-of date', value: values.as_of!, time: true },
      ],
    },
    series: { kind: 'json', caption: 'The reply of the LLM, word for word', json: pretty(series.reply) },
    sum: { kind: 'json', caption: 'The second reply, word for word', json: pretty(sum.reply) },
    finish: { kind: 'json', caption: 'The third reply, word for word', json: pretty(finish.reply) },
    looked: {
      kind: 'table', caption: 'Exact values, each with its filing',
      rows: items.results.slice(0, 2).map((entry) => ({ label: entry.id, value: `${entry.label}: ${entry.display}` })).concat([{ label: 'Filing', value: filing }]),
    },
    computed: {
      kind: 'table', caption: 'Calculated by code, never by the LLM', rows: [
        { label: 'Inputs', value: `${items.results[0]!.id}, ${items.results[1]!.id}` },
        { label: 'Formula', value: items.results[2]!.computation!.split(' = ')[0]!, mono: true },
        { label: 'Result', value: items.results[2]!.display },
      ],
    },
    answer: {
      kind: 'table', caption: 'The recorded run', rows: [
        { label: 'Filing', value: `${story.filings[filing]!.company}, ${story.filings[filing]!.form}` },
        { label: 'Figures', value: `${values.figures_checked} checked: ${figures.join(', ')}` },
        { label: 'LLM replies', value: values.llm_replies! },
        { label: 'Time', value: values.total_seconds! },
      ],
    },
  };

  const scene: Scene = {
    id: 'agent',
    lane: 'agent',
    wide: withTools(wide, items.tools, 1, 30, 36, { first: 566, y: 89, pitch: 32 }, lampCount),
    phone: withTools(phone, items.tools, 2, 26, 30, { first: 176, y: 114, pitch: 32 }, lampCount),
    nodes: [
      {
        id: 'question', name: '', look: 'frame', notesBeside: true,
        explain: { title: 'When an agent helps', text: 'An agent is useful when one lookup is not enough. Growth needs two figures and a calculation.' },
      },
      {
        id: 'loop', name: 'Our loop', look: 'box', notesBeside: true,
        explain: { title: 'It cannot go on for ever', text: 'The loop is our own code. It counts the steps and adds the date. If no step is left, there is no answer, and the reply lists what was found.' },
      },
      {
        id: 'llm', name: 'LLM', notesBeside: true, act: LOOP,
        explain: { title: 'What the model may not do', text: 'It only chooses the next step and writes the last sentence. It cannot move the date, type a number into a calculation, or go on for ever.' },
      },
      {
        id: 'request', name: 'Request', look: 'tray', mono: true, act: LOOP,
        explain: { title: 'One action at a time', text: 'Each reply of the model holds one action with its arguments, and code reads it. An argument that is not known is refused, and the refused try still costs a step.' },
      },
      { id: 'tools', name: 'Our tools', look: 'frame', act: LOOP },
      ...items.tools.map((tool) => ({ id: `tool-${tool}`, name: tool, act: LOOP })),
      {
        id: 'sentence', name: 'The sentence of the LLM', look: 'box', act: CHECK,
        explain: {
          title: 'What the first try taught', text: 'The growth was right, yet refused twice: the sentence cited only the calculation, not its two revenues. Now a cited calculation also stands for its inputs. A check tuned on prepared replies fits the replies its author imagined.',
          link: { href: `${page('/flows/checking/')}?step=7`, label: 'See the refused sentences' },
        },
      },
      {
        id: 'check', name: 'Check', look: 'box', notesBeside: true, act: CHECK,
        explain: { title: 'The last sentence is not trusted either', text: 'Each figure in it must match a result that is cited in the same sentence. If one does not, the model gets one more try. After that there is no answer, and the reason is given.' },
      },
      {
        id: 'results', name: 'Results', look: 'box',
        explain: { title: 'Names, not numbers', text: 'Every result gets a short name. The model works with the names, and code puts the figures in.' },
      },
    ],
    lines: [
      { id: 'question-loop', from: 'question', to: 'loop' },
      { id: 'loop-llm', from: 'loop', to: 'llm', act: LOOP },
      { id: 'loop-request', from: 'loop', to: 'request', act: LOOP },
      { id: 'llm-request', from: 'llm', to: 'request', act: LOOP },
      { id: 'request-tools', from: 'request', to: 'tools', act: LOOP },
      { id: 'tools-results', from: 'tools', to: 'results', act: LOOP },
      { id: 'sentence-check', from: 'sentence', to: 'check', act: CHECK },
      ...compared.map((id) => ({ id, from: 'check', to: 'results', over: true, act: CHECK })),
      ...ties.map((id) => ({ id, from: 'results', to: 'results', over: true, onlyActive: true })),
    ],
    steps,
    remember: 'The model points, the code fetches, the code counts, the code checks.',
    onMap: ['agent', 'gateway'],
  };
  return { scene, panels, values };
}
