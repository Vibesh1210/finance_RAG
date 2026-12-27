/**
 * The living picture of the home page. It tells three recorded questions one after the other, once,
 * and then rests on the first answer. As in every scene, a stage is a complete picture and CSS moves
 * from one to the next; so pausing and choosing another question need no extra care.
 *
 * Without JavaScript and with reduced motion the picture stands still on a finished answer.
 */
import { useEffect, useRef, useState } from 'preact/hooks';
import { alongLine, headPath, linePath, textWidth, wrap } from '../../lib/geometry';
import type { Layout, Rect } from '../../lib/scene';
import { phone, WAY_NAMES, WAYS, wide, type Told, type Way } from '../../scenes/home';
import { Icon } from '../Icon';
import { PictureNoteButtons, PictureNoteTexts, type NotedBox } from '../PictureNotes';

type Props = { told: Told[]; notes: NotedBox[] };
type Shape = 'wide' | 'phone';

/** What a stage adds to the picture before it. */
const TYPING = 0;
const TO_ROUTER = 1;
const ROUTER = 2;
const TO_WAY = 3;
const ON_WAY = 4;
const TO_ANSWER = 5;
const ANSWERED = 6;
const TRAVEL = 620;
const LETTER = 26;
const STAY: Record<number, number> = { [TO_ROUTER]: TRAVEL, [ROUTER]: 420, [TO_WAY]: TRAVEL + 100, [ON_WAY]: 850, [TO_ANSWER]: TRAVEL + 100 };
/** Reading time of an answer. */
const holdFor = ({ inWords }: Told) => 2600 + 16 * inWords.length;
const MOVE = 'cubic-bezier(0.4, 0, 0.2, 1)';
const movesLess = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const LANES: Partial<Record<Way, 'numbers' | 'text'>> = { figure: 'numbers', text: 'text' };

export default function LivingPicture({ told, notes }: Props) {
  const [which, setWhich] = useState(0);
  const [stage, setStage] = useState(ANSWERED);
  const [typed, setTyped] = useState(Infinity);
  /** `all` plays through the three questions, `one` plays the chosen one. */
  const [playing, setPlaying] = useState<'all' | 'one' | null>(null);
  /** An open note stops the picture until it is closed. */
  const [held, setHeld] = useState(false);
  const [waiting, setWaiting] = useState(true);
  const [pressed, setPressed] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const now = told[which]!;

  const play = (index: number, how: 'all' | 'one') => {
    setWaiting(false);
    setWhich(index);
    if (movesLess()) { setStage(ANSWERED); setTyped(Infinity); setPlaying(null); return; }
    setTyped(0);
    setStage(TYPING);
    setPlaying(how);
  };

  // It starts once, when it is seen, and only if nobody has pressed anything before.
  const touched = useRef(false);
  useEffect(() => {
    const picture = root.current?.querySelector('.living-picture');
    if (!picture || movesLess()) { setWaiting(false); return; }
    const watcher = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting) return;
      watcher.disconnect();
      if (!touched.current) play(0, 'all');
    }, { threshold: 0.35 });
    watcher.observe(picture);
    return () => watcher.disconnect();
  }, []);

  useEffect(() => {
    const element = root.current!;
    const look = () => setHeld(element.querySelector('.cell-note:popover-open') !== null);
    element.addEventListener('toggle', look, true); // this event does not bubble
    return () => element.removeEventListener('toggle', look, true);
  }, []);

  const moving = playing !== null && !held;
  useEffect(() => {
    if (!moving) return;
    const next = () => {
      if (stage === TYPING) {
        if (typed < now.question.length) setTyped(typed + 2);
        else setStage(TO_ROUTER);
      } else if (stage < ANSWERED) setStage(stage + 1);
      else if (playing === 'all' && which < told.length - 1) play(which + 1, 'all');
      else {
        setPlaying(null);
        if (playing === 'all') setWhich(0); // it rests on the exact figure
      }
    };
    const stay = stage === TYPING ? (typed < now.question.length ? 2 * LETTER : 350) : stage === ANSWERED ? holdFor(now) : STAY[stage]!;
    const timer = setTimeout(next, stay);
    return () => clearTimeout(timer);
  }, [moving, playing, stage, typed, which]);

  // The slip travels along its line. At rest it cannot be seen, so nothing can be left half-way.
  const line = stage === TO_ROUTER ? 'ask' : stage === TO_WAY ? `to-${now.way}` : stage === TO_ANSWER ? `from-${now.way}` : null;
  useEffect(() => {
    if (!line || movesLess()) return;
    const running = (['wide', 'phone'] as const).flatMap((shape) => {
      const slip = root.current!.querySelector(`[data-shape="${shape}"] .slip`);
      const frames = alongLine((shape === 'wide' ? wide : phone).lines[line]!).map(([offset, [x, y]]) => ({ offset, transform: `translate(${x}px, ${y}px)`, opacity: 1 }));
      return slip ? [slip.animate(frames, { duration: TRAVEL, easing: MOVE })] : [];
    });
    return () => running.forEach((animation) => animation.cancel());
  }, [line, which]);
  useEffect(() => {
    root.current?.getAnimations({ subtree: true }).forEach((animation) => {
      if (playing && !moving) animation.pause();
      else if (animation.playState === 'paused') animation.play();
    });
  }, [moving]);

  const pause = () => {
    touched.current = true;
    setPressed(true);
    if (playing) setPlaying(null);
    else if (stage < ANSWERED) setPlaying('one');
    else play(0, 'all');
  };

  const shown = { now, stage, typed, live: !waiting && playing !== null };
  return (
    <div class={`living${waiting ? ' waiting' : ''}`} ref={root} data-story>
      <div class="living-picture">
        <div class="drawing moves" data-wide-from="960">
          {([['wide', wide], ['phone', phone]] as const).map(([shape, layout]) => (
            <div key={shape} class={`for-${shape}`}>
              <Drawing shape={shape} layout={layout} {...shown} />
              <PictureNoteButtons picture="home" notes={notes} boxes={layout.boxes} view={{ x: 0, y: 0, w: layout.width, h: layout.height }} />
            </div>
          ))}
        </div>
        <PictureNoteTexts picture="home" notes={notes} />
      </div>
      <p class="visually-hidden" aria-live={pressed && !playing ? 'polite' : 'off'}>{now.question} {now.inWords}</p>
      <div class="living-choices js-only" role="group" aria-label="Choose a question">
        <button type="button" class="control play" onClick={pause} aria-label={playing ? 'Pause' : stage < ANSWERED ? 'Play' : 'Play again'}><Icon name={playing ? 'pause' : 'play'} /></button>
        {told.map((entry, i) => (
          <button key={entry.way} type="button" class="living-choice" data-lane={LANES[entry.way]} aria-pressed={i === which} onClick={() => { touched.current = true; setPressed(true); play(i, 'one'); }}>
            {entry.question}
          </button>
        ))}
      </div>
    </div>
  );
}

const SIZES = {
  wide: { ask: 24, askLine: 32, name: 22, big: 52, text: 20, textLine: 27, small: 17, pad: 24, way: 22 },
  phone: { ask: 19, askLine: 26, name: 17, big: 37, text: 16.5, textLine: 22, small: 14.5, pad: 16, way: 14.5 },
};
type Sizes = (typeof SIZES)[Shape];

type DrawingProps = { shape: Shape; layout: Layout; now: Told; stage: number; typed: number; live: boolean };

function Drawing({ shape, layout, now, stage, typed, live }: DrawingProps) {
  const size = SIZES[shape];
  const { boxes, lines } = layout;
  const drawn = [stage >= TO_ROUTER && 'ask', stage >= TO_WAY && `to-${now.way}`, stage >= TO_ANSWER && `from-${now.way}`];
  const answered = stage >= ANSWERED;
  return (
    <svg class="scene" viewBox={`0 0 ${layout.width} ${layout.height}`} aria-hidden="true" data-shape={shape} data-scene="home">
      {(['rest', 'drawn'] as const).map((layer) => Object.entries(lines).map(([id, points]) => (
        <g key={`${layer} ${id}`} class={`link${drawn.includes(id) ? ' active' : ''}`} data-line={id} data-lane={LANES[id.split('-')[1] as Way]}>
          <path class={layer} d={linePath(points)} pathLength={layer === 'drawn' ? 1 : undefined} />
          <path class={`${layer}-head`} d={headPath(points.at(-2)!, points.at(-1)!)} />
        </g>
      )))}
      <Question rect={boxes.question!} size={size} text={now.question} typed={typed} caret={live && stage === TYPING} active={stage <= TO_ROUTER} />
      <g class={`node${stage >= ROUTER ? ' active' : ''}`} data-node="router">
        <Outline rect={boxes.router!} corner={4} />
        <text class="name label" x={mid(boxes.router!)} y={boxes.router!.y + boxes.router!.h / 2 + size.name * 0.35} text-anchor="middle" style={{ fontSize: `${size.name}px` }}>Router</text>
      </g>
      {WAYS.map((way) => <WayBox key={way} way={way} rect={boxes[way]!} size={size} shape={shape} active={stage >= ON_WAY && now.way === way} aside={stage >= ON_WAY && now.way !== way} />)}
      <Answer rect={boxes.answer!} size={size} shape={shape} told={now} shown={answered} lane={stage >= TO_ANSWER ? LANES[now.way] : undefined} />
      <g class="token slip" data-token="slip" data-lane={stage >= TO_WAY ? LANES[now.way] : undefined} aria-hidden="true">
        <rect class="chip" x={-17} y={-13} width={34} height={26} rx={3} />
        <path class="slip-lines" d="M-9 -4h18M-9 4h11" />
      </g>
    </svg>
  );
}

const mid = ({ x, w }: Rect) => x + w / 2;

function Outline({ rect: { x, y, w, h }, corner }: { rect: Rect; corner: number }) {
  const outline = { x, y, width: w, height: h, rx: corner };
  return (
    <>
      <rect class="shape" {...outline} />
      <g class="lit"><rect class="wash" {...outline} /><rect class="outline" {...outline} /></g>
    </>
  );
}

/** The question types itself. The lines are broken for the whole text, so no word jumps while it grows. */
function Question({ rect, size, text, typed, caret, active }: { rect: Rect; size: Sizes; text: string; typed: number; caret: boolean; active: boolean }) {
  const lines = wrap(text, rect.w - 2 * size.pad, size.ask);
  const top = rect.y + rect.h / 2 - (lines.length * size.askLine) / 2 + size.ask * 0.95;
  let left = typed;
  let end: { line: string; i: number } = { line: '', i: 0 };
  const rows = lines.map((line, i) => {
    const part = line.slice(0, Math.max(0, left));
    if (left >= 0) end = { line: part, i };
    left -= line.length + 1;
    return part;
  });
  return (
    <g class={`node asked${active ? ' active' : ''}`} data-node="question">
      <Outline rect={rect} corner={4} />
      {rows.map((row, i) => row && <text key={i} class="label" x={rect.x + size.pad} y={top + i * size.askLine} style={{ fontSize: `${size.ask}px` }}>{row}</text>)}
      {caret && <rect class="caret" x={rect.x + size.pad + textWidth(end.line, size.ask) * 0.94 + 3} y={top + end.i * size.askLine - size.ask * 0.85} width={2.5} height={size.ask * 1.1} />}
    </g>
  );
}

function WayBox({ way, rect, size, shape, active, aside }: { way: Way; rect: Rect; size: Sizes; shape: Shape; active: boolean; aside: boolean }) {
  const lane = LANES[way];
  const { x, y, h } = rect;
  const isWide = shape === 'wide';
  const letter = isWide ? 30 : 24;
  const name = WAY_NAMES[way];
  // Wide: sign and name side by side. Phone: the sign above the name.
  const signX = isWide ? x + 24 : mid(rect) - letter / 2;
  const signY = isWide ? y + h / 2 - letter / 2 : y + 12;
  return (
    <g class={`node way${active ? ' active' : ''}${aside ? ' aside' : ''}`} data-node={way} data-lane={lane}>
      <Outline rect={rect} corner={lane === 'numbers' ? 0 : 4} />
      {lane === 'text' && <path class="mark" d={Array.from({ length: Math.floor((h - 10) / 10) }, (_, i) => `M${x} ${y + 10 + i * 10}h${isWide ? 8 : 6}`).join('')} />}
      {lane
        ? <>
          <rect class="letter-box" x={signX} y={signY} width={letter} height={letter} rx={lane === 'text' ? 4 : 0} />
          <text class="letter label" x={signX + letter / 2} y={signY + letter * 0.72} style={{ fontSize: `${letter * 0.62}px` }}>{lane[0]!.toUpperCase()}</text>
        </>
        : <path class="no-sign" d={`M${signX + 4} ${signY + 4}l${letter - 8} ${letter - 8}m0 ${8 - letter}l${8 - letter} ${letter - 8}`} />}
      <text class="name label" x={isWide ? signX + letter + 14 : mid(rect)} y={isWide ? y + h / 2 + size.way * 0.35 : y + h - 14} text-anchor={isWide ? 'start' : 'middle'} style={{ fontSize: `${size.way}px` }}>{name}</text>
    </g>
  );
}

/** The answer: large, with its source below it. An honest no has a dashed line where the source would be. */
function Answer({ rect, size, shape, told, shown, lane }: { rect: Rect; size: Sizes; shape: Shape; told: Told; shown: boolean; lane?: 'numbers' | 'text' }) {
  const { x, y, w, h } = rect;
  const left = x + size.pad;
  const room = w - 2 * size.pad;
  const isWide = shape === 'wide';
  const figure = told.way === 'figure' && told.big ? told.big.split(' ') : null;
  const lines = (part?: string) => (part ? wrap(part, room * 1.04, size.text) : []);
  // The question that the system asks back is a thing of its own, so it stands apart.
  const [words, asks] = [lines(told.words), lines(told.asks)];
  const bottom = y + h - size.pad;
  const stamp = told.publicSince ? `public since ${told.publicSince}` : '';
  const stampW = textWidth(stamp, size.small, true) + 18;
  const stampH = size.small + 13;
  const top = y + size.pad;
  return (
    <g class={`node answer${shown ? ' active' : ''}`} data-node="answer" data-lane={lane}>
      <Outline rect={rect} corner={4} />
      {!shown && <text class="label empty" x={mid(rect)} y={y + h / 2 + size.name * 0.35} text-anchor="middle" style={{ fontSize: `${size.name}px` }}>Answer</text>}
      <g class={`answer-in${shown ? '' : ' unseen'}`} key={told.way}>
        {figure && (isWide
          ? <>
            <text class="big" x={left - 2} y={top + size.big * 1.15} style={{ fontSize: `${size.big}px` }}>{figure[0]}</text>
            <text class="big" x={left} y={top + size.big * 1.95} style={{ fontSize: `${size.big * 0.62}px` }}>{figure.slice(1).join(' ')}</text>
          </>
          : <text class="big" x={left - 1} y={top + size.big * 1.05} style={{ fontSize: `${size.big}px` }}>{told.big}</text>)}
        {!figure && told.big && wrap(told.big, room, size.big * 0.6).map((line, i) => <text key={line} class="big" x={left} y={top + size.big * (0.75 + i * 0.7)} style={{ fontSize: `${size.big * 0.6}px` }}>{line}</text>)}
        {[...words, ...asks].map((line, i) => (
          <text key={line} class="said" x={left} y={top + (told.big ? size.big * 0.95 + size.textLine : size.text * 0.9) + (i + (i < words.length ? 0 : 0.7)) * size.textLine} style={{ fontSize: `${size.text}px` }}>{line}</text>
        ))}
        {told.source
          ? <>
            <text class="source" x={left} y={bottom - stampH - size.small * 1.95} style={{ fontSize: `${size.small}px` }}>{told.source}</text>
            <text class="source mono" x={left} y={bottom - stampH - size.small * 0.6} style={{ fontSize: `${size.small * 0.94}px` }}>{told.filing}</text>
            <rect class="stamp-frame" x={left} y={bottom - stampH} width={stampW} height={stampH} rx={2} />
            <text class="stamp-text" x={left + 9} y={bottom - stampH / 2 + size.small * 0.34} style={{ fontSize: `${size.small}px` }}>{stamp}</text>
          </>
          : <>
            <path class="no-source" d={`M${left} ${bottom - size.small * 1.9}h${room}`} />
            <text class="source" x={left} y={bottom - size.small * 0.3} style={{ fontSize: `${size.small}px` }}>No figure, so no source.</text>
          </>}
      </g>
    </g>
  );
}
