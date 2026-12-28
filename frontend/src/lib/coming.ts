/**
 * The measurements that step EV1 adds, group by group (plan 2.4 and docs/plans/EV1_evaluation_experiments.md).
 * No figures here. When a chart gets its data, build it and take its line out of this list.
 */
export type Sketch = 'grid' | 'stairs' | 'groups' | 'bars' | 'stack' | 'causes' | 'pair';
export type Coming = { id: string; title: string; asks: string; sketch: Sketch; charts: { name: string; shows: string }[]; waits: string; anchor: string };

export const coming: Coming[] = [
  {
    id: 'question-sets', title: 'Question sets', asks: 'Are there enough good questions to trust a score?', sketch: 'grid',
    charts: [{ name: 'What the sets contain', shows: 'Questions by company, by kind, and by who wrote them. Gaps become visible.' }],
    waits: 'Three checks of the present answer keys: by code, by a second AI agent, and a sample read by a person. Then AI agents write a larger set.', anchor: 'step-1-question-sets-that-can-be-trusted',
  },
  {
    id: 'search', title: 'Search', asks: 'What does each technique add, and where does the answer get lost?', sketch: 'stairs',
    charts: [
      { name: 'The ladder', shows: 'A staircase from plain RAG to the best row, one technique for each step.' },
      { name: 'Recall curve', shows: 'How much more is found when more passages are read.' },
      { name: 'Settings', shows: 'One line for each setting: quality against its value.' },
      { name: 'Chunk size', shows: 'How large a piece of text should be.' },
      { name: 'Reranker', shows: 'Quality gained against seconds added.' },
      { name: 'Two embedding models', shows: 'Whether a smaller model does as well. Optional.' },
      { name: 'Where the answer gets lost', shows: 'A funnel: at which stage the answering sentence disappears.' },
      { name: 'The vector index', shows: 'Results missed by the shortcut against time saved.' },
    ],
    waits: 'A machine with a graphics processor for the embedder and the reranker.', anchor: 'step-2-search-experiments',
  },
  {
    id: 'answers', title: 'Answers', asks: 'Are written answers true to their sources, and does it say no at the right times?', sketch: 'groups',
    charts: [
      { name: 'The judge', shows: 'A Claude Code agent grades the answers. First it is tested: how many planted mistakes it finds, by kind, and how many good answers it fails.' },
      { name: 'Answer quality', shows: 'Supported claims and relevance, graded by that judge.' },
      { name: 'Wrong answers stopped', shows: 'How many wrong answers our own check stops, and how many right ones it refuses.' },
      { name: 'Refusing well', shows: 'Right refusals beside wrong refusals.' },
      { name: 'Plain RAG beside this system', shows: 'Right figures out of all, for both.' },
      { name: 'The agent', shows: 'Steps and success by kind of question.' },
      { name: 'The router', shows: 'A grid: where a question should have gone, and where it went.' },
      { name: 'Writers and prompts', shows: 'The same questions, written by two models or with two prompts.' },
    ],
    waits: 'A language model with enough calls, and a judge that has passed its test.', anchor: 'step-3-answer-experiments',
  },
  {
    id: 'robustness', title: 'Robustness', asks: 'What happens with untidy or hostile input?', sketch: 'bars',
    charts: [
      { name: 'Other words, same question', shows: 'Whether the same answer comes back.' },
      { name: 'Typos and nicknames', shows: 'How far the scores fall.' },
      { name: 'Time travel', shows: 'Whether a later filing stays hidden before its date.' },
      { name: 'Planted instructions', shows: 'Whether text inside a filing can give the model orders.' },
      { name: 'Repeatability', shows: 'How much a score moves by itself.' },
    ],
    waits: 'Small sets of stress questions, and a language model.', anchor: 'step-4-robustness',
  },
  {
    id: 'speed', title: 'Speed, load and cost', asks: 'What does one answer take, and what gives way first?', sketch: 'stack',
    charts: [
      { name: 'Time per stage', shows: 'Where the time goes, for the middle and for the slow questions.' },
      { name: 'Load', shows: 'Response time against the number of users.' },
      { name: 'Cold start', shows: 'How long a new copy needs until its first answer.' },
      { name: 'Cost per answer', shows: 'Tokens and machines, for each configuration.' },
      { name: 'Laptop against cloud', shows: 'Whether both give identical answers.' },
      { name: 'Scale', shows: 'Search time and missed results with far more text.' },
      { name: 'The decision chart', shows: 'Every configuration by quality, time and cost. The default is chosen from it.' },
    ],
    waits: 'The system running in a cloud.', anchor: 'step-5-speed-load-and-cost',
  },
  {
    id: 'failures', title: 'Failures and history', asks: 'Why do questions fail, and does it get better over time?', sketch: 'causes',
    charts: [
      { name: 'Causes of failure', shows: 'One cause for each failed question, the largest first.' },
      { name: 'Scores over time', shows: 'Each score for each version of the code.' },
    ],
    waits: 'The search rows on the larger set.', anchor: 'step-7-failure-analysis',
  },
  {
    id: 'outside', title: 'Outside proof', asks: 'Do the results hold on questions that we did not write?', sketch: 'pair',
    charts: [{ name: 'A public question set', shows: 'Our score on a public set over company filings, with the number of questions we could ask.' }],
    waits: 'A look at whether a public set covers our companies and years.', anchor: 'step-9-outside-proof-from-9-to-9',
  },
];
