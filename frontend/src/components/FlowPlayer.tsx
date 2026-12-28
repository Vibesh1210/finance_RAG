/**
 * The player of every flow. It draws picture n of a scene and nothing in between: CSS moves
 * things from the last picture to this one. So pause, back, replay and links need no extra code.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { ComponentChildren, TargetedKeyboardEvent } from 'preact';
import { alongLine } from '../lib/geometry';
import { usePractice } from '../lib/practice-mode';
import { explained, type Layout, type Panel, type Picture, type Point, type Rect, type Scene, type Step } from '../lib/scene';
import { Icon } from './Icon';
import { NoteBody, NoteButton } from './Note';
import { PanelView } from './PanelView';
import { PictureNoteButtons, PictureNoteTexts } from './PictureNotes';
import { SceneView, tokenPoint, viewOf } from './SceneView';

export type TermText = { term: string; meaning: string };

type Props = {
  /** A resolved scene: see resolveScene(). */
  scene: Scene;
  panels: Record<string, Panel>;
  terms: Record<string, TermText>;
  /** For example "Run …, code …". Stands in the note of the line under the picture. */
  recording: string;
  /** The day of the recording, for that line. */
  recordedOn?: string | null;
  /** `beside`: words to the right of the picture. `stacked`: picture over the full width, words in the bar below it. */
  arrange?: 'beside' | 'stacked';
  /** Width of the frame from which the wide drawing is used. */
  wideFrom?: 700 | 960;
  /** Plays once by itself when it comes into view. Only the home page does this. Never with reduced motion. */
  autoplay?: boolean;
  /** False if the page has a player among other things: then the step is not kept in the address and the list is folded. */
  main?: boolean;
  /** Something of one flow's own to stand right under the picture, such as a slider. */
  extra?: (step: Step) => ComponentChildren;
};

const TOKEN_MS = 700;
const OPENING_MS = 900;
/** Chips that reorder (plan 4, Motion). */
const REORDER_MS = 600;
const REORDER_GAP_MS = 25;
const MOVE = 'cubic-bezier(0.4, 0, 0.2, 1)';
/** Reading time (plan 3.0): 1.2 seconds and 55 ms for each character. */
const stayFor = (text: string) => 1200 + 55 * text.length;
/** Every player shows its recording slower than it was. Some sentences say so themselves. */
const slowedDown = (text: string) => (text.includes('slowed down') ? text : `${text} Playback is slowed down.`.trim());
const movesLess = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export default function FlowPlayer({ scene, panels, terms, recording, recordedOn, arrange = 'beside', wideFrom = 700, autoplay = false, main = true, extra }: Props) {
  const last = scene.steps.length - 1;
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [opening, setOpening] = useState(false);
  /** Redraw mode and "What happens next?" (components/practice). "Hide labels" opens the first. */
  const practice = usePractice(['redraw', 'next']);
  const labelsOff = practice.mode === 'redraw';
  const asking = practice.mode === 'next';
  const [ready, setReady] = useState(false);
  /** Once the reader opens the data behind a step, it stays open for the next steps. */
  const [dataOpen, setDataOpen] = useState(false);
  /** An open note stops the playing until it is closed. */
  const [held, setHeld] = useState(false);
  const root = useRef<HTMLElement>(null);
  /** True while the reader steers. Then the page follows the active part, if it is hidden. */
  const follow = useRef(false);

  const step = scene.steps[index]!;
  const picture: Picture = opening && scene.opening ? scene.opening : step;

  // Open at the step in the address, without movement. Then allow movement.
  useEffect(() => {
    const wanted = Number(new URLSearchParams(window.location.search).get('step'));
    if (main && Number.isInteger(wanted) && wanted >= 1 && wanted <= last + 1) setIndex(wanted - 1);
    if (document.documentElement.dataset.notes === 'shown') setDataOpen(true);
    const element = root.current!;
    const look = () => setHeld(element.querySelector('.cell-note:popover-open') !== null);
    element.addEventListener('toggle', look, true); // this event does not bubble
    const frame = requestAnimationFrame(() => requestAnimationFrame(() => setReady(true)));
    return () => { cancelAnimationFrame(frame); element.removeEventListener('toggle', look, true); };
  }, []);

  const show = useCallback((next: number) => {
    setOpening(false);
    setIndex(next);
    root.current?.querySelectorAll<HTMLElement>('.cell-note:popover-open').forEach((note) => note.hidePopover()); // it belongs to the step before
    if (!main) return;
    const address = new URL(window.location.href);
    address.searchParams.set('step', String(next + 1));
    window.history.replaceState(null, '', address);
  }, []);

  const goTo = useCallback((next: number) => {
    setPlaying(false);
    follow.current = true;
    if (labelsOff) practice.stop(); // a step is shown with its labels
    show(Math.max(0, Math.min(last, next)));
  }, [show, last, labelsOff]);

  const playFromStart = useCallback(() => {
    if (labelsOff) practice.stop();
    show(0);
    if (scene.opening && !movesLess()) setOpening(true);
    setPlaying(true);
  }, [show, scene, labelsOff]);

  const togglePlay = useCallback(() => {
    follow.current = true;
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
    if (!playing || opening || held) return;
    const timer = setTimeout(() => (index === last ? setPlaying(false) : show(index + 1)), stayFor(step.text));
    return () => clearTimeout(timer);
  }, [playing, opening, held, index]);

  useTravel(root, scene, picture, opening ? -1 : index, ready);
  useFollow(root, scene, picture, opening ? -1 : index, follow, ready);

  // The one replay that starts by itself, once, and only if nobody has pressed anything yet.
  useEffect(() => {
    const target = root.current?.querySelector('.player-picture');
    if (!autoplay || !target || movesLess()) return;
    const watcher = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting) return;
      watcher.disconnect();
      if (!follow.current) playFromStart();
    }, { rootMargin: '0px 0px -40% 0px' });
    watcher.observe(target);
    return () => watcher.disconnect();
  }, []);

  // A link from the Practice page leads straight to the tool.
  useEffect(() => { if (practice.linked && main) root.current?.scrollIntoView({ block: 'start', behavior: 'instant' }); }, [practice.linked]);
  /** The button that ends a tool disappears with it, so the player takes the focus. */
  const leave = () => { practice.stop(); root.current?.focus({ preventScroll: true }); };
  const toggleLabels = () => { setPlaying(false); if (labelsOff) practice.stop(); else practice.open('redraw'); };

  const replay = () => { follow.current = true; playFromStart(); };

  // Keys work while the focus is inside the player, so they never take a key from the page.
  const onKeyDown = (event: TargetedKeyboardEvent<HTMLElement>) => {
    if (event.ctrlKey || event.metaKey || event.altKey || asking) return;
    const onControl = (event.target as HTMLElement).closest('button, a') !== null;
    const actions: Record<string, () => void> = {
      ArrowRight: () => goTo(index + 1),
      ArrowLeft: () => goTo(index - 1),
      r: replay,
      l: toggleLabels,
    };
    if (!onControl) actions[' '] = togglePlay; // on a button, space presses the button
    const action = actions[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (!action) return;
    event.preventDefault();
    action();
  };

  const term = step.term ? terms[step.term] : undefined;
  const atEnd = index === last && !playing;
  const Title = main ? 'h2' : 'h3';
  const playLabel = playing ? 'Pause' : atEnd ? 'Play again' : 'Play';

  const { Redraw, NextStep } = practice.loaded ?? {};
  const notes = explained(scene, picture);
  /** What the boxes of the other acts say. It stands with the steps in words, so that it can be read from any step. */
  const others = scene.nodes.filter(({ id, explain }) => explain && !notes.some((note) => note.id === id));
  const onPicture = (shape: 'wide' | 'phone') => !labelsOff && <PictureNoteButtons picture={scene.id} notes={notes} boxes={scene[shape].boxes} view={viewOf(scene[shape])} />;

  return (
    <section class={`player ${arrange}${practice.mode ? ` practising ${practice.mode}` : ''}`} data-lane={scene.lane} data-story ref={root} style={`--ratio: ${+(viewOf(scene.wide).w / viewOf(scene.wide).h).toFixed(3)}`} tabIndex={-1} onKeyDown={onKeyDown} aria-label="Step-by-step picture">
      <div class="player-main">
        {labelsOff && Redraw && <Redraw key={scene.id} scene={scene} index={index} start={practice.linked ? 'place' : 'reveal'} wideFrom={wideFrom} main={main} onClose={leave} />}
        {!(labelsOff && Redraw) && <div class="player-picture">
          <div class={`drawing${ready ? ' moves' : ''}${labelsOff ? ' labels-off' : ''}`} data-wide-from={wideFrom}>
            {/* Until the player is ready the picture cannot move, so the page is sent without its unseen parts. */}
            <div class="for-wide"><SceneView scene={scene} picture={picture} shape="wide" still={!ready} />{onPicture('wide')}</div>
            <div class="for-phone"><SceneView scene={scene} picture={picture} shape="phone" still={!ready} />{onPicture('phone')}</div>
          </div>
          {extra && <div class="player-extra">{extra(step)}</div>}
          {!labelsOff && <PictureNoteTexts picture={scene.id} notes={notes} />}
          <p class="player-source small">
            <NoteButton id="note-recording" class="term">{recordedOn ? `Recorded on ${recordedOn}` : 'How this was recorded'}</NoteButton>
            <NoteBody id="note-recording" class="player-recording">{slowedDown(step.recording ?? recording)}</NoteBody>
          </p>
        </div>}

        {!(labelsOff && Redraw) && <div class="player-words">
          <div class="player-step" aria-live={playing ? 'off' : 'polite'}>
            <p class="quiet small">Step {index + 1} of {last + 1}</p>
            <Title class="player-title">{step.title}</Title>
            <p class="player-text">{step.text}</p>
            {asking && NextStep && <NextStep scene={scene} index={index} onShow={goTo} onStop={leave} />}
          </div>
          <div class="player-more">
            {term && <p class="player-term">New word: <NoteButton key={step.term} id={`step-term-${step.term}`} class="term">{term.term}</NoteButton><NoteBody id={`step-term-${step.term}`} title={term.term}>{term.meaning}</NoteBody></p>}
            {step.panel && <PanelView panel={panels[step.panel.ref]!} open={dataOpen} onToggle={setDataOpen} />}
          </div>
        </div>}

        {!(asking && NextStep) && <div class="player-controls js-only" role="group" aria-label="Controls">
          <button type="button" class="control" onClick={() => goTo(index - 1)} aria-disabled={index === 0} aria-label="Previous step"><Icon name="back" /></button>
          <button type="button" class="control play" onClick={togglePlay} aria-label={playLabel}><Icon name={playing ? 'pause' : 'play'} /></button>
          <button type="button" class="control" onClick={() => goTo(index + 1)} aria-disabled={index === last} aria-label="Next step"><Icon name="next" /></button>
          <button type="button" class="control" onClick={replay} aria-label="Replay from the start"><Icon name="replay" /></button>
          <div class="dots">
            {scene.steps.map((entry, i) => (
              <button type="button" key={entry.id} class={`dot${i <= index ? ' done' : ''}`} onClick={() => goTo(i)} aria-label={`Step ${i + 1}: ${entry.title}`} aria-current={i === index ? 'step' : undefined} />
            ))}
          </div>
          <NoteButton id="note-keys" class="control wide-text player-keys">Keys</NoteButton>
          <NoteBody id="note-keys">Once you have clicked the picture: <kbd>←</kbd> <kbd>→</kbd> step, <kbd>space</kbd> play or pause, <kbd>R</kbd> replay, <kbd>L</kbd> labels.</NoteBody>
          <button type="button" class="control wide-text" onClick={toggleLabels} aria-pressed={labelsOff}>Hide labels</button>
        </div>}
      </div>

      {!main && (
        <details class="player-words-only" data-explains>
          <summary>The steps in words</summary>
          <ol>{scene.steps.map((entry) => <li key={entry.id}><strong>{entry.title}.</strong> {entry.text}</li>)}</ol>
        </details>
      )}

      {/* The anchor stands on the list itself, so that a link to it unfolds the list. */}
      {main && <details class="player-list" data-explains>
        <summary>All steps in words</summary>
        <ol id="all-steps">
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
        {others.length > 0 && <>
          <p class="quiet small">Notes of the other pictures in this flow</p>
          <dl class="other-notes">
            {others.map(({ id, explain }) => (
              <div key={id}>
                <dt>{explain!.title}</dt>
                <dd>{explain!.text}{explain!.link && <> <a href={explain!.link.href}>{explain!.link.label}</a></>}</dd>
              </div>
            ))}
          </dl>
        </>}
      </details>}
    </section>
  );
}

/**
 * On a small screen the bar with the words and the controls lies over the lower part of the picture.
 * When the reader steps and the active part is hidden, the page scrolls just far enough to show it.
 * It never scrolls while the reader scrolls, and never for a replay that started by itself.
 */
function useFollow(root: { current: HTMLElement | null }, scene: Scene, picture: Picture, position: number, follow: { current: boolean }, ready: boolean) {
  useEffect(() => {
    const stop = () => { follow.current = false; };
    window.addEventListener('wheel', stop, { passive: true });
    window.addEventListener('touchmove', stop, { passive: true });
    return () => {
      window.removeEventListener('wheel', stop);
      window.removeEventListener('touchmove', stop);
    };
  }, []);
  useEffect(() => {
    const words = root.current?.querySelector<HTMLElement>('.player-step');
    const controls = root.current?.querySelector<HTMLElement>('.player-controls');
    if (!ready || !follow.current || !words || getComputedStyle(words).position !== 'sticky') return;
    const shape = (['wide', 'phone'] as const).find((name) => root.current!.querySelector(`svg[data-shape="${name}"]`)!.getClientRects().length);
    if (!shape) return;
    const drawn = root.current!.querySelector(`svg[data-shape="${shape}"]`)!.getBoundingClientRect();
    const layout: Layout = scene[shape];
    const view = viewOf(layout);
    const scale = drawn.width / view.w;
    const onScreen = ({ y, h }: Rect) => ({ top: drawn.top + (y - view.y) * scale, bottom: drawn.top + (y + h - view.y) * scale });
    const boxes = picture.active.map((id) => onScreen(layout.boxes[id]!));
    if (!boxes.length) return;
    // Where the bar will lie once the picture is in view; at the top of the page it may still be lower.
    const lies = (bar: HTMLElement) => window.innerHeight - parseFloat(getComputedStyle(bar).bottom) - bar.offsetHeight;
    // A bar that a page keeps at the upper edge, such as the banner of Results, covers the top.
    const covered = document.querySelector<HTMLElement>('[data-top-bar]')?.offsetHeight ?? 0;
    const free = { top: covered + 12, bottom: Math.min(lies(words), controls ? lies(controls) : Infinity) - 12 };
    const fits = ({ top, bottom }: { top: number; bottom: number }) => bottom - top <= free.bottom - free.top;
    let part = { top: Math.min(...boxes.map((box) => box.top)), bottom: Math.max(...boxes.map((box) => box.bottom)) };
    // Too tall for the free space: show the box where the step ends.
    if (!fits(part)) part = boxes.at(-1)!;
    // A slider under the picture belongs to what the reader needs in this step.
    const extra = root.current!.querySelector('.player-extra')?.getBoundingClientRect();
    if (extra?.height && fits({ top: part.top, bottom: extra.bottom })) part = { top: part.top, bottom: extra.bottom };
    // A single box that is still too tall is shown from its top.
    const distance = part.top < free.top || !fits(part) ? part.top - free.top : Math.max(0, part.bottom - free.bottom);
    if (distance) window.scrollBy({ top: distance, behavior: movesLess() ? 'instant' : 'smooth' });
    // Only a new step moves the page, not a change inside a step, such as a date that is dragged.
  }, [position, ready]);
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
