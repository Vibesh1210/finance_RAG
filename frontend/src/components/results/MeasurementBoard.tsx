/**
 * "Did a change help?" as one picture: a row for each change, a square for each question. The squares
 * of a row are sorted into lost, tied and won, so the row leans to the side that has more. Colour
 * appears only where a change passes the test for luck. It opens on a score where that happens. Without
 * JavaScript that score is shown, and the tables hold the rest.
 */
import { useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { TargetedKeyboardEvent } from 'preact';
import { answerInWords, beside, counts, finding, firstScore, luckPercent, passes, placeInWords, stageName, type BoardRow, type Compared, type Group } from '../../lib/results';
import { scoreText } from '../../lib/scores';
import { NoteBody, NoteButton } from '../Note';
import { Mark, type Kind } from './marks';

type Props = { groups: Group[] };
type Cell = { row: string; question: string };

const kindOf = (row: BoardRow, comparison?: Compared): Kind =>
  (!row.parent ? 'base' : !passes(comparison) ? 'noise' : comparison!.better.length > comparison!.worse.length ? 'better' : 'worse');
const VERDICT: Record<Kind, string> = { base: 'The baseline', noise: 'Could be luck', better: 'Better', worse: 'Worse' };

export default function MeasurementBoard({ groups }: Props) {
  const [groupId, setGroupId] = useState(groups[0]?.id);
  const [wanted, setWanted] = useState<string>();
  const group = groups.find((entry) => entry.id === groupId);
  if (!group) return <p class="lead">Search has not been measured yet.</p>;
  const score = wanted && group.scores.includes(wanted) ? wanted : firstScore(group);
  const winsOn = (key: string) => group.rows.some((row) => passes(row.comparisons[key]));
  const winners = group.rows.filter((row) => group.scores.some((key) => passes(row.comparisons[key]))).length;
  return (
    <div class="board" data-story>
      <p class="board-answer">
        {answerInWords(group)}{' '}
        <NoteButton id="note-again" class="term change-again">{winners ? `${winners === 1 ? 'It has' : 'They have'} to win again on other questions.` : 'That does not mean “no effect”.'}</NoteButton>
        <NoteBody id="note-again">{winners > 0 && 'With this many comparisons, one can pass by luck alone. '}“Could be luck” does not mean “no effect”: these questions cannot show one.</NoteBody>
      </p>
      {groups.length > 1 && (
        <div class="board-choice" role="group" aria-label="Question set">
          {groups.map((entry) => <button type="button" class="choice" key={entry.id} aria-pressed={entry.id === group.id} onClick={() => setGroupId(entry.id)}>{entry.label}</button>)}
        </div>
      )}
      <div class="board-choice js-only" role="group" aria-label="Score">
        {group.scores.map((key) => (
          <button type="button" class="choice" key={key} aria-pressed={key === score} onClick={() => setWanted(key)}>
            {scoreText(key, group.texts).name}{winsOn(key) && <Mark kind="better" />}
          </button>
        ))}
      </div>
      <Changes group={group} score={score} />
      <Waiting group={group} />
    </div>
  );
}

/** The stages of the way of a question as small boxes. The filled one is the one that was changed. */
function Stages({ row, stages }: { row: BoardRow; stages: string[] }) {
  return (
    <svg class="stages" width={stages.length * 11} height="12" aria-hidden="true">
      {stages.map((stage, i) => <rect key={stage} class={stage === row.change?.stage ? 'changed' : undefined} x={i * 11 + 1} y="1.5" width="8" height="9" />)}
    </svg>
  );
}

function Changes({ group, score }: { group: Group; score: string }) {
  const { name, says } = scoreText(score, group.texts);
  const rows = group.rows.filter((row) => row.state === 'here');
  const compared = rows.filter((row) => row.comparisons[score]);
  const [cell, setCell] = useState<Cell>();
  const box = useRef<HTMLUListElement>(null);
  useSorting(box, score);

  const result = (row: BoardRow, id: string) => {
    const { better, worse } = row.comparisons[score]!;
    return better.includes(id) ? 'won' : worse.includes(id) ? 'lost' : 'tied';
  };
  const ORDER = ['lost', 'tied', 'won'];
  const sorted = (row: BoardRow) => group.questions.map(({ id }) => ({ id, how: result(row, id) })).sort((a, b) => ORDER.indexOf(a.how) - ORDER.indexOf(b.how));
  const chosen = compared.find((row) => row.name === cell?.row);
  const asked = chosen && group.questions.find((question) => question.id === cell!.question);
  /** The one square that the tab key reaches. The arrow keys lead to the others. */
  const stop = asked ? cell! : { row: compared[0]?.name, question: compared[0] && sorted(compared[0]).at(-1)?.id };
  const move = (event: TargetedKeyboardEvent<HTMLElement>) => {
    const [across, down] = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[event.key] ?? [0, 0];
    if ((!across && !down) || !(event.target as HTMLElement).dataset.cell) return;
    event.preventDefault();
    const from = compared.findIndex((entry) => entry.name === stop.row);
    const row = compared[from + down!];
    const line = row && sorted(row);
    const question = down ? stop.question : line?.[line.findIndex((entry) => entry.id === stop.question) + across!]?.id;
    if (!row || !question) return;
    setCell({ row: row.name, question });
    event.currentTarget.querySelector<HTMLElement>(`[data-cell="${row.name} ${question}"]`)?.focus();
  };
  const place = chosen?.places[cell!.question];
  const provisional = rows.some((row) => row.provisional);

  return (
    <figure class="chart changes" data-chart="scores">
      <figcaption>
        <h3><NoteButton id="note-score" class="term">{name}</NoteButton>: {finding(group, score)}</h3>
        <NoteBody id="note-score" title={name} link={{ href: '#learn', label: 'See the scores on an example' }}>{says}</NoteBody>
        <ul class="legend small" aria-label="Squares">
          <li><i class="square lost" aria-hidden="true">−</i> lost</li>
          <li><i class="square tied" aria-hidden="true" /> tied</li>
          <li><i class="square won" aria-hidden="true">+</i> won</li>
          <li class="quiet">One square, one question. Colour: more than luck.</li>
          <li class="quiet stage-key"><svg class="stages" width="33" height="12" aria-hidden="true"><rect x="1" y="1.5" width="8" height="9" /><rect class="changed" x="12" y="1.5" width="8" height="9" /><rect x="23" y="1.5" width="8" height="9" /></svg> the changed stage</li>
        </ul>
      </figcaption>
      <ul class="change-rows" ref={box} onKeyDown={move} aria-label="Changes. Move between the questions with the arrow keys">
        {rows.map((row) => {
          const comparison = row.comparisons[score];
          const kind = kindOf(row, comparison);
          return (
            <li class={`change-row ${kind}`} key={row.name} data-configuration={row.name}>
              <div class="change-name">
                {row.change && <Stages row={row} stages={group.stages} />}
                <p><NoteButton id={`change-${row.name}`} class="term">{row.plain}</NoteButton></p>
                {row.older && <p class="small"><NoteButton id={`older-${row.name}`} class="term quiet">older measurement</NoteButton></p>}
              </div>
              {comparison
                ? (
                  <div class="squares" role="group" aria-label={`${row.plain}, question by question`}>
                    {sorted(row).map(({ id, how }) => (
                      <button
                        type="button" key={id} class={`square ${how}${asked?.id === id ? ' same' : ''}`} data-cell={`${row.name} ${id}`}
                        tabIndex={stop.row === row.name && stop.question === id ? 0 : -1} aria-label={`${id}, ${row.name}: ${how}`}
                        onFocus={() => setCell({ row: row.name, question: id })} onMouseEnter={() => setCell({ row: row.name, question: id })} onClick={() => setCell({ row: row.name, question: id })}
                      >{how !== 'tied' && <span aria-hidden="true">{how === 'won' ? '+' : '−'}</span>}</button>
                    ))}
                  </div>
                )
                : <p class="change-none quiet small">{row.parent ? 'Not compared question by question' : 'The baseline'}</p>}
              {comparison && (
                <div class="change-verdict">
                  <Mark kind={kind} />
                  <NoteButton id={`verdict-${row.name}`} class="term">{comparison.better.length + comparison.worse.length === 0 ? 'No difference' : VERDICT[kind]}</NoteButton>
                  {row.otherPartner && <span class="change-against small quiet">against “{row.partner}”</span>}
                </div>
              )}
              <p class="change-value"><strong>{row.scores[score]?.display ?? 'Not taken'}</strong> {row.scores[score] && <span class="quiet small">{beside(row.provisional, row.scores[score]!.n)}</span>}</p>
            </li>
          );
        })}
      </ul>
      <p class="change-detail" aria-live="polite">
        {asked
          ? <><strong>{asked.id}, {result(chosen!, asked.id)} for “{chosen!.plain}”.</strong> {asked.question}{place && <span class="change-place">First right filing section: {placeInWords(place)}.</span>} <span class="quiet">Kind: {asked.group.replaceAll('_', ' ')}.{provisional && ' Provisional.'}</span></>
          : <span class="quiet"><span class="by-pointer">Point at</span><span class="by-touch">Tap</span> a square to read it.</span>}
      </p>
      <Notes group={group} score={score} />
    </figure>
  );
}

/** What each change is, and the figures that its verdict rests on. The notes stand together, so that "Show notes" lays them out below the picture. */
function Notes({ group, score }: { group: Group; score: string }) {
  const rows = group.rows.filter((row) => row.state === 'here');
  return (
    <div class="picture-notes">
      {rows.map((row) => (
        <NoteBody key={row.name} id={`change-${row.name}`} title={row.name} link={{ href: '#switchboard', label: 'See all stages' }}>
          {row.purpose}{row.change && ` ${stageName(row.change.stage)}: ${row.change.to}, not ${row.change.from}.`}
        </NoteBody>
      ))}
      {rows.filter((row) => row.older).map((row) => <NoteBody key={`older ${row.name}`} id={`older-${row.name}`} title={`${row.name}: older`}>{row.older}</NoteBody>)}
      {rows.map((row) => {
        const comparison = row.comparisons[score];
        const own = row.scores[score];
        const parentRow = group.rows.find((entry) => entry.name === row.parent);
        const parent = parentRow?.scores[score];
        if (!comparison || !own) return null;
        const { better, worse, same, verdict, chance } = comparison;
        return (
          <NoteBody key={`verdict ${row.name}`} id={`verdict-${row.name}`} title={`${row.name}: ${better.length} won, ${worse.length} lost, ${same} tied`} link={{ href: '#luck', label: 'Try the test for luck' }}>
            {scoreText(score, group.texts).name}: {+own.value!.toFixed(4)}, {beside(row.provisional, own.n)}.{' '}
            {parent && <>Compared with “{row.partner}” ({row.parent}): {+parent.value!.toFixed(4)}. </>}
            Verdict: {verdict}{better.length + worse.length > 0 && <>, by luck alone {luckPercent(chance)}</>}.
            {row.errors > 0 && <> {counts(row.errors)} ended in an error and counts as zero.</>}
          </NoteBody>
        );
      })}
    </div>
  );
}

/** Dashed boxes for what has no row in the picture: not measured yet, or measured with other questions. */
function Waiting({ group }: { group: Group }) {
  const none = group.rows.filter((row) => row.state === 'none');
  const elsewhere = group.rows.filter((row) => row.state === 'elsewhere');
  return (
    <div class="waiting">
      {none.length > 0 && (
        <div>
          <h3>Not measured yet</h3>
          <ul>
            {none.map((row) => (
              <li class="hatch noted" key={row.name} data-configuration={row.name}>
                <span>{row.plain}</span>
                <NoteButton id={`change-${row.name}`}><span class="visually-hidden">Note: {row.plain}</span></NoteButton>
              </li>
            ))}
          </ul>
          <div class="picture-notes">
            {none.map((row) => <NoteBody key={row.name} id={`change-${row.name}`} title={row.name}>{row.purpose} Not measured yet. Needs: {row.needs}.</NoteBody>)}
          </div>
        </div>
      )}
      {elsewhere.length > 0 && (
        <div>
          <h3>Measured with <a href="#whole-answers">whole answers</a></h3>
          <ul>{elsewhere.map((row) => <li class="elsewhere" key={row.name} data-configuration={row.name}>{row.plain}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

/** When another score is chosen, each square glides from its old place to its new one: what moved is what changed. */
function useSorting(box: { current: HTMLElement | null }, score: string) {
  const before = useRef(new Map<string, [number, number]>());
  useLayoutEffect(() => {
    if (!box.current) return;
    const origin = box.current.getBoundingClientRect();
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const now = new Map<string, [number, number]>();
    for (const square of box.current.querySelectorAll<HTMLElement>('[data-cell]')) {
      const { left, top } = square.getBoundingClientRect();
      const at: [number, number] = [left - origin.left, top - origin.top];
      const old = before.current.get(square.dataset.cell!);
      now.set(square.dataset.cell!, at);
      if (still || !old || Math.hypot(old[0] - at[0], old[1] - at[1]) < 1) continue;
      square.animate([{ translate: `${old[0] - at[0]}px ${old[1] - at[1]}px` }, { translate: '0 0' }], { duration: 520, easing: 'cubic-bezier(0.3, 0, 0.1, 1)' });
    }
    before.current = now;
  }, [score]);
}
