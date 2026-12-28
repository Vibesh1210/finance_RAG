/**
 * The living picture of the home page: a question goes in, takes one of three ways, and comes out as
 * an answer with its source and date, or as an honest no. It is much simpler than the system map: six
 * large shapes. Every text of an answer is cut from its recording, so nothing here can be invented.
 */
import { longDate, page, shortDate } from '../lib/links';
import { formInWords, readCitation } from '../lib/recording';
import type { Layout } from '../lib/scene';
import type { Recording } from '../lib/schemas';
import type { NotedBox } from '../components/PictureNotes';

export const WAYS = ['figure', 'text', 'no'] as const;
export type Way = (typeof WAYS)[number];

export type Told = {
  way: Way;
  question: string;
  /** Set large. */
  big?: string;
  /** Set as text below it, or alone. */
  words?: string;
  /** The question that the system asks back. */
  asks?: string;
  source?: string;
  filing?: string;
  publicSince?: string;
  /** The same for readers who hear the page. */
  inWords: string;
};

export const wide: Layout = {
  width: 1160,
  height: 400,
  boxes: {
    question: { x: 1, y: 80, w: 288, h: 240 },
    router: { x: 345, y: 150, w: 120, h: 100 },
    figure: { x: 521, y: 8, w: 238, h: 104 },
    text: { x: 521, y: 148, w: 238, h: 104 },
    no: { x: 521, y: 288, w: 238, h: 104 },
    answer: { x: 815, y: 24, w: 344, h: 352 },
  },
  lines: {
    ask: [[289, 200], [345, 200]],
    'to-figure': [[465, 200], [493, 200], [493, 60], [521, 60]],
    'to-text': [[465, 200], [521, 200]],
    'to-no': [[465, 200], [493, 200], [493, 340], [521, 340]],
    'from-figure': [[759, 60], [787, 60], [787, 200], [815, 200]],
    'from-text': [[759, 200], [815, 200]],
    'from-no': [[759, 340], [787, 340], [787, 200], [815, 200]],
  },
};

export const phone: Layout = {
  width: 360,
  height: 520,
  boxes: {
    question: { x: 1, y: 1, w: 358, h: 100 },
    router: { x: 116, y: 127, w: 128, h: 44 },
    figure: { x: 1, y: 207, w: 113, h: 76 },
    text: { x: 122, y: 207, w: 116, h: 76 },
    no: { x: 246, y: 207, w: 113, h: 76 },
    answer: { x: 1, y: 319, w: 358, h: 200 },
  },
  lines: {
    ask: [[180, 101], [180, 127]],
    'to-figure': [[180, 171], [180, 189], [57, 189], [57, 207]],
    'to-text': [[180, 171], [180, 207]],
    'to-no': [[180, 171], [180, 189], [302, 189], [302, 207]],
    'from-figure': [[57, 283], [57, 301], [180, 301], [180, 319]],
    'from-text': [[180, 283], [180, 319]],
    'from-no': [[302, 283], [302, 301], [180, 301], [180, 319]],
  },
};

export const WAY_NAMES: Record<Way, string> = { figure: 'Look it up', text: 'Read the text', no: 'Say no' };

/** The part of a recorded text up to `end`, which must be there: a new recording that reads differently stops the build. */
function upTo(text: string, end: string): string {
  const at = text.indexOf(end);
  if (at < 0) throw new Error(`home: the recording no longer holds "${end}": choose the shown part again`);
  return text.slice(0, at);
}

function sourced(recording: Recording): Pick<Told, 'source' | 'filing' | 'publicSince'> {
  const filing = readCitation(recording.response.citations[0]!).accession;
  const { company, form, public_at } = recording.filings[filing]!;
  return { source: `${company}, ${formInWords(form)}`, filing, publicSince: shortDate(public_at) };
}

/** The three recordings: an exact figure, an answer from text, an honest no. */
export function tellings(figure: Recording, text: Recording, no: Recording): Told[] {
  const [amount] = /\$[\d,.]+ \w+/.exec(figure.response.text) ?? [];
  if (!amount || figure.response.status !== 'answered' || figure.response.route !== 'metric') throw new Error('home: the first recording is no exact figure');
  if (text.response.status !== 'answered' || !text.llm) throw new Error('home: the second recording is no written answer');
  if (no.response.status === 'answered' || !no.response.reason) throw new Error('home: the third recording is no honest no');
  // The part shown is a whole statement by itself. What follows it has a condition ("if suppliers fail"), so it is shown whole or not at all.
  const sentence = `${upTo(text.response.text, ', which can lead to supply shortages')} …`;
  const [why, because] = no.response.reason.split(' — ');
  const reason = because && `${because[0]!.toUpperCase()}${because.slice(1)}.`;
  const asks = /[^.]+\?$/.exec(no.response.text)?.[0].trim();
  const told = (way: Way, recording: Recording, rest: Omit<Told, 'way' | 'question' | 'inWords'>): Told => ({
    way, question: recording.request.question, ...rest,
    inWords: [rest.big, rest.words, rest.asks, rest.source && `Source: ${rest.source}, filing ${rest.filing}, public since ${rest.publicSince}`].filter(Boolean).map((part) => (/[.?…]$/.test(part!) ? part : `${part}.`)).join(' '),
  });
  return [
    told('figure', figure, { big: amount, ...sourced(figure) }),
    told('text', text, { words: sentence, ...sourced(text) }),
    told('no', no, { big: why, words: reason, asks }),
  ];
}

type Values = { quarter: string; before: string; after: string };

export function homeNotes({ recorded_at: recordedAt, request }: Recording, { quarter, before, after }: Values): NotedBox[] {
  return [
    {
      id: 'question', title: 'Three real questions',
      text: `They were asked on ${longDate(recordedAt!)}, as of ${longDate(request.as_of)}, and the replies were recorded. This picture plays the recordings, slowed down.`,
      link: { href: page('/ask/'), label: 'Open the recorded replies' },
    },
    {
      id: 'router', title: 'The router',
      text: 'Fixed rules choose the way, always in the same order. So everyone can read why a question went where it went.',
      link: { href: page('/flows/router/'), label: 'See how it decides' },
    },
    {
      id: 'figure', title: 'Code looks the figure up', lane: 'numbers',
      text: `No model takes part. Some figures stand in no filing, such as a fourth quarter. Code then subtracts three filed quarters from the filed year: ${quarter} for Caterpillar.`,
      link: { href: `${page('/flows/numbers/')}?step=7`, label: 'Watch the subtraction' },
    },
    {
      id: 'text', title: 'A model reads and writes', lane: 'text',
      text: 'Search finds passages in the filings. A language model writes an answer from them. Code then compares every citation and every figure with the source.',
      link: { href: page('/flows/text/'), label: 'See the search' },
    },
    {
      id: 'no', title: 'An honest no',
      text: 'A bank has no gross margin. A guess would look just like a right figure, so the system gives a reason instead of a number.',
      link: { href: page('/ask/jpm-margin/'), label: 'Open this reply' },
    },
    {
      id: 'answer', title: 'Every answer has a source and a date',
      text: `Figures change later. Johnson & Johnson first reported ${before} for half a year, then ${after}. Only what was public on the date you ask for counts.`,
      link: { href: `${page('/flows/as-of/')}?step=4`, label: 'Watch the date decide' },
    },
  ];
}
