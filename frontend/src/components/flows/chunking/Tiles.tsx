/** Small rectangles inside a box, drawn to scale: the squares of a vector, the chunks of a section, the parts of a filing. */
import type { Tile } from '../../../lib/scene';

export function Tiles({ tiles }: { tiles: Tile[] }) {
  return (
    <g class="tiles">
      {tiles.map((tile, i) => <path key={i} class={`tile ${tile.look}`} style={{ '--turn': tile.turn ?? 0 }} d={tile.d} />)}
    </g>
  );
}
