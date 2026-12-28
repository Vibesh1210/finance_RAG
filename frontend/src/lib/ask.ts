/**
 * The recorded questions of the Ask page: the filter, and the nearest ones to a typed question.
 * Pure functions, safe in an island. Nothing here answers a question.
 */
import { readAnswer, type Outcome, type Reply } from './recording';

export type Question = {
  id: string;
  group: string;
  /** What the recording shows, for example "An exact figure". */
  teaches: string;
  question: string;
  as_of: string;
  status: Outcome;
  /** The start of the recorded answer, as the system wrote it. */
  answer: string;
  href: string;
};
export type QuestionGroup = { id: string; title: string };

const MAX_WORDS = 40;
const sentencesOf = (text: string) => text.replace(/\s+/g, ' ').replace(/ ([.,;])/g, '$1').trim().split(/(?<=[.!?][”"]?) (?=[“"\p{Lu}])/u).filter(Boolean);
/**
 * The start of an answer without its references, for a note. If only passages were shown, the first one follows.
 * Only whole sentences and whole lines are taken, so that none loses its condition, its "not" or its date.
 * Empty if already the first one is too long.
 */
export function answerStart(response: Reply['response']): string {
  const { pieces, quoted } = readAnswer(response);
  const lines = pieces.map((piece) => ('text' in piece ? piece.text : '')).join(' ').split('\n');
  const all = [...lines.flatMap(sentencesOf), ...sentencesOf(quoted[0]?.text ?? '')];
  for (let taken = all.length; taken > 0; taken -= 1) {
    const text = `${all.slice(0, taken).join(' ')}${taken < all.length ? ' …' : ''}`;
    if (text.split(' ').length <= MAX_WORDS) return text;
  }
  return '';
}

/** The as-of date that most of the questions have. A row shows its own date only if it is another one. */
export function usualDate(questions: Question[]): string {
  const count = (date: string) => questions.filter((entry) => entry.as_of === date).length;
  return questions.reduce((usual, entry) => (count(entry.as_of) > count(usual) ? entry.as_of : usual), questions[0]!.as_of);
}

/** Words that stand in almost every question and say nothing about its subject. */
const COMMON = new Set('a about an and any are as at by can compare did do does for from give had has have how i in is it its many me much of on or report reported show tell that the their there they this to was were what when which who why with would you'.split(' '));

/** "What were Apple's risks?" → apple, risk */
export function subjectWords(text: string): string[] {
  const words = text.toLowerCase().normalize('NFKD').replace(/['’]s\b/g, '').match(/[\p{L}\p{N}]+/gu) ?? [];
  return [...new Set(words.filter((word) => !COMMON.has(word)).map((word) => (word.length > 3 ? word.replace(/s$/, '') : word)))];
}

const plain = (text: string) => text.toLowerCase().replace(/’/g, "'").replace(/[\s?.!]+/g, ' ').trim();

export const sameQuestion = (typed: string, questions: Question[]) => questions.find((entry) => plain(entry.question) === plain(typed));

/** The questions that hold every typed word, also the start of one: "app rev" finds Apple's revenue. */
export function filterQuestions(typed: string, questions: Question[]): Question[] {
  const parts = plain(typed).split(' ').filter(Boolean);
  return questions.filter((entry) => {
    const text = plain(`${entry.question} ${entry.teaches}`);
    return parts.every((part) => text.includes(part));
  });
}

/**
 * The recorded questions that share the most words with the typed one, each wording once.
 * `shared` is false if none shares a word; then the first question of each group stands in.
 */
export function nearestQuestions(typed: string, questions: Question[], count = 3): { shared: boolean; questions: Question[] } {
  const words = new Set(subjectWords(typed));
  const wordings = questions.filter((entry, i) => questions.findIndex((other) => other.question === entry.question) === i);
  const ranked = wordings
    .map((entry) => ({ entry, shared: subjectWords(entry.question).filter((word) => words.has(word)).length }))
    .filter(({ shared }) => shared > 0)
    .sort((a, b) => b.shared - a.shared)
    .map(({ entry }) => entry);
  const firsts = wordings.filter((entry, i) => wordings.findIndex((other) => other.group === entry.group) === i);
  return { shared: ranked.length > 0, questions: [...new Set([...ranked, ...firsts])].slice(0, count) };
}
