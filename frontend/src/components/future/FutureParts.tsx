/** The parts that are not built, as dashed outlines over the system map. The chosen one is drawn into place. */
import { linePath, wrap } from '../../lib/geometry';
import type { FutureCard } from '../../lib/future';
import type { Rect } from '../../lib/scene';
import type { Place } from '../../scenes/future-map';

const SIZE = 14;
const LINE = 17;

type Props = { cards: FutureCard[]; places: Record<string, Place>; view: Rect; shape: 'wide' | 'phone'; chosen: string | null };

export function FutureParts({ cards, places, view, shape, chosen }: Props) {
  return (
    <svg class="future-parts" viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`} aria-hidden="true" data-shape={shape}>
      {cards.map((card) => <Outline key={card.id} card={card} place={places[card.id]!} shape={shape} chosen={card.id === chosen} />)}
    </svg>
  );
}

function Outline({ card, place: { x, y, w, h, plug }, shape, chosen }: { card: FutureCard; place: Place; shape: string; chosen: boolean }) {
  const lines = wrap(card.title, w - 10, SIZE);
  const first = y + h / 2 + 5 - ((lines.length - 1) * LINE) / 2;
  const frame = { x, y, width: w, height: h, rx: 4 };
  const mask = `future-${shape}-${card.id}`;
  // The way starts at the outline. It meets the box at its tip; without room it is cut at its start.
  const [start, bend, tip] = [plug?.[0], plug?.[1], plug?.at(-1)];
  return (
    <g class={`future-part${chosen ? ' chosen' : ''}${card.noRoom ? ' no-room' : ''}`} data-part={card.id} data-lane={card.box?.lane}>
      {plug && <path class="way" d={linePath(plug)} />}
      <rect class="frame" {...frame} />
      {chosen && (
        <>
          {/* A dashed line cannot be drawn by its own dashes. So a solid line uncovers it. */}
          <mask id={mask} maskUnits="userSpaceOnUse" x={x - 40} y={y - 160} width={w + 80} height={h + 260}>
            <rect class="uncover" {...frame} pathLength={1} />
            {plug && <path class="uncover late" d={linePath(plug)} pathLength={1} />}
          </mask>
          <rect class="wash" {...frame} />
          <g mask={`url(#${mask})`}>
            <rect class="drawn-frame" {...frame} />
            {plug && <path class="drawn-way" d={linePath(plug)} />}
          </g>
        </>
      )}
      {start && bend && tip && (card.noRoom
        ? <path class="no-plug" d={cross((start[0] + bend[0]) / 2, (start[1] + bend[1]) / 2)} />
        : <circle class="plug" cx={tip[0]} cy={tip[1]} r={4} />)}
      {lines.map((line, i) => <text key={line} x={x + w / 2} y={first + i * LINE}>{line}</text>)}
    </g>
  );
}

const cross = (x: number, y: number) => `M${x - 4} ${y - 4}l8 8M${x + 4} ${y - 4}l-8 8`;
