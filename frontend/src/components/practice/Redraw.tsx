/**
 * Redraw mode: a picture without its labels. The reader reveals them one by one, or puts them back:
 * by dragging, or by pressing a box and choosing from the list. Both ways work at every width, but
 * on a phone a finger that drags scrolls the page, so there the list is the way.
 *
 * It takes the place of the picture and the words of a player. SceneView draws, as everywhere;
 * real buttons lie over the boxes, as on the map.
 */
import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import type { TargetedPointerEvent } from 'preact';
import { remember } from '../../lib/progress';
import { mixed, neighbours, pictureOfStep, redrawPictures, withoutLabels } from '../../lib/redraw';
import type { NodeId, Scene } from '../../lib/scene';
import { SceneView, viewOf } from '../SceneView';

type Way = 'reveal' | 'place';

type Props = {
  scene: Scene;
  /** The step that was open. Its picture comes first. */
  index?: number;
  start: Way;
  wideFrom: 700 | 960;
  /** False if the page has other main content. */
  main?: boolean;
  onClose: () => void;
};

export default function Redraw({ scene, index = 0, start, wideFrom, main = true, onClose }: Props) {
  const pictures = useMemo(() => redrawPictures(scene), [scene]);
  const [nth, setNth] = useState(() => pictureOfStep(scene, pictures, index));
  const [way, setWay] = useState<Way>(start);
  const [round, setRound] = useState(0);
  const head = useRef<HTMLHeadingElement>(null);
  const Title = main ? 'h2' : 'h3';
  const go = (picture: number) => { setNth(picture); setRound(round + 1); head.current?.focus(); };
  return (
    <Board
      key={`${nth} ${way} ${round}`} scene={scene} way={way} seed={nth + round} nth={nth} wideFrom={wideFrom} onClose={onClose}
      again={() => { setRound(round + 1); head.current?.focus(); }}
      next={pictures.length > 1 ? () => go((nth + 1) % pictures.length) : undefined}
      top={(
        <>
          {pictures.length > 1 && <p class="redraw-count quiet small">Picture {nth + 1} of {pictures.length}</p>}
          <Title class="player-title" tabIndex={-1} ref={head}>Redraw it from memory</Title>
          {pictures.length > 1 && <p class="redraw-about quiet small">This part: {pictures[nth]!.about}</p>}
          <div class="redraw-ways" role="group" aria-label="How to practise">
            {([['reveal', 'Reveal labels'], ['place', 'Place labels']] as const).map(([id, label]) => (
              <button key={id} type="button" aria-pressed={way === id} onClick={() => setWay(id)}>{label}</button>
            ))}
          </div>
        </>
      )}
    />
  );
}

type BoardProps = {
  scene: Scene; way: Way; nth: number; seed: number; wideFrom: 700 | 960;
  top: preact.ComponentChildren; again: () => void; next?: () => void; onClose: () => void;
};
type Drag = { label: NodeId; x: number; y: number; over: NodeId | null };

/** One picture, one try. A new try is a new board. */
function Board({ scene, way, nth, seed, wideFrom, top, again, next, onClose }: BoardProps) {
  const picture = useMemo(() => redrawPictures(scene)[nth]!, [scene, nth]);
  const { asked } = picture;
  const nameOf = (id: NodeId) => scene.nodes.find((node) => node.id === id)!.name;
  const number = (id: NodeId) => asked.indexOf(id) + 1;
  /** The labels in a mixed order. A label is known by the box it belongs to, because two may read the same. */
  const labels = useMemo(() => mixed(asked, seed), [asked, seed]);

  const [open, setOpen] = useState<ReadonlySet<NodeId>>(new Set());
  const [placed, setPlaced] = useState<Record<NodeId, NodeId>>({});
  const [wrong, setWrong] = useState<ReadonlySet<NodeId>>(new Set());
  const [box, setBox] = useState<NodeId | null>(null);
  const [label, setLabel] = useState<NodeId | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [said, setSaid] = useState('');
  const [helped, setHelped] = useState(false);
  const counted = useRef(false);
  const root = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);

  const done = open.size === asked.length;
  const used = new Set(Object.values(placed));
  const filled = Object.keys(placed).length;
  const shown = useMemo(() => withoutLabels(scene, picture, open), [scene, picture, open]);
  const drawn = done ? { scene, picture: picture.whole } : shown;

  /** The button of a box in the drawing that is visible now. */
  const button = (id: NodeId) => [...(root.current?.querySelectorAll<HTMLElement>(`[data-box="${id}"]`) ?? [])].find((element) => element.getClientRects().length);
  const focusBox = (id: NodeId) => button(id)?.focus({ preventScroll: true });

  const reveal = (id: NodeId) => {
    if (open.has(id)) return;
    setOpen(new Set([...open, id]));
    setSaid(`Box ${number(id)}: ${nameOf(id)}`);
  };

  const put = (into: NodeId, which: NodeId) => {
    if (open.has(into)) return;
    const now = Object.fromEntries(Object.entries(placed).filter(([, held]) => held !== which));
    now[into] = which;
    setPlaced(now);
    setWrong(new Set([...wrong].filter((id) => id !== into && now[id])));
    setLabel(null);
    setSaid(`${nameOf(which)} stands in box ${number(into)}.`);
    // On to the next empty box, so that a keyboard needs no way back.
    const order = [...asked.slice(asked.indexOf(into) + 1), ...asked];
    setBox(null);
    focusBox(order.find((id) => !open.has(id) && !now[id]) ?? into);
  };
  const takeAway = (from: NodeId) => {
    const { [from]: _, ...rest } = placed;
    setPlaced(rest);
    setWrong(new Set([...wrong].filter((id) => id !== from)));
    setBox(null);
    setSaid(`Box ${number(from)} is empty again.`);
    focusBox(from);
  };

  const check = () => {
    const fits = Object.entries(placed).filter(([into, held]) => nameOf(into) === nameOf(held)).map(([into]) => into);
    const misses = Object.keys(placed).filter((into) => !fits.includes(into));
    if (!counted.current && !helped) {
      counted.current = true;
      remember('redraw', `${scene.id}/${picture.id}`, { right: fits.length, of: asked.length });
    }
    setOpen(new Set([...open, ...fits]));
    setPlaced(Object.fromEntries(Object.entries(placed).filter(([into]) => misses.includes(into))));
    setWrong(new Set(misses));
    setBox(null);
    setLabel(null);
    const right = open.size + fits.length;
    const open_ = asked.length - right - misses.length;
    setSaid([
      right === asked.length ? 'Every label is in its place.' : `Right so far: ${right} of ${asked.length}.`,
      misses.length ? `Not right yet: box ${misses.map(number).sort((a, b) => a - b).join(', ')}.` : '',
      open_ > 0 ? `Still empty: ${open_}.` : '',
    ].filter(Boolean).join(' '));
    panel.current?.querySelector<HTMLElement>('h2, h3')?.focus({ preventScroll: true });
  };
  const showAll = () => {
    if (way === 'place') setHelped(true);
    setOpen(new Set(asked));
    setPlaced({});
    setWrong(new Set());
    setBox(null);
    setLabel(null);
    setSaid('All labels are shown.');
    panel.current?.querySelector<HTMLElement>('h2, h3')?.focus({ preventScroll: true });
  };

  /** Scrolls just far enough that the panel does not cover a box. */
  const uncover = (id: NodeId) => {
    const place = button(id)?.getBoundingClientRect();
    const lies = panel.current?.getBoundingClientRect();
    if (!place || !lies || lies.left > place.right) return;
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    // A bar that a page keeps at the upper edge, such as the banner of Results, covers the top.
    const top = (document.querySelector<HTMLElement>('[data-top-bar]')?.offsetHeight ?? 0) + 12;
    const hidden = Math.max(0, place.bottom + 12 - lies.top);
    const distance = place.top - hidden < top ? place.top - top : hidden;
    if (distance) window.scrollBy({ top: distance, behavior: calm ? 'instant' : 'smooth' });
  };

  // The list opens on a phone, or was open beside the picture: the reader goes on in it.
  useEffect(() => {
    if (!box) return;
    panel.current?.querySelector<HTMLElement>('.redraw-label')?.focus({ preventScroll: true });
    uncover(box);
  }, [box]);
  // A label was placed, and the focus went on to the next empty box.
  useEffect(() => {
    const next = (document.activeElement as HTMLElement | null)?.dataset.box;
    if (next && root.current?.contains(document.activeElement)) uncover(next);
  }, [placed]);

  const press = (id: NodeId) => {
    if (open.has(id)) return;
    if (way === 'reveal') reveal(id);
    else if (label) put(id, label);
    else setBox(box === id ? null : id);
  };

  /** The drag starts after a few pixels, so that a press stays a press. */
  const held = useRef<{ label: NodeId; x: number; y: number; moved: boolean } | null>(null);
  const under = (x: number, y: number): NodeId | null => {
    const hit = document.elementsFromPoint(x, y).find((element) => element instanceof HTMLElement && element.dataset.box && root.current?.contains(element));
    const id = (hit as HTMLElement | undefined)?.dataset.box ?? null;
    return id && !open.has(id) ? id : null;
  };
  const down = (event: TargetedPointerEvent<HTMLButtonElement>, id: NodeId) => {
    // A finger may drag only where the labels do not scroll the page (see practice.css).
    if (event.button !== 0 || (event.pointerType === 'touch' && getComputedStyle(event.currentTarget).touchAction !== 'none')) return;
    held.current = { label: id, x: event.clientX, y: event.clientY, moved: false };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const move = (event: TargetedPointerEvent<HTMLButtonElement>) => {
    const start = held.current;
    if (!start || (!start.moved && Math.hypot(event.clientX - start.x, event.clientY - start.y) < 6)) return;
    start.moved = true;
    setDrag({ label: start.label, x: event.clientX, y: event.clientY, over: under(event.clientX, event.clientY) });
  };
  const up = (event: TargetedPointerEvent<HTMLButtonElement>) => {
    const start = held.current;
    if (!start?.moved) { held.current = null; return; }
    const into = under(event.clientX, event.clientY);
    setDrag(null);
    if (into) put(into, start.label);
    setTimeout(() => { held.current = null; }); // the click that follows a drag is not a press
  };
  const choose = (id: NodeId) => {
    if (held.current?.moved) return;
    if (box) put(box, id);
    else setLabel(label === id ? null : id);
  };

  const stay = (event: KeyboardEvent) => {
    if (event.key === 'Escape' && (box || label)) {
      event.stopPropagation();
      if (box) focusBox(box);
      setBox(null);
      setLabel(null);
    }
    const list = [...(panel.current?.querySelectorAll<HTMLElement>('.redraw-label') ?? [])];
    const at = list.indexOf(document.activeElement as HTMLElement);
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
    if (at >= 0 && step) { event.preventDefault(); list[(at + step + list.length) % list.length]!.focus(); }
    // Arrows and space belong to the boxes and the list here, not to the player around them.
    if (step || event.key === ' ') event.stopPropagation();
  };

  const say = (id: NodeId) => {
    if (open.has(id)) return `Box ${number(id)}: ${nameOf(id)}${way === 'place' && !helped ? ', right' : ''}`;
    if (placed[id]) return `Box ${number(id)}: ${nameOf(placed[id]!)}${wrong.has(id) ? ', not right' : ''}`;
    return `Box ${number(id)}, ${way === 'reveal' ? 'hidden' : 'empty'}`;
  };
  const joined = box ? neighbours(scene, picture, box) : null;
  const free = labels.filter((id) => !open.has(id));

  return (
    <>
      <div class={`player-picture redraw redraw-${way}`} ref={root} onKeyDown={stay}>
        <div class="drawing" data-wide-from={wideFrom}>
          {(['wide', 'phone'] as const).map((shape) => {
            const layout = scene[shape];
            const view = viewOf(layout);
            const share = (part: number, whole: number) => `${(part / whole) * 100}%`;
            return (
              <div key={shape} class={`for-${shape}`}>
                <SceneView scene={drawn.scene} picture={drawn.picture} shape={shape} />
                {!done && asked.map((id) => {
                  const { x, y, w, h } = layout.boxes[id]!;
                  const state = open.has(id) ? 'open' : wrong.has(id) ? 'wrong' : placed[id] ? 'filled' : 'empty';
                  return (
                    <button
                      key={id} type="button" data-box={id} data-state={state} aria-disabled={open.has(id)} aria-expanded={way === 'place' && !open.has(id) ? box === id : undefined}
                      class={`redraw-box${h > 72 ? ' tall' : ''}${box === id ? ' chosen' : ''}${drag?.over === id ? ' over' : ''}`}
                      style={{ left: share(x - view.x, view.w), top: share(y - view.y, view.h), width: share(w, view.w), height: share(h, view.h) }}
                      onClick={() => press(id)}
                    >
                      <span class="visually-hidden">{say(id)}</span>
                      <span aria-hidden="true" class={placed[id] ? 'redraw-put' : 'redraw-number'}>
                        {open.has(id) ? (way === 'place' && !helped ? <Tick /> : null) : placed[id] ? <>{wrong.has(id) && <Cross />}<span>{nameOf(placed[id]!)}</span></> : number(id)}
                      </span>
                    </button>
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>

      <div class="player-words" onKeyDown={stay}>
        <div class={`player-step redraw-panel${box ? ' choosing' : ''}${done ? ' done' : ''}`} ref={panel}>
          <div class="redraw-top">{top}</div>
          {done ? (
            <>
              <p class="redraw-help"><strong>{way === 'reveal' || helped ? 'This is the whole picture.' : 'Every label is in its place.'}</strong> Remember it like this:</p>
              <p class="redraw-line">{scene.remember}</p>
            </>
          ) : way === 'reveal' ? (
            <p class="redraw-help">Say to yourself what stands in a box. Then press the box and see.</p>
          ) : (
            <>
              <p class="redraw-help">
                {box ? <><strong>Which label belongs in box {number(box)}?</strong><span class="visually-hidden">{inWords(joined!, number)}</span></>
                  : label ? <><strong>Now press the box for “{nameOf(label)}”.</strong></>
                    : <><span class="when-wide">Drag a label into its box. Or press a box, then its label.</span><span class="when-narrow">Press a box. Then choose its label.</span></>}
              </p>
              <ul class="redraw-labels" aria-label="Labels">
                {free.map((id) => (
                  <li key={id}>
                    <button
                      type="button" class={`redraw-label${used.has(id) ? ' used' : ''}${drag?.label === id ? ' dragged' : ''}`} aria-pressed={label === id}
                      onPointerDown={(event) => down(event, id)} onPointerMove={move} onPointerUp={up} onPointerCancel={() => { held.current = null; setDrag(null); }}
                      onClick={() => choose(id)}
                    >
                      {nameOf(id)}{used.has(id) && <span class="visually-hidden">, already placed</span>}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          <p class={`redraw-said small${done ? ' visually-hidden' : ''}`} role="status">{said}</p>
          <div class="redraw-actions">
            {box ? (
              <>
                {placed[box] && <button type="button" class="button" onClick={() => takeAway(box)}>Take it away</button>}
                <button type="button" class="button" onClick={() => { const from = box; setBox(null); focusBox(from); }}>Close the list</button>
              </>
            ) : done ? (
              <>
                {next && <button type="button" class="button strong" onClick={next}>Next picture</button>}
                <button type="button" class="button" onClick={again}>Once more</button>
                <button type="button" class="button" onClick={onClose}>Finish</button>
              </>
            ) : (
              <>
                {way === 'place' && <button type="button" class="button strong" aria-disabled={!filled} onClick={() => filled && check()}>Check</button>}
                <button type="button" class="button" onClick={showAll}>Show all</button>
                {next && <button type="button" class="button" onClick={next}>Next picture</button>}
              </>
            )}
          </div>
        </div>
      </div>
      {drag && <span class="redraw-ghost" style={{ left: `${drag.x}px`, top: `${drag.y}px` }} aria-hidden="true">{nameOf(drag.label)}</span>}
    </>
  );
}

/** For readers who hear the page: which boxes the lines of this box lead to. */
function inWords({ from, to }: { from: NodeId[]; to: NodeId[] }, number: (id: NodeId) => number): string {
  const list = (ids: NodeId[]) => ids.map((id) => `box ${number(id)}`).join(' and ');
  if (!from.length && !to.length) return ' No line touches it.';
  return `${from.length ? ` A line comes from ${list(from)}.` : ''}${to.length ? ` A line leads to ${list(to)}.` : ''}`;
}

const Tick = () => <svg class="redraw-tick" width="18" height="18" viewBox="0 0 18 18"><circle cx="9" cy="9" r="8.2" /><path d="M5 9.4l2.7 2.7L13 6.6" /></svg>;
const Cross = () => <svg class="redraw-cross" width="14" height="14" viewBox="0 0 14 14"><path d="M2.5 2.5l9 9M11.5 2.5l-9 9" /></svg>;
