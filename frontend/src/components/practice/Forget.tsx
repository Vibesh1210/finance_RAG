/** What the browser remembers, in one sentence, and the button that deletes it. */
import { useRef, useState } from 'preact/hooks';
import { forget, useProgress } from '../../lib/progress';

export default function Forget() {
  const progress = useProgress();
  const [asked, setAsked] = useState(false);
  const [gone, setGone] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const some = Object.values(progress).some((tool) => Object.keys(tool).length > 0);
  return (
    <div class="forget js-only">
      {asked ? (
        <div class="redraw-actions" role="group" aria-label="Forget my progress?">
          <button type="button" class="button strong" onClick={() => { forget(); setAsked(false); setGone(true); button.current?.focus(); }}>Yes, forget all marks and tries</button>
          <button type="button" class="button" onClick={() => setAsked(false)}>Keep them</button>
        </div>
      ) : (
        <button type="button" class="button" ref={button} aria-disabled={!some} onClick={() => { if (some) { setAsked(true); setGone(false); } }}>Forget my progress</button>
      )}
      <p class="small quiet" role="status">{gone && !some ? 'Your progress is forgotten.' : some ? '' : 'Nothing is remembered yet.'}</p>
    </div>
  );
}
