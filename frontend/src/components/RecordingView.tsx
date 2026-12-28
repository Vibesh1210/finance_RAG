/**
 * Shows one reply of the system: question, outcome, answer, sources, passages and trace.
 * Used for recordings and for live replies: those have no `filings` and no `passages`, so the
 * filing number and the text of the reply are all that is shown, and a line says so.
 * It holds no state and uses <details>, so it works without JavaScript as well as in an island.
 */
import type { ComponentChildren } from 'preact';
import { longDate, shortDate } from '../lib/links';
import {
  formInWords, halvesOf, laneOf, OUTCOMES, passagesHandedOn, passagesOf, readAnswer, readCitation, reasonInWords, timeInWords, traceRows,
  type Answer, type Outcome, type Reply, type TraceRow, type UsedPassage,
} from '../lib/recording';

type Props = {
  reply: Reply;
  /** Where the raw record is, for example page('/recordings/aapl-q3.json'). Without it the trace is shown in a fold-out. */
  raw?: string;
  /** The level of the question's heading. */
  level?: 1 | 2 | 3;
  /** What can be done with this reply. Stands below the question. */
  actions?: ComponentChildren;
};

const ICONS: Record<Outcome, string> = {
  answered: 'M4 10.5l4 4 8-9',
  abstained: 'M4 10h12',
  clarify: 'M6.8 7.4a3.2 3.2 0 1 1 4.6 2.9c-1 .5-1.4 1.1-1.4 2.2M10 15.6v.2',
  refused: 'M4.8 4.8l10.4 10.4M10 2.8a7.2 7.2 0 1 0 0 14.4 7.2 7.2 0 0 0 0-14.4z',
};
const SHORT = 320;

export function RecordingView({ reply, raw, level = 2, actions }: Props) {
  const { request, response, filings = {} } = reply;
  const Question = `h${level}` as 'h1' | 'h2' | 'h3';
  const Part = `h${level + 1}` as 'h2' | 'h3' | 'h4';
  const anchor = reply.id ?? 'reply';
  const lane = laneOf(response.route);
  const outcome = OUTCOMES[response.status];
  const answer = readAnswer(response);
  const passages = passagesOf(reply);
  // Passages that the answer already quotes are not listed twice.
  const codeVersion = reply.code_version ?? response.trace?.code_version;
  const others = passages.filter((passage) => !answer.quoted.some((quote) => quote.text.trim() === passage.text.trim()));
  const cited = others.filter((passage) => passage.cited);
  const uncited = others.filter((passage) => !passage.cited);
  const { rows, total } = traceRows(reply);
  const longest = Math.max(1, ...rows.map((row) => row.ms ?? 0));
  const passageFigure = (passage: UsedPassage) => (
    <figure key={passage.key} class="reply-passage">
      <figcaption class="small"><strong>{passage.section}</strong>, {filings[passage.accession]?.form ?? 'filing'} {passage.accession}{passage.cited && ', cited'}</figcaption>
      <Quote text={passage.text} />
    </figure>
  );

  return (
    <article class="reply" data-lane={lane?.lane} data-outcome={response.status} data-story>
      <header class="reply-head">
        <p class="reply-mode small">
          <strong>{reply.recorded_at ? `Recorded on ${longDate(reply.recorded_at)}` : 'Live'}</strong>
          {codeVersion ? `, code ${String(codeVersion)}` : ''}
        </p>
        <Question id={anchor} class="reply-question">{request.question}</Question>
        <p class="reply-facts">
          <span>Asked as of <span class="stamp">{shortDate(request.as_of)}</span></span>
          <span>{lane ? <><span class={`lane-letter ${lane.lane}`} aria-hidden="true">{lane.lane[0]!.toUpperCase()}</span> {lane.name}</> : 'Ended at the router'}</span>
          {total !== null && <span>{timeInWords(total)}</span>}
        </p>
        {reply.label && <p class="reply-label">{reply.label}</p>}
        {actions && <p class="reply-actions">{actions}</p>}
      </header>

      <div class="reply-result">
        <p class="reply-outcome">
          <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d={ICONS[response.status]} fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" /></svg>
          <strong>{outcome.word}</strong> <span class="quiet">{outcome.meaning}</span>
        </p>
        <AnswerText answer={answer} anchor={anchor} />
        {reasonInWords(response).map((reason) => <p key={reason} class="reply-reason">{reason}</p>)}
        {answer.disclaimer && <p class="quiet small">Sourced information for decision support, not investment advice.</p>}
      </div>

      {response.citations.length > 0 && (
        <section>
          <Part>Sources</Part>
          <ol class="reply-sources">
            {response.citations.map(readCitation).map((citation, i) => {
              const filing = filings[citation.accession];
              return (
                <li key={citation.raw} id={`${anchor}-source-${i + 1}`}>
                  <p><strong>{filing ? `${filing.company}, ${formInWords(filing.form)}` : 'Filing'}</strong>{citation.place && `, ${citation.place}`}</p>
                  <p class="reply-source-line">
                    {filing && <span>Public since <span class="stamp">{shortDate(filing.public_at)}</span></span>}
                    {citation.accession && <span class="mono">{citation.accession}</span>}
                    {filing && <a href={filing.url} aria-label={`Open filing ${citation.accession} at sec.gov`}>Open at sec.gov</a>}
                  </p>
                </li>
              );
            })}
          </ol>
        </section>
      )}

      {others.length > 0 && (
        <section>
          <Part>Passages</Part>
          <p class="quiet small">{answer.quoted.length ? 'The best passages stand in the answer. These were found too.' : 'The LLM received these pieces of the filings. The cited ones come first.'}</p>
          {cited.map(passageFigure)}
          {uncited.length > 0 && (
            <details>
              <summary>{answer.quoted.length ? 'Found, not shown in the answer' : 'Received, not cited'} ({uncited.length})</summary>
              {uncited.map(passageFigure)}
            </details>
          )}
        </section>
      )}
      {!reply.passages && passagesHandedOn(response).length > 0 && (
        <p class="reply-missing">The texts of the passages are not included in a live reply. The sources above are shown as the system names them.</p>
      )}

      {rows.length > 0 && (
        <section class="reply-trace">
          <Part>What happened, step by step</Part>
          <p class="quiet small">This is the trace, the record of every step. Open a step to see what went in and what came out.</p>
          <ol>{rows.map((row, i) => <li key={i} class={row.skipped ? 'skipped' : undefined}><TraceStep row={row} longest={longest} /></li>)}</ol>
          {total !== null && <p class="trace-total"><strong>All together</strong> <span class="mono">{timeInWords(total)}</span></p>}
        </section>
      )}

      <footer class="reply-foot quiet small">
        <p>
          {`Configuration "${request.configuration}"`}
          {reply.recorded_at && (reply.llm ? `, written by ${reply.llm}` : ', no LLM used')}.
          {raw && <> <a href={raw}>Open the raw record</a></>}
        </p>
        {reply.notes?.map((note) => <p key={note}>{note}</p>)}
      </footer>
      {!raw && response.trace && <details><summary>The whole trace as JSON</summary><pre class="mono reply-raw" tabIndex={0}>{JSON.stringify(response.trace, null, 2)}</pre></details>}
    </article>
  );
}

/** One line of the timeline. It opens to the fields of this step, and then to its JSON. */
function TraceStep({ row, longest }: { row: TraceRow; longest: number }) {
  return (
    <details class="trace-step">
      <summary>
        <span class="trace-name">{row.name}</span>
        <span class="trace-what">{row.what.map((line) => <span key={line}>{line} </span>)}</span>
        <span class="trace-time mono">{row.ms === null ? <span class="visually-hidden">time not recorded by itself</span> : timeInWords(row.ms)}</span>
        <span class="trace-bar" aria-hidden="true"><span style={{ width: `${((row.ms ?? 0) / longest) * 100}%` }} /></span>
      </summary>
      <div class="trace-more">
        {halvesOf(row.raw).map(({ title, fields }) => (
          <div key={title} class="trace-half">
            <p class="small"><strong>{title}</strong></p>
            <dl>{fields.map(({ name, value }) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
          </div>
        ))}
        <details class="trace-json"><summary>JSON of this step</summary><pre class="mono reply-raw" tabIndex={0}>{JSON.stringify(row.raw, null, 2)}</pre></details>
      </div>
    </details>
  );
}

function AnswerText({ answer, anchor }: { answer: Answer; anchor: string }) {
  const reference = (source: number) => <a class="reply-ref" href={`#${anchor}-source-${source + 1}`} aria-label={`Source ${source + 1}`}>{source + 1}</a>;
  const { pieces } = answer;
  /** The full stop or comma after a source mark stays on the line of the mark. */
  const stop = (i: number) => { const piece = pieces[i]; return piece && 'text' in piece ? piece.text.match(/^[.,;:)]+/)?.[0] ?? '' : ''; };
  return (
    <>
      <p class="reply-text">
        {pieces.map((piece, i) => ('text' in piece
          ? <span key={i}>{i > 0 && !('text' in pieces[i - 1]!) ? piece.text.slice(stop(i).length) : piece.text}</span>
          : <span key={i} class="reply-mark">{reference(piece.source)}{stop(i + 1)}</span>))}
      </p>
      {answer.quoted.map((quote, i) => (
        <figure key={i} class="reply-passage">
          <figcaption class="small"><strong>{quote.citation.place}</strong> {quote.source >= 0 && reference(quote.source)}</figcaption>
          <Quote text={quote.text} />
        </figure>
      ))}
    </>
  );
}

/** The start of a passage, and the whole of it on request. */
function Quote({ text }: { text: string }) {
  if (text.length <= SHORT * 1.3) return <blockquote>{text}</blockquote>;
  const cut = text.lastIndexOf(' ', SHORT);
  return (
    <>
      <blockquote>{text.slice(0, cut)} …</blockquote>
      <details class="small"><summary>Read the whole passage</summary><blockquote>{text}</blockquote></details>
    </>
  );
}
