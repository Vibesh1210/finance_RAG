/**
 * The as-of flow (storyboard 3.8): two clocks. Act "clocks" follows one figure of Johnson & Johnson
 * and its revision, act "text" two documents of Caterpillar, act "query" the filter in the database.
 * Every place on a time line is calculated from the dates in stories/as-of.json.
 */
import { longDate, page, shortDate } from '../lib/links';
import type { AsOfItems, Story } from '../lib/schemas';
import type { Layout, Panel, Point, Scene, Step, Tick, Token } from '../lib/scene';
import { cardsOn, DAY, LINE, placeOf, share, STAMP, type Drag, type Track } from './as-of-date';

const CLOCKS = 'clocks';
const TEXT = 'text';
const QUERY = 'query';

const isoDay = (moment: number) => new Date(moment).toISOString().slice(0, 10);
const shifted = (iso: string, days: number) => isoDay(Date.parse(iso.slice(0, 10)) + days * DAY);

/** The first and last day of each time line. */
function spans(items: AsOfItems) {
  const [press, report] = documents(items);
  return {
    clocks: { from: `${items.period.start.slice(0, 4)}-01-01`, to: shifted(items.stops[2]!.as_of, 31) },
    text: { from: shifted(press.public_at, -3), to: shifted(report.public_at, 3) },
  };
}

function documents(items: AsOfItems) {
  const of = (kind: string) => items.text.documents.find((entry) => entry.kind === kind)!;
  return [of('press_release'), of('report')] as const;
}

const TRACKS: { wide: Track; phone: Track } = { wide: { x: 20, w: 720 }, phone: { x: 14, w: 332 } };

/** What the slider of step 6 needs, in the browser too. */
export function asOfDrag(items: AsOfItems): Drag {
  return {
    step: 'drag',
    ...spans(items).clocks,
    tracks: TRACKS,
    versions: items.figures.map((figure, i) => ({ from: figure.public_at, box: i ? 'second' : 'first', display: figure.display })),
    nothing: items.stops.find((stop) => stop.shows === null)!.display,
    stops: items.stops.map((stop) => ({ as_of: stop.as_of, label: shortDate(stop.as_of) })),
  };
}

const wide: Layout = {
  width: 760,
  height: 484,
  boxes: {
    about: { x: 8, y: 4, w: 744, h: 124 },
    'about-axis': { x: 20, y: 66, w: 720, h: 24 },
    'text-question': { x: 8, y: 4, w: 744, h: 124 },
    known: { x: 8, y: 144, w: 744, h: 270 },
    'known-axis': { x: 20, y: 218, w: 720, h: 24 },
    'text-axis': { x: 20, y: 218, w: 720, h: 24 },
    first: { x: 0, y: 264, w: 156, h: 120 },
    second: { x: 0, y: 264, w: 156, h: 120 },
    press: { x: 0, y: 264, w: 156, h: 120 },
    report: { x: 0, y: 264, w: 156, h: 120 },
    answer: { x: 8, y: 430, w: 744, h: 50 },
    'text-answer': { x: 8, y: 430, w: 744, h: 50 },
    'lane-numbers': { x: 8, y: 60, w: 232, h: 56 },
    'lane-text': { x: 264, y: 60, w: 232, h: 56 },
    'lane-graph': { x: 520, y: 60, w: 232, h: 56 },
    query: { x: 120, y: 184, w: 520, h: 92 },
    rows: { x: 120, y: 344, w: 520, h: 66 },
  },
  lines: {
    'numbers-query': [[180, 116], [180, 184]],
    'text-query': [[380, 116], [380, 184]],
    'graph-query': [[580, 116], [580, 184]],
    'query-rows': [[380, 276], [380, 344]],
  },
  spots: { 'source-first': [306, 455], 'source-second': [504, 455], 'query-date': [576, 206] },
};

const phone: Layout = {
  width: 360,
  height: 546,
  boxes: {
    about: { x: 4, y: 4, w: 352, h: 144 },
    'about-axis': { x: 14, y: 88, w: 332, h: 24 },
    'text-question': { x: 4, y: 4, w: 352, h: 144 },
    known: { x: 4, y: 160, w: 352, h: 264 },
    'known-axis': { x: 14, y: 234, w: 332, h: 24 },
    'text-axis': { x: 14, y: 234, w: 332, h: 24 },
    first: { x: 12, y: 280, w: 158, h: 120 },
    second: { x: 190, y: 280, w: 158, h: 120 },
    press: { x: 12, y: 280, w: 158, h: 120 },
    report: { x: 190, y: 280, w: 158, h: 120 },
    answer: { x: 4, y: 438, w: 352, h: 50 },
    'text-answer': { x: 4, y: 438, w: 352, h: 104 },
    'lane-numbers': { x: 4, y: 20, w: 300, h: 44 },
    'lane-text': { x: 4, y: 76, w: 300, h: 44 },
    'lane-graph': { x: 4, y: 132, w: 300, h: 44 },
    query: { x: 4, y: 220, w: 352, h: 92 },
    rows: { x: 4, y: 360, w: 352, h: 66 },
  },
  lines: {
    'numbers-query': [[304, 42], [332, 42], [332, 220]],
    'text-query': [[304, 98], [332, 98], [332, 220]],
    'graph-query': [[304, 154], [332, 154], [332, 220]],
    'query-rows': [[180, 312], [180, 360]],
  },
  spots: { 'source-first': [112, 487], 'source-second': [112, 521], 'query-date': [292, 292] },
};

/** Adds everything whose place follows from a date. */
function withDates(layout: Layout, shape: 'wide' | 'phone', items: AsOfItems): Layout {
  const track = TRACKS[shape];
  const { clocks, text } = spans(items);
  const axis = layout.boxes['known-axis']!;
  const base = axis.y + axis.h;
  const stampY = axis.y - 23;
  const boxes = { ...layout.boxes };
  const lines: Record<string, Point[]> = { ...layout.lines };
  const spots: Record<string, Point> = { ...layout.spots };

  const card = (id: string, moment: string, span: { from: string; to: string }) => {
    const x = track.x + share(moment, span.from, span.to) * track.w;
    // On the wide drawing a card begins where it became public, so that the shade covers it from there on.
    if (shape === 'wide') boxes[id] = { ...boxes[id]!, x: x - 16 };
    const box = boxes[id]!;
    lines[`public-${id}`] = [[x, base], [x, box.y]];
    spots[`${id}-date`] = [box.x + 14 + 54, box.y + box.h - 22];
    return box;
  };
  const first = card('first', items.figures[0]!.public_at, clocks);
  const second = card('second', items.figures[1]!.public_at, clocks);
  card('press', documents(items)[0].public_at, text);
  card('report', documents(items)[1].public_at, text);
  const under = first.y + first.h;
  lines['replaced-by'] = [[first.x + first.w / 2, under], [first.x + first.w / 2, under + 18], [second.x + second.w / 2, under + 18], [second.x + second.w / 2, under]];

  const place = (name: string, moment: string, span: { from: string; to: string }) => {
    const { line, stamp } = placeOf(moment, span.from, span.to, track, stampY);
    spots[name === '' ? LINE : `line-${name}`] = line;
    spots[name === '' ? STAMP : `stamp-${name}`] = stamp;
  };
  place('', items.stops[0]!.as_of, clocks);
  place('early', items.stops[1]!.as_of, clocks);
  place('late', items.stops[2]!.as_of, clocks);
  place('text', items.text.as_of, text);

  const aboutAxis = boxes['about-axis']!;
  const [from, to] = [items.period.start, items.period.end].map((day) => track.x + share(day, clocks.from, clocks.to) * track.w) as [number, number];
  spots['period-bar'] = [(from + to) / 2, aboutAxis.y + aboutAxis.h + 14];
  const top = stampY + 15;
  // On the phone the cards are wider than their time, so the shade stays on the time line.
  const bottom = shape === 'wide' ? under + 8 : base + 10;
  return {
    ...layout, boxes, lines, spots,
    tokenSizes: { period: [to - from, 20] },
    sweep: { above: 'known', x: boxes.known!.x + 2, w: boxes.known!.w - 4, y: top, h: bottom - top },
  };
}

function ticks(items: AsOfItems): { years: Tick[]; days: Tick[] } {
  const { clocks, text } = spans(items);
  const [firstYear, lastYear] = [clocks.from, clocks.to].map((day) => Number(day.slice(0, 4))) as [number, number];
  const years = Array.from({ length: lastYear - firstYear + 1 }, (_, i) => `${firstYear + i}-01-01`);
  const length = Math.round((Date.parse(text.to) - Date.parse(text.from)) / DAY);
  const days = Array.from({ length: Math.ceil(length / 3) }, (_, i) => shifted(text.from, i * 3));
  return {
    years: years.map((day) => ({ at: share(day, clocks.from, clocks.to), label: day.slice(0, 4) })),
    days: days.map((day) => ({ at: share(day, text.from, text.to), label: shortDate(day).replace(/ \d{4}$/, '') })),
  };
}

export function asOfFlow(story: Story, items: AsOfItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const drag = asOfDrag(items);
  const [press, report] = documents(items);
  const [original, revised] = items.figures as [AsOfItems['figures'][number], AsOfItems['figures'][number]];
  const company = story.filings[original.accession]!.company;
  const monthOf = (iso: string) => longDate(iso).split(' ').slice(1).join(' ');
  const sources = [...new Set(items.text.passages.map((passage) => passage.accession))];
  const stored = 'Stored rows, not a recorded question.';
  const notAskable = story.missing.find((entry) => entry.what.startsWith('A recorded question'));
  if (!notAskable) throw new Error('stories/as-of no longer says why its first example has no recording: review the note on the first report');
  /** The export marks the example until its two figures have been checked a second time. Then this note goes by itself. */
  const checkedOnce = !(story.items as { countersigned?: boolean }).countersigned;
  const values: Story['values'] = {
    ...story.values,
    company,
    year: items.period.start.slice(0, 4),
    stop_none: shortDate(items.stops[0]!.as_of),
    stop_early: shortDate(items.stops[1]!.as_of),
    stop_late: shortDate(items.stops[2]!.as_of),
    month_early: monthOf(items.stops[1]!.as_of),
    month_late: monthOf(items.stops[2]!.as_of),
    question: items.text.question,
    press_form: press.form,
    report_form: report.form,
    source_first: sources[0]!,
    source_second: sources[1]!,
    filter: items.filter,
    stored,
    not_askable: `${notAskable.why}.`,
  };
  const value = (key: string): string => {
    const found = values[key];
    if (found === undefined) throw new Error(`stories/as-of has no value "${key}"`);
    return found;
  };

  const period: Token = { id: 'period', at: 'period-bar', label: '', tone: 'solid' };
  const firstDay: Token = { id: 'first-day', at: 'first-date', label: '{values.first_day}', tone: 'time', mono: true, via: 'public-first' };
  const secondDay: Token = { id: 'second-day', at: 'second-date', label: '{values.second_day}', tone: 'time', mono: true, via: 'public-second' };
  const asOf = (at: string, key: string): Token => ({ id: 'as-of', at, label: `as of {values.${key}}`, tone: 'time', mono: true });
  const about = { about: ["{values.company}'s revenue, {values.period_start} to {values.period_end}"] };
  const recording = '{values.stored}';
  const notAsked = { recording, act: CLOCKS };
  const published = ['public-first', 'public-second'];
  /** The picture on one date, written with values so that the build can check it. */
  const on = (index: number): Pick<Step, 'active' | 'muted' | 'notes'> => {
    const cards = cardsOn(drag, items.stops[index]!.as_of);
    const names: Record<string, string> = { [original.display]: '{values.first_value}', [revised.display]: '{values.second_value}' };
    const notes = Object.fromEntries(Object.entries(cards.notes!).map(([id, lines]) => [id, lines.map((line) => names[line] ?? line)]));
    return { ...cards, notes: { ...about, ...notes } };
  };

  const steps: Step[] = [
    {
      id: 'period', ...notAsked, title: 'What the number is about',
      text: 'First clock: the period the number is about. Here, the first half of {values.year}.',
      active: ['about'], absent: ['first', 'second', 'answer'], lines: [], tokens: [period], notes: about,
      panel: { kind: 'table', ref: 'period' }, term: 'bitemporal', source: 'HLD 10.4',
    },
    {
      id: 'public', ...notAsked, title: 'When it became public',
      text: 'Second clock: when it became public. {values.company} reported it on {values.first_day}.',
      active: ['known', 'first'], absent: ['second', 'answer'], lines: ['public-first'], tokens: [period, firstDay],
      notes: { ...about, first: ['{values.first_value}'] },
      panel: { kind: 'table', ref: 'original' }, source: 'HLD 10.4',
    },
    {
      id: 'revised', ...notAsked, title: 'A new row, not a correction',
      text: '{values.reason_sentence}',
      active: ['known', 'second'], absent: ['answer'], lines: [...published, 'replaced-by'], tokens: [period, firstDay, secondDay],
      notes: { ...about, first: ['{values.first_value}', 'stays as it is'], second: ['{values.second_value}', 'a new row'] },
      panel: { kind: 'table', ref: 'revised' }, term: 'supersession', source: 'LLD data_model, 3',
    },
    {
      id: 'early', ...notAsked, title: 'Asked before the revision',
      text: 'Asked as of {values.month_early}: {values.first_value}. The revision did not exist yet.',
      ...on(1), asOf: 'line-early', lines: published, tokens: [period, firstDay, secondDay, asOf('stamp-early', 'stop_early')],
      panel: { kind: 'table', ref: 'stops' }, term: 'as-of-date', source: 'HLD 10.4',
    },
    {
      id: 'late', ...notAsked, title: 'Asked after the revision',
      text: 'Asked as of {values.month_late}: {values.second_value}. Both answers are right for their date.',
      ...on(2), asOf: 'line-late', lines: [...published, 'replaced-by'], tokens: [period, firstDay, secondDay, asOf('stamp-late', 'stop_late')],
      panel: { kind: 'table', ref: 'stops' }, term: 'restatement', source: 'HLD 10.4',
    },
    {
      id: drag.step, ...notAsked, title: 'Move the date yourself',
      text: 'Drag the date. Before the first report, the honest answer is that nobody knows.',
      ...on(0), asOf: LINE, lines: published, tokens: [period, firstDay, secondDay, asOf(STAMP, 'stop_none')],
      panel: { kind: 'table', ref: 'stops' }, term: 'look-ahead', source: 'HLD 10.4',
    },
    {
      id: 'text', act: TEXT, title: 'The same rule for text',
      text: 'The same rule guards text. On {values.text_as_of} the press release may be used, the report may not.',
      active: ['press', 'text-answer'], muted: ['report'], asOf: 'line-text', lines: ['public-press', 'public-report'],
      tokens: [
        { id: 'press-day', at: 'press-date', label: '{values.press_release_day}', tone: 'time', mono: true },
        { id: 'report-day', at: 'report-date', label: '{values.report_day}', tone: 'time', mono: true },
        asOf('stamp-text', 'text_as_of'),
        { id: 'source-first', at: 'source-first', label: '{values.source_first}', mono: true },
        { id: 'source-second', at: 'source-second', label: '{values.source_second}', mono: true },
      ],
      notes: {
        'text-question': ['{values.question}'],
        press: ['Form {values.press_form}', 'may be used'],
        report: ['Form {values.report_form}', 'not public yet'],
      },
      panel: { kind: 'table', ref: 'documents' }, source: 'HLD 10.4',
    },
    {
      id: 'query', act: QUERY, title: 'The date is in every query',
      text: 'The date is part of every query, so no code can forget it.',
      active: ['query'], absent: ['known'], lines: ['numbers-query', 'text-query', 'graph-query', 'query-rows'],
      tokens: [{ id: 'as-of', at: 'query-date', label: 'as-of date', tone: 'time' }],
      notes: { query: ['{values.filter}'] }, recording: 'The rule as it stands in the code.',
      panel: { kind: 'table', ref: 'rule' }, source: 'LLD data_model, 3',
    },
  ];

  const row = (figure: AsOfItems['figures'][number], day: string): Panel & { kind: 'table' } => ({
    kind: 'table', caption: 'One row of the facts table', rows: [
      { label: 'Value', value: figure.display, mono: true },
      { label: 'About', value: `${value('period_start')} to ${value('period_end')}` },
      { label: 'Public on', value: day, time: true },
      { label: 'Filing', value: figure.accession, mono: true },
    ],
  });
  const panels: Record<string, Panel> = {
    period: {
      kind: 'table', caption: 'The first of two times in every row', rows: [
        { label: 'Company', value: company },
        { label: 'First day', value: value('period_start') },
        { label: 'Last day', value: value('period_end') },
      ],
    },
    original: row(original, value('first_day')),
    revised: { ...row(revised, value('second_day')), caption: 'A second row about the same period' },
    stops: {
      kind: 'table', caption: 'One question, asked as of three dates',
      rows: items.stops.map((stop) => ({ label: shortDate(stop.as_of), value: stop.display })),
    },
    documents: {
      kind: 'table', caption: 'Two documents about the same quarter', rows: [
        { label: 'Press release', value: `${press.accession}, public on ${value('press_release_day')}` },
        { label: 'Report', value: `${report.accession}, public on ${value('report_day')}` },
        { label: 'Passages used', value: `${items.text.passages.length}, none from the report` },
      ],
    },
    rule: {
      kind: 'table', caption: 'What a row needs to be seen', rows: [
        { label: 'Text and links', value: 'It was public by the as-of date.' },
        { label: 'Figures', value: 'The same, and nothing that replaces it was public by then.' },
      ],
    },
  };
  if (items.text.passages.some((passage) => passage.accession === report.accession)) throw new Error('stories/as-of: a passage comes from the report that was not public yet');

  const { years, days } = ticks(items);
  const scene: Scene = {
    id: 'as-of',
    wide: withDates(wide, 'wide', items),
    phone: withDates(phone, 'phone', items),
    nodes: [
      {
        id: 'about', name: 'What it is about', look: 'box', act: CLOCKS,
        explain: { title: 'The first date', text: 'Every row carries the period it describes. A later figure about the same period gets a row of its own, with the same two days.' },
      },
      { id: 'about-axis', name: '', look: 'axis', ticks: years, act: CLOCKS },
      { id: 'text-question', name: 'Second case: a question to the text lane', look: 'box', act: TEXT },
      {
        id: 'known', name: 'When it became public', look: 'box',
        explain: { title: 'The date that decides', text: 'Every row also carries the moment it became public. An as-of date is compared with this one only. A row counts if it was public by then, and if nothing that replaces it was public by then.' },
      },
      { id: 'known-axis', name: '', look: 'axis', ticks: years, act: CLOCKS },
      { id: 'text-axis', name: '', look: 'axis', ticks: days, act: TEXT },
      {
        id: 'first', name: 'First report', look: 'box', act: CLOCKS,
        explain: { title: 'Why there is no recorded question', text: 'These figures are read from the database, not from an answer of the system. {values.not_askable}' },
      },
      {
        id: 'second', name: 'Revision', look: 'box', act: CLOCKS,
        ...(checkedOnce && { explain: { title: 'Who checked the two figures', text: 'An AI agent compared both figures with the filings. A second agent has not checked them yet.' } }),
      },
      { id: 'press', name: 'Press release', look: 'box', act: TEXT },
      { id: 'report', name: 'Report', look: 'box', act: TEXT },
      {
        id: 'answer', name: 'Answer', look: 'box', notesBeside: true, act: CLOCKS,
        explain: { title: 'The mistake is called look-ahead', text: 'That is using later information by mistake. It makes a system look better in a test than it could ever have been on that day.' },
      },
      { id: 'text-answer', name: 'Passages come from', look: 'box', notesBeside: true, act: TEXT },
      { id: 'lane-numbers', name: 'Numbers lane', lane: 'numbers', act: QUERY },
      { id: 'lane-text', name: 'Text lane', lane: 'text', act: QUERY },
      { id: 'lane-graph', name: 'Graph lane', lane: 'graph', act: QUERY },
      { id: 'query', name: 'Every query', line: 'The database compares, not the caller.', look: 'box', mono: true, act: QUERY },
      {
        id: 'rows', name: 'Only what was public by then', line: 'Facts, passages and links', look: 'box', act: QUERY,
        explain: { title: 'Figures need one thing more', text: 'A passage or a link must have been public by the as-of date. For a figure, nothing that replaces it may have been public by then either.', link: { href: page('/flows/'), label: 'See the lanes at work' } },
      },
    ],
    lines: [
      { id: 'public-first', from: 'known-axis', to: 'first', over: true, onlyActive: true, act: CLOCKS },
      { id: 'public-second', from: 'known-axis', to: 'second', over: true, onlyActive: true, act: CLOCKS },
      { id: 'replaced-by', from: 'first', to: 'second', over: true, onlyActive: true, act: CLOCKS },
      { id: 'public-press', from: 'text-axis', to: 'press', over: true, act: TEXT },
      { id: 'public-report', from: 'text-axis', to: 'report', over: true, act: TEXT },
      { id: 'numbers-query', from: 'lane-numbers', to: 'query', act: QUERY },
      { id: 'text-query', from: 'lane-text', to: 'query', act: QUERY },
      { id: 'graph-query', from: 'lane-graph', to: 'query', act: QUERY },
      { id: 'query-rows', from: 'query', to: 'rows', act: QUERY },
    ],
    steps,
    remember: 'What it is about, when it was known. The red line decides what you may see.',
    onMap: ['database'],
  };
  return { scene, panels, values };
}
