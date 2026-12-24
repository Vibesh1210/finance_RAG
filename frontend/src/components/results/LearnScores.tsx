/** The worked example: one made-up search result, and what each score sees in it. */
import { useState } from 'preact/hooks';
import type { WorkedExample } from '../../lib/made-up';
import { scoreText, type ScoreTexts } from '../../lib/scores';

export default function LearnScores({ example, texts }: { example: WorkedExample; texts: ScoreTexts }) {
  const [active, setActive] = useState(example.scores[0]!.score);
  const now = example.scores.find((entry) => entry.score === active)!;
  const { name, of, says } = scoreText(active, texts);
  return (
    <div class="learn" data-story data-made-up>
      <figure class="chart" data-chart="worked-example">
        <figcaption>
          <h3>One question, ten chunks found: {name} counts {of}</h3>
          <p class="learn-says">{says}</p>
          <p class="quiet small"><strong class="made-up">Made-up figures</strong> The key names two right sections, {example.key.join(' and ')}. Each holds one answering sentence.</p>
        </figcaption>
        <ol class="places">
          {example.positions.map(({ position, section, sentence }) => (
            <li key={position} class={`${position > now.looks_at ? 'outside' : ''}${now.counts.includes(position) ? ' counted' : ''}${section ? ' right' : ''}`}>
              <span class="place-number small">{position}</span>
              <span class="place-section">{section ?? '·'}</span>
              <span class="place-sentence small">{sentence ? '“…”' : ''}</span>
              <span class="visually-hidden">{section ? `From section ${section}${sentence ? ', holds the sentence' : ', without the sentence'}` : 'Another section'}</span>
            </li>
          ))}
        </ol>
        <p class="legend small"><span>A: chunk from a right section</span><span>“…”: the answering sentence is in it</span><span>·: another section</span></p>
      </figure>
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
    </div>
  );
}
