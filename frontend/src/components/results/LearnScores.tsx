/**
 * The worked example: one made-up search result, and what each score sees in it. A found chunk is a small
 * page; a page from a right section has the colour of text, and the answering sentence is its thick line.
 */
import { useState } from 'preact/hooks';
import type { WorkedExample } from '../../lib/made-up';
import { scoreText, type ScoreTexts } from '../../lib/scores';
import { NoteBody, NoteButton } from '../Note';

const LINES = [56, 50, 56, 44, 30];
const ANSWER = 2;
/** The lines of a page. */
const Page = ({ sentence }: { sentence: boolean }) => (
  <svg class="page-lines" viewBox="0 0 56 42" aria-hidden="true">
    {LINES.map((length, i) => <path key={i} class={sentence && i === ANSWER ? 'answer' : undefined} d={`M0 ${3 + i * 9}h${length}`} />)}
  </svg>
);

export default function LearnScores({ example, texts }: { example: WorkedExample; texts: ScoreTexts }) {
  const [active, setActive] = useState(example.scores[0]!.score);
  const now = example.scores.find((entry) => entry.score === active)!;
  const { name, says } = scoreText(active, texts);
  /** The first chunk from a right section that does not hold the answer. */
  const trap = example.positions.find(({ section, sentence }) => section && !sentence)?.position;
  return (
    <div class="learn" data-story data-made-up>
      <ul class="workings">
        {example.scores.map((entry) => (
          <li key={entry.score}>
            <button type="button" aria-pressed={entry.score === active} onClick={() => setActive(entry.score)}>
              <span class="working-name">{scoreText(entry.score, texts).name}</span>
              <span class="working-value">{entry.value} <span class="quiet small">made up</span></span>
              <span class="working-text small">{entry.working}</span>
            </button>
          </li>
        ))}
      </ul>
      <figure class="chart" data-chart="worked-example">
        <figcaption>
          <p class="learn-says"><strong>{name}:</strong> {says}</p>
        </figcaption>
        <ol class="places" data-lane="text">
          {example.positions.map(({ position, section, sentence }) => (
            <li key={position} class={`${position === trap ? 'noted ' : ''}${position > now.looks_at ? 'outside' : ''}${now.counts.includes(position) ? ' counted' : ''}${section ? ' right' : ''}`}>
              <span class="place-number small">{position}</span>
              <span class="place-section">{section}</span>
              <Page sentence={sentence} />
              <span class="visually-hidden">{section ? `From section ${section}${sentence ? ', holds the sentence' : ', without the sentence'}` : 'Another section'}</span>
              {position === trap && (
                <NoteButton id="note-trap" lane="text"><span class="visually-hidden">Note: place {position}</span></NoteButton>
              )}
            </li>
          ))}
        </ol>
        <p class="looks small" style={{ '--looks': now.looks_at / example.positions.length }}>Looks at the first {now.looks_at}</p>
        <p class="legend small" data-lane="text">
          <span><strong class="made-up">Made-up figures</strong></span>
          <span><i class="page-right" aria-hidden="true">A</i> from a right section, {example.key.join(' or ')}</span>
          <span><i class="line-answer" aria-hidden="true" /> the sentence with the answer</span>
          <span><i class="page-counted" aria-hidden="true" /> counts</span>
        </p>
        <div class="picture-notes">
          <NoteBody id="note-trap" lane="text" title={`Place ${trap}: right section, wrong chunk`}>It looks like a success, and the answer is not in it. A writer who saw only the first five chunks could not answer.</NoteBody>
        </div>
      </figure>
    </div>
  );
}
