/**
 * The player of every flow. It draws picture n of a scene and nothing in between: CSS moves
 * things from the last picture to this one. So pause, back, replay and links need no extra code.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { TargetedKeyboardEvent } from 'preact';
import { alongLine } from '../lib/geometry';
import type { Panel, Picture, Point, Scene } from '../lib/scene';
import { Icon } from './Icon';
import { PanelView } from './PanelView';
import { SceneView, tokenPoint } from './SceneView';

export type TermText = { term: string; meaning: string };

type Props = {
  /** A resolved scene: see resolveScene(). */
  scene: Scene;
  panels: Record<string, Panel>;
  terms: Record<string, TermText>;
  /** For example "Run …, code …". Stands in small text under the picture. */
  recording: string;
};

const TOKEN_MS = 700;
const OPENING_MS = 900;
/** Chips that reorder (plan 4, Motion). */
const REORDER_MS = 600;
const REORDER_GAP_MS = 25;
const MOVE = 'cubic-bezier(0.4, 0, 0.2, 1)';
/** Reading time (plan 3.0): 1.2 seconds and 55 ms for each character. */
const stayFor = (text: string) => 1200 + 55 * text.length;
const movesLess = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export default function FlowPlayer({ scene, panels, terms, recording }: Props) {
  const last = scene.steps.length - 1;
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [opening, setOpening] = useState(false);
  const [labelsOff, setLabelsOff] = useState(false);
  const [ready, setReady] = useState(false);
  const root = useRef<HTMLElement>(null);

  const step = scene.steps[index]!;
  const picture: Picture = opening && scene.opening ? scene.opening : step;

  // Open at the step in the address, without movement. Then allow movement.
  useEffect(() => {
    const wanted = Number(new URLSearchParams(window.location.search).get('step'));
    if (Number.isInteger(wanted) && wanted >= 1 && wanted <= last + 1) setIndex(wanted - 1);
    const frame = requestAnimationFrame(() => requestAnimationFrame(() => setReady(true)));
    return () => cancelAnimationFrame(frame);
  }, []);

  const show = useCallback((next: number) => {
    setOpening(false);
    setIndex(next);
    const address = new URL(window.location.href);
    address.searchParams.set('step', String(next + 1));
    window.history.replaceState(null, '', address);
  }, []);

  const goTo = useCallback((next: number) => {
    setPlaying(false);
    show(Math.max(0, Math.min(last, next)));
  }, [show, last]);

  const playFromStart = useCallback(() => {
    show(0);
    if (scene.opening && !movesLess()) setOpening(true);
    setPlaying(true);
  }, [show, scene]);

  const togglePlay = useCallback(() => {
    if (playing) setPlaying(false);
    else if (index === last || index === 0) playFromStart();
    else setPlaying(true);
  }, [playing, index, last, playFromStart]);

  useEffect(() => {
    if (!opening) return;
    const timer = setTimeout(() => setOpening(false), OPENING_MS);
    return () => clearTimeout(timer);
  }, [opening]);

  useEffect(() => {
    if (!playing || opening) return;
    const timer = setTimeout(() => (index === last ? setPlaying(false) : show(index + 1)), stayFor(step.text));
    return () => clearTimeout(timer);
  }, [playing, opening, index]);

  useTravel(root, scene, picture, opening ? -1 : index, ready);

  // Keys work while the focus is inside the player, so they never take a key from the page.
  const onKeyDown = (event: TargetedKeyboardEvent<HTMLElement>) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const onControl = (event.target as HTMLElement).closest('button, a') !== null;
    const actions: Record<string, () => void> = {
      ArrowRight: () => goTo(index + 1),
      ArrowLeft: () => goTo(index - 1),
      r: playFromStart,
      l: () => setLabelsOff((off) => !off),
    };
    if (!onControl) actions[' '] = togglePlay; // on a button, space presses the button
    const action = actions[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (!action) return;
    event.preventDefault();
    action();
  };

  const term = step.term ? terms[step.term] : undefined;
  const atEnd = index === last && !playing;
  const playLabel = playing ? 'Pause' : atEnd ? 'Play again' : 'Play';

  return (
    <section class="player" data-lane={scene.lane} data-story ref={root} tabIndex={-1} onKeyDown={onKeyDown} aria-label="Step-by-step picture">
      <div class="player-main">
        <div class="player-picture">
          <div class={`drawing${ready ? ' moves' : ''}${labelsOff ? ' labels-off' : ''}`} data-wide-from="700">
            <div class="for-wide"><SceneView scene={scene} picture={picture} shape="wide" /></div>
            <div class="for-phone"><SceneView scene={scene} picture={picture} shape="phone" /></div>
          </div>
          <p class="player-recording quiet small">{step.recording ?? recording}</p>
        </div>

        <div class="player-words">
          <div class="player-step" aria-live={playing ? 'off' : 'polite'}>
            <p class="quiet small">Step {index + 1} of {last + 1}</p>
            <h2>{step.title}</h2>
            <p class="player-text">{step.text}</p>
          </div>
          {step.panel && <PanelView panel={panels[step.panel.ref]!} />}
          {term && <p class="player-term small"><strong>{term.term}.</strong> {term.meaning}</p>}
        </div>

        <div class="player-controls js-only" role="group" aria-label="Controls">
          <button type="button" class="control" onClick={() => goTo(index - 1)} aria-disabled={index === 0} aria-label="Previous step"><Icon name="back" /></button>
          <button type="button" class="control play" onClick={togglePlay} aria-label={playLabel}><Icon name={playing ? 'pause' : 'play'} /></button>
          <button type="button" class="control" onClick={() => goTo(index + 1)} aria-disabled={index === last} aria-label="Next step"><Icon name="next" /></button>
          <button type="button" class="control" onClick={playFromStart} aria-label="Replay from the start"><Icon name="replay" /></button>
          <div class="dots">
            {scene.steps.map((entry, i) => (
              <button type="button" key={entry.id} class={`dot${i <= index ? ' done' : ''}`} onClick={() => goTo(i)} aria-label={`Step ${i + 1}: ${entry.title}`} aria-current={i === index ? 'step' : undefined} />
            ))}
          </div>
          <button type="button" class="control wide-text" onClick={() => setLabelsOff(!labelsOff)} aria-pressed={labelsOff}>Hide labels</button>
        </div>
      </div>

      <p class="player-keys quiet small js-only">
        Keys, once you have clicked the picture: <kbd>←</kbd> <kbd>→</kbd> step, <kbd>space</kbd> play or pause, <kbd>R</kbd> replay, <kbd>L</kbd> labels.
      </p>

      <div class="player-list">
        <h2 id="all-steps">All steps in words</h2>
        <ol>
          {scene.steps.map((entry, i) => (
            <li key={entry.id} aria-current={ready && i === index ? 'step' : undefined}>
              <a
                href={`?step=${i + 1}`}
                onClick={(event) => {
                  if (event.ctrlKey || event.metaKey || event.shiftKey) return;
                  event.preventDefault();
                  goTo(i);
                  root.current?.scrollIntoView({ block: 'start' });
                }}
              >
                {entry.title}
              </a>
              <p>{entry.text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

/**
 * Lets tokens with `via` travel along their line when stepping forward. The resting place of a
 * token is always its CSS transform, so cancelling the travel can never leave it half-way.
 */
function useTravel(root: { current: HTMLElement | null }, scene: Scene, picture: Picture, position: number, ready: boolean) {
  const before = useRef<{ picture: Picture; position: number }>({ picture, position });
  useLayoutEffect(() => {
    const from = before.current;
    before.current = { picture, position };
    if (!ready || position !== from.position + 1 || movesLess()) return;
    const running: Animation[] = [];
    for (const shape of ['wide', 'phone'] as const) {
      const layout = scene[shape];
      let order = 0;
      for (const token of picture.tokens) {
        if (token.from && !from.picture.tokens.some((entry) => entry.id === token.id)) {
          const delay = REORDER_GAP_MS * order++;
          token.from.forEach((spot, i) => {
            const copy = root.current?.querySelector(`[data-shape="${shape}"] [data-token="${token.id}${i ? `+${i}` : ''}"]`);
            const way = [layout.spots![spot]!, tokenPoint(token, layout)].map(([x, y]) => ({ transform: `translate(${x}px, ${y}px)`, opacity: 1 }));
            if (copy) running.push(copy.animate(way, { duration: REORDER_MS, delay, easing: MOVE, fill: 'backwards' }));
          });
          continue;
        }
        if (!token.via) continue;
        const earlier = from.picture.tokens.find((entry) => entry.id === token.id);
        if (earlier?.at === token.at) continue; // it already stands there
        const element = root.current?.querySelector(`[data-shape="${shape}"] [data-token="${token.id}"]`);
        const way: Point[] = [...(earlier ? [tokenPoint(earlier, layout)] : []), ...layout.lines[token.via]!, tokenPoint(token, layout)];
        const frames = alongLine(way).map(([offset, [x, y]]) => ({ offset, transform: `translate(${x}px, ${y}px)` }));
        if (element) running.push(element.animate(frames, { duration: TOKEN_MS, easing: MOVE }));
      }
    }
    return () => running.forEach((animation) => animation.cancel());
  }, [picture]);
}
