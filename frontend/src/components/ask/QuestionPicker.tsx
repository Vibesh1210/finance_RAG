/**
 * The recorded questions in their groups, with one box that filters them. If nothing recorded fits,
 * it names the nearest questions. It never answers. Without JavaScript the whole list stays readable.
 */
import { useId, useRef, useState } from 'preact/hooks';
import { filterQuestions, nearestQuestions, sameQuestion, type Question, type QuestionGroup } from '../../lib/ask';
import { shortDate } from '../../lib/links';
import { OUTCOMES } from '../../lib/recording';

type Props = {
  groups: QuestionGroup[];
  questions: Question[];
  /** What the box is called. In live mode another box asks the system itself. */
  label?: string;
};

export default function QuestionPicker({ groups, questions, label = 'Your question' }: Props) {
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
    <div class="ask-picker">
      <form class="ask-form js-only" role="search" onSubmit={submit}>
        <label for={id}>{label}</label>
        <div class="ask-line">
          <input id={id} ref={field} type="text" value={typed} autocomplete="off" maxLength={2000} placeholder="For example: Apple revenue" onInput={(event) => setTyped(event.currentTarget.value)} />
          <button type="submit" class="button strong">Find the answer</button>
        </div>
        <p class="ask-count small quiet" role="status">
          {!text ? 'Type a question, or a word such as a company name.' : unknown ? 'This question has no recording.' : `${fitting.length} of ${questions.length} recorded questions fit.`}
          {text && <> <button type="button" class="ask-clear" onClick={clear}>Clear</button></>}
        </p>
      </form>

      {near && (
        <section class="ask-unknown" aria-live="polite">
          <p class="ask-unknown-lead">This copy replays recorded questions. The nearest ones are:</p>
          {!near.shared && <p class="quiet small">None of them shares a word with your question, so here is one from each of the first groups.</p>}
          <ul class="ask-list">{near.questions.map((entry) => <Entry key={entry.id} entry={entry} />)}</ul>
        </section>
      )}

      {!near && groups.map((group) => {
        const entries = fitting.filter((entry) => entry.group === group.id);
        return entries.length > 0 && (
          <section key={group.id} class="ask-group">
            <h2>{group.title}</h2>
            <ul class="ask-list">{entries.map((entry) => <Entry key={entry.id} entry={entry} />)}</ul>
          </section>
        );
      })}
    </div>
  );
}

function Entry({ entry }: { entry: Question }) {
  return (
    <li>
      <a class="ask-entry" href={entry.href}>
        <span class="ask-entry-question">{entry.question}</span>
        <span class="ask-entry-answer"><strong>{OUTCOMES[entry.status].word}.</strong> {entry.answer}</span>
        <span class="ask-entry-side">{entry.teaches}<span class="ask-entry-date mono">as of {shortDate(entry.as_of)}</span></span>
      </a>
    </li>
  );
}
