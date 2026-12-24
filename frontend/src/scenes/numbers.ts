/**
 * The numbers flow (storyboard 3.4): an exact figure without a model.
 * Two acts share the picture. Act "lookup" follows Apple's net sales, act "quarter"
 * calculates Caterpillar's fourth quarter. Every value comes from stories/numbers.json.
 */
import { shortDate } from '../lib/links';
import type { NumbersItems, Story } from '../lib/schemas';
import type { Layout, Panel, Point, Scene, Step, Token } from '../lib/scene';

const LOOKUP = 'lookup';
const QUARTER = 'quarter';

/** The bar of the year, cut into pieces whose widths follow the figures. */
function barPieces(items: NumbersItems, left: number, width: number, gap: number) {
  const { year, quarters, result } = items.fourth_quarter;
  const share = (value: number) => (value / year.value) * width;
  let at = left;
  return [...quarters.map((quarter) => quarter.value), result.value].map((value) => {
    const piece = { middle: at + share(value) / 2, width: share(value) - gap };
    at += share(value);
    return piece;
  });
}

const PIECES = ['piece-first', 'piece-second', 'piece-third', 'piece-rest'];

function withBar(layout: Layout, items: NumbersItems, bar: { left: number; width: number; height: number; yearY: number; cutY: number }): Layout {
  const pieces = barPieces(items, bar.left, bar.width, 2);
  const spots: Record<string, Point> = { ...layout.spots };
  const tokenSizes: Record<string, [number, number]> = {};
  pieces.forEach((piece, i) => {
    spots[`${PIECES[i]}-in-year`] = [piece.middle, bar.yearY];
    spots[`${PIECES[i]}-cut`] = [piece.middle, bar.cutY];
    tokenSizes[PIECES[i]!] = [piece.width, bar.height];
  });
  // The box of the filed quarters is as wide as their pieces. The rest falls past it, to the answer.
  const third = pieces[2]!;
  const cut = layout.boxes['q4-cut']!;
  const boxes = { ...layout.boxes, 'q4-cut': { ...cut, w: third.middle + third.width / 2 + (bar.left - cut.x) - cut.x } };
  return { ...layout, boxes, spots, tokenSizes };
}

const wide: Layout = {
  width: 760,
  height: 492,
  boxes: {
    question: { x: 8, y: 4, w: 744, h: 46 },
    'tray-company': { x: 8, y: 66, w: 150, h: 72 },
    'tray-period': { x: 174, y: 66, w: 178, h: 72 },
    'tray-metric': { x: 368, y: 66, w: 178, h: 72 },
    'tray-harmless': { x: 562, y: 66, w: 190, h: 72 },
    calendar: { x: 60, y: 170, w: 292, h: 98 },
    registry: { x: 368, y: 170, w: 324, h: 98 },
    facts: { x: 60, y: 300, w: 632, h: 92 },
    sentence: { x: 8, y: 424, w: 744, h: 60 },
    'q4-question': { x: 8, y: 4, w: 744, h: 46 },
    'q4-year': { x: 8, y: 74, w: 744, h: 118 },
    'q4-cut': { x: 8, y: 224, w: 744, h: 118 },
    'q4-sentence': { x: 8, y: 390, w: 744, h: 64 },
  },
  lines: {
    'period-calendar': [[263, 138], [263, 170]],
    'metric-registry': [[457, 138], [457, 170]],
    'calendar-facts': [[206, 268], [206, 300]],
    'registry-facts': [[530, 268], [530, 300]],
    'facts-sentence': [[376, 392], [376, 424]],
    'rest-sentence': [[650, 192], [650, 390]],
  },
  spots: {
    'ask-what': [68, 27], 'ask-company': [148, 27], 'ask-metric': [250, 27], 'ask-for': [342, 27], 'ask-period': [436, 27],
    'as-of': [664, 27], 'as-of-quarter': [664, 27],
    'in-company': [83, 117], 'in-period': [263, 117], 'in-metric': [457, 117],
    'in-harmless-first': [616, 117], 'in-harmless-second': [694, 117],
    'fact-tag': [186, 328], 'fact-dates': [354, 328], 'fact-as-of': [570, 328],
    'fact-value': [236, 368], 'fact-filing': [418, 368],
    'said-value': [440, 454], 'said-filing': [626, 454],
  },
};

const phone: Layout = {
  width: 360,
  height: 702,
  boxes: {
    question: { x: 4, y: 4, w: 352, h: 72 },
    'tray-company': { x: 4, y: 84, w: 172, h: 66 },
    'tray-period': { x: 184, y: 84, w: 172, h: 66 },
    'tray-harmless': { x: 4, y: 156, w: 172, h: 66 },
    'tray-metric': { x: 184, y: 156, w: 172, h: 66 },
    calendar: { x: 4, y: 246, w: 160, h: 84 },
    registry: { x: 44, y: 350, w: 312, h: 84 },
    facts: { x: 4, y: 456, w: 352, h: 114 },
    sentence: { x: 4, y: 592, w: 352, h: 106 },
    'q4-question': { x: 4, y: 4, w: 352, h: 104 },
    'q4-year': { x: 4, y: 136, w: 352, h: 112 },
    'q4-cut': { x: 4, y: 280, w: 352, h: 112 },
    'q4-sentence': { x: 4, y: 436, w: 352, h: 78 },
  },
  lines: {
    'period-calendar': [[184, 134], [180, 134], [180, 234], [84, 234], [84, 246]],
    'metric-registry': [[270, 222], [270, 350]],
    'calendar-facts': [[24, 330], [24, 456]],
    'registry-facts': [[200, 434], [200, 456]],
    'facts-sentence': [[180, 570], [180, 592]],
    'rest-sentence': [[304, 248], [304, 436]],
  },
  spots: {
    'ask-what': [52, 24], 'ask-company': [132, 24], 'ask-metric': [234, 24], 'ask-for': [326, 24], 'ask-period': [76, 57],
    'as-of': [270, 54], 'as-of-quarter': [96, 84],
    'in-company': [90, 128], 'in-period': [270, 128], 'in-metric': [270, 200],
    'in-harmless-first': [60, 200], 'in-harmless-second': [134, 200],
    'fact-tag': [96, 477], 'fact-dates': [128, 512], 'fact-as-of': [270, 477],
    'fact-value': [86, 547], 'fact-filing': [256, 547],
    'said-value': [206, 640], 'said-filing': [184, 673],
  },
};

const word = (id: string, at: string, label: string, tone: Token['tone'] = 'plain'): Token => ({ id, at, label, tone });

export function numbersFlow(story: Story, items: NumbersItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const { fact, registry, fourth_quarter: q4 } = items;
  const said = (kind: string, nth = 0): string => {
    const word = items.words.filter((entry) => entry.kind === kind)[nth];
    if (!word) throw new Error(`stories/numbers: the picture needs one more word of kind "${kind}"`);
    return word.text;
  };
  // The words come from the story as text, so they may hold a year. They are handed on as values.
  const values: Story['values'] = {
    ...story.values,
    word_what: said('harmless'),
    word_company: said('company'),
    word_metric: said('metric'),
    word_for: said('harmless', 1),
    word_period: said('period'),
  };
  /** A value that a panel shows. */
  const value = (key: string): string => {
    const found = values[key];
    if (found === undefined) throw new Error(`stories/numbers has no value "${key}"`);
    return found;
  };

  const asOf = (at: string): Token => ({ id: 'as-of', at, label: 'as of {values.as_of}', tone: 'time', mono: true });
  const inTrays: Token[] = [
    word('what', 'in-harmless-first', '{values.word_what}'),
    word('company', 'in-company', '{values.word_company}', 'lane'),
    word('metric', 'in-metric', '{values.word_metric}', 'lane'),
    word('for', 'in-harmless-second', '{values.word_for}'),
    word('period', 'in-period', '{values.word_period}', 'lane'),
  ];
  const question = { question: ['{values.question}'] };
  const calendar = { calendar: ['{values.period_start}', 'to {values.period_end}'] };
  const registryNote = { registry: ['{values.tag_first}', '{values.tag_second}'] };
  const found: Token[] = [
    { id: 'tag', at: 'fact-tag', label: 'tag', tone: 'lane', via: 'registry-facts' },
    { id: 'dates', at: 'fact-dates', label: '{values.period_start} to {values.period_end}', tone: 'lane', via: 'calendar-facts' },
    asOf('fact-as-of'),
  ];
  const figure = (at: string, label: string, tone: Token['tone']): Token => ({ id: 'value', at, label, tone, mono: true });
  const filing = (at: string): Token => ({ id: 'filing', at, label: '{values.accession}', mono: true });

  const pieces = (cut: boolean): Token[] => [
    { id: 'piece-first', at: `piece-first-${cut ? 'cut' : 'in-year'}`, label: cut ? '{values.q4_first_value}' : '', tone: 'lane', mono: true },
    { id: 'piece-second', at: `piece-second-${cut ? 'cut' : 'in-year'}`, label: cut ? '{values.q4_second_value}' : '', tone: 'lane', mono: true },
    { id: 'piece-third', at: `piece-third-${cut ? 'cut' : 'in-year'}`, label: cut ? '{values.q4_third_value}' : '', tone: 'lane', mono: true },
    { id: 'piece-rest', at: 'piece-rest-in-year', label: cut ? '{values.q4_rest}' : '', tone: cut ? 'solid' : 'lane', mono: true },
  ];
  const q4Notes = { 'q4-question': ['{values.q4_question}'], 'q4-year': ['{values.q4_year_value} million dollars'] };

  const steps: Step[] = [
    {
      id: 'words', act: LOOKUP, title: 'Account for every word',
      text: 'Every word must be accounted for. One unknown word is enough to hold back the figure.',
      active: ['tray-company', 'tray-period', 'tray-metric', 'tray-harmless'], lines: [],
      tokens: [...inTrays, asOf('as-of')], notes: question, panel: { kind: 'table', ref: 'words' }, source: 'HLD 8.3',
    },
    {
      id: 'calendar', act: LOOKUP, title: 'Look up the dates',
      text: "The dates are looked up in a table. Apple's year is not the calendar year.",
      active: ['tray-period', 'calendar'], lines: ['period-calendar'],
      tokens: [...inTrays, asOf('as-of')], notes: { ...question, ...calendar },
      panel: { kind: 'table', ref: 'calendar' }, term: 'fiscal-year', source: 'HLD 8.3',
    },
    {
      id: 'registry', act: LOOKUP, title: 'Look up the tag',
      text: 'A list says which tag Apple uses. For Apple, net sales and revenue are the same line.',
      active: ['tray-metric', 'registry'], lines: ['metric-registry'],
      tokens: [...inTrays, asOf('as-of')], notes: { ...question, ...calendar, ...registryNote },
      panel: { kind: 'table', ref: 'registry' }, term: 'xbrl', source: 'LLD numbers_engine, 2',
    },
    {
      id: 'fact', act: LOOKUP, title: 'Find the one row that fits',
      text: 'Tag, dates and as-of date must all fit. One row is left: {values.value_exact}.',
      active: ['facts'], lines: ['calendar-facts', 'registry-facts'],
      tokens: [...inTrays, ...found, figure('fact-value', '{values.value_exact}', 'solid'), filing('fact-filing')],
      notes: { ...question, ...calendar, ...registryNote },
      panel: { kind: 'table', ref: 'fact' }, term: 'as-of-date', source: 'HLD 8.3',
    },
    {
      id: 'sentence', act: LOOKUP, title: 'Fill a fixed sentence',
      text: 'Code fills a fixed sentence. No model took part.',
      active: ['facts', 'sentence'], lines: ['facts-sentence'],
      tokens: [
        ...inTrays, ...found,
        { ...figure('said-value', '{values.value_exact}', 'solid'), via: 'facts-sentence' },
        { ...filing('said-filing'), via: 'facts-sentence' },
      ],
      notes: { ...question, ...calendar, ...registryNote, sentence: ['{values.answer_start}'] },
      panel: { kind: 'table', ref: 'fact' }, term: 'accession-number', source: 'HLD 8.3',
    },
    {
      id: 'answer', act: LOOKUP, title: 'The answer, with its source',
      text: 'The filing ID travels with the number from start to end.',
      active: ['sentence'], lines: [],
      tokens: [...inTrays, ...found, figure('said-value', '{values.answer_value}', 'solid'), filing('said-filing')],
      notes: { ...question, ...calendar, ...registryNote, sentence: ['{values.answer_start}'] },
      panel: { kind: 'passage', ref: 'answer' }, source: 'HLD 8.3',
    },
    {
      id: 'year', act: QUARTER, title: 'A quarter that nobody files',
      text: 'Second case: nobody files a fourth quarter alone. The year is filed.',
      active: ['q4-year'], lines: [], tokens: [...pieces(false), asOf('as-of-quarter')], notes: q4Notes,
      panel: { kind: 'table', ref: 'year' }, source: 'HLD 3.3',
    },
    {
      id: 'subtract', act: QUARTER, title: 'Code subtracts',
      text: 'Code subtracts three quarters from the year: ${values.q4_rest} million. All four filings are cited.',
      active: ['q4-sentence'], lines: ['rest-sentence'], tokens: [...pieces(true), asOf('as-of-quarter')],
      notes: { ...q4Notes, 'q4-sentence': ['{values.q4_answer_start} {values.q4_answer_value}'] },
      panel: { kind: 'formula', ref: 'subtraction' }, source: 'HLD 8.3',
    },
  ];

  const panels: Record<string, Panel> = {
    words: { kind: 'table', caption: 'How each word is sorted', rows: items.words.map((entry) => ({ label: entry.text, value: entry.kind })) },
    calendar: {
      kind: 'table', caption: 'One row of the calendar table', rows: [
        { label: 'Company', value: items.calendar.ticker },
        { label: 'Period', value: items.calendar.period },
        { label: 'First day', value: shortDate(items.calendar.start) },
        { label: 'Last day', value: shortDate(items.calendar.end) },
      ],
    },
    registry: {
      kind: 'table', caption: 'One row of the metric registry', rows: [
        { label: 'Company', value: registry.ticker },
        { label: 'Words', value: registry.metric },
        { label: 'Tag', value: registry.tag, mono: true },
      ],
    },
    fact: {
      kind: 'table', caption: 'One row of the facts table', rows: [
        { label: 'Value', value: `${fact.display} dollars`, mono: true },
        { label: 'Period', value: `${shortDate(fact.start)} to ${shortDate(fact.end)}` },
        { label: 'Filing', value: fact.accession, mono: true },
        { label: 'Known as of', value: value('as_of'), time: true },
      ],
    },
    answer: { kind: 'passage', caption: 'The recorded answer', text: value('answer_text'), origin: `Recorded: ${value('total_ms')}` },
    year: {
      kind: 'table', caption: 'The filed year, in millions of dollars', rows: [
        { label: 'Company', value: 'Caterpillar' },
        { label: 'Year', value: q4.year.period },
        { label: 'Revenue', value: value('q4_year_value'), mono: true },
        { label: 'Filing', value: q4.year.accession, mono: true },
      ],
    },
    subtraction: {
      kind: 'formula', caption: 'In millions of dollars, each line from its own filing',
      terms: [
        { sign: '', value: value('q4_year_value'), label: value('q4_year'), origin: q4.year.accession },
        ...['first', 'second', 'third'].map((name, i) => ({
          sign: '−', value: value(`q4_${name}_value`), label: value(`q4_${name}`), origin: q4.quarters[i]!.accession,
        })),
      ],
      result: { value: value('q4_rest'), label: value('q4_fourth') },
    },
  };

  const scene: Scene = {
    id: 'numbers',
    lane: 'numbers',
    wide: withBar(wide, items, { left: 22, width: 716, height: 48, yearY: 154, cutY: 298 }),
    phone: withBar(phone, items, { left: 14, width: 332, height: 48, yearY: 212, cutY: 356 }),
    nodes: [
      { id: 'question', name: '', look: 'frame', notesBeside: true, act: LOOKUP },
      { id: 'tray-company', name: 'Company', look: 'tray', act: LOOKUP },
      { id: 'tray-period', name: 'Period', look: 'tray', act: LOOKUP },
      { id: 'tray-metric', name: 'Metric', look: 'tray', act: LOOKUP },
      { id: 'tray-harmless', name: 'Harmless', look: 'tray', act: LOOKUP },
      { id: 'calendar', name: 'Calendar', look: 'box', act: LOOKUP },
      { id: 'registry', name: 'Registry', look: 'box', mono: true, act: LOOKUP },
      { id: 'facts', name: 'Facts', look: 'box', act: LOOKUP },
      { id: 'sentence', name: 'Answer', look: 'box', notesBeside: true, act: LOOKUP },
      { id: 'q4-question', name: '', look: 'frame', notesBeside: true, act: QUARTER },
      { id: 'q4-year', name: 'The year, filed', look: 'box', notesBeside: true, act: QUARTER },
      { id: 'q4-cut', name: 'Three quarters, each filed', look: 'box', act: QUARTER },
      { id: 'q4-sentence', name: 'Answer', look: 'box', notesBeside: true, act: QUARTER },
    ],
    lines: [
      { id: 'period-calendar', from: 'tray-period', to: 'calendar', act: LOOKUP },
      { id: 'metric-registry', from: 'tray-metric', to: 'registry', act: LOOKUP },
      { id: 'calendar-facts', from: 'calendar', to: 'facts', act: LOOKUP },
      { id: 'registry-facts', from: 'registry', to: 'facts', act: LOOKUP },
      { id: 'facts-sentence', from: 'facts', to: 'sentence', act: LOOKUP },
      { id: 'rest-sentence', from: 'q4-year', to: 'q4-sentence', act: QUARTER },
    ],
    opening: {
      act: LOOKUP, active: ['question'], lines: [],
      tokens: [
        word('what', 'ask-what', '{values.word_what}'),
        word('company', 'ask-company', '{values.word_company}', 'lane'),
        word('metric', 'ask-metric', '{values.word_metric}', 'lane'),
        word('for', 'ask-for', '{values.word_for}'),
        word('period', 'ask-period', '{values.word_period}', 'lane'),
        asOf('as-of'),
      ],
    },
    steps,
    remember: 'Words into trays, three lookups, one sentence.',
    onMap: ['numbers', 'database'],
  };
  return { scene, panels, values };
}
