/**
 * The chunking flow (storyboard 3.2): a section becomes searchable. Six acts:
 * "cut" packs real paragraphs into two chunks, to scale; "overlap" shows the text that both hold;
 * "border" all chunks of the section and the wall behind it; "sets" three ways of cutting;
 * "embed" one chunk and its real vector; "store" the row, the group of 16 and the complete set.
 * Every value comes from stories/chunking.json.
 */
import { longDate, page, shortDate } from '../lib/links';
import type { ChunkingItems, Story } from '../lib/schemas';
import type { Layout, Panel, Point, Rect, Scene, SceneNode, Step, Tile, Token } from '../lib/scene';
import { rectPath, vectorGrid, vectorKey } from './tiles';

const CUT = 'cut';
const OVERLAP = 'overlap';
const BORDER = 'border';
const SETS = 'sets';
const EMBED = 'embed';
const STORE = 'store';

type Shape = 'wide' | 'phone';
type Chunk = ChunkingItems['chunks'][number];

/** The packer estimates a token as four characters (LLD ingestion, 4). The drawing uses the same scale. */
const CHARACTERS_PER_TOKEN = 4;
/** Paragraphs shorter than this are page lines: too thin for a letter. */
const PAGE_LINE = 60;
const GAP = 4;

type Paragraph = { id: string; letter: string; characters: number; text: string; shared: boolean };

/** The paragraphs of both chunks in reading order, and which of them stand in both. */
function paragraphsOf(first: Chunk, second: Chunk): Paragraph[] {
  if (!first.text || !second.text) throw new Error('stories/chunking: the two chunks have no text');
  const [before, after] = [first.text.split('\n'), second.text.split('\n')];
  const start = before.indexOf(after[0]!);
  const shared = before.length - start;
  if (start < 1 || before.slice(start).some((text, i) => text !== after[i])) throw new Error('stories/chunking: the two chunks do not overlap in whole paragraphs');
  let letters = 0;
  return [...before, ...after.slice(shared)].map((text, i) => {
    const letter = text.length < PAGE_LINE ? '' : 'ABCDEFGH'[letters++]!;
    return { id: letter || `line-${i}`, letter, characters: text.length, text, shared: i >= start && i < before.length };
  });
}

/** Rows of bars that overlap, on two or three levels, so that each overlap can be seen. */
const shingles = (pieces: { start: number; end: number; look: string }[], area: Rect, whole: number, levels: number, bar: number): Tile[] =>
  pieces.map(({ start, end, look }, i) => ({
    d: rectPath({ x: area.x + (start / whole) * area.w, y: area.y + (i % levels) * (bar + 4), w: ((Math.min(end, whole) - start) / whole) * area.w, h: bar }),
    look: `fills ${look}`,
    turn: i / 4,
  }));

/** The pieces that one rule cuts from the same stretch of text: each starts `overlap` before the last one ended. */
function pieces(target: number, overlap: number, whole: number) {
  const all: { start: number; end: number; look: string }[] = [];
  for (let start = 0; start + overlap < whole; start += target - overlap) all.push({ start, end: start + target, look: 'chunk' });
  return all;
}

function layoutOf(shape: Shape, items: ChunkingItems, paragraphs: Paragraph[], batch: number): Layout {
  const isWide = shape === 'wide';
  const boxes: Record<string, Rect> = {};
  const lines: Record<string, Point[]> = {};
  const spots: Record<string, Point> = {};
  const tokenSizes: Record<string, [number, number]> = {};
  const tiles: Record<string, Tile[]> = {};
  const { section, chunk_sets: sets, vector } = items;
  const find = (id: number) => items.chunks.find((chunk) => chunk.chunk_id === id)!;
  const [first, second] = items.overlap.chunks.map(find) as [Chunk, Chunk];

  // Act "cut". The whole section as a strip, and its marked part larger, in three columns of equal scale.
  const [scale, top, tokenWidth] = isWide ? [0.092, 48, 178] : [0.1, 140, 106];
  const columns = isWide ? [150, 354, 558] : [2, 123, 244];
  const columnWidth = isWide ? 194 : 114;
  const strip: Rect = isWide ? { x: 8, y: 4, w: 118, h: 500 } : { x: 4, y: 4, w: 352, h: 84 };
  boxes.section = strip;
  const paper: Rect = isWide ? { x: 24, y: 92, w: 86, h: 398 } : { x: 18, y: 62, w: 324, h: 16 };
  const along = (start: number, end: number): Rect => {
    const [from, size] = [start / section.characters, (end - start) / section.characters];
    return isWide ? { ...paper, y: paper.y + from * paper.h, h: size * paper.h } : { ...paper, x: paper.x + from * paper.w, w: size * paper.w };
  };
  const seen = along(first.start, second.end);
  tiles.section = [{ d: rectPath(paper), look: 'paper' }, { d: rectPath(seen), look: 'window' }];

  let y = top;
  const tops = paragraphs.map((paragraph) => {
    const at = y;
    y += paragraph.characters * scale + GAP;
    return at;
  });
  const bottom = (i: number) => tops[i]! + paragraphs[i]!.characters * scale;
  const last = paragraphs.length - 1;
  const firstShared = paragraphs.findIndex((paragraph) => paragraph.shared);
  const lastShared = last - 1;
  paragraphs.forEach((paragraph, i) => {
    const middle = tops[i]! + (paragraph.characters * scale) / 2;
    (['page', 'first', 'second'] as const).forEach((place, c) => { spots[`${paragraph.id}-${place}`] = [columns[c]! + columnWidth / 2, middle]; });
    tokenSizes[paragraph.id] = tokenSizes[`${paragraph.id}-again`] = [tokenWidth, paragraph.characters * scale];
  });
  const target = sets[0]!.target_tokens * CHARACTERS_PER_TOKEN * scale;
  const limit = top + target + (last - 1) * GAP;
  boxes.page = { x: columns[0]!, y: top - 40, w: columnWidth, h: bottom(last) + 8 - (top - 40) };
  boxes.first = { x: columns[1]!, y: top - 40, w: columnWidth, h: limit - (top - 40) };
  boxes.second = { x: columns[2]!, y: tops[firstShared]! - 40, w: columnWidth, h: bottom(last) + 8 - (tops[firstShared]! - 40) };
  const slot = (c: number, i: number): Rect => ({ x: columns[c]! + (columnWidth - tokenWidth) / 2, y: tops[i]!, w: tokenWidth, h: paragraphs[i]!.characters * scale });
  tiles.page = paragraphs.map((_, i) => ({ d: rectPath(slot(0, i)), look: 'slot' }));
  boxes.ghost = slot(1, last);
  paragraphs.forEach((paragraph, i) => {
    if (paragraph.letter) boxes[`words-${paragraph.letter}`] = { ...slot(1, i), x: columns[1]! - 4, w: (isWide ? 752 : 358) - columns[1]! + 4 };
  });
  boxes.limit = isWide ? { x: columns[2]! - 8, y: limit - 26, w: 200, h: 52 } : { x: columns[2]!, y: limit - 40, w: columnWidth, h: 80 };
  tiles.limit = [{ d: rectPath({ x: columns[1]! - 6, y: limit - 1.5, w: columnWidth + 14, h: 3 }), look: 'limit' }];
  boxes.shared = { x: columns[1]! + columnWidth, y: tops[firstShared]!, w: columns[2]! - columns[1]! - columnWidth, h: bottom(lastShared) - tops[firstShared]! };
  tiles.shared = [{ d: rectPath({ ...boxes.shared, x: boxes.shared.x - 8, w: boxes.shared.w + 16 }), look: 'band' }];
  lines.zoom = isWide
    ? [[strip.x + strip.w, seen.y + seen.h / 2], [columns[0]!, seen.y + seen.h / 2]]
    : [[seen.x + seen.w / 2, strip.y + strip.h], [seen.x + seen.w / 2, top - 40]];
  // Each copy slides straight across, at its own height.
  for (const { id, shared } of paragraphs) if (shared) lines[`repeat-${id}`] = [spots[`${id}-first`]!, spots[`${id}-second`]!];

  // Act "overlap". Two cards that share one band. Wide: side by side and shifted. Phone: one below the other.
  Object.assign(boxes, isWide ? {
    ending: { x: 8, y: 4, w: 356, h: 276 }, 'before-text': { x: 12, y: 42, w: 348, h: 62 }, 'same-first': { x: 20, y: 136, w: 332, h: 130 },
    beginning: { x: 396, y: 96, w: 356, h: 306 }, 'same-second': { x: 408, y: 136, w: 332, h: 130 }, 'after-text': { x: 400, y: 280, w: 348, h: 112 },
    measure: { x: 8, y: 312, w: 356, h: 90 },
  } : {
    ending: { x: 4, y: 4, w: 352, h: 240 }, 'before-text': { x: 6, y: 38, w: 348, h: 64 }, 'same-first': { x: 14, y: 108, w: 332, h: 126 },
    beginning: { x: 4, y: 286, w: 352, h: 288 }, 'same-second': { x: 14, y: 326, w: 332, h: 126 }, 'after-text': { x: 6, y: 456, w: 348, h: 112 },
    measure: { x: 4, y: 590, w: 352, h: 86 },
  });
  lines.same = isWide ? [[352, 201], [408, 201]] : [[300, 234], [300, 326]];

  // Act "border". All chunks of the section, the wall, and the first chunk behind it.
  Object.assign(boxes, isWide ? {
    risks: { x: 8, y: 20, w: 556, h: 230 }, wall: { x: 574, y: 4, w: 12, h: 262 }, next: { x: 596, y: 20, w: 156, h: 230 },
    citation: { x: 8, y: 306, w: 744, h: 92 },
  } : {
    risks: { x: 4, y: 4, w: 352, h: 226 }, wall: { x: 4, y: 240, w: 322, h: 12 }, next: { x: 4, y: 262, w: 322, h: 102 },
    citation: { x: 4, y: 400, w: 352, h: 122 },
  });
  const rows: Rect = { x: boxes.risks!.x + 14, y: boxes.risks!.y + 92, w: boxes.risks!.w - 28, h: 0 };
  const pair = new Set(items.overlap.chunks);
  tiles.risks = shingles(items.chunks.map((chunk) => ({ ...chunk, look: pair.has(chunk.chunk_id) ? 'chunk marked' : 'chunk' })), rows, section.characters, 3, 28);
  tiles.wall = [{ d: rectPath(boxes.wall!), look: 'wall' }];
  const centre = (chunk: Chunk) => rows.x + ((chunk.start + chunk.end) / 2 / section.characters) * rows.w;
  spots['mark-first'] = [centre(first) - 14, rows.y - 20];
  spots['mark-second'] = [centre(second) + 22, rows.y + 114];
  spots['mark-last'] = [rows.x + rows.w - 25, rows.y + 114];
  spots['mark-next'] = isWide ? [boxes.next!.x + 40, rows.y + 114] : [boxes.next!.x + 40, boxes.next!.y + 78];
  spots['cited-filing'] = isWide ? [118, 370] : [106, 462];
  spots['cited-section'] = isWide ? [264, 370] : [252, 462];
  lines['risks-citation'] = isWide ? [[264, 250], [264, 306]] : [[342, 230], [342, 400]];

  // Act "sets". The same stretch of text, cut by three rules, on one scale.
  const whole = sets[2]!.parent_target_tokens!;
  const ruler = isWide ? { x: 230, w: 506 } : { x: 18, w: 324 };
  boxes.stretch = isWide ? { x: 8, y: 4, w: 744, h: 46 } : { x: 4, y: 4, w: 352, h: 64 };
  let from = boxes.stretch.h + 18;
  sets.forEach((set, i) => {
    const nested = set.parent_target_tokens !== null;
    const barsAt = from + (isWide ? 16 : nested ? 90 : 60);
    const h = (isWide ? 32 : nested ? 106 : 76) + (nested ? 34 : 0) + 64;
    boxes[`set-${i}`] = { x: isWide ? 8 : 4, y: from, w: isWide ? 744 : 352, h };
    const childrenAt = barsAt + (nested ? 34 : 0);
    tiles[`set-${i}`] = [
      ...(nested ? [{ d: rectPath({ ...ruler, y: barsAt - 4, h: 106 }), look: 'parent' }] : []),
      ...shingles(pieces(set.target_tokens, set.overlap_tokens, whole), { ...ruler, y: childrenAt, h: 0 }, whole, 2, 28),
    ];
    const size = (set.target_tokens / whole) * ruler.w;
    spots[`size-${i}`] = [ruler.x + size / 2, childrenAt + 14];
    tokenSizes[`size-${i}`] = [size, 28];
    if (nested) {
      spots.parent = [ruler.x + ruler.w / 2, barsAt + 14];
      tokenSizes.parent = [ruler.w - 8, 28];
      if (!isWide) boxes[`set-${i}`]!.h += 4;
    }
    from += boxes[`set-${i}`]!.h + 14;
  });

  // Act "embed". The grid is square: 32 rows of 32 numbers.
  Object.assign(boxes, isWide ? {
    text: { x: 8, y: 84, w: 226, h: 232 }, embedder: { x: 270, y: 168, w: 104, h: 64 }, vector: { x: 410, y: 4, w: 342, h: 422 },
  } : {
    text: { x: 4, y: 4, w: 352, h: 152 }, embedder: { x: 110, y: 184, w: 140, h: 40 }, vector: { x: 4, y: 252, w: 352, h: 422 },
  });
  const grid = { x: boxes.vector!.x + (boxes.vector!.w - 319) / 2, y: boxes.vector!.y + 44 };
  const key = { x: grid.x + 100, y: grid.y + 341 };
  tiles.vector = [...vectorGrid(vector.values, 32, grid, 10), ...vectorKey(key, 12)];
  spots['key-below'] = [grid.x + 45, key.y + 6];
  spots['key-above'] = [grid.x + 275, key.y + 6];
  lines['text-embedder'] = isWide ? [[234, 200], [270, 200]] : [[180, 156], [180, 184]];
  lines['embedder-vector'] = isWide ? [[374, 200], [410, 200]] : [[180, 224], [180, 252]];

  // Act "store". One row, the group it is saved with, and the set that must be complete.
  Object.assign(boxes, isWide ? {
    row: { x: 8, y: 4, w: 744, h: 128 },
    'field-text': { x: 18, y: 42, w: 108, h: 80 }, 'field-filing': { x: 134, y: 42, w: 204, h: 80 }, 'field-section': { x: 346, y: 42, w: 92, h: 80 },
    'field-public': { x: 446, y: 42, w: 134, h: 80 }, 'field-vector': { x: 588, y: 42, w: 154, h: 80 },
    group: { x: 8, y: 178, w: 330, h: 92 }, set: { x: 386, y: 178, w: 366, h: 92 },
    unfinished: { x: 8, y: 318, w: 330, h: 80 }, search: { x: 386, y: 318, w: 366, h: 80 },
  } : {
    row: { x: 4, y: 4, w: 352, h: 290 },
    'field-text': { x: 12, y: 40, w: 116, h: 78 }, 'field-filing': { x: 136, y: 40, w: 212, h: 78 }, 'field-section': { x: 12, y: 124, w: 116, h: 78 },
    'field-public': { x: 136, y: 124, w: 212, h: 78 }, 'field-vector': { x: 12, y: 208, w: 336, h: 78 },
    group: { x: 4, y: 322, w: 352, h: 84 }, set: { x: 4, y: 434, w: 352, h: 84 },
    search: { x: 4, y: 546, w: 352, h: 60 }, unfinished: { x: 4, y: 626, w: 352, h: 60 },
  });
  for (const field of ['text', 'filing', 'section', 'public']) {
    const box = boxes[`field-${field}`]!;
    spots[`in-${field}`] = [box.x + box.w / 2, box.y + 56];
    lines[`drop-${field}`] = [[box.x + box.w / 2, box.y - 34], [box.x + box.w / 2, box.y + 20]];
  }
  const small = boxes['field-vector']!;
  const across = isWide ? 16 : 32;
  tiles['field-vector'] = vectorGrid(vector.values.slice(0, across * 4), across, { x: small.x + (small.w - across * 8) / 2, y: small.y + 38 }, 8);
  const square = (boxes.group!.w - 28) / batch;
  tiles.group = Array.from({ length: batch }, (_, i) => ({
    d: rectPath({ x: boxes.group!.x + 14 + i * square, y: boxes.group!.y + 46, w: square - 3, h: square - 3 }), look: 'fills saved', turn: i,
  }));
  lines['row-group'] = isWide ? [[173, 132], [173, 178]] : [[180, 294], [180, 322]];
  lines['group-set'] = isWide ? [[338, 224], [386, 224]] : [[180, 406], [180, 434]];
  lines['set-search'] = isWide ? [[569, 270], [569, 318]] : [[180, 518], [180, 546]];

  return { width: isWide ? 760 : 360, height: isWide ? Math.max(508, bottom(last) + 12) : 700, boxes, lines, spots, tokenSizes, tiles };
}

/** What each way of cutting is good and bad at. A new set needs a line here, or its box has no note. */
const ABOUT_SETS: Record<string, SceneNode['explain']> = {
  standard: { title: 'Large pieces', text: 'A large chunk keeps the context of a sentence, but its vector mixes several topics.' },
  small: { title: 'Small pieces', text: 'A small chunk matches a question precisely, but it may lose its context.' },
  parent_child: {
    title: 'Search small, read large', text: 'A small piece is found, and the larger one around it is read. Three sets exist so that the choice can be measured and not guessed.',
    link: { href: `${page('/results/')}#scores`, label: 'See what was measured' },
  },
};

const minus = (value: number) => value.toFixed(4).replace('-', '−');
const count = new Intl.NumberFormat('en-US');

export function chunkingFlow(story: Story, items: ChunkingItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  const find = (id: number) => {
    const chunk = items.chunks.find((entry) => entry.chunk_id === id);
    if (!chunk) throw new Error(`stories/chunking has no chunk ${id}`);
    return chunk;
  };
  const [first, second] = items.overlap.chunks.map(find) as [Chunk, Chunk];
  const paragraphs = paragraphsOf(first, second);
  const inFirst = paragraphs.slice(0, -1);
  const next = paragraphs.at(-1)!;
  const shared = paragraphs.filter((paragraph) => paragraph.shared);
  const filing = story.filings[items.section.accession]!;
  /** The first words of a paragraph, fewer for a short one, because they stand beside it. */
  const opening = (paragraph: Paragraph) => `“${paragraph.text.split(' ').slice(0, paragraph.characters < 300 ? 2 : 5).join(' ')} …”`;
  const sentencesOf = (text: string) => text.match(/[^.]+\.(?=\s|$)/g)!.map((sentence) => sentence.trim());

  const values: Story['values'] = {
    ...story.values,
    section: items.section.section,
    section_title: items.section.title,
    before_text: `… ${sentencesOf(inFirst[0]!.text).at(-1)}`,
    after_text: `… ${sentencesOf(next.text)[0]}`,
    first_sentence: `“${sentencesOf(first.text!)[0]} …”`,
    last_chunk: String(items.border.last_chunk),
    next_chunk: String(items.border.next_chunk),
    next_section: items.border.next_section,
    accession: items.section.accession,
    public_day: shortDate(filing.public_at),
    ...Object.fromEntries(paragraphs.filter((paragraph) => paragraph.letter).map((paragraph) => [`words_${paragraph.letter}`, opening(paragraph)])),
    origin: `Read from the stored filing and the database on ${longDate(story.exported_at)}, code ${story.export_code_version}.`,
  };
  const value = (key: string): string => {
    const found = values[key];
    if (found === undefined) throw new Error(`stories/chunking has no value "${key}"`);
    return found;
  };

  const block = (paragraph: Paragraph, place: 'page' | 'first' | 'second', again = false, lit = false): Token => ({
    id: again ? `${paragraph.id}-again` : paragraph.id, at: `${paragraph.id}-${place}`, label: paragraph.letter,
    tone: lit ? 'solid' : 'lane', via: again ? `repeat-${paragraph.id}` : undefined,
  });
  const lettered = paragraphs.filter((paragraph) => paragraph.letter).map((paragraph) => `words-${paragraph.letter}`);
  const cutNodes = [...lettered, 'page', 'first', 'second', 'ghost', 'limit', 'shared'];
  const without = (...shown: string[]) => cutNodes.filter((id) => !shown.includes(id));
  const length = { section: ['{values.section_characters} characters'] };
  const sizes = items.chunk_sets.map((_, i): Token => ({ id: `size-${i}`, at: `size-${i}`, label: `{values.size_${i}}`, tone: 'solid' }));
  items.chunk_sets.forEach((set, i) => { values[`size_${i}`] = String(set.target_tokens); });

  const steps: Step[] = [
    {
      id: 'section', act: CUT, title: 'One section, very long',
      text: 'This is the risk section of one report. It is far too long to compare with a question.',
      active: ['section'], absent: without('page', ...lettered), lines: ['zoom'], tokens: paragraphs.map((paragraph) => block(paragraph, 'page')),
      notes: { ...length, ...Object.fromEntries(lettered.map((id) => [id, [`{values.${id.replace('-', '_')}}`]])) },
      panel: { kind: 'table', ref: 'section' }, source: 'HLD 8.12',
    },
    {
      id: 'pack', act: CUT, title: 'Pack paragraphs into a block',
      text: 'Paragraphs are packed until about {values.target_tokens} tokens. A token is roughly three quarters of a word.',
      active: ['first'], absent: without('page', 'first', 'ghost', 'limit'), lines: [],
      tokens: [...inFirst.map((paragraph) => block(paragraph, 'first')), block(next, 'page')],
      notes: { ...length, ghost: [`${next.letter} does not fit`], limit: ['about {values.target_tokens} tokens'] },
      panel: { kind: 'table', ref: 'paragraphs' }, term: 'token', source: 'LLD ingestion, 4',
    },
    {
      id: 'repeat', act: CUT, title: 'The next chunk begins higher up',
      text: 'The next chunk repeats the end of the last one, so a thought at the border is not lost.',
      active: ['first', 'second'], absent: without('page', 'first', 'second', 'shared'), lines: [],
      tokens: [
        ...inFirst.map((paragraph) => block(paragraph, 'first', false, paragraph.shared)),
        ...shared.map((paragraph) => block(paragraph, 'second', true, true)), block(next, 'second'),
      ],
      notes: length, panel: { kind: 'table', ref: 'pair' }, term: 'chunk-chunk-set', source: 'LLD ingestion, 4',
    },
    {
      id: 'overlap', act: OVERLAP, title: 'The same words, in both chunks',
      text: 'Here is the real overlap between chunks {values.first_chunk} and {values.second_chunk}.',
      active: ['same-first', 'same-second'], lines: ['same'], tokens: [],
      notes: {
        'before-text': ['{values.before_text}'], 'after-text': ['{values.after_text}'],
        'same-first': ['{values.shared_sentence} …'], 'same-second': ['{values.shared_sentence} …'],
        measure: ['{values.shared_characters} characters in all, always whole paragraphs'],
      },
      panel: { kind: 'table', ref: 'overlap' }, term: 'overlap', source: 'HLD 8.12',
    },
    {
      id: 'wall', act: BORDER, title: 'A wall between sections',
      text: 'A chunk never crosses into another section. Every citation can name its section.',
      active: ['wall', 'citation'], lines: ['risks-citation'],
      tokens: [
        { id: 'mark-first', at: 'mark-first', label: '{values.first_chunk}', tone: 'lane' }, { id: 'mark-second', at: 'mark-second', label: '{values.second_chunk}', tone: 'lane' },
        { id: 'mark-last', at: 'mark-last', label: '{values.last_chunk}' }, { id: 'mark-next', at: 'mark-next', label: '{values.next_chunk}' },
        { id: 'cited-filing', at: 'cited-filing', label: '{values.accession}', mono: true, via: 'risks-citation' },
        { id: 'cited-section', at: 'cited-section', label: '{values.section}', tone: 'solid', via: 'risks-citation' },
      ],
      notes: { risks: ['{values.section_chunks} chunks, each overlaps the next'] },
      panel: { kind: 'table', ref: 'border' }, term: 'accession-number', source: 'HLD 8.12',
    },
    {
      id: 'sets', act: SETS, title: 'Three ways of cutting',
      text: 'Three ways of cutting are stored side by side: {values.standard_chunks} chunks, {values.small_chunks} chunks, or {values.child_chunks} small ones inside {values.parents} larger ones.',
      active: ['set-0', 'set-1', 'set-2'], lines: [], tokens: [...sizes, { id: 'parent', at: 'parent', label: '{values.parent_target}', tone: 'lane' }],
      notes: {
        stretch: ['The same {values.parent_target} tokens of text, cut in three ways'],
        'set-0': ['{values.standard_chunks} chunks'], 'set-1': ['{values.small_chunks} chunks'], 'set-2': ['{values.child_chunks} chunks', 'in {values.parents} parents'],
      },
      panel: { kind: 'table', ref: 'sets' }, term: 'parent-child-retrieval', source: 'HLD 8.12',
    },
    {
      id: 'vector', act: EMBED, title: 'Text becomes numbers',
      text: 'A model turns the text into {values.vector_length} numbers that stand for its meaning. That list is a vector.',
      active: ['embedder', 'vector'], lines: ['text-embedder', 'embedder-vector'],
      tokens: [{ id: 'key-below', at: 'key-below', label: 'below zero' }, { id: 'key-above', at: 'key-above', label: 'above zero' }],
      notes: { text: ['{values.first_sentence}'] },
      panel: { kind: 'json', ref: 'vector' }, term: 'embedder-embedding-vector', source: 'HLD 8.12',
    },
    {
      id: 'store', act: STORE, title: 'Stored, and only then searched',
      text: 'Chunks are saved in groups of {values.batch}. Search refuses a set that is not complete.',
      active: ['group', 'set', 'search'], muted: ['unfinished'], lines: ['row-group', 'group-set', 'set-search'],
      tokens: [
        { id: 'in-text', at: 'in-text', label: 'words', tone: 'lane', via: 'drop-text' },
        { id: 'in-filing', at: 'in-filing', label: '{values.accession}', mono: true, via: 'drop-filing' },
        { id: 'in-section', at: 'in-section', label: '{values.section}', via: 'drop-section' },
        { id: 'in-public', at: 'in-public', label: '{values.public_day}', tone: 'time', via: 'drop-public' },
      ],
      notes: {
        set: ['complete: {values.standard_chunks} chunks,', 'with a vector index of their own'],
        search: ['reads complete sets only'], unfinished: ['search refuses it'],
      },
      panel: { kind: 'table', ref: 'row' }, term: 'hnsw', source: 'HLD 9.5',
    },
  ];

  const place = (chunk: Chunk) => `${chunk.tokens} tokens, counted exactly`;
  const panels: Record<string, Panel> = {
    section: {
      kind: 'table', caption: 'The section of this example', rows: [
        { label: 'Report', value: `${filing.company}, ${filing.form}` },
        { label: 'Section', value: `${items.section.section}, ${items.section.title}` },
        { label: 'Length', value: `${value('section_characters')} characters` },
        { label: 'Becomes', value: `${value('section_chunks')} chunks` },
      ],
    },
    paragraphs: {
      kind: 'table', caption: 'The paragraphs, drawn to scale',
      rows: paragraphs.map((paragraph) => ({
        label: paragraph.letter ? `Paragraph ${paragraph.letter}` : 'Page line',
        value: paragraph.letter ? `${paragraph.text.split(' ').slice(0, 4).join(' ')} … ${count.format(paragraph.characters)} characters` : paragraph.text,
      })),
    },
    pair: {
      kind: 'table', caption: 'Two neighbours', rows: [
        { label: `Chunk ${first.chunk_id}`, value: place(first) },
        { label: `Chunk ${second.chunk_id}`, value: place(second) },
        { label: 'In both', value: shared.filter((paragraph) => paragraph.letter).map((paragraph) => paragraph.letter).join(' and ') },
      ],
    },
    overlap: {
      kind: 'table', caption: 'How much is repeated', rows: [
        { label: 'The rule', value: `Whole paragraphs from the end, until at least ${value('overlap_tokens')} tokens` },
        { label: 'Here', value: `About ${items.overlap.estimated_tokens} tokens, because paragraph ${shared[0]!.letter} is long` },
      ],
    },
    border: {
      kind: 'table', caption: 'On both sides of the wall', rows: [
        { label: `Chunk ${items.border.last_chunk}`, value: `the last one of ${items.border.section}` },
        { label: `Chunk ${items.border.next_chunk}`, value: `the first one of ${items.border.next_section}` },
      ],
    },
    sets: {
      kind: 'table', caption: 'Real average length of a chunk',
      rows: items.chunk_sets.map((set) => ({ label: set.name.replace('_', ', '), value: `${set.average_tokens} tokens, status ${set.status}` })),
    },
    vector: { kind: 'json', caption: `The first numbers of chunk ${items.vector.chunk_id}`, json: Array.from({ length: 8 }, (_, i) => items.vector.values.slice(i * 3, i * 3 + 3).map((entry) => minus(entry).padStart(8)).join(' ')).join('\n') },
    row: {
      kind: 'table', caption: 'Why each part is stored', rows: [
        { label: 'Text', value: 'It is what an answer quotes.' },
        { label: 'Filing, section', value: 'They become the citation.' },
        { label: 'Public since', value: 'It hides the chunk from earlier dates.' },
        { label: 'Vector', value: 'Search compares it with the vector of the question.' },
      ],
    },
  };

  const scene: Scene = {
    id: 'chunking',
    lane: 'text',
    wide: layoutOf('wide', items, paragraphs, Number(value('batch'))),
    phone: layoutOf('phone', items, paragraphs, Number(value('batch'))),
    nodes: [
      {
        id: 'section', name: items.section.section, look: 'box', act: CUT,
        explain: { title: 'Why it is cut at all', text: 'A chunk is a piece of a filing, small enough to be compared with a question and large enough to make sense alone.' },
      },
      {
        id: 'page', name: 'Paragraphs', look: 'frame', act: CUT,
        explain: { title: 'Drawn to scale', text: 'The longer a paragraph, the taller its block. Each letter stands for one paragraph, and the words beside it are how the paragraph begins.' },
      },
      {
        id: 'first', name: `Chunk ${first.chunk_id}`, look: 'box', act: CUT,
        explain: { title: 'How a chunk is filled', text: 'Whole paragraphs go in, until the next one would pass the line. The length is only estimated here, as characters divided by four.' },
      },
      {
        id: 'second', name: `Chunk ${second.chunk_id}`, look: 'box', act: CUT,
        explain: { title: 'Why it reaches past the line', text: 'After the repeated paragraphs, one paragraph is always added, even if it passes the line. So the target of {values.target_tokens} is an “about”. The two newer sets count tokens exactly.' },
      },
      ...lettered.map((id) => ({ id, name: '', look: 'frame' as const, notesBeside: true, act: CUT })),
      { id: 'ghost', name: '', look: 'tray', act: CUT },
      { id: 'limit', name: '', look: 'frame', act: CUT },
      { id: 'shared', name: '', look: 'frame', act: CUT },
      { id: 'ending', name: `Chunk ${first.chunk_id}, near its end`, look: 'box', act: OVERLAP },
      { id: 'before-text', name: '', look: 'frame', act: OVERLAP },
      { id: 'same-first', name: '', look: 'box', act: OVERLAP },
      {
        id: 'beginning', name: `Chunk ${second.chunk_id}, its start`, look: 'box', act: OVERLAP,
        explain: { title: 'What the overlap is good for', text: 'The overlap is text that stands in two neighbours. It costs some space. In return, a sentence near the border keeps its neighbours in at least one of them.' },
      },
      { id: 'same-second', name: '', look: 'box', act: OVERLAP },
      { id: 'after-text', name: '', look: 'frame', act: OVERLAP },
      {
        id: 'measure', name: 'The overlap', look: 'frame', act: OVERLAP,
        explain: { title: 'How much is repeated', text: 'Whole paragraphs from the end, until at least {values.overlap_tokens} tokens stand in both. Here it is more, because one of the paragraphs is long.' },
      },
      { id: 'risks', name: `${items.section.section}, ${items.section.title}`, look: 'box', act: BORDER },
      { id: 'wall', name: '', look: 'box', act: BORDER },
      {
        id: 'next', name: items.border.next_section, line: 'the next section that is kept', look: 'box', act: BORDER,
        explain: { title: 'Not every section is kept', text: 'What stands between the two was left out when the report was loaded.', link: { href: page('/flows/ingestion/'), label: 'See what is kept' } },
      },
      {
        id: 'citation', name: 'A citation names', look: 'box', act: BORDER,
        explain: { title: 'What a reader can check', text: 'Filings are public. With the filing ID and the section, anybody can open the report at the SEC and find the words again.' },
      },
      { id: 'stretch', name: '', look: 'frame', act: SETS },
      ...items.chunk_sets.map((set, i) => ({ id: `set-${i}`, name: set.name.replace('_', ', '), look: 'box' as const, act: SETS, explain: ABOUT_SETS[set.name] })),
      { id: 'text', name: `Chunk ${first.chunk_id}`, look: 'box', act: EMBED },
      {
        id: 'embedder', name: 'Embedder', act: EMBED,
        explain: { title: 'A model that writes nothing', text: 'It reads a text and gives numbers. A question goes through the same model later, so that the two lists can be compared.' },
      },
      {
        id: 'vector', name: `Its vector: ${value('vector_length')} numbers`, look: 'box', act: EMBED,
        explain: { title: 'Meaning, as a list of numbers', text: 'Texts with a similar meaning get similar lists, so a search can compare meaning by comparing numbers. No single number means anything by itself.' },
      },
      { id: 'row', name: `Chunk ${first.chunk_id} as one row`, look: 'frame', act: STORE },
      { id: 'field-text', name: 'Text', look: 'box', act: STORE },
      { id: 'field-filing', name: 'Filing', look: 'box', act: STORE },
      { id: 'field-section', name: 'Section', look: 'box', act: STORE },
      { id: 'field-public', name: 'Public since', look: 'box', act: STORE },
      { id: 'field-vector', name: 'Vector', look: 'box', act: STORE },
      {
        id: 'group', name: `Saved in groups of ${value('batch')}`, look: 'box', act: STORE,
        explain: { title: 'If the work is interrupted', text: 'Every group is saved before the next one starts. So a stop loses one group at most, and the next run goes on from there.' },
      },
      {
        id: 'set', name: 'The set “standard”', look: 'box', act: STORE,
        explain: { title: 'An index of its own', text: 'The index finds similar vectors without comparing the question with every single one.', link: { href: page('/glossary/#hnsw'), label: 'The index in the glossary' } },
      },
      {
        id: 'search', name: 'Search', look: 'box', act: STORE,
        explain: { title: 'What happens with the chunks', text: 'This is the end of the preparation. From here on, a question is compared with the stored chunks.', link: { href: page('/flows/text/'), label: 'See how the chunks are searched' } },
      },
      { id: 'unfinished', name: 'A set that is still growing', look: 'box', act: STORE },
    ],
    lines: [
      { id: 'zoom', from: 'section', to: 'page', act: CUT },
      ...shared.map(({ id }) => ({ id: `repeat-${id}`, from: 'first', to: 'second', onlyActive: true, act: CUT })),
      { id: 'same', from: 'same-first', to: 'same-second', both: true, over: true, act: OVERLAP },
      { id: 'risks-citation', from: 'risks', to: 'citation', act: BORDER },
      { id: 'text-embedder', from: 'text', to: 'embedder', act: EMBED },
      { id: 'embedder-vector', from: 'embedder', to: 'vector', act: EMBED },
      ...['text', 'filing', 'section', 'public'].map((field) => ({ id: `drop-${field}`, from: 'row', to: `field-${field}`, onlyActive: true, act: STORE })),
      { id: 'row-group', from: 'row', to: 'group', act: STORE },
      { id: 'group-set', from: 'group', to: 'set', act: STORE },
      { id: 'set-search', from: 'set', to: 'search', act: STORE },
    ],
    steps: steps.map((step) => ({ ...step, recording: '{values.origin}' })),
    remember: 'Cut inside the section, overlap the edges, keep the stamp.',
    onMap: ['loading', 'gateway', 'database'],
  };
  return { scene, panels, values };
}
