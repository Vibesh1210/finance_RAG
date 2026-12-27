/**
 * The router flow (storyboard 3.3): questions fall through one column of tests. Act "names" shows how
 * companies are found, act "fall" one question after the other. The word that a test catches is the
 * token that falls, and it stays at its exit, so the last picture holds every question.
 * Questions, tests and outcomes come from stories/router.json; the story ran the router's own code.
 */
import { textWidth, wrap } from '../lib/geometry';
import { longDate, page } from '../lib/links';
import type { RouterItems, Story } from '../lib/schemas';
import type { Lane, Layout, Panel, Point, Rect, Scene, SceneNode, Step, Token } from '../lib/scene';

const NAMES = 'names';
const FALL = 'fall';

type Goal = RouterItems['tests'][number]['leads_to'];
const GOALS: Record<Goal, { name: string; lane?: Lane; line?: string }> = {
  refuse: { name: 'Refuse' },
  ask_back: { name: 'Ask back' },
  agent: { name: 'Agent lane, if on', lane: 'agent' },
  text: { name: 'Text lane', lane: 'text' },
  graph: { name: 'Graph lane, if on', lane: 'graph', line: 'otherwise: refused' },
  numbers: { name: 'Numbers lane', lane: 'numbers' },
};

/** What each lane is, on the first exit that leads to it. */
const ABOUT_LANES: Partial<Record<Goal, SceneNode['explain']>> = {
  agent: {
    title: 'Off by default', text: 'The agent and the graph are switched off in the normal setting. These pictures show the router with the agent on. The data beside a step says where the question goes without it.',
    link: { href: page('/flows/agent/'), label: 'See the agent at work' },
  },
  text: {
    title: 'The lane for words', text: 'It searches the text of the filings and names a passage for every statement.',
    link: { href: page('/flows/text/'), label: 'See how passages are found' },
  },
  graph: {
    title: 'The lane for links between companies', text: 'It answers who supplies whom and who competes with whom. It is off by default. Without it, such a question is refused.',
    link: { href: page('/flows/graph/'), label: 'See how a link is proved' },
  },
  numbers: {
    title: 'The lane for exact figures', text: 'It looks one figure up in tables. No model takes part.',
    link: { href: page('/flows/numbers/'), label: 'See how a figure is found' },
  },
};

/** The storyboard's seven steps, in the order of the story, with the word that is caught. */
const CAUGHT: { id: string; word: RegExp; title: string; text: string }[] = [
  { id: 'refuse', word: /CUSIP/, title: 'Caught by the first test', text: 'Out of scope: this kind of number is not stored. Refusing is a correct result.' },
  { id: 'unknown', word: /Chevron/, title: 'A company that is not covered', text: 'Chevron is not one of the ten companies, so the system says so.' },
  { id: 'steps', word: /grow/, title: 'More than one step', text: 'This needs a calculation, so it goes to the agent, if the agent is switched on.' },
  { id: 'words', word: /risks/, title: 'About what a filing says', text: "'Risks' and 'disclose' ask about words, so the filings are searched." },
  { id: 'two-ways', word: /Q\d \d{4}/, title: 'Two ways to read it', text: 'Fiscal or calendar quarter? The two differ, so the system asks.' },
  { id: 'product', word: /iPhone/, title: "Not the company's total", text: 'The facts hold company totals only. A total here would be a right number for the wrong question.' },
  { id: 'exact', word: /net sales/, title: 'Nothing left over', text: 'A company, a figure and a period, with nothing left over. This one gets an exact lookup.' },
];

/** On a phone: the space below an exit, before the next test. */
const GAP_BELOW = 8;
const chipWidth = (label: string) => textWidth(label, 15) * 1.02 + 16;

function layoutOf(shape: 'wide' | 'phone', items: RouterItems, caught: { word: string; test: number }[]): Layout {
  const isWide = shape === 'wide';
  const [left, right] = isWide ? [8, 752] : [4, 356];
  const boxes: Record<string, Rect> = {};
  const lines: Record<string, Point[]> = {};
  const spots: Record<string, Point> = {};

  // Act "names": all questions, each as high as its text, with the tickers beside it.
  const noteWidth = right - left - (isWide ? 100 : 76);
  let y = 4;
  items.questions.forEach((entry, i) => {
    const h = 40 + 23 * (wrap(entry.question, noteWidth - 28, 16).length - 1);
    boxes[`ask-${i}`] = { x: left, y, w: noteWidth, h };
    spots[`ticker-${i}`] = [(left + noteWidth + right) / 2 + 3, y + h / 2];
    y += h + 8;
  });
  boxes.capitals = { x: left, y: y + 8, w: right - left, h: 42 };
  const namesEnd = y + 8 + boxes.capitals.h;

  // Act "fall": the column of tests. On a phone each exit stands below its test, and the rows are low,
  // so that question, tests and exit fit above the bar with the step text.
  const [testWidth, exitX, down, testHeight] = isWide ? [400, 470, 208, 40] : [352, 100, 52, 28];
  const question = { x: left, y: 4, w: right - left, h: isWide ? 62 : 80 };
  boxes.question = question;
  y = question.y + question.h + (isWide ? 16 : 12);
  items.tests.forEach((test, i) => {
    const exitHeight = GOALS[test.leads_to].line ? (isWide ? 56 : 54) : testHeight;
    const box = { x: left, y, w: testWidth, h: isWide ? Math.max(testHeight, exitHeight) : testHeight };
    const exit = { x: exitX, y: isWide ? y : y + testHeight + 3, w: right - exitX, h: exitHeight };
    const middle = exit.y + exit.h / 2;
    boxes[`test-${test.number}`] = box;
    boxes[`exit-${test.number}`] = exit;
    lines[`yes-${test.number}`] = isWide ? [[left + testWidth, middle], [exitX, middle]] : [[down, box.y + box.h], [down, middle], [exitX, middle]];
    lines[`fall-${test.number}`] = [[down, question.y + question.h], [down, middle], [exitX, middle]];
    if (i === 0) lines['to-first'] = [[down, question.y + question.h], [down, box.y]];
    else {
      const above = boxes[`test-${items.tests[i - 1]!.number}`]!;
      lines[`no-${items.tests[i - 1]!.number}`] = [[down, above.y + above.h], [down, box.y]];
    }
    y = isWide ? box.y + box.h + 16 : exit.y + exit.h + GAP_BELOW;
  });
  for (const { word, test } of caught) {
    const exit = boxes[`exit-${test}`]!;
    spots[`caught-${test}`] = [exit.x + exit.w - 11 - chipWidth(word) / 2, exit.y + exit.h / 2];
  }
  const tokenSizes = isWide ? undefined : Object.fromEntries(caught.map(({ word, test }): [string, [number, number]] => [`caught-${test}`, [chipWidth(word), 22]]));
  return { width: isWide ? 760 : 360, height: Math.max(namesEnd, y - GAP_BELOW) + 4, boxes, lines, spots, tokenSizes };
}

export function routerFlow(story: Story, items: RouterItems): { scene: Scene; panels: Record<string, Panel>; values: Story['values'] } {
  // The pictures show the router with the agent switched on, as the storyboard asks. The panel names the other way.
  const caught = items.questions.map((entry, i) => {
    const word = entry.question.match(CAUGHT[i]!.word)?.[0];
    if (!word) throw new Error(`stories/router: question ${i + 1} is another one than the storyboard's: "${entry.question}"`);
    return { ...CAUGHT[i]!, ...entry, word, test: entry.agent_on.test, goal: entry.agent_on.lane };
  });
  caught.forEach((entry, i) => {
    if (i > 0 && entry.test <= caught[i - 1]!.test) throw new Error('stories/router: the questions no longer fall to later and later tests');
    if (items.tests.find((test) => test.number === entry.test)?.leads_to !== entry.goal) throw new Error(`stories/router: test ${entry.test} leads elsewhere`);
  });
  const titleOf = (number: number) => {
    const test = items.tests.find((entry) => entry.number === number)!;
    return `${test.number}. ${test.title}`;
  };

  // The story says why this question names a year. The note on its test tells it in plain words.
  const product = caught.find((entry) => entry.id === 'product')!;
  const itsPeriod = product.question.match(/in fiscal \d{4}/)?.[0];
  if (!itsPeriod || !story.missing.some((entry) => entry.what.includes('iPhone'))) throw new Error('stories/router no longer says why the iPhone question names a year: review its note');

  const values: Story['values'] = {
    ...story.values,
    product_period: itsPeriod,
    ...Object.fromEntries(items.questions.flatMap((entry, i) => [[`question_${i}`, entry.question], [`ticker_${i}`, entry.tickers.join(', ')]])),
    ...Object.fromEntries(caught.map((entry, i) => [`word_${i}`, entry.word])),
    origin: `Decided by the router's own code on ${longDate(story.exported_at)}, code ${story.export_code_version}.`,
  };

  const chips = (upTo: number): Token[] => caught.slice(0, upTo + 1).map((entry, i): Token => ({
    id: `caught-${entry.test}`, at: `caught-${entry.test}`, label: `{values.word_${i}}`, lane: GOALS[entry.goal].lane,
    tone: i === upTo ? 'solid' : 'plain', via: `fall-${entry.test}`,
  }));

  const steps: Step[] = [
    {
      id: 'names', act: NAMES, title: 'First, find the companies',
      text: "First, code finds the companies. 'CAT' counts only in capitals, so a cat stays a cat.",
      active: ['capitals'], lines: [],
      tokens: items.questions.map((_, i): Token => ({ id: `ticker-${i}`, at: `ticker-${i}`, label: `{values.ticker_${i}}`, tone: 'solid' })),
      notes: { ...Object.fromEntries(items.questions.map((_, i) => [`ask-${i}`, [`{values.question_${i}}`]])), capitals: ['“CAT” is Caterpillar. “cat” is an animal.'] },
      panel: { kind: 'table', ref: 'names' }, term: 'cik', source: 'HLD 8.2',
    },
    ...caught.map((entry, i): Step => ({
      id: entry.id, act: FALL, title: entry.title, text: entry.text,
      active: ['question', `test-${entry.test}`, `exit-${entry.test}`],
      muted: items.tests.filter((test) => test.number > entry.test).map((test) => `test-${test.number}`),
      // The way through the tests: a "no" leads on, the "yes" leads out. The chip travels along `fall`, which is never drawn.
      lines: ['to-first', ...items.tests.filter((test) => test.number < entry.test).map((test) => `no-${test.number}`), `yes-${entry.test}`],
      tokens: chips(i),
      notes: {
        question: [`{values.question_${i}}`],
        ...Object.fromEntries(items.tests.filter((test) => test.number <= entry.test).map((test) => [`test-${test.number}`, [test.number === entry.test ? 'yes' : 'no']])),
      },
      panel: { kind: 'table', ref: entry.id },
      term: ({ refuse: 'abstain-refuse-clarify', steps: 'agent', words: 'lane', 'two-ways': 'fiscal-year', product: 'segment', exact: 'fact' } as Record<string, string>)[entry.id],
      source: 'HLD 8.2',
    })),
  ];

  const panels: Record<string, Panel> = {
    names: { kind: 'table', caption: 'Why this comes first', rows: [
      { label: 'Limits', value: 'Every later search looks only at filings of these companies.' },
      { label: 'Names', value: 'Found in any spelling: Apple, apple, APPLE.' },
      { label: 'Tickers', value: 'Found only in capitals.' },
    ] },
    ...Object.fromEntries(caught.map((entry): [string, Panel] => {
      const passed = items.tests.filter((test) => test.number < entry.test && test.leads_to === 'graph' && entry.id === 'two-ways');
      const off = entry.agent_off.test === entry.test ? [] : [{ label: 'Agent off', value: `Then it falls on to test ${titleOf(entry.agent_off.test)} ${GOALS[entry.agent_off.lane].name}.` }];
      return [entry.id, {
        kind: 'table', caption: 'What the router decided', rows: [
          { label: 'Caught by', value: titleOf(entry.test) },
          { label: 'Reason', value: entry.agent_on.reason },
          ...off,
          ...passed.map((test) => ({ label: 'In passing', value: `${titleOf(test.number)} The graph lane takes those, if it is on. Otherwise they are refused.` })),
          entry.recording ? { label: 'Reply', value: 'Open the recorded reply', href: page(`/ask/${entry.recording}/`) } : { label: 'Reply', value: 'not recorded yet' },
        ],
      }];
    })),
  };

  const lastTest = items.tests.at(-1)!.number;
  const aboutTests: Record<number, SceneNode['explain']> = {
    1: { title: 'Why this order', text: 'The tests that stop a wrong answer stand above the one that gives an exact figure. A question reaches the numbers lane only after every reason to stop it has been checked.' },
    [product.test]: { title: 'Why the question names a year', text: 'Without a year it is already stopped by the test above, because its period is not clear. With “{values.product_period}” it reaches this test, so that wording is shown.' },
    [lastTest]: { title: 'And if no test fits?', text: 'Then the question goes to the text lane, which can search for anything, or to the agent if that is switched on.' },
  };
  const firstExit = (goal: Goal) => items.tests.find((test) => test.leads_to === goal)!.number;

  const words = caught.map(({ word, test }) => ({ word, test }));
  const nodes: SceneNode[] = [
    ...items.questions.map((_, i): SceneNode => ({ id: `ask-${i}`, name: '', look: 'frame', act: NAMES })),
    {
      id: 'capitals', name: '', look: 'box', act: NAMES,
      explain: { title: 'Why this comes first', text: 'Every later search looks only at filings of the companies found here. Names are found in any spelling. Tickers, the short names on the stock exchange, count only in capitals.' },
    },
    {
      id: 'question', name: '', look: 'frame', act: FALL,
      explain: { title: 'Why rules decide here', text: 'Rules are patterns of words, tried one after the other. They cost nothing, take no time, and every decision can be read. Their weakness is wording that nobody foresaw.' },
    },
    ...items.tests.flatMap((test): SceneNode[] => [
      { id: `test-${test.number}`, name: titleOf(test.number), notesBeside: true, look: 'box', act: FALL, explain: aboutTests[test.number] },
      { id: `exit-${test.number}`, ...GOALS[test.leads_to], act: FALL, explain: firstExit(test.leads_to) === test.number ? ABOUT_LANES[test.leads_to] : undefined },
    ]),
  ];
  const scene: Scene = {
    id: 'router',
    wide: layoutOf('wide', items, words),
    phone: layoutOf('phone', items, words),
    nodes,
    lines: [
      { id: 'to-first', from: 'question', to: 'test-1', act: FALL },
      ...items.tests.slice(0, -1).map((test) => ({ id: `no-${test.number}`, from: `test-${test.number}`, to: `test-${test.number + 1}`, act: FALL })),
      ...items.tests.flatMap((test) => [
        { id: `yes-${test.number}`, from: `test-${test.number}`, to: `exit-${test.number}`, lane: GOALS[test.leads_to].lane, act: FALL },
        { id: `fall-${test.number}`, from: 'question', to: `exit-${test.number}`, onlyActive: true, act: FALL },
      ]),
    ],
    steps: steps.map((step) => ({ ...step, recording: '{values.origin}' })),
    remember: 'Fall until something catches you. The dangerous questions are caught first.',
    onMap: ['router'],
  };
  return { scene, panels, values };
}
