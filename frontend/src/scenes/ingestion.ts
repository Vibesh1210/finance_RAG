/**
 * The ingestion flow (storyboard 3.1): one filing, one stamp, two tracks. One picture for all steps:
 * the filing comes from the SEC, is kept, and parts into tagged numbers and sentences.
 * Every value comes from stories/ingestion.json.
 */
import { textWidth } from '../lib/geometry';
import { longDate, page, shortDate } from '../lib/links';
import type { IngestionItems, Story } from '../lib/schemas';
import type { Layout, Panel, Point, Rect, Scene, Step, Tile, Token } from '../lib/scene';
import { rectPath } from './tiles';

const wide: Layout = {
  width: 760,
  height: 424,
  boxes: {
    program: { x: 8, y: 4, w: 196, h: 110 },
    sec: { x: 8, y: 148, w: 196, h: 44 },
    raw: { x: 8, y: 226, w: 196, h: 194 },
    facts: { x: 236, y: 4, w: 308, h: 184 },
    text: { x: 236, y: 226, w: 308, h: 194 },
    database: { x: 576, y: 4, w: 176, h: 416 },
  },
  lines: {
    'program-sec': [[106, 114], [106, 148]],
    'sec-raw': [[106, 192], [106, 226]],
    'raw-facts': [[204, 258], [220, 258], [220, 96], [236, 96]],
    'raw-text': [[204, 323], [236, 323]],
    'facts-database': [[544, 96], [576, 96]],
    'text-database': [[544, 323], [576, 323]],
  },
  spots: {
    document: [106, 284], stamp: [106, 326],
    'facts-title': [452, 24], 'text-title': [456, 246],
    'facts-stored': [664, 74], 'facts-stamp': [664, 116], 'text-stored': [664, 302], 'text-stamp': [664, 344],
  },
};

const phone: Layout = {
  width: 360,
  height: 754,
  boxes: {
    program: { x: 4, y: 4, w: 238, h: 88 },
    sec: { x: 272, y: 4, w: 84, h: 88 },
    raw: { x: 4, y: 118, w: 352, h: 84 },
    facts: { x: 20, y: 228, w: 314, h: 178 },
    text: { x: 20, y: 432, w: 336, h: 182 },
    database: { x: 4, y: 640, w: 352, h: 110 },
  },
  lines: {
    'program-sec': [[242, 48], [272, 48]],
    'sec-raw': [[314, 92], [314, 118]],
    'raw-facts': [[170, 202], [170, 228]],
    'raw-text': [[346, 202], [346, 432]],
    'facts-database': [[20, 317], [11, 317], [11, 640]],
    'text-database': [[188, 614], [188, 640]],
  },
  spots: {
    document: [90, 172], stamp: [267, 172],
    'facts-title': [242, 248], 'text-title': [268, 452],
    'facts-stored': [96, 692], 'facts-stamp': [96, 728], 'text-stored': [266, 692], 'text-stamp': [266, 728],
  },
};

const STATEMENTS = 'Item 8';
const chipWidth = (label: string) => textWidth(label, 15) * 1.02 + 16;

/** Adds what stands inside the two cards: chips in rows, and the whole filing as a bar to scale. */
function withCards(layout: Layout, items: IngestionItems, labels: { value: string; first: string; last: string; label: string }): Layout {
  const spots: Record<string, Point> = { ...layout.spots };
  const tokenSizes: Record<string, [number, number]> = {};
  const row = (box: Rect, y: number, gap: number, chips: [string, number][]) => {
    let at = box.x + 17;
    for (const [id, width] of chips) {
      spots[id] = [at + width / 2, box.y + y];
      tokenSizes[id] = [width, 30];
      at += width + gap;
    }
  };
  const { facts, text } = layout.boxes as { facts: Rect; text: Rect };
  row(facts, 112, 8, [['value', textWidth(labels.value, 14, true) + 16], ['label', chipWidth(labels.label)]]);
  tokenSizes['label-struck'] = tokenSizes.label!;
  row(facts, 150, 28, [['first-day', chipWidth(labels.first)], ['last-day', chipWidth(labels.last)]]);
  const kept = items.sections.filter((section) => section.kept);
  row(text, 66, 6, kept.map((section, i) => [`kept-${i}`, chipWidth(section.section) - 4]));
  const statements = items.sections.find((section) => section.section === STATEMENTS)!;
  row(text, 158, 0, [['statements', chipWidth(`${statements.section}, ${statements.title}`)]]);

  const whole = items.sections.reduce((sum, section) => sum + section.characters, 0);
  const bar = { x: text.x + 17, y: text.y + 98, w: text.w - 34, h: 24 };
  let at = bar.x;
  const pieces = items.sections.map((section) => {
    const w = (section.characters / whole) * bar.w;
    const piece = { d: rectPath({ x: at, y: bar.y, w: Math.max(0.6, w - 0.8), h: bar.h }), kept: section.kept };
    at += w;
    return piece;
  });
  const tiles: Record<string, Tile[]> = {
    'bar-whole': pieces.map(({ d }) => ({ d, look: 'whole' })),
    'bar-kept': pieces.map(({ d, kept }) => ({ d, look: kept ? 'kept' : 'left-out' })),
  };
  return { ...layout, boxes: { ...layout.boxes, 'bar-whole': bar, 'bar-kept': bar }, spots, tokenSizes, tiles };
}

export function ingestionFlow(story: Story, items: IngestionItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const { filing } = items;
  const kept = items.sections.filter((section) => section.kept);
  const statements = items.sections.find((section) => section.section === STATEMENTS);
  const figure = items.facts.find((fact) => fact.newest_year);
  if (!statements || statements.kept || !statements.title) throw new Error('stories/ingestion: the financial statements are no longer the part that is left out');
  if (!figure) throw new Error('stories/ingestion: no figure of the newest year');
  const cut = figure.tag.indexOf('Customer');
  if (cut < 0) throw new Error('stories/ingestion: the tag is another one, choose where to break its line');

  const values: Story['values'] = {
    ...story.values,
    form: filing.form,
    tag_first: figure.tag.slice(0, cut),
    tag_second: figure.tag.slice(cut),
    label: `fy ${figure.label_fy}, fp ${figure.label_fp}`,
    statements: `${statements.section}, ${statements.title}`,
    ...Object.fromEntries(kept.map((section, i) => [`kept_${i}`, section.section])),
    origin: `Read from the stored filing and the database on ${longDate(story.exported_at)}, code ${story.export_code_version}.`,
  };
  const value = (key: string): string => {
    const found = values[key];
    if (found === undefined) throw new Error(`stories/ingestion has no value "${key}"`);
    return found;
  };

  const stamp = (id: string, at: string, via?: string): Token => ({ id, at, label: 'public {values.public_day}', tone: 'time', via });
  const document: Token = { id: 'document', at: 'document', label: '{values.file}', mono: true };
  const arrived: Token[] = [{ ...document, via: 'sec-raw' }];
  const stamped: Token[] = [document, stamp('stamp', 'stamp')];
  const numbers: Token = { id: 'numbers', at: 'facts-title', label: '{values.facts_from_filing} tagged numbers', tone: 'solid', lane: 'numbers', via: 'raw-facts' };
  const sentences: Token = { id: 'sentences', at: 'text-title', label: '{values.sections_all} sections', tone: 'solid', lane: 'text', via: 'raw-text' };
  const fact = (struck: boolean): Token[] => [
    { id: 'value', at: 'value', label: '{values.value_exact}', mono: true, tone: 'lane', lane: 'numbers' },
    { id: struck ? 'label-struck' : 'label', at: 'label', label: '{values.label}' },
    { id: 'first-day', at: 'first-day', label: '{values.period_start}', tone: struck ? 'solid' : 'lane', lane: 'numbers' },
    { id: 'last-day', at: 'last-day', label: '{values.period_end}', tone: struck ? 'solid' : 'lane', lane: 'numbers' },
  ];
  const sections: Token[] = [
    ...kept.map((_, i): Token => ({ id: `kept-${i}`, at: `kept-${i}`, label: `{values.kept_${i}}`, tone: 'solid', lane: 'text' })),
    { id: 'statements', at: 'statements', label: '{values.statements}' },
  ];
  const program = { program: ['sends a contact address,', '{values.requests_per_second} requests a second'] };
  const tag = { facts: ['{values.tag_first}', '{values.tag_second}'] };

  const steps: Step[] = [
    {
      id: 'ask', title: 'Ask politely',
      text: 'The SEC publishes every filing for free. Our program gives a contact address and stays below the allowed speed.',
      active: ['program', 'sec'], lines: ['program-sec'], tokens: [], notes: program,
      panel: { kind: 'table', ref: 'manners' }, term: 'edgar-sec', source: 'LLD ingestion, 1',
    },
    {
      id: 'keep', title: 'Download once, keep it as it is',
      text: 'The report is downloaded once and kept as it is. Nothing has to be fetched twice.',
      active: ['raw'], lines: ['sec-raw'], tokens: arrived, notes: program,
      panel: { kind: 'table', ref: 'filing' }, term: '10-k-10-q-8-k', source: 'LLD ingestion, 2',
    },
    {
      id: 'stamp', title: 'Note when it became public',
      text: 'Its public time is noted. This stamp decides later who may see it.',
      active: ['raw'], lines: [], tokens: stamped, notes: program,
      panel: { kind: 'table', ref: 'time' }, term: 'as-of-date', source: 'LLD data_model, 2',
    },
    {
      id: 'part', title: 'The report parts ways',
      text: 'Now it parts ways. Tagged numbers go up, sentences go down.',
      active: ['facts', 'text'], lines: ['raw-facts', 'raw-text'], tokens: [...stamped, numbers, sentences], notes: program,
      panel: { kind: 'table', ref: 'tracks' }, term: 'xbrl', source: 'HLD 8.12',
    },
    {
      id: 'figure', title: 'One tagged number',
      text: "The SEC tags each figure. This one is Apple's revenue, with its first and last day.",
      active: ['facts'], lines: [], tokens: [...stamped, numbers, sentences, ...fact(false)], notes: { ...program, ...tag },
      panel: { kind: 'table', ref: 'figure' }, term: 'fact', source: 'LLD ingestion, 3',
    },
    {
      id: 'dates', title: 'Trust the dates, not the label',
      text: 'Labels in the data describe the report, not the number. Only the dates are trusted.',
      active: ['facts'], lines: [], tokens: [...stamped, numbers, sentences, ...fact(true)], notes: { ...program, ...tag },
      panel: { kind: 'table', ref: 'labels' }, term: 'fiscal-year', source: 'LLD ingestion, 3',
    },
    {
      id: 'sections', title: 'Four sections are kept',
      text: 'Four sections of text are kept. The statements are left out, because their numbers came through the tags.',
      active: ['text'], lines: [], notes: { ...program, ...tag },
      tokens: [...stamped, numbers, { ...sentences, label: '{values.sections_kept} of {values.sections_all} sections' }, ...fact(true), ...sections],
      panel: { kind: 'table', ref: 'sections' }, term: 'mda', source: 'LLD ingestion, 4',
    },
    {
      id: 'store', title: 'Both end in one database',
      text: 'Both end in one database, each with the time it became public.',
      active: ['database'], lines: ['facts-database', 'text-database'],
      tokens: [
        ...stamped, ...fact(true), ...sections,
        { ...numbers, at: 'facts-stored', label: '{values.facts_from_filing} facts', via: 'facts-database' }, stamp('facts-stamp', 'facts-stamp', 'facts-database'),
        { ...sentences, at: 'text-stored', label: '{values.chunks_from_filing} chunks', via: 'text-database' }, stamp('text-stamp', 'text-stamp', 'text-database'),
      ],
      notes: { ...program, ...tag },
      panel: { kind: 'table', ref: 'stored' }, term: 'chunk-chunk-set', source: 'HLD 8.12',
    },
  ];

  const panels: Record<string, Panel> = {
    manners: {
      kind: 'table', caption: 'How the program behaves', rows: [
        { label: 'Speed', value: `${value('requests_per_second')} requests a second` },
        { label: 'Allowed', value: `${value('requests_allowed')} requests a second` },
        { label: 'Contact', value: 'A name and an address, sent with each request. They are private and not shown here.' },
      ],
    },
    filing: {
      kind: 'table', caption: 'The filing of this example', rows: [
        { label: 'Company', value: filing.company },
        { label: 'Form', value: `${filing.form}, the annual report` },
        { label: 'Filing ID', value: filing.accession, mono: true },
        { label: 'File', value: filing.file, mono: true },
      ],
    },
    time: {
      kind: 'table', caption: 'One row for the filing', rows: [
        { label: 'Public since', value: filing.public_at, time: true },
        { label: 'Meaning', value: 'Whoever asks about an earlier day does not see this report.' },
      ],
    },
    tracks: {
      kind: 'table', caption: 'What this report holds', rows: [
        { label: 'Up', value: `${value('facts_from_filing')} numbers that we keep, each with a tag` },
        { label: 'Down', value: `${value('sections_all')} sections of text` },
      ],
    },
    figure: {
      kind: 'table', caption: 'One tagged number', rows: [
        { label: 'Tag', value: figure.tag, mono: true },
        { label: 'Value', value: `${figure.display} dollars`, mono: true },
        { label: 'First day', value: shortDate(figure.start) },
        { label: 'Last day', value: shortDate(figure.end) },
      ],
    },
    labels: {
      kind: 'table', caption: `Three years in one report, all labelled “${value('label')}”`,
      rows: items.facts.map((fact) => ({ label: fact.display, value: `${shortDate(fact.start)} to ${shortDate(fact.end)}` })),
    },
    sections: {
      kind: 'table', caption: 'Kept, and left out',
      rows: [...kept.map((section) => ({ label: section.section, value: section.title! })), { label: 'Left out', value: `${value('statements')}: ${value('statements_characters')} characters` }],
    },
    stored: {
      kind: 'table', caption: 'What one report leaves in the database', rows: [
        { label: 'Facts', value: value('facts_from_filing') },
        { label: 'Chunks', value: `${value('chunks_from_filing')} pieces of text` },
        { label: 'Public since', value: value('public_day'), time: true },
      ],
    },
  };

  const at = (id: string) => steps.findIndex((step) => step.id === id);
  const [PARTS, SORTS, STORES] = [at('part'), at('sections'), at('store')];
  const labels = { value: figure.display, first: value('period_start'), last: value('period_end'), label: value('label') };
  const scene: Scene = {
    id: 'ingestion',
    wide: withCards(wide, items, labels),
    phone: withCards(phone, items, labels),
    nodes: [
      {
        id: 'program', name: 'Our program', look: 'box',
        explain: { title: 'A polite guest', text: 'The SEC allows {values.requests_allowed} requests a second, and our program stays below that. It sends a name and an address with each request. They are private and not shown here.' },
      },
      {
        id: 'sec', name: 'SEC',
        explain: { title: 'Where filings come from', text: 'The SEC watches over the US stock market. Companies must file their reports there, and its public archive, EDGAR, gives them to anybody.', link: { href: page('/glossary/#edgar-sec'), label: 'EDGAR and SEC in the glossary' } },
      },
      {
        id: 'raw', name: 'Raw files', look: 'tray',
        explain: { title: 'Kept unchanged', text: 'If a rule for reading the file turns out to be wrong, the file is read again from our own disk, and the SEC is not asked twice.' },
      },
      {
        id: 'facts', name: 'Numbers', look: 'box', lane: 'numbers', mono: true,
        explain: { title: 'A figure must be exact', text: 'So it is stored as a fact, one figure with its tag and its dates. Only the numbers lane reads these.', link: { href: page('/flows/numbers/'), label: 'See how a figure is found' } },
      },
      {
        id: 'text', name: 'Text', look: 'box', lane: 'text',
        explain: { title: 'A sentence is found by its meaning', text: 'So it is stored as text. Of {values.sections_all} sections, {values.sections_kept} are kept. The notes to the financial statements are not searchable today. That is a known limit, not an oversight.' },
      },
      { id: 'bar-whole', name: '', look: 'frame' },
      { id: 'bar-kept', name: '', look: 'frame' },
      {
        id: 'database', name: 'Database', look: 'box',
        explain: { title: 'What the stamp is for', text: 'Everything taken from a filing inherits the moment it became public. A question with an as-of date sees only what is older than that date. Without the stamp, an answer could use hindsight.', link: { href: page('/flows/as-of/'), label: 'See the date at work' } },
      },
    ],
    lines: [
      { id: 'program-sec', from: 'program', to: 'sec' },
      { id: 'sec-raw', from: 'sec', to: 'raw' },
      { id: 'raw-facts', from: 'raw', to: 'facts', lane: 'numbers' },
      { id: 'raw-text', from: 'raw', to: 'text', lane: 'text' },
      { id: 'facts-database', from: 'facts', to: 'database', lane: 'numbers' },
      { id: 'text-database', from: 'text', to: 'database', lane: 'text' },
    ],
    // What the filing has not reached yet is dashed. The bar of its sections comes with the text.
    steps: steps.map((step, i) => ({
      ...step, recording: '{values.origin}',
      muted: i < PARTS ? ['facts', 'text', 'database'] : i < STORES ? ['database'] : [],
      absent: i < PARTS ? ['bar-whole', 'bar-kept'] : [i < SORTS ? 'bar-kept' : 'bar-whole'],
    })),
    remember: 'One filing, one stamp, two tracks.',
    onMap: ['loading', 'database'],
  };
  return { scene, panels, values };
}
