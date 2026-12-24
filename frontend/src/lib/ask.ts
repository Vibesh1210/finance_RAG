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

const ANSWER_LENGTH = 190;
/** The start of an answer without its references. If only passages were shown, the first one follows. */
export function answerStart(response: Reply['response']): string {
  const { pieces, quoted } = readAnswer(response);
  const text = [...pieces.map((piece) => ('text' in piece ? piece.text : '')), quoted[0]?.text ?? ''].join(' ').replace(/\s+/g, ' ').replace(/ ([.,;])/g, '$1').trim();
  return text.length <= ANSWER_LENGTH ? text : `${text.slice(0, text.lastIndexOf(' ', ANSWER_LENGTH))} …`;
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
