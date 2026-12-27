/**
 * The graph flow (storyboard 3.7): links that carry a quote. Acts "build" and "stored" show how the
 * links were made, once; acts "suppliers" and "direction" how a question is answered from them.
 * An arrow always goes from the company that filed to the company it names. Values: stories/graph.json.
 */
import { shortDate } from '../lib/links';
import type { GraphItems, Story } from '../lib/schemas';
import type { Layout, Panel, Point, Rect, Scene, Step, Token } from '../lib/scene';
import { companyWeb } from './company-web';

const BUILD = 'build';
const STORED = 'stored';
const SUPPLIERS = 'suppliers';
const DIRECTION = 'direction';

const wide: Layout = {
  width: 760,
  height: 548,
  boxes: {
    once: { x: 8, y: 4, w: 364, h: 40 },
    always: { x: 388, y: 4, w: 364, h: 40 },
    passage: { x: 8, y: 64, w: 744, h: 126 },
    sentence: { x: 20, y: 102, w: 720, h: 38 },
    after: { x: 20, y: 146, w: 720, h: 38 },
    llm: { x: 8, y: 236, w: 130, h: 96 },
    'link-first': { x: 184, y: 236, w: 276, h: 96 },
    'link-second': { x: 476, y: 236, w: 276, h: 96 },
    gate: { x: 8, y: 384, w: 470, h: 136 },
    refused: { x: 526, y: 384, w: 226, h: 136 },
    web: { x: 8, y: 64, w: 744, h: 476 },
    'suppliers-question': { x: 8, y: 64, w: 744, h: 46 },
    nvidia: { x: 312, y: 156, w: 136, h: 56 },
    'suppliers-quote': { x: 8, y: 392, w: 744, h: 108 },
    'direction-question': { x: 8, y: 64, w: 744, h: 46 },
    'graph-side': { x: 8, y: 128, w: 364, h: 268 },
    'text-side': { x: 388, y: 128, w: 364, h: 268 },
    walmart: { x: 28, y: 248, w: 118, h: 48 },
    costco: { x: 234, y: 248, w: 118, h: 48 },
    'text-costco': { x: 408, y: 268, w: 118, h: 48 },
    'direction-quote': { x: 8, y: 414, w: 744, h: 128 },
  },
  lines: {
    'passage-llm': [[73, 190], [73, 236]],
    'llm-first': [[138, 296], [184, 296]],
    'llm-second': [[138, 264], [161, 264], [161, 212], [614, 212], [614, 236]],
    'first-gate': [[322, 332], [322, 384]],
    'gate-refused': [[478, 452], [526, 452]],
    'walmart-costco': [[146, 272], [234, 272]],
  },
  spots: {
    'quote-filing': [114, 474], 'quote-date': [272, 474],
    'direction-filing': [114, 516], 'direction-date': [272, 516],
  },
};

const phone: Layout = {
  width: 360,
  height: 704,
  boxes: {
    once: { x: 4, y: 4, w: 172, h: 40 },
    always: { x: 184, y: 4, w: 172, h: 40 },
    passage: { x: 4, y: 58, w: 352, h: 192 },
    sentence: { x: 12, y: 96, w: 336, h: 82 },
    after: { x: 12, y: 176, w: 336, h: 72 },
    llm: { x: 4, y: 272, w: 352, h: 40 },
    'link-first': { x: 4, y: 334, w: 172, h: 112 },
    'link-second': { x: 184, y: 334, w: 172, h: 112 },
    gate: { x: 4, y: 468, w: 352, h: 154 },
    refused: { x: 4, y: 642, w: 352, h: 58 },
    web: { x: 4, y: 58, w: 352, h: 560 },
    'suppliers-question': { x: 4, y: 58, w: 352, h: 44 },
    nvidia: { x: 4, y: 122, w: 214, h: 46 },
    'suppliers-quote': { x: 4, y: 496, w: 352, h: 148 },
    'direction-question': { x: 4, y: 58, w: 352, h: 72 },
    'graph-side': { x: 4, y: 142, w: 352, h: 122 },
    'text-side': { x: 4, y: 276, w: 352, h: 230 },
    walmart: { x: 16, y: 208, w: 112, h: 44 },
    costco: { x: 232, y: 208, w: 112, h: 44 },
    'text-costco': { x: 16, y: 396, w: 112, h: 44 },
    'direction-quote': { x: 4, y: 518, w: 352, h: 168 },
  },
  lines: {
    'passage-llm': [[180, 250], [180, 272]],
    'llm-first': [[90, 312], [90, 334]],
    'llm-second': [[270, 312], [270, 334]],
    'first-gate': [[90, 446], [90, 468]],
    'gate-refused': [[180, 622], [180, 642]],
    'walmart-costco': [[128, 230], [232, 230]],
  },
  spots: {
    'quote-filing': [110, 622], 'quote-date': [284, 622],
    'direction-filing': [110, 664], 'direction-date': [284, 664],
  },
};

/** The legal endings and the word for the trade are left out in the picture; the panels keep the full name. */
const shortName = (name: string) => name.replace(/(,? (Inc|Co|Ltd)\.?)+$|,.*$/g, '').replace(/ (Technology|Precision Industry( Co)?|Corporation)$/, '');

/** Where the filing companies stand in the web, as shares of its area. */
const HUBS: Record<string, { wide: Point; phone: Point }> = {
  Caterpillar: { wide: [0.18, 0.4], phone: [0.3, 0.2] },
  Deere: { wide: [0.42, 0.74], phone: [0.7, 0.42] },
  NVIDIA: { wide: [0.52, 0.26], phone: [0.26, 0.55] },
  Microsoft: { wide: [0.83, 0.36], phone: [0.68, 0.7] },
  Costco: { wide: [0.76, 0.86], phone: [0.24, 0.87] },
  Walmart: { wide: [0.93, 0.8], phone: [0.5, 0.97] },
};

type Placed = { suppliers: string[]; rivals: string[]; web: { ids: number[]; links: GraphItems['links']; hubs: Map<number, string> } };

/** Adds the boxes and lines whose number follows from the data. */
function withData(layout: Layout, shape: 'wide' | 'phone', { suppliers, rivals, web }: Placed): Layout {
  const boxes: Record<string, Rect> = { ...layout.boxes };
  const lines: Record<string, Point[]> = { ...layout.lines };
  const spots: Record<string, Point> = { ...layout.spots };

  const from = boxes.nvidia!;
  suppliers.forEach((id, i) => {
    if (shape === 'wide') {
      const pitch = 744 / suppliers.length;
      const box = { x: 8 + i * pitch + 3, y: 290, w: pitch - 6, h: 48 };
      const [start, end] = [from.x + from.w / 2, box.x + box.w / 2];
      boxes[id] = box;
      lines[`nvidia-${id}`] = Math.abs(start - end) < 1 ? [[start, from.y + from.h], [start, box.y]] : [[start, from.y + from.h], [start, 251], [end, 251], [end, box.y]];
    } else {
      const box = { x: 100, y: 184 + i * 43, w: 200, h: 36 };
      boxes[id] = box;
      lines[`nvidia-${id}`] = [[40, from.y + from.h], [40, box.y + 18], [box.x, box.y + 18]];
    }
  });

  const costco = boxes['text-costco']!;
  const side = boxes['text-side']!;
  const pitch = shape === 'wide' ? 48 : 40;
  const top = costco.y + costco.h / 2 - (rivals.length * pitch) / 2;
  rivals.forEach((id, i) => {
    const box = { x: side.x + side.w - 142, y: top + i * pitch + 3, w: 126, h: pitch - 6 };
    boxes[id] = box;
    const [start, turn, y] = [costco.x + costco.w, costco.x + costco.w + 34, box.y + box.h / 2];
    lines[`costco-${id}`] = [[start, costco.y + costco.h / 2], [turn, costco.y + costco.h / 2], [turn, y], [box.x, y]];
  });

  const frame = boxes.web!;
  const area = { x: frame.x + 14, y: frame.y + (shape === 'wide' ? 66 : 84), w: frame.w - 28, h: frame.h - (shape === 'wide' ? 80 : 98) };
  const places = new Map([...web.hubs].map(([id, name]): [number, Point] => {
    const place = HUBS[name]?.[shape];
    if (!place) throw new Error(`stories/graph: "${name}" filed links and has no place in the picture yet`);
    const point: Point = [area.x + place[0] * area.w, area.y + place[1] * area.h];
    spots[`hub-${id}`] = point;
    return [id, point];
  }));
  return { ...layout, boxes, lines, spots, webs: { web: companyWeb(web.ids, web.links, places, area, shape === 'wide' ? 92 : 64) } };
}

export function graphFlow(story: Story, items: GraphItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const names = new Map(items.nodes.map((node) => [node.node_id, node.name]));
  const [supply, named] = items.questions as [GraphItems['questions'][number], GraphItems['questions'][number]];
  const linkOf = (id: number) => {
    const found = items.links.find((link) => link.link_id === id);
    if (!found) throw new Error(`stories/graph has no link ${id}`);
    return found;
  };
  /** The company that a filing names, seen from the company that filed. */
  const otherEnd = (link: GraphItems['links'][number]) => names.get(link.source === link.named_by ? link.target : link.source)!;

  const supplyLinks = supply.links.map(linkOf);
  const filer = names.get(supplyLinks[0]!.named_by)!;
  const proposals = items.proposed.filter((entry) => ['Micron', 'SK Hynix'].includes(shortName(entry.name))).reverse();
  if (proposals.length !== 2) throw new Error('stories/graph: the two proposed links of step 2 are not there');
  const pressed = supplyLinks.find((link) => link.quote === proposals[0]!.quote && otherEnd(link) === proposals[0]!.name)!;
  const direction = linkOf(named.links[0]!);
  const [names_, namedOne] = [names.get(direction.named_by)!, otherEnd(direction)];

  // The sentence right after the one that is lit, so that the reader sees it stands in running text.
  const after = items.passage.text.split(pressed.quote)[1]?.trim().match(/^.*?\.(?=\s)/)?.[0];
  if (!after) throw new Error('stories/graph: the sentence does not stand in the passage');
  const listed = items.text_lane.answer.match(/^(.*?) are among/)?.[1]?.split(/, and |, | and /);
  if (!listed) throw new Error('stories/graph: the answer of the text lane is built differently');

  const noRefusal = story.missing.find((entry) => entry.what.startsWith('A refused link'));
  if (!noRefusal) throw new Error('stories/graph now holds a refused link: show it in the step about the checks');

  const hubs = new Map(items.links.map((link) => [link.named_by, names.get(link.named_by)!]));
  const kinds = (relation: string) => String(items.links.filter((link) => link.relation === relation).length);
  const values: Story['values'] = {
    ...story.values,
    filer,
    pressed: pressed.quote,
    after,
    first_name: shortName(proposals[0]!.name),
    second_name: shortName(proposals[1]!.name),
    quote_start: `“${pressed.quote.split(' ').slice(0, 4).join(' ')} …”`,
    ...Object.fromEntries(items.gate.map((rule, i) => [`gate_${i + 1}`, rule])),
    question_supply: supply.question,
    question_named: named.question,
    pressed_filing: pressed.accession,
    pressed_day: shortDate(pressed.public_at),
    direction_filing: direction.accession,
    direction_quote: `${direction.quote.slice(0, direction.quote.indexOf(namedOne) + namedOne.length)} …`,
    names: names_,
    named: namedOne,
    text_run: items.text_lane.run_id,
    text_code: items.text_lane.code_version,
    graph_run: `${story.run_id}, code ${story.code_version}`,
    label: story.label!,
    no_refusal: `${noRefusal.why}.`,
  };

  const supplierIds = supplyLinks.map((link) => `supplier-${link.link_id}`);
  const rivalIds = listed.map((_, i) => `rival-${i}`);
  const supplierLines = supplierIds.map((id) => `nvidia-${id}`);
  const rivalLines = rivalIds.map((id) => `costco-${id}`);
  const pressedAt = supplyLinks.indexOf(pressed);
  const placed: Placed = { suppliers: supplierIds, rivals: rivalIds, web: { ids: items.nodes.map((node) => node.node_id), links: items.links, hubs } };

  const passage = { sentence: ['{values.pressed}'], after: ['{values.after}'] };
  const proposed = {
    'link-first': ['supplies {values.filer}', '{values.quote_start}'],
    'link-second': ['supplies {values.filer}', '{values.quote_start}'],
  };
  const origin = (at: string, filing: string, day: string, via: string): Token[] => [
    { id: 'filing', at: `${at}-filing`, label: `{values.${filing}}`, mono: true, via },
    { id: 'public-day', at: `${at}-date`, label: `{values.${day}}`, tone: 'time', mono: true, via },
  ];
  const absentLater = ['text-side', 'text-costco', ...rivalIds];

  const steps: Step[] = [
    {
      id: 'sentence', act: BUILD, title: 'A sentence that is a relationship',
      text: 'Some facts are relationships. This sentence names suppliers.',
      active: ['once', 'sentence'], absent: ['link-first', 'link-second'], lines: [], tokens: [], notes: passage,
      panel: { kind: 'passage', ref: 'sentence' }, term: 'graphrag', source: 'HLD 8.7',
    },
    {
      id: 'propose', act: BUILD, title: 'An LLM proposes links',
      text: 'An LLM proposes links, once, while building. Each must carry its sentence.',
      active: ['once', 'llm', 'link-first', 'link-second'], lines: ['passage-llm', 'llm-first', 'llm-second'], tokens: [], notes: { ...passage, ...proposed },
      panel: { kind: 'table', ref: 'proposed' }, term: 'llm', source: 'LLD graph_example, 2',
    },
    {
      id: 'gate', act: BUILD, title: 'Code decides what is kept',
      text: 'Code keeps a link only if the sentence really stands in the filing and names the company.',
      active: ['once', 'gate'], lines: ['first-gate'], tokens: [],
      notes: { ...passage, ...proposed, gate: items.gate.map((_, i) => `{values.gate_${i + 1}}`), refused: ['not recorded yet'] },
      panel: { kind: 'table', ref: 'gate' }, source: 'LLD graph_example, 2',
    },
    {
      id: 'stored', act: STORED, title: 'The links that passed',
      text: 'What passes is stored: {values.links} links between {values.companies} companies, from {values.filings} filings.',
      active: ['once', 'web'], lines: [], notes: { web: ['A point is a company, a line is a link with its sentence.'] },
      tokens: [...hubs].map(([id, name]): Token => ({ id: `hub-${id}`, at: `hub-${id}`, label: name, tone: 'solid' })),
      panel: { kind: 'table', ref: 'stored' }, source: 'HLD 8.7',
    },
    {
      id: 'suppliers', act: SUPPLIERS, title: 'Follow the links',
      text: 'To answer, code follows the links. No model is needed.',
      active: ['always', 'nvidia', ...supplierIds], absent: ['suppliers-quote'], lines: supplierLines, tokens: [], notes: { 'suppliers-question': ['{values.question_supply}'] },
      panel: { kind: 'table', ref: 'suppliers' }, source: 'LLD graph_example, 4',
    },
    {
      id: 'quote', act: SUPPLIERS, title: 'One link and its sentence',
      text: 'Every name comes with the sentence that says so.',
      active: ['always', 'nvidia', supplierIds[pressedAt]!, 'suppliers-quote'], lines: [supplierLines[pressedAt]!],
      tokens: origin('quote', 'pressed_filing', 'pressed_day', supplierLines[pressedAt]!),
      notes: { 'suppliers-question': ['{values.question_supply}'], 'suppliers-quote': ['“{values.pressed}”'] },
      panel: { kind: 'passage', ref: 'pressed' }, term: 'accession-number', source: 'LLD graph_example, 4',
    },
    {
      id: 'direction', act: DIRECTION, title: 'An arrow has a direction',
      text: 'Direction matters. {values.names} names {values.named}, in a filing of {values.names_costco_day}.',
      active: ['always', 'walmart', 'costco', 'direction-quote'], absent: absentLater, lines: ['walmart-costco'],
      tokens: origin('direction', 'direction_filing', 'names_costco_day', 'walmart-costco'),
      notes: {
        'direction-question': ['{values.question_named}'], 'graph-side': ['Who names {values.named}?'],
        'direction-quote': ['“{values.direction_quote}”'],
      },
      panel: { kind: 'passage', ref: 'direction' }, source: 'LLD graph_example, 4',
    },
    {
      id: 'turned', act: DIRECTION, title: 'The same question, turned round',
      text: 'The text lane turned the question round: it listed whom {values.named} names. The graph kept the direction.',
      active: ['always', 'text-side', 'text-costco', ...rivalIds], lines: ['walmart-costco', ...rivalLines],
      tokens: origin('direction', 'direction_filing', 'names_costco_day', 'walmart-costco'),
      notes: {
        'direction-question': ['{values.question_named}'], 'graph-side': ['Who names {values.named}?'], 'text-side': ['Whom does {values.named} name?'],
        'direction-quote': ['“{values.direction_quote}”'],
      },
      recording: 'Graph lane: run {values.graph_run}. Text lane: run {values.text_run}, code {values.text_code}. {values.label}',
      panel: { kind: 'passage', ref: 'text-lane' }, term: 'lane', source: 'LLD graph_example, 5',
    },
  ];

  const where = (accession: string, section: string) => {
    const filing = story.filings[accession]!;
    return `${filing.company}, ${filing.form}, ${section}, public on ${shortDate(filing.public_at)}`;
  };
  const panels: Record<string, Panel> = {
    sentence: { kind: 'passage', caption: 'The sentence, word for word', text: pressed.quote, origin: where(items.passage.accession, items.passage.section) },
    proposed: {
      kind: 'table', caption: 'What each proposal holds', rows: [
        { label: 'First name', value: proposals[0]!.name },
        { label: 'Second name', value: proposals[1]!.name },
        { label: 'Relation', value: proposals[0]!.relation, mono: true },
        { label: 'Sentence', value: proposals[0]!.quote },
        { label: 'In all', value: `${items.proposed.length} proposals from this passage` },
      ],
    },
    gate: {
      kind: 'table', caption: 'Why each check is there', rows: [
        { label: 'Word for word', value: 'An LLM can invent a sentence.' },
        { label: 'Names it', value: 'A true sentence may be about somebody else.' },
        { label: 'No figure', value: 'Figures belong to the numbers lane.' },
        { label: 'Not itself', value: 'No company is its own competitor.' },
      ],
    },
    stored: {
      kind: 'table', caption: 'What the links say', rows: [
        { label: 'Competitors', value: kinds('competitor_of') },
        { label: 'Suppliers', value: kinds('supplier_of') },
        { label: 'Filed by', value: [...hubs.values()].join(', ') },
      ],
    },
    suppliers: { kind: 'table', caption: 'The names as they are stored', rows: supplyLinks.map((link) => ({ label: shortName(otherEnd(link)), value: otherEnd(link) })) },
    pressed: { kind: 'passage', caption: `The link from ${filer} to ${shortName(otherEnd(pressed))}`, text: pressed.quote, origin: where(pressed.accession, pressed.section) },
    direction: { kind: 'passage', caption: 'The whole sentence', text: direction.quote, origin: where(direction.accession, direction.section) },
    'text-lane': { kind: 'passage', caption: 'The answer of the text lane', text: items.text_lane.answer.split('\n')[0]!, origin: `Written by ${items.text_lane.llm}` },
  };

  const scene: Scene = {
    id: 'graph',
    lane: 'graph',
    wide: withData(wide, 'wide', placed),
    phone: withData(phone, 'phone', placed),
    nodes: [
      {
        id: 'once', name: 'Built once, by hand', look: 'box', notesBeside: true,
        explain: { title: 'The model works only here', text: 'An LLM reads the filings while the graph is built. When a question comes, code follows the stored links, and no model is needed.' },
      },
      {
        id: 'always', name: 'For every question', look: 'box', notesBeside: true,
        explain: { title: 'When a graph helps', text: 'A graph stores companies as points and relationships as lines. It suits questions about who is connected with whom, above all when several filings must be combined.' },
      },
      { id: 'passage', name: 'A passage of an annual report', look: 'frame', act: BUILD },
      { id: 'sentence', name: '', look: 'tray', notesBeside: true, act: BUILD },
      { id: 'after', name: '', look: 'frame', notesBeside: true, act: BUILD },
      { id: 'llm', name: 'LLM', act: BUILD },
      { id: 'link-first', name: shortName(proposals[0]!.name), look: 'box', act: BUILD },
      { id: 'link-second', name: shortName(proposals[1]!.name), look: 'box', act: BUILD },
      {
        id: 'gate', name: 'Checks by code', look: 'box', act: BUILD,
        explain: { title: 'What the checks prove', text: 'They prove that the sentence exists and holds the name. They do not prove that the model chose the right relation.' },
      },
      {
        id: 'refused', name: 'A refused link', look: 'tray', act: BUILD,
        explain: { title: 'Why this box stays empty', text: 'A refused link cannot be shown. {values.no_refusal}' },
      },
      {
        id: 'web', name: 'The stored links', look: 'frame', act: STORED,
        explain: { title: 'Not reviewed yet', text: 'Only some companies have links yet, and no person has reviewed them.' },
      },
      { id: 'suppliers-question', name: '', look: 'frame', notesBeside: true, act: SUPPLIERS },
      {
        id: 'nvidia', name: `${filer} names`, act: SUPPLIERS,
        explain: { title: 'Only what a filing says by name', text: 'The graph holds what the filings read so far state by name. Companies often do not name their suppliers or customers, so a missing link proves nothing.' },
      },
      ...supplyLinks.map((link, i) => ({ id: supplierIds[i]!, name: shortName(otherEnd(link)), act: SUPPLIERS })),
      { id: 'suppliers-quote', name: 'The sentence on this link', look: 'box', act: SUPPLIERS },
      { id: 'direction-question', name: '', look: 'frame', notesBeside: true, act: DIRECTION },
      {
        id: 'graph-side', name: 'Graph lane', look: 'frame', lane: 'graph', act: DIRECTION,
        explain: { title: 'Which way an arrow points', text: 'From the company that filed to the company it names. That is what a filing can prove: whom it names, not who names it.' },
      },
      { id: 'text-side', name: 'Text lane', look: 'frame', lane: 'text', act: DIRECTION },
      { id: 'walmart', name: names_, act: DIRECTION },
      { id: 'costco', name: namedOne, act: DIRECTION },
      { id: 'text-costco', name: namedOne, act: DIRECTION },
      ...listed.map((name, i) => ({ id: rivalIds[i]!, name, act: DIRECTION })),
      { id: 'direction-quote', name: 'The sentence on this link', look: 'box', act: DIRECTION },
    ],
    lines: [
      { id: 'passage-llm', from: 'passage', to: 'llm', act: BUILD },
      { id: 'llm-first', from: 'llm', to: 'link-first', onlyActive: true, act: BUILD },
      { id: 'llm-second', from: 'llm', to: 'link-second', onlyActive: true, act: BUILD },
      { id: 'first-gate', from: 'link-first', to: 'gate', onlyActive: true, act: BUILD },
      { id: 'gate-refused', from: 'gate', to: 'refused', act: BUILD },
      ...supplierLines.map((id, i) => ({ id, from: 'nvidia', to: supplierIds[i]!, act: SUPPLIERS })),
      { id: 'walmart-costco', from: 'walmart', to: 'costco', over: true, act: DIRECTION },
      ...rivalLines.map((id, i) => ({ id, from: 'text-costco', to: rivalIds[i]!, over: true, onlyActive: true, lane: 'text' as const, act: DIRECTION })),
    ],
    steps,
    remember: 'A line between two names, with a sentence hanging on it.',
    onMap: ['graph', 'database'],
  };
  return { scene, panels, values };
}
