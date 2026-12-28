/**
 * All "check yourself" questions, in one place. The page of a flow shows its own group
 * (components/practice/Questions.astro), the Practice page shows all of them.
 *
 * A figure is never typed. {fact:corpus.counts.facts} reads it from the data, like <Fact>.
 * The `id` of a question is what the browser remembers: do not change it when the words change.
 */
export type Question = { id: string; ask: string; answer: string };
export type QuestionGroup = { id: string; title: string; questions: Question[] };

/** The groups of flows have the slug of the flow, and take its title. */
export const QUESTIONS: Record<string, Question[]> = {
  // From section 10 of the first learning document (commit b3de050), as far as docs/hld.md still says so.
  whole: [
    {
      id: 'no-search-for-numbers',
      ask: 'Why does the numbers lane never use search, and why does no model write the number?',
      answer: 'Search finds what is similar, and similar is not good enough for a figure that must be exact. A model can write a wrong figure that looks exactly like a right one. So code looks the figure up and puts it into the sentence.',
    },
    {
      id: 'report-after-the-date',
      ask: 'A question is asked as of {fact:stories/as-of.values.text_as_of}. Caterpillar filed its quarterly report on {fact:stories/as-of.values.report_day}. May the answer use it?',
      answer: 'No. On the as-of date the report was not public yet, so for this question it lies in the future. The press release of {fact:stories/as-of.values.press_release_day} may be used.',
    },
    {
      id: 'two-revenues',
      ask: "Johnson & Johnson's revenue for the same half year is stored as {fact:stories/as-of.values.first_value} and as {fact:stories/as-of.values.second_value}. Which one is wrong?",
      answer: 'Neither. The first became public on {fact:stories/as-of.values.first_day}, the restated one on {fact:stories/as-of.values.second_day}. The system keeps both and uses the one that was known on the as-of date.',
    },
    {
      id: 'bank-without-margin',
      ask: "Why is there no number for JPMorgan's gross margin?",
      answer: 'A gross margin is calculated from gross profit, and a bank does not report one. The numbers lane says so and puts nothing in its place.',
    },
  ],
  ingestion: [
    {
      id: 'label-not-trusted',
      ask: 'Why is the label of a number not trusted?',
      answer: 'It names the year of the report, not of the number. One annual report shows three years of revenue, and all three carry the same label. Only the first and the last day tell them apart.',
    },
    {
      id: 'statements-not-as-text',
      ask: 'Why are the financial statements not kept as text?',
      answer: 'Their numbers already came through the tags, exact and with dates. As text, the same table would be a second and weaker source for the same figures.',
    },
    {
      id: 'keep-the-raw-file',
      ask: 'Why keep the raw file, when facts and text are in the database?',
      answer: 'It is the proof, and it makes a repair cheap. Everything else can be built again from it without another download.',
    },
    {
      id: 'two-kinds-of-date',
      ask: 'Which two kinds of date does a fact carry?',
      answer: 'The first and last day it is about, and the moment it became public. The first kind finds the right figure. The second decides who may see it.',
    },
  ],
  chunking: [
    {
      id: 'one-vector-per-section',
      ask: 'Why not turn the whole section into one vector?',
      answer: 'One vector would mix dozens of risks. A question about one of them would match the mixture only weakly, and the answer could not point to a place.',
    },
    {
      id: 'without-overlap',
      ask: 'What would be lost without an overlap?',
      answer: 'A thought that begins at the end of one chunk and ends in the next would be whole in neither. A search might then find neither of them.',
    },
    {
      id: 'never-across-sections',
      ask: 'Why does a chunk never cross into the next section?',
      answer: 'It would mix two topics, and its citation could no longer name one section.',
    },
    {
      id: 'incomplete-set',
      ask: 'Why does search refuse a set that is not complete?',
      answer: 'It would look like a working search but silently miss passages. An error is noticed, a gap is not.',
    },
  ],
  router: [
    {
      id: 'iphone-not-numbers',
      ask: 'Why does the iPhone question not go to the numbers lane?',
      answer: 'The facts hold totals of whole companies. The lane would return the total of Apple, with a correct source, for a question about one product. That is the most dangerous kind of wrong answer.',
    },
    {
      id: 'steps-before-readings',
      ask: 'Why does the test for several steps come before the test for two readings?',
      answer: '"Why did the margin fall?" names no period. Tested for two readings first, it would only earn a question back. The agent can work with it, and it states the periods it used.',
    },
    {
      id: 'companies-first',
      ask: 'Why are companies found before any test?',
      answer: 'Several tests need them, and every later search is limited to the companies named.',
    },
    {
      id: 'refusal-a-failure',
      ask: 'Is a refusal a failure?',
      answer: 'No. If a thing is not stored, saying so is the correct result. A guess would be the failure.',
    },
  ],
  numbers: [
    {
      id: 'one-unknown-word',
      ask: 'Why does one unknown word hold back the figure?',
      answer: 'The word may change what is asked, as "adjusted" does. With a list of harmless words, a gap costs an answer. With a list of dangerous words, a gap would produce a wrong one.',
    },
    {
      id: 'dates-not-labels',
      ask: 'Why is a period found by its dates and not by its label?',
      answer: 'A quarter and the year to date can end on the same day. Only the first day tells them apart.',
    },
    {
      id: 'fourth-quarter',
      ask: 'Why must the fourth quarter be calculated?',
      answer: 'Companies file three quarterly reports and one annual report. The last quarter is the year minus the other three.',
    },
  ],
  text: [
    {
      id: 'fusion-ignores-scores',
      ask: 'Why does fusion ignore the scores of the two searches?',
      answer: 'One is a distance between vectors, the other counts words. They have no common scale. A position means the same in both lists.',
    },
    {
      id: 'all-words-find-nothing',
      ask: 'Why did the search by all words find nothing?',
      answer: 'A full question holds many words, and one chunk rarely holds all of them. With "any word", some are enough, and chunks with more of them rank higher.',
    },
    {
      id: 'slow-model-last',
      ask: 'Why is the slow model not used for the whole search?',
      answer: 'It must read the question again with every single chunk. Vectors are calculated once, before any question, and are then only compared.',
    },
    {
      id: 'labels-not-filings',
      ask: 'Why does the LLM write labels and not filing numbers?',
      answer: 'A short label is easy to copy, and code can check it. Code puts in the filing afterwards, so the model cannot invent one.',
    },
  ],
  checking: [
    {
      id: 'rounded-figure-fails',
      ask: 'Why does a correctly rounded figure fail?',
      answer: 'Rounding is arithmetic, and the model is not trusted with arithmetic. In the text lane a figure must stand in the source with the same digits.',
    },
    {
      id: 'one-more-try',
      ask: 'Why is there only one more try?',
      answer: 'The reasons tell the model exactly what was wrong. If that does not help, the sources probably do not support the answer, and saying so is more honest.',
    },
    {
      id: 'what-still-passes',
      ask: 'Which wrong sentence can still pass?',
      answer: 'One with the right figure for the wrong thing, such as revenue called net income. The check sees that a number is in the source, not what it means.',
    },
  ],
  'as-of': [
    {
      id: 'both-answers-right',
      ask: 'Why are both answers right?',
      answer: 'Each one is what the world could know on its date. Asked as of {fact:stories/as-of.values.first_day} plus a few days, nobody could give the revised figure.',
    },
    {
      id: 'old-row-stays',
      ask: 'Why is the old row not corrected?',
      answer: 'A corrected row would answer an old question with new knowledge. So rows are only added, and the old one gets a link to the one that replaces it.',
    },
    {
      id: 'red-line-cuts',
      ask: 'Which of the two dates does the red line cut?',
      answer: 'The second: when it became public. The period a figure is about never decides whether it may be seen.',
    },
    {
      id: 'filter-in-the-query',
      ask: 'Why is the filter in the database query and not in the code after it?',
      answer: 'A search that returns too much and is cleaned up later can be forgotten in one place. A row that the database never returns cannot leak.',
    },
  ],
  agent: [
    {
      id: 'names-of-results',
      ask: 'Why does a result get a name such as {fact:stories/agent.items.results.r1.id}?',
      answer: 'So that the model can point at it. A calculation accepts only names, so no invented number can enter it.',
    },
    {
      id: 'who-adds-the-date',
      ask: 'Who adds the as-of date, and why?',
      answer: 'Our code adds it to every call. If the model could choose the date, it could look into the future of the question.',
    },
    {
      id: 'budget-of-steps',
      ask: 'What does the budget of steps protect against?',
      answer: 'A model that goes in circles. An unreadable reply costs a step too, and the same call is never run twice.',
    },
    {
      id: 'billion-and-million',
      ask: 'The sentence says "billion", the result says "million". Why does it pass?',
      answer: 'An exact result may be rounded, if the rounding is correct and keeps at least two digits. A figure quoted from a passage must match exactly.',
    },
  ],
  graph: [
    {
      id: 'link-with-sentence',
      ask: 'Why must every link carry its sentence?',
      answer: 'A model proposed the link, and a model can invent one. The sentence lets code check it and lets a reader see it.',
    },
    {
      id: 'where-a-model-works',
      ask: 'Where does a model work here, and where not?',
      answer: 'Only while building, once. A question is answered by following stored links, so the same question always gives the same answer.',
    },
    {
      id: 'costco-names-back',
      ask: '{fact:stories/graph.values.names_costco} names Costco. Does Costco name it too?',
      answer: 'In this case yes, but in another filing and with another sentence. One link never proves the other.',
    },
    {
      id: 'no-graph-database',
      ask: 'Why two ordinary tables and not a graph database?',
      answer: 'With {fact:corpus.counts.graph_links} links a second system would add work and no benefit.',
    },
  ],
  'evaluation-run': [
    {
      id: 'score-went-up',
      ask: 'A score went up. Why is that not enough to say that the change helped?',
      answer: 'One question more or less can move an average. Look at how many questions were won and lost, and ask how often luck alone gives such a split.',
    },
    {
      id: 'within-noise',
      ask: 'Why is “within noise” not the same as “no effect”?',
      answer: 'There may be an effect that is too small to be seen with these few questions. More questions can show it.',
    },
    {
      id: 'section-found-answer-missing',
      ask: 'The right section was found. Why can the answer still be missing?',
      answer: 'A section is cut into many chunks. A chunk from the right section counts as found, even if the answering sentence stands in another one.',
    },
  ],
};

export type Piece = { text: string } | { fact: string };

/** Cuts a text at its {fact:…} marks. */
export const pieces = (text: string): Piece[] => text.split(/\{fact:([^}]+)\}/)
  .map((part, i): Piece => (i % 2 ? { fact: part } : { text: part }))
  .filter((piece) => !('text' in piece) || piece.text !== '');
