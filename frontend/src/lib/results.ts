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
  parent: string | null;
  /** `here`: a row in this group. `elsewhere`: measured, but with other questions. `none`: hatched. */
  state: 'here' | 'elsewhere' | 'none';
  /** What an unmeasured configuration waits for. */
  needs: string;
  provisional: boolean;
  errors: number;
  scores: ResultRow['scores'];
  comparisons: Record<string, Compared>;
  /** By question. Empty if the export does not hold the places of this run. */
  places: Record<string, Place>;
};
export type Note = { title: string; text: string };
export type Group = { id: string; label: string; scores: string[]; questions: Question[]; rows: BoardRow[]; notes: Note[]; /** What its scores are called and count. */ texts: ScoreTexts };

const SETS: Record<string, string> = {
  golden_text: 'Questions about the text of filings',
  golden_numbers: 'Questions about exact figures',
  relationships: 'Questions about suppliers and competitors',
  multi_step: 'Questions with several steps',
  generated: 'Questions written by a model',
};
export const setName = (set: string) => SETS[set] ?? `Question set “${words(set)}”`;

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
  return [...new Set(rows.map((row) => row.question_set))].map((set) => {
    const inSet = new Map(rows.filter((row) => row.question_set === set).map((row) => [row.configuration, row]));
    const board = configurations.map((configuration): BoardRow => {
      const row = inSet.get(configuration.name);
      const failed = results.rows.find((entry) => entry.configuration === configuration.name && !complete(entry));
      return {
        name: configuration.name,
        plain: configuration.plain_name,
        parent: row?.compared_with ?? configuration.based_on,
        state: row ? 'here' : measured.has(configuration.name) ? 'elsewhere' : 'none',
        needs: configuration.needs ?? (failed?.reason || 'Not recorded yet'),
        provisional: !row || isProvisional(row),
        errors: row?.errors ?? 0,
        scores: row?.scores ?? {},
        comparisons: row ? compared(row) : {},
        places: row ? placesOf(row) : {},
      };
    });
    const scores = [...new Set([...inSet.values()].flatMap((row) => Object.keys(row.scores)))]
      .filter((key) => scoreText(key, texts, [...inSet.values()].find((row) => row.scores[key])!.scores[key]!.display).kind === 'share')
      .sort(byScoreOrder(texts));
    const questions = results.question_sets.find((entry) => entry.name === set)?.questions.filter((question) => question.search_is_scored) ?? [];
    return { id: set, label: setName(set), scores, questions, rows: board, notes: notesOf(inSet, board, texts), texts: Object.fromEntries(scores.flatMap((key) => (texts[key] ? [[key, texts[key]]] : []))) };
  });
}

/** The notes that must stand beside the plot (plan 2.4). They follow the rows, so they never outlive them. */
function notesOf(rows: Map<string, ResultRow>, board: BoardRow[], texts: ScoreTexts): Note[] {
  const winners = board.flatMap((row) => Object.entries(row.comparisons).filter(([, comparison]) => passes(comparison))
    .map(([score, { better, worse }]) => `${row.name} on ${scoreText(score, texts).name}: ${better.length} won, ${worse.length} lost`));
  const title = winners.length === 0 ? 'No difference passes the test for luck' : winners.length === 1 ? 'Only one difference passes the test for luck' : 'Some differences pass the test for luck';
  const luck = winners.length
    ? `${winners.join('. ')}. With this many comparisons, one can pass by luck alone, so it has to win again on other questions.`
    : 'That does not mean “no effect”. It means that these questions cannot show one.';
  const older = [...rows.values()].filter((row) => {
    const parent = row.compared_with ? rows.get(row.compared_with) : undefined;
    return parent && row.compared_run_id !== parent.run_id && row.finished_at < parent.finished_at && row.code_version !== parent.code_version;
  });
  return [
    { title, text: luck },
    ...older.map((row) => ({
      title: `${row.configuration} is an older measurement`,
      text: `An earlier version of the code made this row. Its time${row.latency_ms.total ? `, ${duration(row.latency_ms.total.p50)} for the middle question,` : ''} is no fair measure. It has to be measured again.`,
    })),
    { title: '“Answered” does not mean “right”', text: 'For a question about text, the score “answered when it should” says only that passages were shown.' },
  ];
}

/** The title of the plot: the finding, not the name of the axis. */
export function finding(group: Group, score: string): string {
  const { name } = scoreText(score, group.texts);
  const rows = group.rows.filter((row) => row.comparisons[score]);
  if (!rows.length) return `${name}: shown, but not compared question by question`;
  const winners = rows.filter((row) => passes(row.comparisons[score]));
  if (!winners.length) return `${name}: no change passes the test for luck`;
  return `${name}: only ${winners.map((row) => row.name).join(' and ')} ${winners.length === 1 ? 'passes' : 'pass'} the test for luck`;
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
  change: { stage: string; from: string; to: string } | null;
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
export type AnswerSet = {
  set: string; label: string; questions: number; rows: ResultRow[]; scores: string[];
  /** "17 of 18", by run and score. A score that is only counted, such as the outcome, stands here alone. */
  counted: Record<string, Record<string, Counted>>;
};

/** Whole answers: rows where the system went all the way to a reply. One table for each question set. */
export function answerSets(results: Results, texts: ScoreTexts, details?: ScoreDetails): AnswerSet[] {
  const rows = results.rows.filter((row) => row.mode !== 'search_only' && complete(row));
  return [...new Set(rows.map((row) => row.question_set))].map((set) => {
    const inSet = rows.filter((row) => row.question_set === set);
    const counted = Object.fromEntries(inSet.map((row) => [row.run_id, details?.rows.find((entry) => entry.run_id === row.run_id)?.counts ?? {}]));
    const scores = [...new Set(inSet.flatMap((row) => [...Object.keys(row.scores), ...Object.keys(counted[row.run_id]!)]))].sort(byScoreOrder(texts));
    return { set, label: setName(set), questions: inSet[0]!.questions, rows: inSet, scores, counted };
  });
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
