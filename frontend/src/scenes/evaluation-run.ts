/**
 * One evaluation run (storyboard 3.10 and HLD 9.6), ten steps on the Results page.
 * Act "run" follows the arrows between the parts. In act "compare" the same questions sort
 * themselves into tied, won and lost: that movement is the point of the flow.
 * Everything comes from stories/evaluation-run.json.
 */
import { z } from 'zod';
import { measuredRows, scoreTexts } from '../lib/data';
import { anyProvisional } from '../lib/key-state';
import type { Story } from '../lib/schemas';
import type { Layout, Panel, Point, Rect, Scene, Step, Token } from '../lib/scene';
import { stageName } from '../lib/results';
import { scoreText, words } from '../lib/scores';

const text = z.string().min(1);
const run = z.object({ configuration: text, run_id: text, code_version: text, finished_at: text });
export const evaluationItemsSchema = z.object({
  row: run,
  parent: run,
  changed: z.object({ stage: text, from: z.union([z.string(), z.number()]), to: z.union([z.string(), z.number()]) }),
  score: text,
  squares: z.array(z.object({ id: text, question: text, outcome: z.enum(['better', 'worse', 'same']), parent: text, changed: text })).min(1),
});
export type EvaluationItems = z.infer<typeof evaluationItemsSchema>;

const RUN = 'run';
const COMPARE = 'compare';
const TRAYS = [['same', 'tied'], ['better', 'won'], ['worse', 'lost']] as const;
const LINE_HEIGHT = 36;

/** Places for the questions, first together and then sorted, in rows of `perRow`. */
function withQuestions(layout: Layout, items: EvaluationItems, { perRow, pitch, left, top }: { perRow: number; pitch: number; left: number; top: number }): Layout {
  const boxes: Record<string, Rect> = { ...layout.boxes };
  const spots: Record<string, Point> = { ...layout.spots };
  const lines = { ...layout.lines };
  const tokenSizes: Record<string, [number, number]> = {};
  const width = perRow * pitch + 12;
  const place = (ids: string[], y: number, where: string) => {
    ids.forEach((id, i) => {
      spots[`${id}-${where}`] = [left + 8 + (i % perRow) * pitch + pitch / 2, y + 50 + Math.floor(i / perRow) * LINE_HEIGHT];
      tokenSizes[id] = [pitch - 4, 30];
    });
    return { x: left, y, w: width, h: 36 + Math.max(1, Math.ceil(ids.length / perRow)) * LINE_HEIGHT };
  };
  boxes.questions = place(items.squares.map((square) => square.id), top, 'asked');
  // The boxes of each act stand below its questions, so they follow the number of questions.
  const asked = boxes.questions.y + boxes.questions.h;
  const down = asked + 30 - boxes.runner!.y;
  for (const id of ['configuration', 'runner', 'system', 'models', 'results']) boxes[id] = { ...boxes[id]!, y: boxes[id]!.y + down };
  for (const id of ['configuration-runner', 'runner-system', 'system-runner', 'runner-models', 'system-models', 'runner-results']) lines[id] = lines[id]!.map(([x, at]) => [x, at + down]);
  for (const id of ['in-system', 'in-runner', 'in-results', 'in-models']) spots[id] = [spots[id]![0], spots[id]![1] + down];
  const middle = boxes.runner!.x + boxes.runner!.w / 2;
  lines['questions-runner'] = [[middle, asked], [middle, boxes.runner!.y]];
  let y = top;
  for (const [outcome, tray] of TRAYS) {
    boxes[tray] = place(items.squares.filter((square) => square.outcome === outcome).map((square) => square.id), y, 'sorted');
    y += boxes[tray].h + 8;
  }
  const below = y + 22 - boxes.luck!.y;
  for (const id of ['luck', 'row', 'report']) boxes[id] = { ...boxes[id]!, y: boxes[id]!.y + below };
  for (const id of ['luck-row', 'row-report']) lines[id] = lines[id]!.map(([x, at]) => [x, at + below]);
  const luck = boxes.luck!;
  lines['lost-luck'] = [[luck.x + 60, boxes.lost!.y + boxes.lost!.h], [luck.x + 60, luck.y]];
  const height = Math.max(...Object.values(boxes).map((box) => box.y + box.h)) + 4;
  return { ...layout, boxes, spots, lines, tokenSizes, height };
}

const wide: Layout = {
  width: 760,
  height: 0,
  boxes: {
    configuration: { x: 48, y: 150, w: 200, h: 106 },
    runner: { x: 280, y: 150, w: 200, h: 106 },
    system: { x: 512, y: 150, w: 200, h: 106 },
    results: { x: 48, y: 304, w: 390, h: 106 },
    models: { x: 512, y: 304, w: 200, h: 106 },
    luck: { x: 48, y: 0, w: 316, h: 84 },
    row: { x: 396, y: 0, w: 316, h: 84 },
    report: { x: 396, y: 116, w: 316, h: 52 },
  },
  lines: {
    'configuration-runner': [[248, 203], [280, 203]],
    'runner-system': [[480, 184], [512, 184]],
    'system-runner': [[512, 226], [480, 226]],
    'runner-models': [[460, 256], [460, 357], [512, 357]],
    'system-models': [[640, 256], [640, 304]],
    'runner-results': [[340, 256], [340, 304]],
    'luck-row': [[364, 42], [396, 42]],
    'row-report': [[554, 84], [554, 116]],
  },
  spots: { 'in-system': [612, 232], 'in-runner': [380, 232], 'in-results': [243, 385], 'in-models': [612, 385] },
};

const phone: Layout = {
  width: 360,
  height: 0,
  boxes: {
    configuration: { x: 4, y: 212, w: 160, h: 124 },
    runner: { x: 188, y: 212, w: 154, h: 124 },
    models: { x: 4, y: 372, w: 160, h: 124 },
    system: { x: 188, y: 372, w: 154, h: 124 },
    results: { x: 4, y: 524, w: 352, h: 106 },
    luck: { x: 4, y: 0, w: 352, h: 84 },
    row: { x: 4, y: 112, w: 352, h: 84 },
    report: { x: 4, y: 224, w: 352, h: 52 },
  },
  lines: {
    'configuration-runner': [[164, 274], [188, 274]],
    'runner-system': [[250, 336], [250, 372]],
    'system-runner': [[310, 372], [310, 336]],
    'runner-models': [[212, 336], [212, 354], [84, 354], [84, 372]],
    'system-models': [[188, 434], [164, 434]],
    'runner-results': [[342, 274], [352, 274], [352, 524]],
    'luck-row': [[180, 84], [180, 112]],
    'row-report': [[180, 196], [180, 224]],
  },
  spots: { 'in-system': [265, 474], 'in-runner': [265, 314], 'in-results': [180, 605], 'in-models': [84, 474] },
};

export function evaluationRun(story: Story, items: EvaluationItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const { row, parent, changed, squares } = items;
  const provisional = anyProvisional(measuredRows().filter((entry) => entry.run_id === row.run_id));
  const values: Story['values'] = {
    ...story.values,
    beside: `${provisional ? 'provisional, ' : ''}${story.values.questions} questions`,
    ...Object.fromEntries(squares.map((square) => [`id_${square.id}`, square.id])),
    score_name: scoreText(items.score, scoreTexts).name,
    from: words(String(changed.from)),
    to: words(String(changed.to)),
  };
  /** The question to follow: the one that gained the most. Nothing is calculated for the page, only chosen. */
  const example = squares.filter((square) => square.outcome === 'better').sort((a, b) => Number(b.changed) - Number(b.parent) - Number(a.changed) + Number(a.parent))[0] ?? squares[0]!;

  const asked = (lit?: string, done = false): Token[] => squares.map((square) => ({
    id: square.id, at: `${square.id}-asked`, label: `{values.id_${square.id}}`, tone: square.id === lit ? 'solid' : done ? 'lane' : 'plain',
  }));
  const sorted: Token[] = squares.map((square) => ({
    id: square.id, at: `${square.id}-sorted`, label: `{values.id_${square.id}}`, tone: square.outcome === 'better' ? 'solid' : square.outcome === 'worse' ? 'lane' : 'plain',
  }));
  const travels = (at: string, label: string, via?: string): Token => ({ id: 'copy', at, label, tone: 'solid', via });
  const named = { configuration: ['{values.configuration}'] };

  const steps: Step[] = [
    {
      id: 'configuration', act: RUN, title: 'Choose a named configuration',
      text: 'The configuration differs from its parent in one thing: chunks of {values.target_tokens} tokens.',
      active: ['configuration', 'runner'], lines: ['configuration-runner'], tokens: asked(), notes: named,
      panel: { kind: 'table', ref: 'change' }, term: 'configuration', source: 'HLD 9.6, arrow 1',
    },
    {
      id: 'questions', act: RUN, title: 'Load the questions and their keys',
      text: '{values.questions} questions come with the sentence that answers each of them. AI agents wrote these keys.',
      active: ['questions', 'runner'], lines: ['questions-runner'], tokens: asked(example.id), notes: named,
      panel: { kind: 'table', ref: 'question' }, term: 'golden-set', source: 'HLD 9.6, arrow 2',
    },
    {
      id: 'ready', act: RUN, title: 'Check that everything is there',
      text: 'Before the first question, the runner asks: do the models answer, and is the chunk set complete?',
      active: ['runner', 'models'], lines: ['runner-models'], tokens: [...asked(), travels('in-models', 'ready?', 'runner-models')], notes: named,
      term: 'chunk-chunk-set', source: 'HLD 9.6, arrow 3',
    },
    {
      id: 'not-run', act: RUN, title: 'Yes, or the row says “not run”',
      text: 'If something is missing, the row says “not run” and why. It never gets an invented score.',
      active: ['models', 'runner'], lines: [], tokens: [...asked(), travels('in-runner', 'yes')], notes: named,
      source: 'HLD 9.6, arrow 4',
    },
    {
      id: 'ask', act: RUN, title: 'Ask one question',
      text: 'It goes through the same search code as a user’s question. A fallback counts as an error here.',
      active: ['runner', 'system'], lines: ['runner-system'], tokens: [...asked(example.id), travels('in-system', `{values.id_${example.id}}`, 'runner-system')], notes: named,
      panel: { kind: 'table', ref: 'question' }, term: 'strict-mode', source: 'HLD 9.6, arrow 5',
    },
    {
      id: 'reply', act: RUN, title: 'Passages and trace come back',
      text: 'The passages come back, and with them the trace: a record of everything that happened.',
      active: ['system', 'runner'], lines: ['system-runner'], tokens: [...asked(example.id), travels('in-runner', 'passages', 'system-runner')], notes: named,
      term: 'trace', source: 'HLD 9.6, arrow 6',
    },
    {
      id: 'save', act: RUN, title: 'Save at once, then the next one',
      text: 'Trace and scores are saved after each question. A run that stops can go on where it stopped.',
      active: ['runner', 'results'], lines: ['runner-results'], tokens: [...asked(undefined, true), travels('in-results', 'trace and scores', 'runner-results')], notes: named,
      panel: { kind: 'table', ref: 'saved' }, source: 'HLD 9.6, arrow 7',
    },
    {
      id: 'compare', act: COMPARE, title: 'Compare with the parent',
      text: 'Each question is compared with the same question for the parent: {values.won} won, {values.lost} lost, {values.tied} tied.',
      active: ['won', 'lost'], lines: [], tokens: sorted,
      panel: { kind: 'table', ref: 'squares' }, term: 'baseline', source: 'HLD 9.6, arrow 8',
    },
    {
      id: 'luck', act: COMPARE, title: 'Could it be luck? Then add the row',
      text: 'For {values.won} against {values.lost} the chance is about {values.chance}, below the limit of {values.limit}. The row is added.',
      active: ['luck', 'row'], lines: ['lost-luck', 'luck-row'], tokens: sorted,
      notes: { luck: ['By luck: about {values.chance}'], row: ['{values.score_name} {values.score}, {values.beside}'] },
      panel: { kind: 'table', ref: 'row' }, term: 'sign-test', source: 'HLD 9.6, arrow 9; 12.2',
    },
    {
      id: 'report', act: COMPARE, title: 'Write the report again',
      text: 'The report is made from all rows. With {values.comparisons_made} comparisons one can pass by luck, so a second set of questions must confirm it.',
      active: ['row', 'report'], lines: ['row-report'], tokens: sorted,
      notes: { luck: ['By luck: about {values.chance}'], row: ['{values.score_name} {values.score}, {values.beside}'] },
      term: provisional ? 'provisional' : undefined, source: 'HLD 9.6, arrow 10',
    },
  ];

  const largest = squares.filter((square) => square.outcome !== 'same').slice(0, 5);
  const panels: Record<string, Panel> = {
    change: {
      kind: 'table', caption: 'The one change', rows: [
        { label: 'Row', value: row.configuration, mono: true },
        { label: 'Parent', value: parent.configuration, mono: true },
        { label: stageName(changed.stage), value: `${values.from} → ${values.to}` },
      ],
    },
    question: { kind: 'table', caption: 'The question to follow', rows: [{ label: example.id, value: example.question }] },
    saved: {
      kind: 'table', caption: 'Where it is kept', rows: [
        { label: 'Run', value: row.run_id, mono: true },
        { label: 'Code', value: row.code_version, mono: true },
      ],
    },
    squares: {
      kind: 'table', caption: `One divided by the place of the first right filing section, parent → row. ${provisional ? 'Provisional, one' : 'One'} question each`,
      rows: largest.map((square) => ({ label: square.id, value: `${square.parent} → ${square.changed}, ${square.outcome === 'better' ? 'won' : 'lost'}` })),
    },
    row: {
      kind: 'table', caption: provisional ? 'The new row, provisional' : 'The new row', rows: [
        { label: values.score_name!, value: `${values.score}, ${values.beside}` },
        { label: 'Parent', value: `${values.parent_score}, ${values.beside}` },
        { label: 'Verdict', value: values.verdict ?? 'Not recorded yet' },
      ],
    },
  };

  const scene: Scene = {
    id: 'evaluation-run',
    wide: withQuestions(wide, items, { perRow: 13, pitch: 50, left: 49, top: 4 }),
    phone: withQuestions(phone, items, { perRow: 7, pitch: 48, left: 6, top: 4 }),
    nodes: [
      { id: 'questions', name: 'Questions with answer keys', look: 'tray', act: RUN },
      { id: 'configuration', name: 'Configuration', look: 'box', mono: true, act: RUN },
      { id: 'runner', name: 'Runner', line: 'Asks one by one', look: 'box', act: RUN },
      { id: 'system', name: 'The system', line: 'As for a user', look: 'box', act: RUN },
      { id: 'models', name: 'Models, chunks', line: 'What a row needs', look: 'box', act: RUN },
      { id: 'results', name: 'Result files', line: 'One record for each question', look: 'box', act: RUN },
      { id: 'tied', name: 'Tied', look: 'tray', act: COMPARE },
      { id: 'won', name: 'Won', look: 'tray', act: COMPARE },
      { id: 'lost', name: 'Lost', look: 'tray', act: COMPARE },
      { id: 'luck', name: 'Sign test', look: 'box', act: COMPARE },
      { id: 'row', name: 'One new row', look: 'box', act: COMPARE },
      { id: 'report', name: 'Report, made from all rows', act: COMPARE },
    ],
    lines: [
      { id: 'questions-runner', from: 'questions', to: 'runner', act: RUN },
      { id: 'configuration-runner', from: 'configuration', to: 'runner', act: RUN },
      { id: 'runner-system', from: 'runner', to: 'system', act: RUN },
      { id: 'system-runner', from: 'system', to: 'runner', act: RUN },
      { id: 'runner-models', from: 'runner', to: 'models', both: true, act: RUN },
      { id: 'system-models', from: 'system', to: 'models', act: RUN },
      { id: 'runner-results', from: 'runner', to: 'results', act: RUN },
      { id: 'lost-luck', from: 'lost', to: 'luck', act: COMPARE },
      { id: 'luck-row', from: 'luck', to: 'row', act: COMPARE },
      { id: 'row-report', from: 'row', to: 'report', act: COMPARE },
    ],
    steps,
    remember: 'Change one thing, ask the same questions, count who won.',
    onMap: ['ways-in', 'configuration', 'trace'],
  };
  return { scene, panels, values };
}
