/**
 * All check-yourself questions, by flow. The answer opens like any fold-out, also without
 * JavaScript. After it the reader says "knew it" or "again", and can list only what is left.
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
        return (
          <section key={group.id} class="check-group" aria-labelledby={`check-${group.id}`}>
            <div class="check-head">
              <h3 id={`check-${group.id}`}>{group.title}</h3>
              {knew > 0 && <p class="quiet small">You knew {knew} of {group.questions.length}.</p>}
              <p class="small"><a href={group.href}>See the picture<span class="visually-hidden">: {group.title}</span></a></p>
            </div>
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
          </section>
        );
      })}
    </div>
  );
}
