/**
 * The recorded questions, one kind at a time, with one box that searches all of them. If nothing recorded
 * fits, it names the nearest questions. It never answers. scripts/tabs.ts makes tabs of the kinds; without
 * JavaScript the whole list stays readable. The start of an answer stands in the cell note of its row.
 */
import { useId, useRef, useState } from 'preact/hooks';
import { filterQuestions, nearestQuestions, sameQuestion, type Question, type QuestionGroup } from '../../lib/ask';
import { longDate, shortDate } from '../../lib/links';
import { OUTCOMES, type Outcome } from '../../lib/recording';
import Note from '../Note';

type Props = {
  groups: QuestionGroup[];
  questions: Question[];
  /** The as-of date of most questions. The page names it once, and a row only if it has another one. */
  usual: string;
  /** What the box is called. In live mode another box asks the system itself. */
  label?: string;
};

export default function QuestionPicker({ groups, questions, usual, label = 'Your question' }: Props) {
  const [typed, setTyped] = useState('');
  /** The question for which the reader pressed the button, and which is not recorded. */
  const [asked, setAsked] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  const id = useId();

  const text = typed.trim();
  const fitting = text ? filterQuestions(text, questions) : questions;
  const unknown = text !== '' && (asked === text || fitting.length === 0);
  const near = unknown ? nearestQuestions(text, questions) : null;

  const submit = (event: Event) => {
    event.preventDefault();
    if (!text) return field.current?.focus();
    const known = sameQuestion(text, questions);
    if (known) window.location.assign(known.href);
    else setAsked(text);
  };
  const clear = () => {
    setTyped('');
    setAsked(null);
    field.current?.focus();
  };

  return (
    <div class={`ask-picker${text ? ' searching' : ''}`}>
      <form class="ask-form js-only" role="search" onSubmit={submit}>
        <label for={id}>{label}</label>
        <div class="ask-line">
          <input id={id} ref={field} type="text" value={typed} autocomplete="off" maxLength={2000} placeholder="For example: Apple revenue" onInput={(event) => setTyped(event.currentTarget.value)} />
          <button type="submit" class="button strong">Find the answer</button>
        </div>
        <p class="ask-count small quiet" role="status">
          {text && <>{unknown ? 'This question has no recording.' : `${fitting.length} of ${questions.length} recorded questions fit.`} <button type="button" class="ask-clear" onClick={clear}>Clear</button></>}
        </p>
      </form>

      {near && (
        <section class="ask-unknown" aria-live="polite">
          <p class="ask-unknown-lead">This copy replays recorded questions. The nearest ones are:</p>
          {!near.shared && <p class="quiet small">None of them shares a word with your question, so here is one from each of the first groups.</p>}
          <List entries={near.questions} usual={usual} />
        </section>
      )}

      <nav class="tabs" aria-label="Kinds of questions" data-tabs>
        {groups.map((group) => <a key={group.id} href={`#${group.id}`} id={`tab-${group.id}`}>{group.title}</a>)}
      </nav>
      {/* Each part stays on the page, also without a fitting question, because the tabs lead to it. */}
      {groups.map((group, i) => {
        const entries = near ? [] : fitting.filter((entry) => entry.group === group.id);
        return (
          <section key={group.id} class="ask-group tab-panel" id={group.id} data-open={i === 0 ? '' : undefined} hidden={!entries.length}>
            <h2>{group.title}</h2>
            <List entries={entries} usual={usual} />
          </section>
        );
      })}
    </div>
  );
}

/** A question that was asked several times stands once, beside all its replies, as a merged cell does. */
function List({ entries, usual }: { entries: Question[]; usual: string }) {
  return (
    <ul class="ask-list">
      {entries.map((entry, i) => {
        const again = entries[i - 1]?.question === entry.question;
        return (
          <li key={entry.id} class={`noted${again ? ' again' : ''}`} style={`--row: --row-${entry.id}; anchor-name: --row-${entry.id}`}>
            <a class="ask-entry" href={entry.href}>
              <span class="ask-entry-question"><span class={again ? 'visually-hidden' : undefined}>{entry.question}</span></span>
              <span class="ask-entry-outcome"><OutcomeMark of={entry.status} />{OUTCOMES[entry.status].word}</span>
              <span class="ask-entry-shows">{entry.teaches}{entry.as_of !== usual && <> <span class="stamp">as of {shortDate(entry.as_of)}</span></>}</span>
            </a>
            <Note id={`reply-${entry.id}`} press="corner" title={`${OUTCOMES[entry.status].word}, as of ${longDate(entry.as_of)}`} about={`the reply to: ${entry.question}`}>
              {entry.answer || 'The reply begins with a long sentence. Open it to read the whole one.'}
            </Note>
          </li>
        );
      })}
    </ul>
  );
}

/** Full: an answer. Empty: none. With a sign: a question back, or a refusal. */
function OutcomeMark({ of }: { of: Outcome }) {
  return (
    <svg class="outcome-mark" data-outcome={of} width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <rect x="1" y="1" width="14" height="14" rx="1.5" />
      {of === 'refused' && <path d="M5 5l6 6M11 5l-6 6" />}
      {of === 'clarify' && <path d="M5.9 6.2a2.1 2.1 0 1 1 3 1.9c-.6.3-.9.6-.9 1.3M8 11.4v.4" />}
    </svg>
  );
}
