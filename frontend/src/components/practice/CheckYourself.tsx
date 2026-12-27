/**
 * All check-yourself questions, in one fold for each flow. The answer opens like any fold-out, also
 * without JavaScript. After it the reader says "knew it" or "again", and can list only what is left.
 * The dots beside a flow are its questions, so the progress is seen without opening anything.
 */
import { useState } from 'preact/hooks';
import { remember, useProgress, type Mark } from '../../lib/progress';
import type { QuestionGroup } from '../../lib/questions';

type Props = { groups: (QuestionGroup & { href: string })[] };
type Filter = 'all' | 'again' | 'new';

const FILTERS: [Filter, string, string][] = [
  ['all', 'All', ''],
  ['again', 'Marked “again”', 'Nothing is marked “again”.'],
  ['new', 'Not marked yet', 'Every question has a mark.'],
];

export default function CheckYourself({ groups }: Props) {
  const { check } = useProgress();
  const [filter, setFilter] = useState<Filter>('all');
  /** The list stays as it was when it was chosen, so that a question does not vanish under the reader's hand. */
  const [kept, setKept] = useState<ReadonlySet<string> | null>(null);

  const fits = (id: string, by: Filter) => by === 'all' || (by === 'again' ? check[id] === 'again' : !check[id]);
  const choose = (by: Filter) => {
    setFilter(by);
    setKept(by === 'all' ? null : new Set(groups.flatMap((group) => group.questions.map((question) => question.id)).filter((id) => fits(id, by))));
  };
  const shown = groups.map((group) => ({ ...group, listed: group.questions.filter((question) => !kept || kept.has(question.id)) })).filter((group) => group.listed.length);
  const marks: [Mark, string][] = [['knew', 'Knew it'], ['again', 'Again']];

  return (
    <div class="check-yourself">
      <div class="check-filter js-only" role="group" aria-label="Which questions to show">
        {FILTERS.map(([id, label]) => <button key={id} type="button" class="choice" aria-pressed={filter === id} onClick={() => choose(id)}>{label}</button>)}
      </div>
      {shown.length === 0 && <p class="quiet">{FILTERS.find(([id]) => id === filter)![2]}</p>}
      {shown.map((group) => {
        const knew = group.questions.filter((question) => check[question.id] === 'knew').length;
        // A list that was asked for is open. The key makes a new fold, so that a fold of before does not stay as it was.
        return (
          <details key={`${group.id} ${filter}`} class="check-group" open={kept !== null}>
            <summary class="check-head">
              <h3>{group.title}</h3>
              <span class="check-dots">
                <span class="visually-hidden">{group.questions.length} questions{knew > 0 ? `, you knew ${knew}` : ''}</span>
                {group.questions.map((question) => <span key={question.id} class="check-dot" data-mark={check[question.id]} aria-hidden="true" />)}
              </span>
            </summary>
            <div data-story>
              {group.listed.map((question) => {
                const mark = check[question.id];
                return (
                  <details key={question.id} data-question={question.id}>
                    <summary>{question.ask}{mark && <span class="check-mark"> {mark === 'knew' ? 'knew it' : 'again'}</span>}</summary>
                    <p>{question.answer}</p>
                    <p class="check-say js-only" role="group" aria-label="Did you know it?">
                      {marks.map(([id, label]) => <button key={id} type="button" class="choice" aria-pressed={mark === id} onClick={() => remember('check', question.id, id)}>{label}</button>)}
                    </p>
                  </details>
                );
              })}
            </div>
            <p class="small"><a href={group.href}>See the picture<span class="visually-hidden">: {group.title}</span></a></p>
          </details>
        );
      })}
    </div>
  );
}
