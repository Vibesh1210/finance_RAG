/**
 * The numbers flow (storyboard 3.4): an exact figure without a model.
 * Two acts share the picture. Act "lookup" follows Apple's net sales, act "quarter"
 * calculates Caterpillar's fourth quarter. Every value comes from stories/numbers.json, except the
 * rows that do not fit: they are real rows from the calendar (corpus.json) and from a recording.
 *
 * How movement explains here, for flows that copy this one:
 * - A row that fits lights up where it stands; rows that do not fit turn faint.
 * - What travels is a copy. The original stays in its table, so the way back to the source is visible.
 * - A number arrives where it is used, and only then the text speaks about the result.
 */
import { page, shortDate } from '../lib/links';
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
  const pieces = barPieces(items, bar.left, bar.width, 1.5);
  const spots: Record<string, Point> = { ...layout.spots };
  const tokenSizes: Record<string, [number, number]> = { ...layout.tokenSizes };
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
  height: 500,
  view: { x: 6, y: 2, w: 748, h: 492 },
  boxes: {
    question: { x: 8, y: 4, w: 744, h: 46 },
    'tray-company': { x: 8, y: 66, w: 150, h: 72 },
    'tray-period': { x: 174, y: 66, w: 178, h: 72 },
    'tray-metric': { x: 368, y: 66, w: 178, h: 72 },
    'tray-harmless': { x: 562, y: 66, w: 190, h: 72 },
    calendar: { x: 24, y: 168, w: 328, h: 108 },
    registry: { x: 368, y: 168, w: 360, h: 108 },
    facts: { x: 24, y: 306, w: 704, h: 94 },
    sentence: { x: 8, y: 432, w: 744, h: 60 },
    'q4-question': { x: 8, y: 4, w: 744, h: 46 },
    'q4-year': { x: 8, y: 82, w: 744, h: 118 },
    'q4-cut': { x: 8, y: 240, w: 744, h: 118 },
    'q4-sentence': { x: 8, y: 414, w: 744, h: 64 },
  },
  lines: {
    'period-calendar': [[263, 138], [263, 168]],
    'metric-registry': [[457, 138], [457, 168]],
    'calendar-facts': [[188, 276], [188, 306]],
    'registry-facts': [[536, 276], [536, 306]],
    'facts-sentence': [[376, 400], [376, 432]],
    'rest-sentence': [[650, 200], [650, 414]],
  },
  spots: {
    'ask-what': [68, 27], 'ask-company': [148, 27], 'ask-metric': [250, 27], 'ask-for': [342, 27], 'ask-period': [436, 27],
    'as-of': [664, 27], 'as-of-quarter': [664, 27],
    'in-company': [83, 117], 'in-period': [263, 117], 'in-metric': [457, 117],
    'in-harmless-first': [616, 117], 'in-harmless-second': [694, 117],
    'calendar-first': [188, 218], 'calendar-second': [188, 254],
    'fact-tag': [126, 332], 'fact-dates': [310, 332], 'fact-as-of': [548, 332],
    'fact-value': [278, 374], 'fact-filing': [456, 374],
    'fact-other-first': [126, 374], 'fact-other-second': [636, 374],
    'said-value': [440, 462], 'said-filing': [626, 462],
    'said-quarter': [450, 446],
  },
  tokenSizes: { 'other-year': [304, 30], year: [304, 30] },
};

const phone: Layout = {
  width: 360,
  height: 750,
  view: { x: 2, y: 2, w: 356, h: 746 },
  boxes: {
    question: { x: 4, y: 4, w: 352, h: 72 },
    'tray-company': { x: 4, y: 84, w: 172, h: 62 },
    'tray-harmless': { x: 184, y: 84, w: 172, h: 62 },
    'tray-period': { x: 4, y: 152, w: 172, h: 62 },
    'tray-metric': { x: 184, y: 152, w: 172, h: 62 },
    calendar: { x: 4, y: 236, w: 318, h: 104 },
    registry: { x: 44, y: 362, w: 312, h: 80 },
    facts: { x: 4, y: 464, w: 352, h: 148 },
    sentence: { x: 4, y: 634, w: 352, h: 112 },
    'q4-question': { x: 4, y: 4, w: 352, h: 104 },
    'q4-year': { x: 4, y: 136, w: 352, h: 112 },
    'q4-cut': { x: 4, y: 284, w: 352, h: 112 },
    'q4-sentence': { x: 4, y: 440, w: 352, h: 84 },
  },
  lines: {
    'period-calendar': [[90, 214], [90, 236]],
    'metric-registry': [[339, 214], [339, 362]],
    'calendar-facts': [[24, 340], [24, 464]],
    'registry-facts': [[200, 442], [200, 464]],
    'facts-sentence': [[180, 612], [180, 634]],
    'rest-sentence': [[316, 248], [316, 440]],
  },
  spots: {
    'ask-what': [52, 24], 'ask-company': [132, 24], 'ask-metric': [234, 24], 'ask-for': [326, 24], 'ask-period': [76, 57],
    'as-of': [270, 54], 'as-of-quarter': [96, 84],
    'in-company': [90, 125], 'in-period': [90, 193], 'in-metric': [270, 193],
    'in-harmless-first': [240, 125], 'in-harmless-second': [314, 125],
    'calendar-first': [163, 284], 'calendar-second': [163, 319],
    'fact-tag': [96, 485], 'fact-dates': [128, 519], 'fact-as-of': [270, 485],
    'fact-value': [86, 589], 'fact-filing': [256, 589],
    'fact-other-first': [82, 554], 'fact-other-second': [226, 554],
    'said-value': [205, 679], 'said-filing': [108, 721],
    'said-quarter': [205, 485],
  },
  tokenSizes: { 'other-year': [302, 30], year: [302, 30] },
};

const word = (id: string, at: string, label: string, tone: Token['tone'] = 'plain'): Token => ({ id, at, label, tone });

/** Real rows that were looked at and do not fit. They show what the lookup leaves out. */
export type OtherRows = {
  /** All years of the company in the calendar table, in order. */
  years: { label: string; start: string; end: string }[];
  /** A fact with another tag: Apple's operating cash flow, from the recording aapl-cash-q3. */
  otherTag: { name: string; value: number; until: string };
};

export function numbersFlow(story: Story, items: NumbersItems, others: OtherRows): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const { fact, registry, fourth_quarter: q4 } = items;
  const said = (kind: string, nth = 0): string => {
    const word = items.words.filter((entry) => entry.kind === kind)[nth];
    if (!word) throw new Error(`stories/numbers: the picture needs one more word of kind "${kind}"`);
    return word.text;
  };
  const otherYear = others.years.find((year) => year.label !== items.calendar.period);
  if (!otherYear) throw new Error('stories/numbers: the calendar picture needs a second year');
  const filingOf = (accession: string) => {
    const found = story.filings[accession];
    if (!found) throw new Error(`stories/numbers: filing ${accession} is not listed`);
    return found;
  };
  const grouped = new Intl.NumberFormat('en-US');
  const source = filingOf(fact.accession);
  // The words come from the story as text, so they may hold a year. They are handed on as values.
  const values: Story['values'] = {
    ...story.values,
    word_what: said('harmless'),
    word_company: said('company'),
    word_metric: said('metric'),
    word_for: said('harmless', 1),
    word_period: said('period'),
    year_row: `${items.calendar.period}: ${story.values.period_start} to ${story.values.period_end}`,
    other_year_row: `${otherYear.label}: ${shortDate(otherYear.start)} to ${shortDate(otherYear.end)}`,
    other_tag_value: grouped.format(others.otherTag.value),
    other_company_value: q4.year.display,
    source_form: source.form,
    source_day: shortDate(source.public_at),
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
  const registryNote = { registry: ['{values.tag_first}', '{values.tag_second}'] };
  /** The tables hold their rows from the start. A lookup only changes how a row looks. */
  const years = (looked: boolean): Token[] => [
    { id: 'other-year', at: 'calendar-first', label: '{values.other_year_row}', tone: looked ? 'faint' : 'plain' },
    { id: 'year', at: 'calendar-second', label: '{values.year_row}', tone: looked ? 'solid' : 'plain' },
  ];
  const facts = (looked: boolean): Token[] => [
    { id: 'other-tag', at: 'fact-other-first', label: '{values.other_tag_value}', tone: looked ? 'faint' : 'plain', mono: true },
    { id: 'other-company', at: 'fact-other-second', label: '{values.other_company_value}', tone: looked ? 'faint' : 'plain', mono: true },
    { id: 'row-value', at: 'fact-value', label: '{values.value_exact}', tone: looked ? 'solid' : 'plain', mono: true },
    { id: 'row-filing', at: 'fact-filing', label: '{values.accession}', tone: looked ? 'lane' : 'plain', mono: true },
  ];
  const found: Token[] = [
    { id: 'tag', at: 'fact-tag', label: 'tag', tone: 'lane', via: 'registry-facts' },
    { id: 'dates', at: 'fact-dates', label: '{values.period_start} to {values.period_end}', tone: 'lane', via: 'calendar-facts' },
    asOf('fact-as-of'),
  ];
  const figure = (at: string, label: string, tone: Token['tone']): Token => ({ id: 'value', at, label, tone, mono: true });
  const filing = (at: string): Token => ({ id: 'filing', at, label: '{values.accession}', mono: true });

  /** One solid bar for the year. Then three pieces are taken away, and only the rest stays solid. */
  const pieces = (cut: boolean): Token[] => [
    { id: 'piece-first', at: `piece-first-${cut ? 'cut' : 'in-year'}`, label: cut ? '{values.q4_first} {values.q4_first_value}' : '', tone: cut ? 'lane' : 'solid', mono: true },
    { id: 'piece-second', at: `piece-second-${cut ? 'cut' : 'in-year'}`, label: cut ? '{values.q4_second} {values.q4_second_value}' : '', tone: cut ? 'lane' : 'solid', mono: true },
    { id: 'piece-third', at: `piece-third-${cut ? 'cut' : 'in-year'}`, label: cut ? '{values.q4_third} {values.q4_third_value}' : '', tone: cut ? 'lane' : 'solid', mono: true },
    { id: 'piece-rest', at: 'piece-rest-in-year', label: cut ? '{values.q4_rest}' : '', tone: 'solid', mono: true },
  ];
  const q4Notes = { 'q4-question': ['{values.q4_question}'], 'q4-year': ['{values.q4_year_value} million dollars'] };

  const steps: Step[] = [
    {
      id: 'words', act: LOOKUP, title: 'Account for every word',
      text: 'Every word must be accounted for. One unknown word is enough to hold back the figure.',
      active: ['tray-company', 'tray-period', 'tray-metric', 'tray-harmless'], lines: [],
      tokens: [...inTrays, asOf('as-of'), ...years(false), ...facts(false)], notes: question,
      panel: { kind: 'table', ref: 'words' }, source: 'HLD 8.3',
    },
    {
      id: 'calendar', act: LOOKUP, title: 'Look up the dates',
      text: "The dates are looked up in a table. Apple's year is not the calendar year.",
      active: ['tray-period', 'calendar'], lines: ['period-calendar'],
      tokens: [...inTrays, asOf('as-of'), ...years(true), ...facts(false)], notes: question,
      panel: { kind: 'table', ref: 'calendar' }, term: 'fiscal-year', source: 'HLD 8.3',
    },
    {
      id: 'registry', act: LOOKUP, title: 'Look up the tag',
      text: 'A list says which tag Apple uses. For Apple, net sales and revenue are the same line.',
      active: ['tray-metric', 'registry'], lines: ['metric-registry'],
      tokens: [...inTrays, asOf('as-of'), ...years(true), ...facts(false)], notes: { ...question, ...registryNote },
      panel: { kind: 'table', ref: 'registry' }, term: 'xbrl', source: 'LLD numbers_engine, 2',
    },
    {
      id: 'fact', act: LOOKUP, title: 'Find the one row that fits',
      text: 'Tag, dates and as-of date must all fit. One row is left: {values.value_exact}.',
      active: ['facts'], lines: ['calendar-facts', 'registry-facts'],
      tokens: [...inTrays, ...years(true), ...found, ...facts(true)], notes: { ...question, ...registryNote },
      panel: { kind: 'table', ref: 'fact' }, term: 'as-of-date', source: 'HLD 8.3',
    },
    {
      id: 'sentence', act: LOOKUP, title: 'Fill a fixed sentence',
      text: 'Code fills a fixed sentence. No model took part.',
      active: ['facts', 'sentence'], lines: ['facts-sentence'],
      tokens: [
        ...inTrays, ...years(true), ...found, ...facts(true),
        { ...figure('said-value', '{values.value_exact}', 'solid'), via: 'facts-sentence' },
        { ...filing('said-filing'), via: 'facts-sentence' },
      ],
      notes: { ...question, ...registryNote, sentence: ['{values.answer_start}'] },
      panel: { kind: 'table', ref: 'copied' }, term: 'accession-number', source: 'HLD 8.3',
    },
    {
      id: 'answer', act: LOOKUP, title: 'The answer, with its source',
      text: 'The filing ID travels with the number from start to end.',
      active: ['sentence'], lines: [],
      tokens: [...inTrays, ...years(true), ...found, ...facts(true), figure('said-value', '{values.answer_value}', 'solid'), filing('said-filing')],
      notes: { ...question, ...registryNote, sentence: ['{values.answer_start}'] },
      panel: { kind: 'passage', ref: 'answer' }, source: 'HLD 8.3',
    },
    {
      id: 'year', act: QUARTER, title: 'A quarter that nobody files',
      text: 'Second case: nobody files a fourth quarter alone. The year is filed.',
      active: ['q4-year'], lines: [], tokens: [...pieces(false), asOf('as-of-quarter')], notes: q4Notes,
      panel: { kind: 'table', ref: 'year' }, source: 'HLD 3.3',
    },
    {
      id: 'cut', act: QUARTER, title: 'Take away what was filed',
      text: 'The first three quarters are filed, each in its own report. Code takes them away from the year.',
      active: ['q4-year', 'q4-cut'], lines: [], tokens: [...pieces(true), asOf('as-of-quarter')], notes: q4Notes,
      panel: { kind: 'table', ref: 'quarters' }, source: 'HLD 8.3',
    },
    {
      id: 'subtract', act: QUARTER, title: 'The rest is the fourth quarter',
      text: 'Code subtracts three quarters from the year: ${values.q4_rest} million. All four filings are cited.',
      active: ['q4-sentence'], lines: ['rest-sentence'],
      tokens: [...pieces(true), asOf('as-of-quarter'), { id: 'rest-value', at: 'said-quarter', label: '{values.q4_answer_value}', tone: 'solid', mono: true, via: 'rest-sentence' }],
      notes: { ...q4Notes, 'q4-sentence': ['{values.q4_answer_start}'] },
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
        { label: 'Does not fit', value: value('other_year_row') },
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
      kind: 'table', caption: 'Three rows of the facts table', rows: [
        { label: 'Fits', value: `${fact.display} dollars`, mono: true },
        { label: 'Known as of', value: value('as_of'), time: true },
        { label: value('other_tag_value'), value: `Another tag: ${others.otherTag.name}, until ${shortDate(others.otherTag.until)}` },
        { label: value('other_company_value'), value: `Another company: Caterpillar, ${q4.year.period}` },
      ],
    },
    copied: {
      kind: 'table', caption: 'What is copied into the sentence', rows: [
        { label: 'Value', value: `${fact.display} dollars`, mono: true },
        { label: 'Period', value: `${shortDate(fact.start)} to ${shortDate(fact.end)}` },
        { label: 'Filing', value: fact.accession, mono: true },
        { label: 'Public since', value: value('source_day'), time: true },
      ],
    },
    answer: {
      kind: 'passage', caption: 'The recorded answer', text: value('answer_text'),
      origin: `${source.company}, ${source.form}, public since ${value('source_day')}. Recorded: ${value('total_ms')}.`,
      link: { label: 'Open the filing at sec.gov', href: source.url },
    },
    year: {
      kind: 'table', caption: 'The filed year, in millions of dollars', rows: [
        { label: 'Company', value: 'Caterpillar' },
        { label: 'Year', value: q4.year.period },
        { label: 'Revenue', value: value('q4_year_value'), mono: true },
        { label: 'Filing', value: q4.year.accession, mono: true },
      ],
    },
    quarters: {
      kind: 'table', caption: 'Three filed quarters, in millions of dollars', rows: q4.quarters.map((quarter, i) => {
        const name = ['first', 'second', 'third'][i]!;
        const report = filingOf(quarter.accession);
        return { label: `${value(`q4_${name}`)}: ${value(`q4_${name}_value`)}`, value: `${report.form}, public since ${shortDate(report.public_at)}` };
      }),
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
    wide: withBar(wide, items, { left: 22, width: 716, height: 48, yearY: 162, cutY: 316 }),
    phone: withBar(phone, items, { left: 14, width: 332, height: 48, yearY: 212, cutY: 360 }),
    nodes: [
      {
        id: 'question', name: '', look: 'frame', notesBeside: true, act: LOOKUP,
        explain: { title: 'A question and a date', text: 'Every question is asked as of a day. Only what was public on that day may be used.', link: { href: page('/flows/as-of/'), label: 'See why the date matters' } },
      },
      {
        id: 'tray-company', name: 'Company', look: 'tray', act: LOOKUP,
        explain: { title: 'Whose figure', text: 'Only the companies of the collection are known. If another name stands here, the system says that it does not cover it.' },
      },
      {
        id: 'tray-period', name: 'Period', look: 'tray', act: LOOKUP,
        explain: { title: 'Which stretch of time', text: 'A year or a quarter. If the words could mean two periods, such as a calendar year or a fiscal year, the system asks back.' },
      },
      {
        id: 'tray-metric', name: 'Metric', look: 'tray', act: LOOKUP,
        explain: { title: 'What is measured', text: 'Net sales and revenue are not always the same. Where a company reports both, one is never given in place of the other.' },
      },
      {
        id: 'tray-harmless', name: 'Harmless', look: 'tray', act: LOOKUP,
        explain: { title: 'Words that change nothing', text: 'They stand in a closed list. A list of dangerous words would never be complete. With a list of harmless words, a gap costs an answer and never makes a wrong one.' },
      },
      {
        id: 'calendar', name: 'Calendar', look: 'box', act: LOOKUP,
        explain: { title: 'The first and last day of every period', text: 'Each company ends its year on its own date. So the dates are read from this table and never worked out by a rule.' },
      },
      {
        id: 'registry', name: 'Registry', look: 'box', mono: true, act: LOOKUP,
        explain: { title: 'Which tag means what', text: 'Companies tag the same idea with different names. This list says which tag to use for which company. An AI agent wrote it, and no second reader has checked it yet.' },
      },
      {
        id: 'facts', name: 'Facts', look: 'box', act: LOOKUP,
        explain: { title: 'Three things must fit', text: 'The tag, the first and last day, and the as-of date, all at the same time. If one does not fit, there is no answer, and the system says why.', link: { href: page('/glossary/#fact'), label: 'What a fact is' } },
      },
      {
        id: 'sentence', name: 'Answer', look: 'box', notesBeside: true, act: LOOKUP,
        explain: { title: 'Why no model is used', text: 'A wrong number looks exactly like a right one. So this part of the system does not estimate. It looks one figure up, or it says that it has none.' },
      },
      {
        id: 'q4-question', name: '', look: 'frame', notesBeside: true, act: QUARTER,
        explain: { title: 'Why this one is harder', text: 'Companies file a report for three quarters and one for the whole year. No report covers the fourth quarter alone, so there is nothing to look up.' },
      },
      {
        id: 'q4-year', name: 'The year, filed', look: 'box', notesBeside: true, act: QUARTER,
        explain: { title: 'From the annual report', text: 'The bar is the whole year. The pieces have widths that follow the figures, so the picture is drawn to scale.' },
      },
      {
        id: 'q4-cut', name: 'Three quarters, each filed', look: 'box', act: QUARTER,
        explain: { title: 'They must fill the year', text: 'The quarters have to follow each other without a gap and start with the year. If one is missing, nothing is calculated.' },
      },
      {
        id: 'q4-sentence', name: 'Answer', look: 'box', notesBeside: true, act: QUARTER,
        explain: { title: 'An honest miss', text: 'The evaluation expects {values.miss_key}, a rounded figure from the press release. Code calculated {values.q4_answer_value} from four filings, so this answer counts as a miss.', link: { href: `${page('/results/')}#whole-answers`, label: 'See how answers are scored' } },
      },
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
        asOf('as-of'), ...years(false), ...facts(false),
      ],
    },
    steps,
    remember: 'Words into trays, three lookups, one sentence.',
    onMap: ['numbers', 'database'],
  };
  return { scene, panels, values };
}
