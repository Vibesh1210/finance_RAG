/** A toy to get a feeling for the sign test. It is the only place where the browser calculates. */
import { useState } from 'preact/hooks';
import { outOfHundred, signTest } from '../../lib/sign-test';

type Split = { won: number; lost: number };
type Props = {
  /** The most questions that can differ. */
  questions: number;
  /** Splits to try. `from` names the real row, if there is one. */
  splits: (Split & { from?: string })[];
  /** For example "5 percent". */
  limit: string;
};
const LIMIT = 0.05;

export default function SignTest({ questions, splits, limit }: Props) {
  const [{ won, lost }, setSplit] = useState<Split>(splits[0] ?? { won: 0, lost: 0 });
  const { tosses, chance } = signTest(won, lost);
  const highest = Math.max(...tosses.map((toss) => toss.chance));
  const even = won + lost === 0;
  const counts = chance < LIMIT;
  const change = (which: keyof Split) => (event: Event) => {
    const value = Number((event.target as HTMLInputElement).value);
    const other = which === 'won' ? lost : won;
    const rest = Math.min(other, questions - value);
    setSplit(which === 'won' ? { won: value, lost: rest } : { won: rest, lost: value });
  };
  return (
    <div class="toy" data-story>
      <div class="toy-controls js-only">
        {([['won', won], ['lost', lost]] as const).map(([which, value]) => (
          <label key={which}>
            <span>Questions {which}: <strong>{value}</strong></span>
            <input type="range" min={0} max={questions} value={value} onInput={change(which)} />
          </label>
        ))}
        <div class="toy-splits" role="group" aria-label="Splits to try">
          {splits.map((split) => (
            <button type="button" class="choice" key={`${split.won} ${split.lost}`} aria-pressed={split.won === won && split.lost === lost} onClick={() => setSplit(split)}>
              {split.won} to {split.lost}{split.from && <span class="small"> {split.from}</span>}
            </button>
          ))}
        </div>
      </div>
      <figure class="chart" data-chart="sign-test">
        <figcaption aria-live="polite">
          <h3>{even ? 'No question differs, so there is nothing to test' : `${won} won and ${lost} lost: luck alone does this in ${outOfHundred(chance)}`}</h3>
          <p>{counts ? `That is below the limit of ${limit}. It counts as a difference.` : `That is not below the limit of ${limit}. It is within noise.`}</p>
        </figcaption>
        <svg class="toss-svg" width="100%" height="150" aria-hidden="true">
          {tosses.map((toss) => {
            const step = 100 / tosses.length;
            const height = Math.max(1.5, (toss.chance / highest) * 140);
            return <rect key={toss.won} class={toss.uneven ? 'uneven' : 'usual'} x={`${(toss.won + 0.08) * step}%`} width={`${step * 0.84}%`} y={150 - height} height={height} />;
          })}
        </svg>
        <div class="toss-axis small" aria-hidden="true" style={{ '--n': tosses.length }}>
          <span class={`here-mark${won > lost ? ' to-left' : ''}`} style={{ '--k': won }}>▲<b>{won} won</b></span>
        </div>
        <p class="toss-ends small quiet"><span>0 won</span><span>questions won, if each of the {won + lost} were a coin toss</span><span>{won + lost} won</span></p>
        <p class="small quiet">Filled bars: results at least as uneven as {won} to {lost}, on either side. Together they are the chance named above.</p>
        <details class="small">
          <summary>The bars as a table</summary>
          <table class="plain-table">
            <thead><tr><th scope="col">Won</th><th scope="col">How often by luck</th><th scope="col">At least this uneven</th></tr></thead>
            <tbody>{tosses.map((toss) => <tr key={toss.won}><td>{toss.won}</td><td>{outOfHundred(toss.chance)}</td><td>{toss.uneven ? 'yes' : 'no'}</td></tr>)}</tbody>
          </table>
        </details>
      </figure>
    </div>
  );
}
