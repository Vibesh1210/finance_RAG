/**
 * The centre of the Results page: one score at a time as a plot, and below it the same score
 * question by question. Without JavaScript the first score is shown, and the tables hold the rest.
 */
import { useState } from 'preact/hooks';
import type { TargetedKeyboardEvent } from 'preact';
import { beside, counts, finding, luckPercent, passes, placeInWords, type BoardRow, type Group } from '../../lib/results';
import { scoreText } from '../../lib/scores';
import { Axis, Hatch, Strip } from './marks';

type Props = { groups: Group[]; glossary: string };

export default function MeasurementBoard({ groups, glossary }: Props) {
  const [groupId, setGroupId] = useState(groups[0]?.id);
  const [wanted, setWanted] = useState('recall_at_10');
  const group = groups.find((entry) => entry.id === groupId);
  if (!group) return <p class="lead">Search has not been measured yet.</p>;
  const score = group.scores.includes(wanted) ? wanted : group.scores[0]!;
  const { name, says } = scoreText(score, group.texts);
  return (
    <div class="board" data-story>
      {groups.length > 1 && (
        <div class="board-choice" role="group" aria-label="Question set">
          {groups.map((entry) => <button type="button" class="choice" key={entry.id} aria-pressed={entry.id === group.id} onClick={() => setGroupId(entry.id)}>{entry.label}</button>)}
        </div>
      )}
      <div class="board-choice js-only" role="group" aria-label="Score">
        {group.scores.map((key) => <button type="button" class="choice" key={key} aria-pressed={key === score} onClick={() => setWanted(key)}>{scoreText(key, group.texts).name}</button>)}
      </div>
      <p class="board-says"><strong>{name}:</strong> {says} <a href={glossary}>Glossary</a></p>
      <div class="board-main">
        <Plot group={group} score={score} />
        <aside class="board-notes" aria-label="Notes on these scores">
          {group.notes.map((note) => <div key={note.title}><h3>{note.title}</h3><p>{note.text}</p></div>)}
        </aside>
      </div>
      <QuestionStrip group={group} score={score} />
    </div>
  );
}

const outcome = (row: BoardRow, score: string) => {
  const comparison = row.comparisons[score];
  if (!row.parent) return 'The baseline';
  if (!comparison) return `Not compared with ${row.parent}`;
  return `${comparison.better.length} won, ${comparison.worse.length} lost, ${comparison.same} tied against ${row.parent}: ${comparison.verdict}`;
};

function Plot({ group, score }: { group: Group; score: string }) {
  const { name } = scoreText(score, group.texts);
  const provisional = group.rows.some((row) => row.state === 'here' && row.provisional);
  return (
    <figure class="chart plot" data-chart="scores">
      <figcaption>
        <h3>{finding(group, score)}</h3>
        <p class="quiet small">{name} from none to all{provisional && ', provisional'}. The mark is the configuration, the ring is its parent, the line is the change.</p>
        <ul class="legend small" aria-label="Marks">
          <li><Mark kind="base" /> baseline</li>
          <li><Mark kind="noise" /> within noise</li>
          <li><Mark kind="better" /> better</li>
          <li><Mark kind="worse" /> worse</li>
        </ul>
      </figcaption>
      <Axis />
      <ul class="plot-rows">
        {group.rows.map((row) => <PlotRow key={row.name} row={row} group={group} score={score} />)}
      </ul>
      <Axis />
    </figure>
  );
}

const Mark = ({ kind }: { kind: 'base' | 'noise' | 'better' | 'worse' }) => (
  <svg width="16" height="16" viewBox="-8 -8 16 16" aria-hidden="true"><Strip.Shape kind={kind} /></svg>
);

function PlotRow({ row, group, score }: { row: BoardRow; group: Group; score: string }) {
  const own = row.scores[score];
  const parentRow = group.rows.find((entry) => entry.name === row.parent);
  const parent = parentRow?.scores[score];
  const name = <p class="plot-name"><span class="mono">{row.name}</span><span class="quiet small">{row.plain}</span></p>;
  if (row.state === 'none') {
    return <li class="plot-row unmeasured" data-configuration={row.name}>{name}<Hatch>Not measured yet. Needs: {row.needs}</Hatch></li>;
  }
  if (row.state === 'elsewhere' || !own || own.value === null) {
    return <li class="plot-row" data-configuration={row.name}>{name}<p class="plot-elsewhere quiet small">{row.state === 'elsewhere' ? <>Measured with other questions: <a href="#whole-answers">whole answers</a></> : 'This score was not taken for this row'}</p></li>;
  }
  const comparison = row.comparisons[score];
  const kind = !row.parent ? 'base' : !passes(comparison) ? 'noise' : comparison!.better.length > comparison!.worse.length ? 'better' : 'worse';
  const label = beside(row.provisional, own.n);
  const exact = `${scoreText(score, group.texts).name}: ${+own.value.toFixed(4)}`;
  const against = outcome(row, score);
  return (
    <li class="plot-row" data-configuration={row.name}>
      {name}
      <div class="plot-strip">
        <Strip value={own.value} parent={parent?.value ?? undefined} kind={kind} />
        <button type="button" class="plot-target" aria-label={`${row.name}, ${exact}, ${label}. ${against}.`} />
        <p class="plot-tip small" aria-hidden="true" style={{ '--at': `${own.value * 100}%` }}>
          <strong>{exact}</strong>, {label}<br />
          {parent && <>{row.parent}: {+parent.value!.toFixed(4)}, {beside(parentRow!.provisional, parent.n)}<br /></>}
          {against}{comparison && `. By luck alone: ${luckPercent(comparison.chance)}`}
          {row.errors > 0 && <><br />{counts(row.errors)} ended in an error and counts as zero</>}
        </p>
      </div>
      <p class="plot-value"><strong>{own.display}</strong> <span class="quiet">{label}</span></p>
    </li>
  );
}

type Cell = { row: string; question: string };

/** Each square is one question. Arrow keys move between the squares; one tab stop for the whole picture. */
function QuestionStrip({ group, score }: { group: Group; score: string }) {
  const rows = group.rows.filter((row) => row.comparisons[score]);
  const [cell, setCell] = useState<Cell>();
  const { name } = scoreText(score, group.texts);
  if (!rows.length) {
    return (
      <figure class="chart strip" data-chart="questions" id="questions">
        <figcaption><h3>Question by question</h3><p class="quiet small">{name} was not compared question by question. Choose another score.</p></figcaption>
      </figure>
    );
  }
  // Starts on a question that was won, since a tied one shows nothing.
  const first = rows.find((row) => row.comparisons[score]!.better.length) ?? rows[0]!;
  const at = rows.some((row) => row.name === cell?.row) ? cell! : { row: first.name, question: first.comparisons[score]!.better[0] ?? group.questions[0]?.id ?? '' };
  const move = (event: TargetedKeyboardEvent<HTMLElement>) => {
    const [across, down] = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[event.key] ?? [0, 0];
    if (!across && !down) return;
    event.preventDefault();
    const row = rows[rows.findIndex((entry) => entry.name === at.row) + down!];
    const question = group.questions[group.questions.findIndex((entry) => entry.id === at.question) + across!];
    if (!row || !question) return;
    setCell({ row: row.name, question: question.id });
    event.currentTarget.querySelector<HTMLElement>(`[data-cell="${row.name} ${question.id}"]`)?.focus();
  };
  const result = (row: BoardRow, id: string) => {
    const { better, worse } = row.comparisons[score]!;
    return better.includes(id) ? 'won' : worse.includes(id) ? 'lost' : 'tied';
  };
  const asked = group.questions.find((question) => question.id === at.question);
  const shown = rows.find((row) => row.name === at.row)!;
  const place = shown.places[at.question];
  const most = rows.reduce((best, row) => (row.comparisons[score]!.same < best.comparisons[score]!.same ? row : best));
  const title = most.comparisons[score]!.better.length + most.comparisons[score]!.worse.length === 0
    ? `${name}, question by question: nothing changed`
    : `${name}, question by question: ${most.name} moves the most questions`;
  return (
    <figure class="chart strip" data-chart="questions" id="questions">
      <figcaption>
        <h3>{title}</h3>
        <p class="quiet small">Each square is one question, compared with the same question for the parent{rows.some((row) => row.provisional) && '. Provisional'}.</p>
        <ul class="legend small" aria-label="Squares">
          <li><i class="square won" aria-hidden="true">+</i> won</li>
          <li><i class="square lost" aria-hidden="true">−</i> lost</li>
          <li><i class="square tied" aria-hidden="true" /> tied</li>
        </ul>
      </figcaption>
      <div onKeyDown={move} role="group" aria-label="Questions. Move with the arrow keys">
        {rows.map((row) => {
          const comparison = row.comparisons[score]!;
          return (
            <div class="strip-row" key={row.name} data-configuration={row.name}>
              <p class="strip-name"><span class="mono">{row.name}</span><span class="quiet small">against {row.parent}</span></p>
              <div class="squares">
                {group.questions.map(({ id }) => {
                  const how = result(row, id);
                  const here = at.row === row.name && at.question === id;
                  return (
                    <button
                      type="button" key={id} class={`square ${how}`} data-cell={`${row.name} ${id}`} tabIndex={here ? 0 : -1} aria-label={`${id}, ${row.name}: ${how}`}
                      onFocus={() => setCell({ row: row.name, question: id })} onMouseEnter={() => setCell({ row: row.name, question: id })} onClick={() => setCell({ row: row.name, question: id })}
                    >
                      <span>{id.replace(/^\D+/, '')}</span>{how !== 'tied' && <b>{how === 'won' ? '+' : '−'}</b>}
                    </button>
                  );
                })}
              </div>
              <p class="strip-count small"><strong>{comparison.better.length} won, {comparison.worse.length} lost</strong>, {comparison.same} tied<br /><span class="quiet">{comparison.verdict}{comparison.better.length + comparison.worse.length > 0 && `, by luck ${luckPercent(comparison.chance)}`}</span></p>
            </div>
          );
        })}
      </div>
      {asked && (
        <p class="strip-detail" aria-live="polite">
          <strong>{asked.id}: {result(shown, asked.id)} for {shown.name}.</strong> {asked.question}
          {place && <span class="strip-place">First right filing section: {placeInWords(place)}.</span>} <span class="quiet">Kind: {asked.group.replaceAll('_', ' ')}.</span>
        </p>
      )}
    </figure>
  );
}
