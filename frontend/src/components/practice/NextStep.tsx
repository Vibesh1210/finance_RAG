/**
 * "What happens next?": the flow has stopped, and the reader chooses the next step from three titles
 * of the same flow. Then the player shows the step, whatever was chosen. It stands in the words of
 * the player; the player owns the present step.
 */
import { useEffect, useRef, useState } from 'preact/hooks';
import { remember } from '../../lib/progress';
import { nextChoices } from '../../lib/redraw';
import type { Scene } from '../../lib/scene';

type Props = { scene: Scene; index: number; onShow: (index: number) => void; onStop: () => void };
type Answer = { title: string; right: boolean };

export default function NextStep({ scene, index, onShow, onStop }: Props) {
  const { steps } = scene;
  const last = index === steps.length - 1;
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [seed, setSeed] = useState(() => Math.floor(Math.random() * 1000));
  const head = useRef<HTMLParagraphElement>(null);
  const before = answers.at(-1);
  const missed = answers.filter((answer) => !answer.right);

  // The three buttons have new words after each answer, so the focus goes back to the question.
  useEffect(() => { if (answers.length) head.current?.focus({ preventScroll: true }); }, [index, seed]);

  const answer = (choice: string) => {
    const title = steps[index + 1]!.title;
    const all = [...answers, { title, right: choice === title }];
    setAnswers(all);
    if (index + 1 === steps.length - 1) remember('next', scene.id, { right: all.filter((entry) => entry.right).length, of: all.length });
    onShow(index + 1);
  };
  const again = () => { setAnswers([]); setSeed(seed + 1); onShow(0); };

  return (
    <div class="next-step">
      {before && (
        <p class="next-said small">
          <strong>{before.right ? 'Yes.' : 'Not that one.'}</strong> “{before.title}” came next.
        </p>
      )}
      {last ? (
        <>
          <p class="next-ask" tabIndex={-1} ref={head}>That was the last step.</p>
          {answers.length > 0 && (
            <p class="small">
              {missed.length === 0 ? 'You knew every step.' : <>You knew {answers.length - missed.length} of {answers.length}. Look again at: {missed.map((entry) => entry.title).join('; ')}.</>}
            </p>
          )}
          <div class="redraw-actions">
            <button type="button" class="button strong" onClick={again}>Once more</button>
            <button type="button" class="button" onClick={onStop}>Finish</button>
          </div>
        </>
      ) : (
        <>
          <div class="next-head">
            <p class="next-ask" tabIndex={-1} ref={head}>What happens next?</p>
            <button type="button" class="next-stop" onClick={onStop}>Stop asking</button>
          </div>
          <div class="next-choices" role="group" aria-label="What happens next?">
            {nextChoices(steps, index, seed).map((title, i) => <button key={i} type="button" onClick={() => answer(title)}>{title}</button>)}
          </div>
        </>
      )}
    </div>
  );
}
