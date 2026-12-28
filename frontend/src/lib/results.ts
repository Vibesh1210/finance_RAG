/**
 * Turns results.json and configurations.json into what the Results page shows. It arranges and
 * counts rows; it never calculates a score. Everything follows from the rows, so a new row, a first
 * row or a new score appears without a change here.
 */
import type { z } from 'zod';
import { anyProvisional, isProvisional, keysInWords } from './key-state';
import type { configurationsSchema, resultsSchema, ScoreDetails } from './schemas';
import { byScoreOrder, scoreText, words, type ScoreTexts } from './scores';

export type Results = z.infer<typeof resultsSchema>;
export type Configurations = z.infer<typeof configurationsSchema>['configurations'];
export type ResultRow = Results['rows'][number];
export type Question = Results['question_sets'][number]['questions'][number];
export type Compared = { better: string[]; worse: string[]; same: number; verdict: string; chance: number };
/** Where the first right filing section stood in the list. Null: none was found. No parent: the row has none. */
export type Place = { own: number | null; parent?: number | null };

export type BoardRow = {
  name: string;
  plain: string;
  /** What it is for, in one or two sentences. */
  purpose: string;
  /** The one stage that differs from the parent. The baseline has none. */
  change: Change | null;
  parent: string | null;
  /** The plain name of the row it is compared with. Empty for the baseline. */
  partner: string;
  /** True if that row is not the baseline. The page then has to name it, because every reader compares with the first row. */
  otherPartner: boolean;
  /** `here`: a row in this group. `elsewhere`: measured, but with other questions. `none`: hatched. */
  state: 'here' | 'elsewhere' | 'none';
  /** What an unmeasured configuration waits for. */
  needs: string;
  provisional: boolean;
  errors: number;
  /** Why this row has to be measured again, if it was made by an older version of the code. */
  older: string;
  scores: ResultRow['scores'];
  comparisons: Record<string, Compared>;
  /** By question. Empty if the export does not hold the places of this run. */
  places: Record<string, Place>;
};
export type Change = { stage: string; from: string; to: string };
export type Group = { id: string; label: string; scores: string[]; questions: Question[]; rows: BoardRow[]; /** The stages that differ somewhere, in the order of the way of a question. */ stages: string[]; /** What its scores are called and count. */ texts: ScoreTexts };

const SETS: Record<string, string> = {
  golden_numbers: 'Questions about exact figures',
  golden_text: 'Questions about the text of filings',
  relationships: 'Questions about suppliers and competitors',
  multi_step: 'Questions with several steps',
  generated: 'Questions written by a model',
};
export const setName = (set: string) => SETS[set] ?? `Question set “${words(set)}”`;
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
/** The kind of question alone, for the head of a column: "Exact figures". */
export const kindName = (set: string) => capital(setName(set).replace(/^Questions (?:about |with )?/, ''));

export const complete = (row: ResultRow) => row.status === 'complete';
export const measuredNames = (results: Results) => new Set(results.rows.filter(complete).map((row) => row.configuration));
export const counts = (n: number) => (n === 1 ? '1 question' : `${n} questions`);
/** The label that stands beside every score. */
export const beside = (provisional: boolean, n: number) => (provisional ? `provisional, ${counts(n)}` : counts(n));
/** "found at place 1, with the parent at place 5" */
export function placeInWords({ own, parent }: Place): string {
  if (own === null && parent === null) return 'not found, and not found by the parent either';
  const here = own === null ? 'not found' : `found at place ${own}`;
  return parent === undefined ? here : `${here}, with the parent ${parent === null ? 'not found' : `at place ${parent}`}`;
}
export const passes = (comparison?: Compared) => comparison !== undefined && !['within noise', 'no difference'].includes(comparison.verdict);

export function duration(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${+ms.toFixed(1)} ms`;
}

const compared = (row: ResultRow): Record<string, Compared> => Object.fromEntries(Object.entries(row.comparisons)
  .map(([score, { chance_by_luck: chance, ...rest }]) => [score, { ...rest, chance }]));

/** One group for each question set that was used to measure search alone. The first one is shown first. */
export function searchGroups(results: Results, configurations: Configurations, texts: ScoreTexts, details?: ScoreDetails): Group[] {
  const placesOf = (row: ResultRow) => Object.fromEntries((details?.rows.find((entry) => entry.run_id === row.run_id)?.questions ?? [])
    .map(({ id, first_right_place: own, parent_first_right_place: parent }): [string, Place] => [id, { own, parent }]));
  const rows = results.rows.filter((row) => row.mode === 'search_only' && complete(row));
  const measured = measuredNames(results);
  const { stages, rows: switches } = switchboard(results, configurations);
  const byName = new Map(configurations.map((entry) => [entry.name, entry]));
  return [...new Set(rows.map((row) => row.question_set))].map((set) => {
    const inSet = new Map(rows.filter((row) => row.question_set === set).map((row) => [row.configuration, row]));
    const board = configurations.map((configuration): BoardRow => {
      const row = inSet.get(configuration.name);
      const failed = results.rows.find((entry) => entry.configuration === configuration.name && !complete(entry));
      const parent = row?.compared_with ?? configuration.based_on;
      return {
        name: configuration.name,
        plain: configuration.plain_name,
        purpose: configuration.purpose,
        change: switches.find((entry) => entry.name === configuration.name)!.change,
        parent,
        partner: parent ? byName.get(parent)?.plain_name ?? parent : '',
        otherPartner: parent !== null && byName.get(parent)?.based_on !== null,
        state: row ? 'here' : measured.has(configuration.name) ? 'elsewhere' : 'none',
        needs: configuration.needs ?? (failed?.reason || 'Not recorded yet'),
        provisional: !row || isProvisional(row),
        errors: row?.errors ?? 0,
        older: row ? olderInWords(row, inSet) : '',
        scores: row?.scores ?? {},
        comparisons: row ? compared(row) : {},
        places: row ? placesOf(row) : {},
      };
    });
    const scores = [...new Set([...inSet.values()].flatMap((row) => Object.keys(row.scores)))]
      .filter((key) => scoreText(key, texts, [...inSet.values()].find((row) => row.scores[key])!.scores[key]!.display).kind === 'share')
      .sort(byScoreOrder(texts));
    const questions = results.question_sets.find((entry) => entry.name === set)?.questions.filter((question) => question.search_is_scored) ?? [];
    return { id: set, label: setName(set), scores, questions, rows: board, stages, texts: Object.fromEntries(scores.flatMap((key) => (texts[key] ? [[key, texts[key]]] : []))) };
  });
}

/** A row that an older version of the code made, although its parent has been measured again since. */
function olderInWords(row: ResultRow, rows: Map<string, ResultRow>): string {
  const parent = row.compared_with ? rows.get(row.compared_with) : undefined;
  if (!parent || row.compared_run_id === parent.run_id || row.finished_at >= parent.finished_at || row.code_version === parent.code_version) return '';
  return `An earlier version of the code made this row. Its time${row.latency_ms.total ? `, ${duration(row.latency_ms.total.p50)} for the middle question,` : ''} is no fair measure. It has to be measured again.`;
}

const listed = (parts: string[]) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`);

/** The answer to "Did a change help?" over all scores of a question set. */
export function answerInWords(group: Group): string {
  /** A change can be better on one score and worse on another, so each direction is named. */
  const winners = group.rows.flatMap((row) => {
    const names = (better: boolean) => Object.entries(row.comparisons)
      .filter(([, comparison]) => passes(comparison) && comparison.better.length > comparison.worse.length === better)
      .map(([score]) => scoreText(score, group.texts).name);
    return ([['better', names(true)], ['worse', names(false)]] as const).filter(([, scores]) => scores.length)
      .map(([how, scores]) => `“${row.plain}”, ${how} on ${listed(scores)}`);
  });
  if (!winners.length) return 'Every change so far could be luck.';
  return `${winners.length === 1 ? 'Only one change is' : `${winners.length} changes are`} more than luck: ${winners.join('; ')}.`;
}

/** The score that the picture opens on: the first one on which a change is more than luck, so that the headline and the picture say the same. */
export function firstScore(group: Group): string {
  const winner = group.scores.find((score) => group.rows.some((row) => passes(row.comparisons[score])));
  return winner ?? (group.scores.includes('recall_at_10') ? 'recall_at_10' : group.scores[0]!);
}

/** What the picture of one score shows, after the name of the score. */
export function finding(group: Group, score: string): string {
  const rows = group.rows.filter((row) => row.comparisons[score]);
  if (!rows.length) return 'shown, but not compared question by question';
  const winners = rows.filter((row) => passes(row.comparisons[score]));
  if (!winners.length) return 'every change could be luck';
  // The headline above names them all, and the picture marks them.
  return winners.length === 1 ? `“${winners[0]!.plain}” is more than luck` : `${winners.length} changes are more than luck`;
}

export const luckPercent = (chance: number) => `${Math.round(chance * 100)}%`;

const STAGES: Record<string, string> = {
  router: 'Router', rewrite: 'Rewrite', meaning: 'Search by meaning', keyword: 'Search by words', rerank: 'Rerank', context: 'Passages',
  generate: 'Answer', check: 'Check', chunk_set: 'Chunks', agent: 'Agent', graph: 'Graph',
  leg_k: 'results per search', search_top_k: 'kept after joining', passages_k: 'passages for the writer',
};
export const stageName = (stage: string) => STAGES[stage] ?? words(stage);

export type SwitchRow = {
  name: string; plain: string; purpose: string; parent: string | null;
  cells: { stage: string; value: string; was: string | null }[];
  change: Change | null;
  sets: string[]; measured: boolean; needs: string;
};

/** The switchboard: only stages that differ somewhere get a column. The rest is named once. */
export function switchboard(results: Results, configurations: Configurations): { stages: string[]; same: { stage: string; value: string }[]; rows: SwitchRow[] } {
  const all = Object.keys(configurations[0]?.stages ?? {});
  const show = (value: string | number | undefined) => words(String(value ?? 'not set'));
  const differs = (stage: string) => new Set(configurations.map((entry) => entry.stages[stage])).size > 1;
  const stages = all.filter(differs);
  const measured = measuredNames(results);
  return {
    stages,
    same: all.filter((stage) => !differs(stage)).map((stage) => ({ stage, value: show(configurations[0]!.stages[stage]) })),
    rows: configurations.map((entry) => ({
      name: entry.name, plain: entry.plain_name, purpose: entry.purpose, parent: entry.based_on,
      cells: stages.map((stage) => ({ stage, value: show(entry.stages[stage]), was: entry.changed?.stage === stage ? show(entry.changed.from) : null })),
      change: entry.changed && { stage: entry.changed.stage, from: show(entry.changed.from), to: show(entry.changed.to) },
      sets: [...new Set(results.rows.filter((row) => row.configuration === entry.name && complete(row)).map((row) => row.question_set))],
      measured: measured.has(entry.name),
      needs: entry.needs ?? (results.rows.find((row) => row.configuration === entry.name && !complete(row))?.reason || 'Not recorded yet'),
    })),
  };
}

export type Counted = NonNullable<ScoreDetails['rows'][number]['counts']>[string];
/** One column of the table: a kind of question, measured with one configuration, or with several that came out the same. */
export type AnswerColumn = {
  set: string; kind: string; questions: number; rows: ResultRow[]; provisional: boolean;
  scores: ResultRow['scores'];
  /** "17 of 18", by score. A score that is only counted, such as the outcome, stands here alone. */
  counted: Record<string, Counted>;
};
/** These count something that should not happen, so none is best. */
const NONE_IS_BEST = ['rejection_rate', 'lookahead_leaks', 'answers_in_no_chunk'];
export const noneIsBest = (score: string) => NONE_IS_BEST.includes(score);

/**
 * Whole answers: rows where the system went all the way to a reply, as one table. A column is a kind of
 * question, so a kind that fails stands beside the others and never disappears in a total. The score
 * with the worst column comes first, those where none is best come last.
 */
export function answerTable(results: Results, texts: ScoreTexts, details?: ScoreDetails): { columns: AnswerColumn[]; scores: string[] } {
  const columns: AnswerColumn[] = [];
  for (const row of results.rows.filter((entry) => entry.mode !== 'search_only' && complete(entry))) {
    const counted = details?.rows.find((entry) => entry.run_id === row.run_id)?.counts ?? {};
    const figures = JSON.stringify([row.scores, counted, isProvisional(row)]);
    const twin = columns.find((column) => column.set === row.question_set && JSON.stringify([column.scores, column.counted, column.provisional]) === figures);
    if (twin) twin.rows.push(row);
    else columns.push({ set: row.question_set, kind: kindName(row.question_set), questions: row.questions, rows: [row], provisional: isProvisional(row), scores: row.scores, counted });
  }
  const order = Object.keys(SETS);
  const setPlace = (set: string) => (order.includes(set) ? order.indexOf(set) : order.length);
  columns.sort((a, b) => setPlace(a.set) - setPlace(b.set) || a.set.localeCompare(b.set));
  const share = ({ counted, scores }: AnswerColumn, score: string) => (counted[score]?.total ? counted[score].count / counted[score].total : scores[score]?.value ?? 1);
  const place = (score: string) => (noneIsBest(score) ? 2 : Math.min(...columns.map((column) => share(column, score))));
  const inOrder = byScoreOrder(texts);
  const scores = [...new Set(columns.flatMap((column) => [...Object.keys(column.scores), ...Object.keys(column.counted)]))].sort((a, b) => place(a) - place(b) || inOrder(a, b));
  return { columns, scores };
}

/** What the banner says. It follows the answer keys of the rows and nothing else. `part`: some sets have passed all checks. */
export function banner(results: Results): { state: 'draft' | 'part' | 'confirmed'; lead: string; text: string } {
  const rows = results.rows.filter(complete);
  const scored = Math.max(0, ...results.question_sets.map((set) => set.questions.filter((question) => question.search_is_scored).length));
  const text = `${keysInWords(rows)}. With ${scored} questions, small differences cannot be told from luck.`;
  if (!anyProvisional(rows)) return { state: 'confirmed', lead: 'Answer keys checked.', text };
  const sets = [...new Set(rows.map((row) => row.question_set))];
  const done = sets.filter((set) => !anyProvisional(rows.filter((row) => row.question_set === set)));
  if (!done.length) return { state: 'draft', lead: 'Provisional.', text };
  const open = rows.filter((row) => !done.includes(row.question_set));
  return { state: 'part', lead: `Provisional, except “${done.map(setName).join('” and “')}”.`, text: `For the other sets: ${keysInWords(open).replace('The', 'the')}.` };
}
