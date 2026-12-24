/**
 * What each score is called and what it means, in one sentence (HLD 12.3, LLD testing_and_evaluation 6).
 * A score that the export adds later and that is not listed here is still shown, under its own name.
 * Used by pages and islands: keep it free of other imports.
 */
export type ScoreText = {
  name: string;
  says: string;
  /** `share` runs from none to all and gets a picture. `count` must be zero and is shown as a number. */
  kind: 'share' | 'count';
};

const SCORES: Record<string, ScoreText> = {
  recall_at_10: { name: 'Recall@10', kind: 'share', says: 'Of the filing sections that hold the answer, the share found in the first ten.' },
  mrr: { name: 'MRR', kind: 'share', says: 'How high the first right section stands. First place counts one, second place a half, third place a third.' },
  ndcg_at_10: { name: 'nDCG@10', kind: 'share', says: 'Points for each right section in the first ten, more for a higher place, divided by the best possible total.' },
  answer_hit_at_5: { name: 'Answer in the first five', kind: 'share', says: 'Of the sentences that hold the answer, the share that stands in one of the first five chunks.' },
  answer_hit_at_10: { name: 'Answer in the first ten', kind: 'share', says: 'Of the sentences that hold the answer, the share that stands in one of the first ten chunks.' },
  answer_in_passages: { name: 'Answer in the passages used', kind: 'share', says: 'Of the sentences that hold the answer, the share that reaches the passages handed to the writer.' },
  exact_match: { name: 'Exact number', kind: 'share', says: 'The share of figures that equal the answer key exactly.' },
  answered_when_expected: { name: 'Answered when it should', kind: 'share', says: 'The share of answerable questions that got an answer. It does not say that the answer is right.' },
  refusal_correct: { name: 'Refused when it should', kind: 'share', says: 'The share of unanswerable questions that got no answer.' },
  clarify_correct: { name: 'Asked back when it should', kind: 'share', says: 'The share of incomplete questions where the system asked for the missing detail.' },
  router_accuracy: { name: 'Right lane', kind: 'share', says: 'The share of questions that the router sent the expected way.' },
  entities_found: { name: 'Expected companies named', kind: 'share', says: 'Of the companies in the answer key, the share that the answer names.' },
  rejection_rate: { name: 'Drafts refused by the check', kind: 'share', says: 'The share of written drafts that failed the check at least once. Lower is better.' },
  faithfulness: { name: 'Faithfulness', kind: 'share', says: 'The share of claims in an answer that its passages support, graded by a second model.' },
  relevance: { name: 'Relevance', kind: 'share', says: 'Whether the answer addresses the question, graded by a second model.' },
  lookahead_leaks: { name: 'Texts from the future', kind: 'count', says: 'Texts used that are newer than the date of the question. It must be zero.' },
  answers_in_no_chunk: { name: 'Sentences cut apart', kind: 'count', says: 'Answering sentences that stand whole in no chunk. It should be zero.' },
};

const ORDER = Object.keys(SCORES);

export const words = (key: string) => key.replaceAll('_', ' ');

export function scoreText(key: string, display = ''): ScoreText {
  return SCORES[key] ?? { name: words(key), kind: display.includes('.') ? 'share' : 'count', says: 'This score is new. Its explanation has not been written yet.' };
}

/** Known scores in the order above, then new ones by name. */
export const byScoreOrder = (a: string, b: string) => {
  const place = (key: string) => (ORDER.includes(key) ? ORDER.indexOf(key) : ORDER.length);
  return place(a) - place(b) || a.localeCompare(b);
};
