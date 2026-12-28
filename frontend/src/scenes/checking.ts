/**
 * The checking flow (storyboard 3.9): a draft is not an answer.
 * Example A (acts compare, versions, retry) uses a real passage and the claims of the
 * documentation. Example B (acts refused, rule) is recorded: a correct answer, refused twice,
 * and accepted after the rule was corrected.
 */
import { page, shortDate } from '../lib/links';
import type { Story } from '../lib/schemas';
import type { Layout, Panel, Scene, SceneNode, Step, Token } from '../lib/scene';
import type { CheckingItems } from './checking-items';

const COMPARE = 'compare';
const VERSIONS = 'versions';
const RETRY = 'retry';
const REFUSED = 'refused';
const RULE = 'rule';

/** The order of the storyboard. The ids are those of the story. */
const CLAIMS = ['bare', 'million', 'billion', 'rounded'];
/** Keeps the name at the top of a box whose content is chips. */
const CHIPS: SceneNode['art'] = { kind: 'prose', first: { wide: 56, phone: 52 }, size: 15 };
const claimBox = (id: string) => `claim-${id}`;

const wide: Layout = {
  width: 760,
  height: 444,
  boxes: {
    draft: { x: 8, y: 8, w: 744, h: 96 },
    passage: { x: 8, y: 152, w: 744, h: 226 },
    'source-of-claims': { x: 8, y: 8, w: 744, h: 104 },
    ...Object.fromEntries(CLAIMS.map((id, i) => [claimBox(id), { x: 8 + i * 189, y: 160, w: 177, h: 128 }])),
    writer: { x: 8, y: 40, w: 200, h: 116 },
    checker: { x: 272, y: 40, w: 200, h: 116 },
    reader: { x: 536, y: 40, w: 216, h: 156 },
    bin: { x: 272, y: 300, w: 200, h: 124 },
    'first-try': { x: 8, y: 8, w: 744, h: 160 },
    'second-try': { x: 8, y: 200, w: 744, h: 136 },
    accepted: { x: 8, y: 8, w: 744, h: 136 },
    calculation: { x: 250, y: 190, w: 260, h: 84 },
    'input-first': { x: 80, y: 330, w: 270, h: 84 },
    'input-second': { x: 410, y: 330, w: 270, h: 84 },
  },
  lines: {
    'label-passage': [[390, 104], [390, 152]],
    'figure-passage': [[264, 104], [264, 152]],
    'writer-checker': [[208, 98], [272, 98]],
    'checker-writer': [[372, 156], [372, 230], [108, 230], [108, 156]],
    'checker-reader': [[472, 98], [536, 98]],
    'checker-bin': [[420, 156], [420, 300]],
    'first-second': [[380, 168], [380, 200]],
    'accepted-calculation': [[380, 144], [380, 190]],
    'calculation-first': [[320, 274], [320, 302], [215, 302], [215, 330]],
    'calculation-second': [[440, 274], [440, 302], [545, 302], [545, 330]],
  },
  spots: {
    subject: [88, 72], figure: [264, 72], label: [390, 72], 'verdict-first': [518, 72], 'verdict-second': [664, 72],
    'passage-label': [390, 174], 'row-name': [88, 292], 'row-digits': [264, 292], filing: [158, 342],
    'claims-digits': [80, 80], 'claims-scale': [250, 80],
    ...Object.fromEntries(CLAIMS.map((id, i) => [`at-${id}`, [8 + i * 189 + 88, 190] as [number, number]])),
    'at-writer': [108, 122], 'at-checker': [372, 122], 'at-reasons': [240, 254], 'at-lamp': [108, 20],
    'bin-first': [372, 356], 'bin-second': [372, 396],
    figures: [100, 118], 'at-calculation': [380, 246], 'at-first': [215, 386], 'at-second': [545, 386],
  },
};

const phone: Layout = {
  width: 360,
  height: 492,
  boxes: {
    draft: { x: 4, y: 4, w: 352, h: 156 },
    passage: { x: 4, y: 192, w: 352, h: 244 },
    'source-of-claims': { x: 4, y: 4, w: 352, h: 104 },
    ...Object.fromEntries(CLAIMS.map((id, i) => [claimBox(id), { x: 4, y: 128 + i * 88, w: 352, h: 78 }])),
    writer: { x: 4, y: 40, w: 160, h: 96 },
    checker: { x: 196, y: 40, w: 160, h: 96 },
    reader: { x: 4, y: 270, w: 160, h: 150 },
    bin: { x: 196, y: 270, w: 160, h: 124 },
    'first-try': { x: 4, y: 4, w: 352, h: 226 },
    'second-try': { x: 4, y: 252, w: 352, h: 184 },
    accepted: { x: 4, y: 4, w: 352, h: 184 },
    calculation: { x: 60, y: 228, w: 240, h: 84 },
    'input-first': { x: 4, y: 368, w: 172, h: 84 },
    'input-second': { x: 184, y: 368, w: 172, h: 84 },
  },
  lines: {
    'label-passage': [[270, 160], [270, 192]],
    'figure-passage': [[98, 160], [98, 192]],
    'writer-checker': [[164, 88], [196, 88]],
    'checker-writer': [[240, 136], [240, 180], [60, 180], [60, 136]],
    'checker-reader': [[280, 136], [280, 236], [84, 236], [84, 270]],
    'checker-bin': [[320, 136], [320, 270]],
    'first-second': [[180, 230], [180, 252]],
    'accepted-calculation': [[180, 188], [180, 228]],
    'calculation-first': [[120, 312], [120, 340], [89, 340], [89, 368]],
    'calculation-second': [[240, 312], [240, 340], [271, 340], [271, 368]],
  },
  spots: {
    subject: [80, 54], figure: [98, 96], label: [270, 96], 'verdict-first': [84, 139], 'verdict-second': [262, 139],
    'passage-label': [270, 216], 'row-name': [80, 352], 'row-digits': [258, 352], filing: [153, 404],
    'claims-digits': [70, 78], 'claims-scale': [230, 78],
    ...Object.fromEntries(CLAIMS.map((id, i) => [`at-${id}`, [93, 152 + i * 88] as [number, number]])),
    'at-writer': [84, 108], 'at-checker': [276, 108], 'at-reasons': [150, 206], 'at-lamp': [84, 20],
    'bin-first': [276, 326], 'bin-second': [276, 366],
    figures: [98, 160], 'at-calculation': [180, 284], 'at-first': [89, 424], 'at-second': [271, 424],
  },
};

export function checkingFlow(story: Story, items: CheckingItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const values: Story['values'] = { ...story.values };
  const use = (key: string, text: string | number): string => {
    values[key] = String(text);
    return `{values.${key}}`;
  };
  const { passage, accepted, shown_instead: instead } = items;
  /** The story's sentence on the refusals is longer than a step may be. Its opening is the title of the step, the rest its text. */
  const [, refusedShort, refusedHow] = story.values.refused_sentence?.match(/^(.+?\.) (.+)$/) ?? [];
  if (!refusedShort || !refusedHow) throw new Error('stories/checking: values.refused_sentence no longer has two sentences');
  const claim = (id: string) => {
    const found = items.claims.find((entry) => entry.id === id);
    if (!found) throw new Error(`stories/checking: the picture needs the claim "${id}"`);
    return found;
  };
  /** What the story says is not recorded. If it is recorded one day, the note on the passage goes by itself. */
  const gap = story.missing[0];
  const limit = /^(\D+) (\d.*)$/.exec(claim('known_limit').claim);
  const scale = /\([^)]*\)/.exec(passage.note)?.[0];
  if (!limit || !scale) throw new Error('stories/checking: the note or the last claim has another form than the picture expects');

  /** "$60.92 billion is the value of r1, which its sentence does not cite: put the ID …" */
  const failures = items.refused.map((entry) => entry.failures.map(({ detail }) => {
    const parts = /^(.+) is the value of (r\d+), [^:]+/.exec(detail);
    if (!parts) throw new Error(`stories/checking: this reason has another form than the picture expects: ${detail}`);
    return { reason: parts[0], value: parts[1]!, id: parts[2]! };
  }));
  const [first, second] = failures as [(typeof failures)[0], (typeof failures)[0]];
  const inputs = first;
  const result = second[0]!;
  if (inputs.length !== 2) throw new Error('stories/checking: the picture has room for two inputs');
  const markAll = (text: string, parts: string[], sign: '' | '!') => parts.reduce((marked, part) => marked.replace(part, `[[${sign}${part}]]`), text);

  /* Example A: tokens of the draft and of the passage */
  const label = use('label', `[${passage.passage_id}]`);
  const draft = (subject: string, figure: string): Token[] => [
    { id: 'subject', at: 'subject', label: subject },
    { id: 'figure', at: 'figure', label: figure, tone: 'lane' },
    { id: 'label', at: 'label', label, tone: 'lane', mono: true },
  ];
  const rightDraft = draft(use('row', passage.row), use('claim_million', claim('million').claim));
  const wrongMeaning = draft(use('limit_subject', limit[1]!), use('limit_figure', limit[2]!));
  const source: Token[] = [
    { id: 'passage-label', at: 'passage-label', label: use('passage_id', passage.passage_id), tone: 'lane', mono: true },
    { id: 'row-name', at: 'row-name', label: '{values.row}' },
    { id: 'row-digits', at: 'row-digits', label: use('digits', passage.digits), tone: 'lane', mono: true },
    { id: 'filing', at: 'filing', label: use('filing', `${passage.accession} · ${passage.section}`), mono: true },
  ];
  const plainNote = { passage: [use('table_note', passage.note)] };
  const litNote = { passage: [use('table_note_lit', passage.note.replace(scale, `[[${scale}]]`))] };
  const lens = (at: string): Token => ({ id: 'lens', at, label: '', tone: 'lens' });
  const verdict = (nth: 'first' | 'second', text: string, tone: Token['tone'] = 'plain'): Token => ({ id: `verdict-${nth}`, at: `verdict-${nth}`, label: text, tone });

  /* Example A: a draft that fails twice. Both figures are refused claims of the story. */
  const tries = { first: claim('rounded'), second: claim('billion') };
  const failed = (nth: 'first' | 'second', at: string): Token => ({ id: `draft-${nth}`, at, label: use(`claim_${tries[nth].id}`, tries[nth].claim) });

  const steps: Step[] = [
    {
      id: 'draft', act: COMPARE, title: 'A draft, not yet an answer',
      text: 'What a model writes is a draft. Nobody sees it until code has read it.',
      active: ['draft'], lines: [], tokens: [...rightDraft, ...source], notes: plainNote,
      panel: { kind: 'table', ref: 'passage' }, term: 'llm', source: 'HLD 8.4.6',
    },
    {
      id: 'citation', act: COMPARE, title: 'Is the citation real?',
      text: 'Does the citation point to a passage it was given?',
      active: ['draft', 'passage'], lines: ['label-passage'],
      tokens: [...rightDraft, ...source, lens('label'), verdict('first', '✓ passage exists')], notes: plainNote,
      panel: { kind: 'table', ref: 'passage' }, term: 'accession-number', source: 'HLD 8.4.6',
    },
    {
      id: 'figure', act: COMPARE, title: 'Is the figure there, in the same scale?',
      text: 'Do the digits stand there? Is the scale the same?',
      active: ['draft', 'passage'], lines: ['figure-passage'],
      tokens: [...rightDraft, ...source, lens('figure'), verdict('first', '✓ same digits'), verdict('second', '✓ same scale')], notes: litNote,
      panel: { kind: 'table', ref: 'figure' }, term: 'grounded', source: 'LLD answering, 4',
    },
    {
      id: 'versions', act: VERSIONS, title: 'Four ways to write one figure',
      text: 'A wrong scale fails. So does rounding, because rounding is arithmetic.',
      active: ['source-of-claims', ...CLAIMS.filter((id) => claim(id).passes).map(claimBox)], lines: [],
      tokens: [
        { id: 'claims-digits', at: 'claims-digits', label: '{values.digits}', tone: 'lane', mono: true },
        { id: 'claims-scale', at: 'claims-scale', label: use('scale', scale), tone: 'lane' },
        ...CLAIMS.map((id): Token => ({ id: `claim-${id}`, at: `at-${id}`, label: use(`claim_${id}`, claim(id).claim), tone: claim(id).passes ? 'lane' : 'plain' })),
      ],
      notes: Object.fromEntries(CLAIMS.map((id) => {
        const { passes, reason } = claim(id);
        return [claimBox(id), passes ? ['[[✓ passes]]'] : [`✗ fails. ${use(`because_${id}`, `The passage ${reason}`)}`]];
      })),
      panel: { kind: 'table', ref: 'claims' }, source: 'LLD answering, 4',
    },
    {
      id: 'retry', act: RETRY, title: 'One more try',
      text: 'If it fails, the model gets the reasons and one more try.',
      active: ['checker', 'writer'], lines: ['writer-checker', 'checker-writer'],
      tokens: [failed('first', 'at-checker'), { id: 'reasons', at: 'at-reasons', label: 'the reasons' }, { id: 'lamp', at: 'at-lamp', label: 'second try', tone: 'solid' }],
      panel: { kind: 'table', ref: 'retry' }, term: 'prompt', source: 'HLD 8.4.6',
    },
    {
      id: 'nothing', act: RETRY, title: 'Or nothing',
      text: 'If it fails twice, there is no answer. A wrong draft is never shown.',
      active: ['bin', 'reader'], lines: ['checker-bin', 'checker-reader'],
      tokens: [{ ...failed('first', 'bin-first'), via: 'checker-bin' }, { ...failed('second', 'bin-second'), via: 'checker-bin' }],
      notes: { reader: [use('shown_instead', instead.text)] },
      panel: { kind: 'table', ref: 'nothing' }, term: 'abstain-refuse-clarify', source: 'HLD 8.4.6',
    },
    {
      id: 'too-strict', act: REFUSED, title: use('refused_short', refusedShort.replace(/\.$/, '')),
      text: use('refused_how', refusedHow),
      active: ['first-try', 'second-try'], lines: ['first-second'], tokens: [],
      notes: {
        'first-try': [
          use('refused_first', markAll(items.refused[0]!.draft, first.map((entry) => entry.value), '!')),
          ...first.map((entry, i) => `✗ ${use(`reason_first_${i}`, `${entry.reason}.`)}`),
        ],
        'second-try': [
          use('refused_second', markAll(items.refused[1]!.draft, second.map((entry) => entry.value), '!')),
          ...second.map((entry, i) => `✗ ${use(`reason_second_${i}`, `${entry.reason}.`)}`),
        ],
      },
      panel: { kind: 'table', ref: 'refused' }, term: 'trace', source: 'LLD agent_lane, 5',
    },
    {
      id: 'rule', act: RULE, title: 'The corrected rule',
      text: 'The rule was corrected: a cited calculation stands for its inputs. The question was then answered.',
      active: ['accepted', 'calculation'], lines: ['accepted-calculation', 'calculation-first', 'calculation-second'],
      tokens: [
        { id: 'figures', at: 'figures', label: `✓ ${use('figures_checked', accepted.figures_checked)} figures checked`, tone: 'solid' },
        { id: 'calculation', at: 'at-calculation', label: use('result', `${result.id}: ${result.value}`), tone: 'lane' },
        { id: 'input-first', at: 'at-first', label: use('input_first', `${inputs[0]!.id}: ${inputs[0]!.value}`) },
        { id: 'input-second', at: 'at-second', label: use('input_second', `${inputs[1]!.id}: ${inputs[1]!.value}`) },
      ],
      notes: { accepted: [use('accepted', markAll(accepted.draft, [`[${result.id}]`], ''))] },
      panel: { kind: 'passage', ref: 'accepted' }, source: 'LLD agent_lane, 5',
    },
    {
      id: 'limit', act: COMPARE, title: 'What the check cannot see',
      text: 'Known limit: the check sees that a number is in the source, not what it means.',
      active: ['draft', 'passage'], lines: ['figure-passage'],
      tokens: [...wrongMeaning, ...source, lens('figure'), verdict('first', '✓ passes'), verdict('second', '! wrong meaning')], notes: litNote,
      panel: { kind: 'table', ref: 'limit' }, term: 'grounded', source: 'HLD 8.4.6',
    },
  ];

  /* Which recording stands behind which step. Example A has none, and says so. */
  for (const step of steps) {
    if (step.act === RULE) step.recording = `Run ${use('accepted_run', accepted.run_id)}, code ${use('accepted_code', accepted.code_version)}.`;
    else if (step.act !== REFUSED) step.recording = 'A real passage. The claims are examples from the documentation, not a recorded run.';
  }
  const panels: Record<string, Panel> = {
    passage: {
      kind: 'table', caption: 'The cited passage', rows: [
        { label: 'Company', value: story.filings[passage.accession]!.company },
        { label: 'Filing', value: passage.accession, mono: true },
        { label: 'Section', value: passage.section },
        { label: 'Claims', value: 'Examples from the documentation' },
      ],
    },
    figure: {
      kind: 'table', caption: 'Draft against passage', rows: [
        { label: 'Draft', value: claim('million').claim, mono: true },
        { label: 'Digits', value: passage.digits, mono: true },
        { label: 'Scale', value: scale },
      ],
    },
    claims: {
      kind: 'table', caption: 'What today’s check decided about each', rows: CLAIMS.map((id) => {
        const { claim: text, passes, reason } = claim(id);
        return { label: passes ? 'Passes' : 'Fails', value: reason ? `${text}: the passage ${reason}` : text };
      }).map((row, i) => ({ ...row, label: `${row.label} (${'abcd'[i]})` })),
    },
    retry: {
      kind: 'table', caption: gap ? `${gap.what}: not recorded yet. The figures are claims from the documentation.` : 'Claims from the documentation', rows: [
        { label: 'First draft', value: tries.first.claim, mono: true },
        { label: 'Reason', value: `The passage ${tries.first.reason}` },
      ],
    },
    nothing: {
      kind: 'table', caption: 'What the user gets, from the recorded run of the next step', rows: [
        { label: 'Status', value: instead.status, mono: true },
        { label: 'Reason', value: instead.reason, mono: true },
        { label: 'Draft', value: 'Never part of the reply' },
      ],
    },
    refused: {
      kind: 'table', caption: 'Refused draft, shown to explain the check', rows: [
        { label: 'Question', value: story.question ?? '' },
        { label: 'Recorded', value: `${shortDate(story.recorded_at!)}, code ${story.code_version}` },
        ...[...inputs, result].map((entry) => ({ label: entry.id, value: entry.value, mono: true })),
      ],
    },
    accepted: { kind: 'passage', caption: 'The answer that the user got', text: accepted.answer, origin: `Run ${accepted.run_id}, code ${accepted.code_version}` },
    limit: {
      kind: 'table', caption: 'It passes, and it is wrong', rows: [
        { label: 'Draft', value: claim('known_limit').claim },
        { label: 'Passage', value: `${passage.row}: ${passage.digits}` },
        { label: 'Checked', value: 'Digits and scale' },
        { label: 'Not checked', value: 'What the figure stands for' },
      ],
    },
  };

  const sizes = (figure: number): Layout['tokenSizes'] => ({ 'lens@label': [70, 46], 'lens@figure': [figure, 46] });
  const scene: Scene = {
    id: 'checking',
    lane: 'text',
    wide: { ...wide, tokenSizes: sizes(172) },
    phone: { ...phone, tokenSizes: { ...sizes(168), ...Object.fromEntries(CLAIMS.map((id) => [claimBox(id), [150, 30] as [number, number]])) } },
    nodes: [
      {
        id: 'draft', name: 'Draft', art: CHIPS, act: COMPARE,
        explain: { title: 'Asking is not enough', text: 'An instruction to an LLM is a request. A check by code is a guarantee, within known limits. Code compares each citation and each figure with the passage that the draft cites.' },
      },
      {
        id: 'passage', name: 'Cited passage', art: { kind: 'prose', first: { wide: 62, phone: 64 } }, act: COMPARE,
        ...(gap && { explain: { title: `${gap.what}: not recorded yet`, text: use('gap', `${gap.why}.`) } }),
      },
      {
        id: 'source-of-claims', name: 'The passage says', art: CHIPS, act: VERSIONS,
        explain: { title: 'Digits and scale', text: 'Filings often write the scale only once, above the table. So the check looks beside the number, and then in the note above it.' },
      },
      ...CLAIMS.map((id) => ({ id: claimBox(id), name: '', art: { kind: 'prose' as const, first: { wide: 76, phone: 58 }, size: 15 }, act: VERSIONS })),
      {
        id: 'writer', name: 'LLM writes', art: CHIPS, act: RETRY,
        explain: { title: 'The passages come first', text: 'The model writes only from passages that search has found.', link: { href: page('/flows/text/'), label: 'See the flow before this one' } },
      },
      {
        id: 'checker', name: 'Code checks', art: CHIPS, act: RETRY,
        explain: { title: 'What can fail', text: 'A citation that points to no passage, a figure that the cited passages do not hold, another scale, or a reply that was cut off in the middle.' },
      },
      { id: 'reader', name: 'What you see', art: CHIPS, act: RETRY },
      {
        id: 'bin', name: 'Thrown away', look: 'tray', art: CHIPS, act: RETRY,
        explain: { title: 'Never seen again', text: 'Refused drafts are left out of every reply and of its trace, the record of each step. The next step on this page is the only place that shows one.' },
      },
      {
        id: 'first-try', name: 'Refused draft, first try', art: CHIPS, act: REFUSED,
        explain: { title: 'A stricter check', text: 'These drafts come from the agent. Its own check is stricter: it also compares company, period and direction.', link: { href: page('/flows/agent/'), label: 'See the agent at work' } },
      },
      { id: 'second-try', name: 'Refused draft, second try', art: CHIPS, act: REFUSED },
      { id: 'accepted', name: 'The first draft again, accepted', art: CHIPS, act: RULE },
      {
        id: 'calculation', name: 'Cited calculation', art: CHIPS, act: RULE,
        explain: { title: 'Two figures behind one', text: 'Code knows which figures went into a calculation. So the sentence may name them, although it cites only the result.' },
      },
      { id: 'input-first', name: 'Its first input', art: CHIPS, act: RULE },
      { id: 'input-second', name: 'Its second input', art: CHIPS, act: RULE },
    ],
    lines: [
      { id: 'label-passage', from: 'draft', to: 'passage', onlyActive: true, act: COMPARE },
      { id: 'figure-passage', from: 'draft', to: 'passage', onlyActive: true, act: COMPARE },
      { id: 'writer-checker', from: 'writer', to: 'checker', act: RETRY },
      { id: 'checker-writer', from: 'checker', to: 'writer', act: RETRY },
      { id: 'checker-reader', from: 'checker', to: 'reader', act: RETRY },
      { id: 'checker-bin', from: 'checker', to: 'bin', act: RETRY },
      { id: 'first-second', from: 'first-try', to: 'second-try', act: REFUSED },
      { id: 'accepted-calculation', from: 'accepted', to: 'calculation', act: RULE },
      { id: 'calculation-first', from: 'calculation', to: 'input-first', act: RULE },
      { id: 'calculation-second', from: 'calculation', to: 'input-second', act: RULE },
    ],
    steps,
    remember: 'Draft, lens, one more try, or nothing.',
    onMap: ['text'],
  };
  return { scene, panels, values };
}
