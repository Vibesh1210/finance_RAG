/**
 * The replay on the home page (plan 2.1): Apple's net sales question travels over the system map.
 * It is the same map as everywhere, with places for tokens and three hidden ways back.
 * Values come from the recording aapl-net-sales-fy2025 and from the story of the numbers flow.
 */
import { shortDate } from '../lib/links';
import { checkScene, resolveScene, type Layout, type Point, type Scene, type Step, type Token } from '../lib/scene';
import type { NumbersItems, Recording, Story } from '../lib/schemas';
import { systemMap } from './system-map';

const back = (points: Point[]): Point[] => [...points].reverse();

/** Ways that only tokens use: a line is drawn towards the lane, and the answer returns along it. */
function withWaysBack(layout: Layout, spots: Record<string, Point>): Layout {
  const line = (id: string) => layout.lines[id]!;
  return {
    ...layout, spots,
    lines: {
      ...layout.lines,
      'database-numbers': back(line('numbers-database')),
      'numbers-ways': [...back(line('router-numbers')), ...back(line('ways-router'))],
    },
  };
}

export function homeReplay(recording: Recording, story: Story, items: NumbersItems): Scene {
  const { request, response, filings } = recording;
  const filing = filings[items.fact.accession];
  if (!filing || !response.text.includes(story.values.answer_value!)) throw new Error('home: the recording and the story of the numbers flow do not agree');
  const values: Record<string, string> = {
    asked: items.registry.metric,
    as_of: shortDate(request.as_of),
    exact: items.fact.display,
    answer: story.values.answer_value!,
    company: filing.company,
    form: filing.form,
    public_day: shortDate(filing.public_at),
  };
  const ask = (at: string, via?: string): Token => ({ id: 'ask', at, label: '{values.asked}', tone: 'lane', via });
  const stamp = (at: string): Token => ({ id: 'as-of', at, label: 'as of {values.as_of}', tone: 'time', mono: true });

  const steps: Step[] = [
    {
      id: 'ask', title: 'A question comes in',
      text: 'It carries an as-of date. Nothing published after {values.as_of} may be used.',
      active: ['ways-in', 'router'], lines: ['ways-router'], tokens: [ask('at-router', 'ways-router')], source: 'HLD 7',
    },
    {
      id: 'lane', title: 'The router picks a lane',
      text: 'It asks for a reported figure, so the numbers lane takes it. No model is involved.',
      active: ['router', 'numbers'], lines: ['router-numbers'], tokens: [ask('at-numbers', 'router-numbers')], source: 'HLD 8.2',
    },
    {
      id: 'lookup', title: 'Code looks it up',
      text: 'Three lookups: the dates of the fiscal year, the tag for net sales, and the fact that fits both.',
      active: ['numbers', 'database'], lines: ['numbers-database'], tokens: [ask('at-database', 'numbers-database'), stamp('stamp-database')], source: 'HLD 8.3',
    },
    {
      id: 'found', title: 'One fact fits',
      text: 'The exact figure comes back together with the ID of its filing. Code writes the sentence.',
      active: ['database', 'numbers'], lines: ['numbers-database'],
      tokens: [{ id: 'value', at: 'at-numbers', label: '{values.exact}', tone: 'solid', mono: true, via: 'database-numbers' }, stamp('stamp-database')], source: 'HLD 8.3',
    },
    {
      id: 'answer', title: 'The answer, with its source',
      text: "{values.answer}, from {values.company}'s {values.form}, public since {values.public_day}. The trace keeps every step.",
      active: ['ways-in', 'trace'], lines: ['ways-router', 'router-trace'],
      tokens: [{ id: 'value', at: 'answer-ways', label: '{values.answer}', tone: 'solid', mono: true, via: 'numbers-ways' }], source: 'HLD 7',
    },
  ];

  const scene: Scene = {
    ...systemMap,
    id: 'home',
    lane: 'numbers',
    lines: [
      ...systemMap.lines,
      { id: 'database-numbers', from: 'database', to: 'numbers', onlyActive: true },
      { id: 'numbers-ways', from: 'numbers', to: 'ways-in', onlyActive: true },
    ],
    wide: withWaysBack(systemMap.wide, {
      'at-ways': [806, 52], 'at-router': [660, 172], 'at-numbers': [165, 362],
      'at-database': [660, 600], 'stamp-database': [800, 600], 'answer-ways': [782, 52],
    }),
    phone: withWaysBack(systemMap.phone, {
      'at-ways': [300, 25], 'at-router': [300, 256], 'at-numbers': [178, 385],
      'at-database': [66, 1007], 'stamp-database': [198, 1007], 'answer-ways': [264, 25],
    }),
    opening: { active: ['ways-in'], lines: [], tokens: [ask('at-ways')] },
    steps,
  };
  checkScene(scene, {}, values);
  return resolveScene(scene, values);
}
