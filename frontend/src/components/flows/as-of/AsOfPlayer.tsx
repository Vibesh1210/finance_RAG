/**
 * The player of the as-of flow. It is the normal player; in one step the reader moves the date.
 * The date only changes the scene that the player receives, so every date is a complete picture.
 */
import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import type { TargetedPointerEvent } from 'preact';
import { longDate } from '../../../lib/links';
import type { Panel, Scene } from '../../../lib/scene';
import { DAY, shownOn, withDate, type Drag } from '../../../scenes/as-of-date';
import FlowPlayer, { type TermText } from '../../FlowPlayer';

type Props = { scene: Scene; panels: Record<string, Panel>; terms: Record<string, TermText>; recording: string; drag: Drag };

const dayOf = (iso: string) => Math.round(Date.parse(iso) / DAY);
const isoOf = (day: number) => new Date(day * DAY).toISOString().slice(0, 10);

export default function AsOfPlayer({ scene, panels, terms, recording, drag }: Props) {
  const start = drag.stops[0]!.as_of;
  const [date, setDate] = useState(start);
  const [held, setHeld] = useState(false);
  const shown = useMemo(() => withDate(scene, drag, date), [scene, drag, date]);
  const [first, last] = [dayOf(drag.from), dayOf(drag.to)];
  const move = (day: number) => setDate(isoOf(Math.max(first, Math.min(last, day))));

  const follow = (event: TargetedPointerEvent<HTMLDivElement>, svg: SVGSVGElement) => {
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM()!.inverse());
    const track = drag.tracks[svg.dataset.shape as 'wide' | 'phone'];
    move(Math.round(first + ((point.x - track.x) / track.w) * (last - first)));
  };
  const grip = (event: TargetedPointerEvent<HTMLDivElement>): SVGSVGElement | null => {
    const target = event.target as Element;
    // The slider exists only in the step in which the date can be moved.
    if (!event.currentTarget.querySelector('.date-slider')) return null;
    return target.closest('.as-of-line, [data-token="as-of"]')?.closest('svg') ?? null;
  };
  const dragged = useRef<SVGSVGElement | null>(null);
  const release = () => { dragged.current = null; setHeld(false); };

  return (
    <div
      class={`as-of-player${held ? ' held' : ''}`}
      onPointerDown={(event) => {
        const svg = grip(event);
        if (!svg || event.button !== 0) return;
        event.preventDefault();
        event.currentTarget.setPointerCapture(event.pointerId);
        dragged.current = svg;
        setHeld(true);
      }}
      onPointerMove={(event) => { if (dragged.current) follow(event, dragged.current); }}
      onPointerUp={release}
      onPointerCancel={release}
    >
      <FlowPlayer
        scene={shown} panels={panels} terms={terms} recording={recording}
        extra={(step) => step.id === drag.step && (
          <DateSlider drag={drag} day={dayOf(date)} first={first} last={last} move={move} hold={setHeld} reset={() => setDate(start)} />
        )}
      />
    </div>
  );
}

type SliderProps = { drag: Drag; day: number; first: number; last: number; move: (day: number) => void; hold: (held: boolean) => void; reset: () => void };

/** The same movement by keyboard, by touch and by three buttons. */
function DateSlider({ drag, day, first, last, move, hold, reset }: SliderProps) {
  useEffect(() => reset, []); // when the reader leaves the step, it is as before
  const date = isoOf(day);
  return (
    <div class="date-slider js-only" onKeyDown={(event) => { if (event.key !== 'Tab') event.stopPropagation(); }}>
      <label class="small" for="as-of-slider">As-of date</label>
      <input
        id="as-of-slider" type="range" min={first} max={last} step={1} value={day}
        aria-valuetext={`${longDate(date)}: ${shownOn(drag, date).display}`}
        onInput={(event) => move(Number(event.currentTarget.value))}
        onPointerDown={() => hold(true)} onPointerUp={() => hold(false)} onPointerCancel={() => hold(false)}
      />
      <div class="date-stops" role="group" aria-label="Go to a date">
        {drag.stops.map((stop) => (
          <button type="button" key={stop.as_of} aria-pressed={stop.as_of === date} onClick={() => move(dayOf(stop.as_of))}>{stop.label}</button>
        ))}
      </div>
    </div>
  );
}
