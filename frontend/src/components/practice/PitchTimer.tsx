/**
 * Pitch rehearsal: a timer, the key words of each part, and the full text on request. While the
 * timer runs, the part that should be reached by now is marked. Without JavaScript the texts are shown.
 */
import { useEffect, useRef, useState } from 'preact/hooks';
import type { Pitch } from '../../lib/practice';
import { remember, useProgress } from '../../lib/progress';

/** 75 seconds → 1:15 */
const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
const countOf = (text: string) => text.split(/\s+/).length;

export default function PitchTimer({ pitches }: { pitches: Pitch[] }) {
  /** Only one timer runs at a time. */
  const [running, setRunning] = useState<string | null>(null);
  return <div class="pitches">{pitches.map((pitch) => <One key={pitch.id} pitch={pitch} running={running === pitch.id} setRunning={(on) => setRunning(on ? pitch.id : null)} />)}</div>;
}

function One({ pitch, running, setRunning }: { pitch: Pitch; running: boolean; setRunning: (on: boolean) => void }) {
  const [passed, setPassed] = useState(0);
  const [text, setText] = useState(false);
  const [ready, setReady] = useState(false);
  const last = useProgress().pitch[pitch.id];
  useEffect(() => setReady(true), []);

  /** The time spoken so far, without pauses. Each tick adds what has passed since the one before. */
  const spent = useRef(0);
  const counting = useRef(false);
  useEffect(() => {
    if (!running) return;
    let before = performance.now();
    counting.current = true;
    const timer = setInterval(() => {
      const now = performance.now();
      if (counting.current) setPassed(spent.current += (now - before) / 1000);
      before = now;
    }, 200);
    return () => { counting.current = false; clearInterval(timer); };
  }, [running]);

  const reset = () => { counting.current = false; spent.current = 0; setPassed(0); setRunning(false); };
  const finish = () => { remember('pitch', pitch.id, Math.max(1, Math.round(passed))); reset(); };

  const seconds = Math.floor(passed);
  const over = seconds - pitch.seconds;
  const words = pitch.parts.map((part) => countOf(part.text));
  const whole = words.reduce((sum, count) => sum + count, 0);
  let before = 0;
  const ends = words.map((count) => ((before += count) / whole) * pitch.seconds);
  const now = passed > 0 && over < 0 ? ends.findIndex((end) => passed < end) : -1;
  const started = running || passed > 0;

  return (
    <section class="pitch" data-pitch={pitch.id} aria-labelledby={`pitch-${pitch.id}`}>
      <div class="pitch-head">
        <h3 id={`pitch-${pitch.id}`}>{pitch.title}</h3>
        <p class="quiet small">{pitch.when}</p>
        <div class="pitch-timer js-only">
          <p class="pitch-clock" role="timer" aria-label="Time left">{ready && (over > 0 ? `${clock(over)} over` : clock(pitch.seconds - seconds))}</p>
          <div class="pitch-bar" aria-hidden="true"><span style={{ transform: `scaleX(${Math.min(1, passed / pitch.seconds)})` }} /></div>
          <div class="redraw-actions">
            <button type="button" class="button strong" onClick={() => setRunning(!running)}>{running ? 'Pause' : started ? 'Go on' : 'Start'}</button>
            {started && <button type="button" class="button" onClick={finish}>Done</button>}
            {started && <button type="button" class="button" onClick={reset}>From the start</button>}
          </div>
          <p class="small quiet" role="status">
            {running && over >= 0 ? 'The time is up. Finish your sentence.' : !started && last ? `Your last try took ${clock(last)}.` : ''}
          </p>
        </div>
      </div>
      <div class="pitch-body" data-story>
        <ol class="pitch-parts">
          {pitch.parts.map((part, i) => (
            <li key={i} aria-current={i === now ? 'step' : undefined}>
              <p class="pitch-words">{part.words}</p>
              <p class={`pitch-text${text ? '' : ' closed'}`}>{part.text}</p>
            </li>
          ))}
        </ol>
        <button type="button" class="button js-only" aria-expanded={text} onClick={() => setText(!text)}>{text ? 'Only the key words' : 'Show the full text'}</button>
      </div>
    </section>
  );
}
