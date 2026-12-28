/**
 * Live mode of the Ask page (plan 5.6): asks the system on the owner's laptop. Every situation of
 * the plan's table has one place here. The reply is shown by the same RecordingView as a recording.
 * It is not part of the public build: `withoutLive` in astro.config.ts puts NoLive in its place.
 */
import { useEffect, useRef, useState } from 'preact/hooks';
import { nearestQuestions, type Question } from '../../../lib/ask';
import { shortDate } from '../../../lib/links';
import { list, type Reply } from '../../../lib/recording';
import { askReplay } from '../../../scenes/ask';
import { RecordingView } from '../../RecordingView';
import MapReplay, { MAP_ANCHOR } from '../MapReplay';
import { ANSWER_LIMIT_MS, askLive, checkHealth, type Asked, type Health, type Result } from './api';
import '../../../styles/live.css';

type Props = {
  questions: Question[];
  configurations: { name: string; plain_name: string }[];
};
type Shown = Exclude<Result, { kind: 'cancelled' }> & { asked: Asked };

/** An exact figure takes far less. So a longer wait means a text question, and its model may be loading. */
const LOADING_AFTER_S = 4;
const ROLES: Record<string, string> = { embedder: 'Embedder', reranker: 'Reranker', llm: 'LLM' };
const today = () => new Date().toLocaleDateString('sv-SE'); // the form YYYY-MM-DD

export default function LiveAsk({ questions, configurations }: Props) {
  const [health, setHealth] = useState<Health | null | 'checking'>('checking');
  const [question, setQuestion] = useState('');
  const [asOf, setAsOf] = useState('');
  const [configuration, setConfiguration] = useState('');
  const [waiting, setWaiting] = useState<number | null>(null);
  const [shown, setShown] = useState<Shown | null>(null);
  const [cancelled, setCancelled] = useState(false);
  /** True once a reply came from the search: then the model that reads text is loaded. */
  const [textReady, setTextReady] = useState(false);
  const cancel = useRef<AbortController | null>(null);
  const result = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);

  const check = async () => {
    setHealth('checking');
    setHealth(await checkHealth());
  };
  useEffect(() => {
    void check();
    return () => cancel.current?.abort();
  }, []);

  useEffect(() => {
    if (waiting === null) return;
    const timer = setTimeout(() => setWaiting(waiting + 1), 1000);
    return () => clearTimeout(timer);
  }, [waiting]);

  useEffect(() => {
    if (!shown) return;
    if (shown.kind === 'invalid') field.current?.focus();
    else result.current?.focus();
  }, [shown]);

  const ask = async (asked: Asked) => {
    cancel.current = new AbortController();
    setShown(null);
    setCancelled(false);
    setWaiting(0);
    const answer = await askLive(asked, cancel.current.signal);
    setWaiting(null);
    if (answer.kind === 'cancelled') {
      setCancelled(true);
      field.current?.focus();
      return;
    }
    if (answer.kind === 'reply' && list(answer.response.trace?.stages).some((stage) => stage.stage === 'search')) setTextReady(true);
    // The list of parts was read when the page opened. After such a reply it may be out of date.
    if (answer.kind === 'missing') void checkHealth().then((found) => found && setHealth(found));
    setShown({ ...answer, asked });
  };

  if (health === 'checking') return <p class="live-state" role="status">Looking for the system on this laptop.</p>;
  if (health === null) {
    return (
      <div class="live-state" role="status">
        <p><strong>The system is not running here. Showing recorded answers.</strong></p>
        <p><button type="button" class="button" onClick={check}>Look again</button></p>
      </div>
    );
  }

  const invalid = shown?.kind === 'invalid' ? shown.detail : null;
  const example = questions[0]?.as_of;
  return (
    <div class="live">
      <form
        class="live-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (waiting === null) void ask({ question, as_of: asOf, ...(configuration && { configuration }) });
        }}
      >
        <p class="live-mode small"><strong>Live.</strong> The system on this laptop answers.</p>
        <div class="live-field live-question">
          <label for="live-question">Your question</label>
          <textarea id="live-question" ref={field} rows={3} required value={question} onInput={(event) => setQuestion(event.currentTarget.value)} aria-invalid={invalid !== null} aria-describedby={invalid !== null ? 'live-invalid' : undefined} />
          {invalid !== null && <p id="live-invalid" class="live-invalid" role="alert">The system did not take this question: {invalid}</p>}
        </div>
        <div class="live-field">
          <label for="live-as-of">As of</label>
          <input id="live-as-of" type="date" required value={asOf} onInput={(event) => setAsOf(event.currentTarget.value)} aria-describedby="live-as-of-help" />
          <p id="live-as-of-help" class="small quiet">
            Only what was public on this day counts.{' '}
            <button type="button" class="ask-clear" onClick={() => setAsOf(today())}>Today</button>
            {example && <> or <button type="button" class="ask-clear" onClick={() => setAsOf(example)}>{shortDate(example)}, as in the recordings</button></>}
          </p>
        </div>
        <div class="live-field">
          <label for="live-configuration">Configuration</label>
          <select id="live-configuration" value={configuration} onChange={(event) => setConfiguration(event.currentTarget.value)}>
            <option value="">What the system is set to</option>
            {configurations.map(({ name, plain_name }) => <option key={name} value={name}>{plain_name} ({name})</option>)}
          </select>
          <p class="small quiet">Which version of each stage is on.</p>
        </div>
        {/* Two buttons with their own keys: one that changed from Cancel to Ask during a press would send the question again. */}
        <p class="live-send">
          {waiting === null
            ? <button key="ask" type="submit" class="button strong">Ask the system</button>
            : <button key="cancel" type="button" class="button" onClick={() => cancel.current?.abort()}>Cancel</button>}
        </p>
      </form>

      <Parts health={health} />

      {waiting !== null && (
        <div class="live-state">
          <p role="status">{waiting >= LOADING_AFTER_S && !textReady ? 'The model that reads text is loading. This can take a minute.' : 'The system is working on it.'}</p>
          <p class="mono quiet" aria-hidden="true">{waiting} s of at most {ANSWER_LIMIT_MS / 1000} s</p>
        </div>
      )}
      {cancelled && <p class="live-state" role="status">Cancelled. Nothing is shown for this question.</p>}

      <div ref={result} tabIndex={-1} class="live-result">
        {shown && shown.kind !== 'invalid' && <Outcome shown={shown} questions={questions} retry={() => ask(shown.asked)} />}
      </div>
    </div>
  );
}

/** What the health check says about the database and the models, one line each. */
function Parts({ health }: { health: Health }) {
  const parts = [
    { name: 'Database', ok: health.database, detail: health.database ? '' : 'cannot be reached' },
    ...health.models.map((model) => ({ name: `${ROLES[model.role] ?? model.role} ${model.name}`, ok: model.ok, detail: model.detail })),
  ];
  return (
    <ul class="live-parts small" aria-label="Parts of the running system">
      {parts.map((part) => (
        <li key={part.name} data-ok={part.ok}>
          <strong>{part.ok ? 'Ready' : 'Missing'}</strong> {part.name}{part.detail && `, ${part.detail}`}
        </li>
      ))}
    </ul>
  );
}

function Outcome({ shown, questions, retry }: { shown: Exclude<Shown, { kind: 'invalid' }>; questions: Question[]; retry: () => void }) {
  if (shown.kind === 'reply') {
    const { response, asked } = shown;
    const used = response.trace?.configuration as { name?: string } | undefined;
    const reply: Reply = { request: { question: asked.question, as_of: asked.as_of, configuration: used?.name ?? asked.configuration ?? 'not named' }, response };
    const replay = askReplay(reply);
    return (
      <>
        <RecordingView reply={reply} actions={replay && <a class="button" href={`#${MAP_ANCHOR}`}>Play this on the map</a>} />
        {replay && (
          <section id={MAP_ANCHOR} class="ask-map">
            <h2>The way of this question</h2>
            <MapReplay key={response.trace_id} replay={replay} recording="A live reply. The playback is slowed down." />
          </section>
        )}
      </>
    );
  }
  const near = nearestQuestions(shown.asked.question, questions, 1).questions[0];
  return (
    <div class="live-state" role="alert">
      {shown.kind === 'timeout' && <p><strong>No answer after {ANSWER_LIMIT_MS / 1000} seconds.</strong></p>}
      {shown.kind === 'missing' && <><p><strong>A part of the system is missing.</strong></p><p>The system says: {shown.detail}</p></>}
      {shown.kind === 'broken' && <><p><strong>The system gave no reply that can be shown.</strong></p>{shown.detail && <p>The system says: {shown.detail}</p>}</>}
      <p><button type="button" class="button" onClick={retry}>Ask again</button></p>
      {near && <p>The nearest recorded question: <a href={near.href}>{near.question}</a></p>}
    </div>
  );
}
