/**
 * The text flow (storyboard 3.5): six stages, and how chunks are found.
 *
 * Ten chunks are followed through every list. A chunk keeps its number, its look and its place
 * in the reading order, so the eye can follow it: `m-` is its chip in the list by meaning, `w-`
 * by words, `f-` in the fused list, `r-` after reranking, `c-` in the context, `p-` as a passage
 * of the written answer. A chip of the next list always arrives `from` the lists before it.
 *
 * The three runs of the story and the run with the written answer are kept apart: passages of
 * the fused run never carry the labels of the written answer, whose order differs.
 */
import { rowSpot, rulerChip, type RowGrid } from '../lib/node-art';
import { page, shortDate } from '../lib/links';
import type { Story } from '../lib/schemas';
import type { Layout, Panel, Point, Scene, SceneNode, Step, Token } from '../lib/scene';
import type { TextChunk, TextFlowItems, TextRecording, Versions } from './text-items';

const ASK = 'ask';
const REWRITE = 'rewrite';
const RULER = 'ruler';
const LISTS = 'lists';
const RERANK = 'rerank';
const CONTEXT = 'context';
const WRITE = 'write';
const BEST = 'best';

const STAGES = ['Rewrite', 'Search', 'Rerank', 'Context', 'Generate', 'Check'];
const stageId = (name: string) => `stage-${name.toLowerCase()}`;

type Shape = 'wide' | 'phone';
type Grids = Record<Shape, RowGrid>;
const CHIP: Record<Shape, number> = { wide: 174, phone: 80 };

const SOURCE_CHIP = 278;

const LIST: Grids = {
  wide: { first: 90, step: 31, chipLeft: 32, remarks: true },
  phone: { first: 68, step: 30, chipLeft: 28, remarks: false },
};
const RANKED: Grids = { wide: LIST.wide, phone: { ...LIST.phone, remarks: true } };
/** Passages of the written answer: a column on the wide drawing, two short rows on the phone. */
const LABELLED: Grids = {
  wide: LIST.wide,
  phone: { first: 70, step: 32, chipLeft: 30, perColumn: 2, columnWidth: 86 },
};
const SOURCES: Grids = {
  wide: { first: 67, step: 29, chipLeft: 14, remarks: true },
  phone: { first: 70, step: 30, chipLeft: 14 },
};

const wide: Layout = {
  width: 760,
  height: 492,
  boxes: {
    ...Object.fromEntries(STAGES.map((name, i) => [stageId(name), { x: 8 + i * 126, y: 2, w: 114, h: 46 }])),
    question: { x: 8, y: 68, w: 744, h: 88 },
    'only-company': { x: 8, y: 196, w: 364, h: 112 },
    'only-date': { x: 388, y: 196, w: 364, h: 112 },
    searched: { x: 8, y: 348, w: 744, h: 76 },
    'version-off': { x: 8, y: 196, w: 364, h: 112 },
    'version-multi_query': { x: 388, y: 196, w: 364, h: 112 },
    'version-hyde': { x: 8, y: 324, w: 364, h: 112 },
    'version-decompose': { x: 388, y: 324, w: 364, h: 112 },
    ruler: { x: 8, y: 196, w: 744, h: 264 },
    meaning: { x: 8, y: 84, w: 212, h: 400 },
    words: { x: 244, y: 84, w: 212, h: 400 },
    fused: { x: 480, y: 84, w: 272, h: 400 },
    before: { x: 8, y: 84, w: 212, h: 400 },
    reader: { x: 254, y: 172, w: 172, h: 166 },
    after: { x: 460, y: 84, w: 292, h: 400 },
    source: { x: 8, y: 84, w: 212, h: 400 },
    slots: { x: 244, y: 84, w: 508, h: 328 },
    budget: { x: 244, y: 420, w: 508, h: 64 },
    passages: { x: 8, y: 84, w: 212, h: 400 },
    draft: { x: 240, y: 84, w: 512, h: 236 },
    sources: { x: 240, y: 340, w: 512, h: 144 },
    'best-first': { x: 8, y: 84, w: 744, h: 116 },
    'best-second': { x: 8, y: 214, w: 744, h: 116 },
    'best-third': { x: 8, y: 344, w: 744, h: 116 },
  },
  lines: {
    'question-company': [[48, 156], [48, 196]],
    'question-date': [[482, 156], [482, 196]],
    'company-searched': [[190, 308], [190, 348]],
    'date-searched': [[570, 308], [570, 348]],
    'question-ruler': [[94, 156], [94, 196]],
    'meaning-fused': [[220, 205], [232, 205], [232, 68], [660, 68], [660, 84]],
    'words-fused': [[456, 174], [466, 174], [466, 136], [480, 136]],
    'before-reader': [[220, 250], [254, 250]],
    'reader-after': [[426, 250], [460, 250]],
    'source-slots': [[220, 174], [244, 174]],
    'passages-draft': [[220, 200], [240, 200]],
    'draft-sources': [[496, 320], [496, 340]],
  },
  spots: {
    company: [48, 133], 'as-of': [482, 133],
    vector: [94, 396],
    sum: [616, 136],
    'pair-question': [340, 262], 'pair-chunk': [340, 298], 'pair-lens': [340, 280],
  },
};

const phone: Layout = {
  width: 360,
  height: 516,
  boxes: {
    ...Object.fromEntries(([[4, 52], [60, 50], [114, 50], [168, 54], [226, 66], [296, 60]] as const).map(([x, w], i) => [stageId(STAGES[i]!), { x, y: 0, w, h: 30 }])),
    question: { x: 4, y: 42, w: 352, h: 124 },
    'only-company': { x: 4, y: 190, w: 172, h: 140 },
    'only-date': { x: 184, y: 190, w: 172, h: 140 },
    searched: { x: 4, y: 354, w: 352, h: 84 },
    'version-off': { x: 4, y: 172, w: 352, h: 82 },
    'version-multi_query': { x: 4, y: 258, w: 352, h: 82 },
    'version-hyde': { x: 4, y: 344, w: 352, h: 82 },
    'version-decompose': { x: 4, y: 430, w: 352, h: 82 },
    ruler: { x: 4, y: 182, w: 352, h: 330 },
    meaning: { x: 4, y: 96, w: 112, h: 356 },
    words: { x: 124, y: 96, w: 112, h: 356 },
    fused: { x: 244, y: 96, w: 112, h: 356 },
    before: { x: 4, y: 140, w: 116, h: 356 },
    reader: { x: 4, y: 40, w: 352, h: 76 },
    after: { x: 164, y: 140, w: 192, h: 356 },
    source: { x: 4, y: 40, w: 112, h: 356 },
    slots: { x: 132, y: 40, w: 224, h: 296 },
    budget: { x: 4, y: 408, w: 352, h: 64 },
    passages: { x: 4, y: 40, w: 352, h: 122 },
    draft: { x: 4, y: 176, w: 352, h: 176 },
    sources: { x: 4, y: 366, w: 352, h: 148 },
    'best-first': { x: 4, y: 40, w: 352, h: 148 },
    'best-second': { x: 4, y: 200, w: 352, h: 148 },
    'best-third': { x: 4, y: 360, w: 352, h: 148 },
  },
  lines: {
    'question-company': [[44, 166], [44, 190]],
    'question-date': [[270, 166], [270, 190]],
    'company-searched': [[90, 330], [90, 354]],
    'date-searched': [[270, 330], [270, 354]],
    'question-ruler': [[50, 166], [50, 182]],
    'meaning-fused': [[116, 194], [120, 194], [120, 62], [142, 62]],
    'words-fused': [[236, 164], [240, 164], [240, 77]],
    'before-reader': [[62, 140], [62, 116]],
    'reader-after': [[260, 116], [260, 140]],
    'source-slots': [[116, 108], [132, 108]],
    'passages-draft': [[180, 162], [180, 176]],
    'draft-sources': [[180, 352], [180, 366]],
  },
  spots: {
    company: [44, 143], 'as-of': [270, 143],
    vector: [50, 236],
    sum: [236, 62],
    'pair-question': [207, 78], 'pair-chunk': [300, 78], 'pair-lens': [258, 78],
  },
};

const ORDINALS = new Intl.PluralRules('en', { type: 'ordinal' });
const ordinal = (n: number) => `${n}${{ one: 'st', two: 'nd', few: 'rd', other: 'th', zero: 'th', many: 'th' }[ORDINALS.select(n)]}`;

/** One plain word for a section, for the chip. The panels give the section as filed. */
function sectionWord(section: string): string {
  if (section.includes('Item 1A')) return 'risks';
  if (section.includes('MD&A')) return 'MD&A';
  if (section.startsWith('EX-99')) return 'release';
  throw new Error(`stories/text: no short word for the section "${section}"`);
}

/** The first sentences of a text that fit into `limit` characters; a longer first sentence is cut. */
function opening(text: string, limit: number): string {
  const first = text.split('\n')[0]!;
  const end = first.lastIndexOf('. ', limit);
  if (end > 0) return first.slice(0, end + 1);
  return first.length <= limit ? first : `${first.slice(0, first.lastIndexOf(' ', limit))} …`;
}

export type TextSources = { items: TextFlowItems; written: TextRecording; withoutLlm: TextRecording; versions: Versions };
type Built = { scene: Scene; panels: Record<string, Panel>; values: Story['values'] };

/** `scene` is the whole flow. `offScene` is the same flow without an LLM: its last two steps are one. */
export function textFlow(story: Story, { items, written, withoutLlm, versions }: TextSources): Built & { offScene: Scene } {
  const values: Story['values'] = { ...story.values };
  /** Hands a text of the data on as a value, and gives the way to write it. */
  const use = (key: string, text: string | number): string => {
    const name = key.replace(/[^\w-]/g, '_');
    values[name] = String(text);
    return `{values.${name}}`;
  };
  const need = <T>(value: T | null | undefined, what: string): T => {
    if (value === null || value === undefined) throw new Error(`stories/text: the picture needs ${what}`);
    return value;
  };
  const chunk = (id: number): TextChunk => need(items.chunks.find((entry) => entry.chunk_id === id), `chunk ${id}`);
  const by = (field: 'dense_rank' | 'keyword_rank' | 'fused_rank' | 'rerank_rank') => (a: TextChunk, b: TextChunk) => need(a[field], field) - need(b[field], field);

  /* The ten chunks of the first act are the first ten of the fused list; those of the second act are the
     best eight after reranking and the two of the first eight that fell out of them. */
  const fused = items.chunks.filter((entry) => entry.fused_rank !== null && entry.fused_rank <= 10).sort(by('fused_rank'));
  const meaning = [...fused].sort(by('dense_rank'));
  const words = [...fused].sort(by('keyword_rank'));
  const ranked = items.chunks.filter((entry) => entry.rerank_rank !== null);
  const reordered = [...new Set([
    ...ranked.filter((entry) => entry.rerank_rank! <= 8),
    ...ranked.filter((entry) => entry.dense_rank! <= 7),
  ])].sort(by('rerank_rank'));
  const started = [...reordered].sort(by('dense_rank'));

  const winner = fused[0]!;
  const climber = reordered.reduce((best, entry) => (entry.dense_rank! - entry.rerank_rank! > best.dense_rank! - best.rerank_rank! ? entry : best));
  const former = started[0]!;
  const second = meaning[1]!;
  if (String(winner.chunk_id) !== story.values.winner) throw new Error('stories/text: the winner is not the first of the fused list');
  use('meaning_first', former.chunk_id);
  use('meaning_second', second.chunk_id);
  use('climber', climber.chunk_id);
  use('climber_from', ordinal(climber.dense_rank!));
  use('climber_to', ordinal(climber.rerank_rank!));
  use('former_from', ordinal(former.dense_rank!));
  use('former_to', ordinal(former.rerank_rank!));

  /* Chips */
  const detail = (entry: TextChunk): Token['detail'] => ({
    wide: use(`about_${entry.chunk_id}`, `${entry.form} ${entry.public_at.slice(0, 4)} · ${sectionWord(entry.section)}`),
    phone: use(`form_${entry.chunk_id}`, entry.form),
  });
  const chip = (list: string, entry: TextChunk, at: string, tone: Token['tone'] = 'plain'): Token => ({
    id: `${list}-${entry.chunk_id}`, at, label: use(`chunk_${entry.chunk_id}`, entry.chunk_id), detail: detail(entry),
    tone: entry === winner ? 'solid' : tone,
  });
  const inList = (list: string, entries: TextChunk[], from: (entry: TextChunk) => string[] | undefined = () => undefined) =>
    entries.map((entry, i): Token => {
      const places = from(entry);
      return { ...chip(list, entry, `${list}-row-${i}`), ...(places && { from: places }) };
    });
  const place = (list: TextChunk[], prefix: string, entry: TextChunk) => (list.includes(entry) ? [`${prefix}-row-${list.indexOf(entry)}`] : []);
  /** A row of a ranked list: its place, and a remark at its end. */
  const row = (rank: number, remark = '') => `${use(`place_${rank}`, rank)}|${remark}`;

  const byMeaning = inList('m', meaning);
  const byWords = inList('w', words);
  const inFused = inList('f', fused, (entry) => [...place(meaning, 'm', entry), ...place(words, 'w', entry)]);
  const inFusedAgain = fused.map((entry, i) => chip('f', entry, `s-row-${i}`));
  /** The rerank run starts from the list by meaning, so its chips are the chips of that list. */
  const beforeReading = started.map((entry, i) => chip('m', entry, `b-row-${i}`, [climber, former].includes(entry) ? 'lane' : 'plain'));
  const afterReading = reordered.map((entry, i): Token => ({
    ...chip('r', entry, `r-row-${i}`, [climber, former].includes(entry) ? 'lane' : 'plain'), from: place(started, 'b', entry),
  }));
  const context = items.passages.map((passage, i): Token => {
    const entry = chunk(passage.chunk_id);
    return { ...chip('c', entry, `c-row-${i}`), from: place(fused, 's', entry) };
  });
  const cited = (label: string) => items.written.cited.includes(label);
  const passages = written.passages.map((passage, i): Token => {
    const token = chip('p', chunk(passage.chunk), `p-row-${i}`, cited(passage.label) ? 'lane' : 'plain');
    return { ...token, detail: { wide: (token.detail as { wide: string }).wide, phone: '' } };
  });
  const citedPassages = written.passages.filter((passage) => cited(passage.label));
  /** Several labels can stand for one filing, so they meet in one chip. */
  const filings = [...new Set(citedPassages.map((passage) => passage.accession))].map((accession) => citedPassages.filter((passage) => passage.accession === accession));
  const filed = filings.map((group, i): Token => ({
    id: `source-${i}`, at: `source-row-${i}`, label: use(`labels_${i}`, group.map((passage) => passage.label).join(' ')),
    detail: use(`accession_${i}`, group[0]!.accession), tone: 'lane', from: group.map((passage) => `p-row-${written.passages.indexOf(passage)}`),
  }));

  const limits: Token[] = [
    { id: 'company', at: 'company', label: '{values.company}', tone: 'lane' },
    { id: 'as-of', at: 'as-of', label: 'as of {values.as_of}', tone: 'time', mono: true },
  ];
  const sum: Token = { id: 'sum', at: 'sum', label: '{values.winner_fusion}', tone: 'lane', mono: true };

  /* Notes inside the boxes */
  const question = { question: [use('question', need(story.question, 'a question'))] };
  const meaningNotes = { meaning: ['{values.leg_k} closest', ...meaning.map((entry) => row(entry.dense_rank!))] };
  const wordsNotes = { words: ['any word', ...words.map((entry) => row(entry.keyword_rank!))] };
  const fusedNotes = { fused: ['', ...fused.map((entry) => row(entry.fused_rank!, use(`score_${entry.chunk_id}`, entry.fused_score!.toFixed(4))))] };
  const beforeNotes = { before: ['separate run', ...started.map((entry) => row(entry.dense_rank!))] };
  const slotNotes = {
    source: ['the fused run', ...fused.map((entry) => row(entry.fused_rank!))],
    slots: ['tokens → sum so far', ...items.passages.map((passage) =>
      `|${use(`fill_${passage.passage_id}`, `${passage.tokens} → ${passage.tokens_so_far.toLocaleString('en-US')}`)}`)],
    budget: ['{values.budget_used} of {values.budget} tokens used'],
  };
  const passageNotes = { passages: ['run with an LLM', ...written.passages.map((passage) => `${use(`label_${passage.label}`, passage.label)}|`)] };
  const draftSentences = items.written.draft.split(/(?<=\.) /);
  /** Labels are marked, and never cut at the end of a line. */
  const marked = (text: string) => text.replace(/\[p\d+(?:, p\d+)*\]/g, (labels) => `[[${labels.replace(/ /g, '\u00a0')}]]`);
  const draftNotes = { draft: [use('draft_start', marked(draftSentences[0]!)), use('draft_next', marked(draftSentences[1]!))] };
  const found = need(items.runs.find((run) => run.part === 'default'), 'the default run').words_found;

  /** The version that each stage uses in this step. */
  const stages = (changes: Record<string, string> = {}) => Object.fromEntries(
    Object.entries({ Rewrite: 'off', Search: 'all words', Rerank: 'off', Context: 'top results', Generate: 'written', Check: 'standard', ...changes })
      .map(([name, version]) => [stageId(name), [version]]),
  );
  const anyWord = { Search: 'any word' };
  const start = { ...stages(), ...question };

  const steps: Step[] = [
    {
      id: 'limits', act: ASK, title: 'Two limits travel with the question',
      text: 'The question carries two limits: only {values.company}, and only what was public by this date.',
      active: ['question', 'only-company', 'only-date'], lines: ['question-company', 'question-date', 'company-searched', 'date-searched'], tokens: limits,
      notes: start, panel: { kind: 'table', ref: 'limits' }, term: 'as-of-date', source: 'HLD 8.4.2',
    },
    {
      id: 'rewrite', act: REWRITE, title: 'Stage one: rewrite',
      text: 'Stage one can reword the question. By default it does not.',
      active: [stageId('Rewrite'), 'version-off'], lines: [], tokens: limits,
      notes: { ...start, 'version-off': ['Chosen'], 'version-multi_query': ['Not measured yet'], 'version-hyde': ['Not measured yet'], 'version-decompose': ['For several companies'] },
      panel: { kind: 'table', ref: 'versions' }, term: 'hyde', source: 'HLD 8.4.1',
    },
    {
      id: 'vector', act: RULER, title: 'Stage two: search by meaning',
      text: 'The question becomes a vector too. The {values.leg_k} chunks closest in meaning come back.',
      active: [stageId('Search'), 'ruler'], lines: ['question-ruler'],
      tokens: [...limits, { id: 'vector', at: 'vector', label: 'question', tone: 'lane' }, ...meaning.map((entry, i): Token => {
        const { detail: _, ...plain } = chip('m', entry, `ruler-${i}`);
        return { ...plain, mono: true };
      })],
      notes: {
        ...start,
        ruler: [
          `closest: ${use('distance_first', items.closest[0]!.cosine_distance)}`,
          `the {values.leg_k}th: ${use('distance_last', items.closest.at(-1)!.cosine_distance)}`,
          ...meaning.map((entry) => use(`distance_${entry.chunk_id}`, entry.cosine_distance!)),
        ],
      },
      panel: { kind: 'table', ref: 'distances' }, term: 'cosine-distance', source: 'HLD 8.4.2',
    },
    {
      id: 'meaning', act: LISTS, title: 'The first list: by meaning',
      text: 'Ranked by meaning, chunk {values.meaning_first} is first and chunk {values.meaning_second} is second.',
      active: [stageId('Search'), 'meaning'], lines: [], tokens: byMeaning,
      notes: { ...stages(), ...meaningNotes }, panel: { kind: 'table', ref: 'chunks' }, term: 'embedder-embedding-vector', source: 'HLD 8.4.2',
    },
    {
      id: 'all-words', act: LISTS, title: 'Search by words finds nothing',
      text: 'By default a chunk must hold every important word. For this question none does.',
      active: [stageId('Search'), 'words'], lines: [], tokens: byMeaning,
      notes: { ...stages(), ...meaningNotes, words: ['all words', `${use('words_found', found)} found`] },
      panel: { kind: 'table', ref: 'settings' }, term: 'hybrid-search', source: 'HLD 8.4.2',
    },
    {
      id: 'any-word', act: LISTS, title: 'The second list: by words',
      text: 'Asking for some of the words finds chunks. Now chunk {values.winner} is first.',
      active: [stageId('Search'), 'words'], lines: [], tokens: [...byMeaning, ...byWords],
      notes: { ...stages(anyWord), ...meaningNotes, ...wordsNotes }, panel: { kind: 'table', ref: 'places' }, source: 'HLD 8.4.2',
    },
    {
      id: 'positions', act: LISTS, title: 'Fusion counts positions',
      text: 'Only positions count: {values.one} / ({values.rrf_k} + position) from each list, added up.',
      active: [stageId('Search'), 'fused'], lines: ['meaning-fused', 'words-fused'], tokens: [...byMeaning, ...byWords, { ...sum, via: 'words-fused' }],
      notes: { ...stages(anyWord), ...meaningNotes, ...wordsNotes }, panel: { kind: 'formula', ref: 'fusion' }, term: 'rrf', source: 'HLD 8.4.2',
    },
    {
      id: 'fused', act: LISTS, title: 'Two lists become one',
      text: 'Chunk {values.winner} wins, because two different methods agree. This is reciprocal rank fusion.',
      active: [stageId('Search'), 'fused'], lines: ['meaning-fused', 'words-fused'], tokens: [...byMeaning, ...byWords, sum, ...inFused],
      notes: { ...stages(anyWord), ...meaningNotes, ...wordsNotes, ...fusedNotes }, panel: { kind: 'table', ref: 'fused' }, term: 'rrf', source: 'HLD 8.4.2',
    },
    {
      id: 'pairs', act: RERANK, title: 'Stage three: a second reading',
      text: 'A slower model can read the question and each chunk together, and score the pair.',
      active: [stageId('Rerank'), 'reader'], lines: ['before-reader'],
      tokens: [
        ...beforeReading,
        { id: 'pair-question', at: 'pair-question', label: 'question', tone: 'lane' },
        { id: 'pair-chunk', at: 'pair-chunk', label: `chunk {values.climber}`, tone: 'lane', from: place(started, 'b', climber) },
        { id: 'lens', at: 'pair-lens', label: '', tone: 'lens' },
      ],
      notes: { ...stages({ Rerank: 'cross-encoder' }), ...beforeNotes },
      panel: { kind: 'passage', ref: 'pair' }, term: 'cross-encoder-reranker', source: 'HLD 8.4.3',
    },
    {
      id: 'reranked', act: RERANK, title: 'The order changes',
      text: 'Chunk {values.climber} climbs from {values.climber_from} to {values.climber_to}. Chunk {values.meaning_first} falls from {values.former_from} to {values.former_to}.',
      active: [stageId('Rerank'), 'after'], lines: ['before-reader', 'reader-after'],
      tokens: [...beforeReading, ...afterReading],
      notes: {
        ...stages({ Rerank: 'cross-encoder' }), ...beforeNotes,
        after: ['second reading', ...reordered.map((entry) => row(entry.rerank_rank!, `was ${use(`was_${entry.chunk_id}`, ordinal(entry.dense_rank!))}`))],
      },
      panel: { kind: 'table', ref: 'reranked' }, term: 'cross-encoder-reranker', source: 'HLD 8.4.3',
    },
    {
      id: 'context', act: CONTEXT, title: 'Stage four: what the LLM may see',
      text: 'At most {values.passages} passages, at most {values.budget} tokens. A passage is never cut.',
      active: [stageId('Context'), 'slots', 'budget'], lines: ['source-slots'], tokens: [...inFusedAgain, ...context],
      notes: { ...stages(anyWord), ...slotNotes }, panel: { kind: 'table', ref: 'budget' }, term: 'token', source: 'HLD 8.4.4',
    },
    {
      id: 'generate', act: WRITE, title: 'Stage five: a draft with labels',
      text: 'An LLM may write only from these passages, and names one after each statement.',
      active: [stageId('Generate'), 'draft'], lines: ['passages-draft'], tokens: passages,
      notes: { ...stages(), ...passageNotes, ...draftNotes }, panel: { kind: 'passage', ref: 'draft' }, term: 'llm', source: 'HLD 8.4.5',
    },
    {
      id: 'check', act: WRITE, title: 'Stage six: check, then name the filings',
      text: 'Code checks every citation and figure. Then the labels become real filings.',
      active: [stageId('Check'), 'sources'], lines: ['draft-sources'], tokens: [...passages, ...filed],
      notes: { ...stages(), ...passageNotes, ...draftNotes, sources: [`${use('figures_checked', items.written.figures_checked)} figures to check in this draft`, ...filings.map((group, i) => `|${use(`section_${i}`, group[0]!.section)}`)] },
      panel: { kind: 'table', ref: 'check' }, term: 'accession-number', source: 'HLD 8.4.6',
    },
  ];
  use('one', 1);

  /* Which recording stands behind which step */
  const runOf = (part: (typeof items.runs)[number]['part']) => {
    const run = need(items.runs.find((entry) => entry.part === part), `the run ${part}`);
    return `Run ${use(`run_${part}`, run.run_id)}, code ${use(`code_${part}`, run.code_version)}.`;
  };
  if ((story.items as { answer_key: { sentences: { in_passages: boolean }[] } }).answer_key.sentences.some((sentence) => sentence.in_passages)) throw new Error('stories/text: a sentence of the answer key is in the passages now, so the honest note on this example no longer fits');
  if (items.written.attempts !== 1) throw new Error('stories/text: the panel of the check says that the first try passed');
  const recordings: Record<string, string> = {
    limits: runOf('default'), rewrite: runOf('default'), 'all-words': runOf('default'),
    pairs: `A separate run, started from the list by meaning. ${runOf('rerank')}`,
    reranked: `A separate run, started from the list by meaning. ${runOf('rerank')}`,
    generate: `A separate run with an LLM, started from the default search. Code ${use('written_code', items.written.code_version)}.`,
    check: `A separate run with an LLM, started from the default search. Code ${use('written_code', items.written.code_version)}.`,
  };
  for (const step of steps) step.recording = recordings[step.id] ?? runOf('any_words');

  const best = withoutLlm.passages.slice(0, 3);
  const BEST_BOXES = ['best-first', 'best-second', 'best-third'];
  const offStep: Step = {
    id: 'no-llm', act: BEST, title: 'No LLM: the passages are the answer',
    text: 'No model wrote anything. You get the best three passages with their sources.',
    active: [stageId('Generate'), ...BEST_BOXES], lines: [],
    tokens: best.flatMap((passage, i): Token[] => [
      { ...chip('best', chunk(passage.chunk), `${BEST_BOXES[i]}-chunk`) },
      { id: `best-filing-${i}`, at: `${BEST_BOXES[i]}-filing`, label: use(`best_filing_${i}`, passage.accession), mono: true },
    ]),
    notes: {
      ...stages({ Generate: 'passages', Check: 'nothing to do' }),
      ...Object.fromEntries(best.map((passage, i) => [BEST_BOXES[i]!, [use(`best_text_${i}`, opening(chunk(passage.chunk).text, 130))]])),
    },
    panel: { kind: 'table', ref: 'no-llm' }, term: 'rag', source: 'HLD 9.4',
    recording: `The default search, without an LLM. Code ${use('no_llm_code', withoutLlm.codeVersion)}.`,
  };

  /* Panels */
  const label = (entry: TextChunk) => `Chunk ${entry.chunk_id}`;
  const filing = (entry: TextChunk) => `${entry.form}, ${entry.section}, public ${shortDate(entry.public_at)}`;
  const purpose = (name: string) => {
    const found = need(versions.find((entry) => entry.name === name), `the configuration ${name}`);
    return `${found.purpose}${found.needs ? ' Not measured yet.' : ''}`;
  };
  const sentence = 'Substantially all of the Company’s manufacturing';
  const from = climber.text.indexOf(sentence);
  if (from < 0) throw new Error('stories/text: the quoted sentence is not in the chunk that climbs');
  const quote = climber.text.slice(from, climber.text.indexOf('. ', from) + 1);
  const recordedWith = `${items.written.llm}, recorded ${shortDate(items.written.recorded_at)}, code ${items.written.code_version}`;
  const panels: Record<string, Panel> = {
    limits: {
      kind: 'table', caption: 'Both limits are part of every search', rows: [
        { label: 'Company', value: story.values.company! },
        { label: 'Known as of', value: story.values.as_of!, time: true },
        { label: 'Lane', value: 'Text, because the question asks for risks' },
      ],
    },
    versions: {
      kind: 'table', caption: 'Four versions of this stage', rows: [
        { label: 'off', value: 'The question is searched as it was asked.' },
        ...[['multi_query', 'with_multi_query'], ['hyde', 'with_hyde'], ['decompose', 'with_decompose']].map(([name, configuration]) => ({ label: name!, value: purpose(configuration!) })),
      ],
    },
    distances: {
      kind: 'table', caption: 'Distance from the question; smaller is closer',
      rows: meaning.slice(0, 6).map((entry) => ({ label: label(entry), value: String(entry.cosine_distance), mono: true })),
    },
    chunks: {
      kind: 'table', caption: 'The first five, as filed',
      rows: meaning.slice(0, 5).map((entry) => ({ label: label(entry), value: filing(entry) })),
    },
    settings: {
      kind: 'table', caption: 'One setting of the search by words', rows: [
        { label: 'all words', value: `The default. Chunks found: ${found}` },
        { label: 'any word', value: 'Some words are enough. More of them rank higher.' },
      ],
    },
    places: {
      kind: 'table', caption: 'Place by words, for the chunks that we follow. The run did not record the chunks between them.',
      rows: words.slice(0, 5).map((entry) => ({ label: ordinal(entry.keyword_rank!), value: `${label(entry)}, by meaning ${ordinal(entry.dense_rank!)}` })),
    },
    fusion: {
      kind: 'formula', caption: `Chunk ${winner.chunk_id}: one share from each list`,
      terms: [
        { sign: '', value: `1/${Number(story.values.rrf_k) + winner.dense_rank!}`, label: 'by meaning', origin: `${ordinal(winner.dense_rank!)} place` },
        { sign: '+', value: `1/${Number(story.values.rrf_k) + winner.keyword_rank!}`, label: 'by words', origin: `${ordinal(winner.keyword_rank!)} place` },
      ],
      result: { value: need(winner.fusion, 'the sum of the winner').split(' = ')[1]!, label: 'score' },
    },
    fused: {
      kind: 'table', caption: 'Best five of the fused list',
      rows: fused.slice(0, 5).map((entry) => ({ label: label(entry), value: need(entry.fusion, 'a sum'), mono: true })),
    },
    pair: { kind: 'passage', caption: `From chunk ${climber.chunk_id}, which search put only ${ordinal(climber.dense_rank!)}`, text: quote, origin: filing(climber) },
    reranked: {
      kind: 'table', caption: 'Score of the pair, question and chunk',
      rows: reordered.slice(0, 6).map((entry) => ({ label: label(entry), value: String(entry.rerank_score), mono: true })),
    },
    budget: {
      kind: 'table', caption: 'Back in the run with two lists', rows: [
        { label: 'Passages', value: `${items.passages.length} of at most ${story.values.passages}` },
        { label: 'Tokens', value: `${story.values.budget_used} of at most ${story.values.budget}` },
        { label: 'Left out', value: fused.slice(items.passages.length).map((entry) => `chunk ${entry.chunk_id}`).join(', ') },
      ],
    },
    draft: { kind: 'passage', caption: 'The whole draft. This run started from the default search.', text: items.written.draft, origin: recordedWith },
    check: {
      kind: 'table', caption: 'What code compared', rows: [
        { label: 'Citations', value: `${items.written.cited.length} passages cited, all of them supplied` },
        { label: 'Figures', value: `${items.written.figures_checked} in this draft` },
        { label: 'Result', value: 'Passed at the first try' },
        { label: 'Recorded', value: recordedWith },
      ],
    },
    'no-llm': {
      kind: 'table', caption: 'What the reply says about itself', rows: [
        { label: 'Reason', value: need(withoutLlm.reason, 'a reason'), mono: true },
        { label: 'Search', value: 'Today’s default: by meaning, and by all words' },
        { label: 'Recorded', value: `${shortDate(withoutLlm.recordedAt)}, code ${withoutLlm.codeVersion}` },
      ],
    },
  };

  /* Places of the chips, for both drawings */
  const placed = (layout: Layout, shape: Shape): Layout => {
    const spots: Record<string, Point> = { ...layout.spots };
    const width = CHIP[shape];
    const small = shape === 'wide' ? CHIP.wide : 48;
    const tokenSizes: Record<string, [number, number]> = { lens: shape === 'wide' ? [126, 88] : [190, 46] };
    const rows = (prefix: string, box: string, grids: Grids, count: number, chipWidth = width) => {
      for (let i = 0; i < count; i += 1) spots[`${prefix}-row-${i}`] = rowSpot(layout.boxes[box]!, grids[shape], i, chipWidth);
    };
    rows('m', 'meaning', LIST, meaning.length);
    rows('w', 'words', LIST, words.length);
    rows('f', 'fused', LIST, fused.length);
    rows('b', 'before', LIST, started.length);
    rows('r', 'after', RANKED, reordered.length);
    rows('s', 'source', LIST, fused.length);
    rows('c', 'slots', RANKED, items.passages.length);
    rows('p', 'passages', LABELLED, written.passages.length, small);
    rows('source', 'sources', SOURCES, filings.length, SOURCE_CHIP);
    meaning.forEach((entry, i) => {
      spots[`ruler-${i}`] = rulerChip(layout.boxes.ruler!, shape, i, meaning.length);
      tokenSizes[`m-${entry.chunk_id}@ruler-${i}`] = [48, 26];
    });
    for (const entry of items.chunks) for (const list of ['m', 'w', 'f', 'r', 'c', 'best']) tokenSizes[`${list}-${entry.chunk_id}`] = [width, 26];
    for (const passage of written.passages) tokenSizes[`p-${passage.chunk}`] = [small, 26];
    filings.forEach((_, i) => { tokenSizes[`source-${i}`] = [SOURCE_CHIP, 26]; });
    for (const id of BEST_BOXES) {
      const box = layout.boxes[id]!;
      spots[`${id}-chunk`] = [box.x + 14 + width / 2, box.y + 26];
      spots[`${id}-filing`] = [box.x + (shape === 'wide' ? 310 : 208), box.y + 26];
    }
    return { ...layout, spots, tokenSizes };
  };

  const scene: Scene = {
    id: 'text',
    lane: 'text',
    wide: placed(wide, 'wide'),
    phone: placed(phone, 'phone'),
    nodes: [
      ...STAGES.map((name): SceneNode => ({ id: stageId(name), name, art: { kind: 'stage' } })),
      {
        id: 'question', name: '', look: 'frame', act: [ASK, REWRITE, RULER],
        explain: { title: 'A question about words', text: 'It asks what a company says, so the answer has to come from the text of its filings. A question about a figure takes another way.', link: { href: page('/flows/numbers/'), label: 'See how a figure is found' } },
      },
      { id: 'only-company', name: 'Only this company', line: 'Chunks of the other companies are never ranked.', act: ASK },
      { id: 'only-date', name: 'Only by this date', line: 'A later chunk cannot push an earlier one out.', act: ASK },
      {
        id: 'searched', name: 'What is left is searched', line: 'The limits stand inside the search itself.', act: ASK,
        explain: { title: 'What is searched', text: 'The filings were cut into chunks beforehand, pieces small enough to be compared with a question.', link: { href: page('/flows/chunking/'), label: 'See how they are cut' } },
      },
      { id: 'version-off', name: 'off', line: 'Search with the question as it is', act: REWRITE },
      { id: 'version-multi_query', name: 'multi_query', line: 'An LLM adds other wordings', act: REWRITE },
      { id: 'version-hyde', name: 'hyde', line: 'An LLM imagines an answer', act: REWRITE },
      { id: 'version-decompose', name: 'decompose', line: 'One search for each company', act: REWRITE },
      {
        id: 'ruler', name: 'Distance from the question', act: RULER,
        explain: { title: 'Near means similar', text: 'Each mark is one chunk. The further left it stands, the closer its meaning is to the question.' },
        art: {
          kind: 'ruler',
          marks: items.closest.map((entry) => (entry.cosine_distance - items.closest[0]!.cosine_distance) / (items.closest.at(-1)!.cosine_distance - items.closest[0]!.cosine_distance)),
          named: meaning.map((entry) => items.closest.findIndex((mark) => mark.chunk_id === entry.chunk_id)),
        },
      },
      {
        id: 'meaning', name: 'By meaning', art: { kind: 'rows', grid: LIST }, act: LISTS,
        explain: { title: 'Strong on other words, weak on names', text: 'Search by meaning finds text that says the same in other words, but it is weak on exact names.' },
      },
      {
        id: 'words', name: 'By words', art: { kind: 'rows', grid: LIST }, act: LISTS,
        explain: { title: 'Strong on names, weak on other words', text: 'Search by words is the opposite of search by meaning. Using both is called hybrid search.', link: { href: page('/glossary/#hybrid-search'), label: 'Hybrid search in the glossary' } },
      },
      {
        id: 'fused', name: 'Fused', art: { kind: 'rows', grid: LIST }, act: LISTS,
        explain: { title: 'Why only positions count', text: 'The scores of the two searches cannot be compared. So a chunk that both lists place high rises above one that a single list places first.' },
      },
      { id: 'before', name: 'By meaning', art: { kind: 'rows', grid: LIST }, act: RERANK },
      {
        id: 'reader', name: 'Reranker', line: 'reads both together', act: RERANK,
        explain: { title: 'Careful, and slow', text: 'The reranker reads more carefully than the search and is much slower. So it reads only the few chunks that search has already found.' },
      },
      { id: 'after', name: 'Reranked', art: { kind: 'rows', grid: RANKED }, act: RERANK },
      { id: 'source', name: 'Fused', art: { kind: 'rows', grid: LIST }, act: CONTEXT },
      {
        id: 'slots', name: 'Passages', art: { kind: 'rows', grid: RANKED }, act: CONTEXT,
        explain: { title: 'An honest note on this example', text: 'Search found the right section: it is number {values.right_section_rank} in the fused list. But neither of the two sentences in the answer key is among these {values.passages} passages. That is why sentences are scored as well as sections.' },
      },
      {
        id: 'budget', name: '', act: CONTEXT,
        art: {
          kind: 'budget', parts: items.passages.map((passage) => passage.tokens / Number(story.values.budget!.replace(',', ''))),
          followed: items.passages.findIndex((passage) => passage.chunk_id === winner.chunk_id),
        },
      },
      { id: 'passages', name: 'Passages', art: { kind: 'rows', grid: LABELLED }, act: WRITE },
      {
        id: 'draft', name: 'Draft, first part', art: { kind: 'prose', first: { wide: 54, phone: 52 }, size: 15, limit: { wide: 2, phone: 1 } }, act: WRITE,
        explain: { title: 'Only the start fits here', text: 'The labels in the draft name passages. In the finished reply each one has become a filing.', link: { href: page(`/ask/${items.written.recording}/`), label: 'Read the whole answer' } },
      },
      { id: 'sources', name: 'Labels and their filings', art: { kind: 'rows', grid: SOURCES }, act: WRITE },
      ...BEST_BOXES.map((id, i): SceneNode => ({
        id, name: '', art: { kind: 'prose', first: { wide: 68, phone: 64 }, size: 15 }, act: BEST,
        explain: i ? undefined : { title: 'Still an answer', text: 'The passages are quoted from the filings. So search can be used and measured without any LLM.', link: { href: page('/ask/aapl-risks/'), label: 'Open the recorded reply' } },
      })),
    ],
    lines: [
      { id: 'question-company', from: 'question', to: 'only-company', act: ASK },
      { id: 'question-date', from: 'question', to: 'only-date', act: ASK },
      { id: 'company-searched', from: 'only-company', to: 'searched', act: ASK },
      { id: 'date-searched', from: 'only-date', to: 'searched', act: ASK },
      { id: 'question-ruler', from: 'question', to: 'ruler', act: RULER },
      { id: 'meaning-fused', from: 'meaning', to: 'fused', onlyActive: true, act: LISTS },
      { id: 'words-fused', from: 'words', to: 'fused', onlyActive: true, act: LISTS },
      { id: 'before-reader', from: 'before', to: 'reader', act: RERANK },
      { id: 'reader-after', from: 'reader', to: 'after', act: RERANK },
      { id: 'source-slots', from: 'source', to: 'slots', act: CONTEXT },
      { id: 'passages-draft', from: 'passages', to: 'draft', act: WRITE },
      { id: 'draft-sources', from: 'draft', to: 'sources', act: WRITE },
    ],
    steps,
    remember: 'Two searches, one list, a second reading, eight passages, then write and check.',
    onMap: ['text', 'gateway', 'database'],
  };
  const offScene: Scene = { ...scene, steps: [...steps.slice(0, -2), offStep] };
  return { scene, offScene, panels, values };
}
