/**
 * The system map with the parts that do not exist yet. The map itself is the one of system-map.ts:
 * on the wide drawing no box moves, and the outlines stand in its free places. The phone drawing
 * has no free places, so its rows move apart; their order and their size stay.
 */
import type { Layout, NodeId, Point, Rect, Scene } from '../lib/scene';
import { systemMap } from './system-map';

/** An outline, and the way from it to the box that it plugs into. */
export type Place = Rect & { plug?: Point[] };
type Shape = 'wide' | 'phone';

const at = (x: number, y: number, w: number, h: number, ...plug: Point[]): Place => ({ x, y, w, h, plug: plug.length ? plug : undefined });

const wide: Record<string, Place> = {
  // Left and right of "Ways in"
  cloud: at(40, 20, 270, 28, [310, 34], [330, 34]),
  login: at(40, 56, 270, 28, [310, 70], [330, 70]),
  'answer-cache': at(890, 20, 270, 28, [890, 34], [870, 34]),
  'follow-up': at(890, 56, 270, 28, [890, 70], [870, 70]),
  // Beside "Configuration" and "Trace", above the lines to the router
  'missing-rows': at(290, 128, 176, 32, [290, 144], [270, 144]),
  'live-monitoring': at(734, 118, 176, 44, [910, 144], [930, 144]),
  // Above the graph lane, between the lines from the router
  'larger-graph': at(542, 220, 114, 44, [600, 264], [600, 275]),
  // Above the text lane
  'tables-and-notes': at(728, 184, 196, 44, [850, 228], [850, 275]),
  streaming: at(980, 226, 180, 28, [1070, 254], [1070, 275]),
  // Below the numbers lane, on both sides of its line to the database
  'share-prices': at(56, 403, 103, 44, [56, 425], [48, 425], [48, 385]),
  'press-release-figures': at(56, 457, 103, 64, [56, 489], [48, 489], [48, 385]),
  'segment-figures': at(190, 403, 118, 44, [190, 425], [179, 425], [179, 385]),
  'reported-then-and-now': at(190, 457, 118, 64, [190, 489], [179, 489], [179, 385]),
  // Below the gateway
  'gpu-models': at(330, 528, 190, 28, [425, 528], [425, 515]),
  'hosted-llm': at(540, 528, 140, 28, [610, 528], [610, 515]),
  'training-the-embedder': at(700, 528, 190, 28, [795, 528], [795, 515]),
  // Below the database
  'automatic-loading': at(50, 647, 204, 26, [152, 647], [152, 635]),
  'split-index': at(274, 647, 216, 26, [382, 647], [382, 635]),
  // On no box
  'larger-question-set': at(40, 764, 260, 28),
};

/** Room between the rows of the phone drawing: everything from `from` on moves down by `by`. */
const ROOM = [
  { from: 100, by: 156 }, // below "Ways in", and above "Configuration" and "Trace"
  { from: 415, by: 140 }, // below the numbers lane
  { from: 620, by: 52 }, // below the graph lane
  { from: 780, by: 88 }, // below the text lane
  { from: 890, by: 100 }, // below the gateway
  { from: 1040, by: 98 }, // below the database
];
const down = (y: number) => y + ROOM.reduce((sum, { from, by }) => sum + (y >= from ? by : 0), 0);

/** Two outlines side by side, with their ways along the outer edges, so that the middle line stays free. */
const pair = (boxBottom: number, y: number, h: number, edge: { left: number; right: number }, side: 'left' | 'right'): Place => {
  const middle = y + h / 2;
  const w = 172 - edge.left - 10;
  return side === 'left'
    ? at(edge.left + 10, y, w, h, [edge.left + 10, middle], [edge.left, middle], [edge.left, boxBottom])
    : at(edge.right - 10 - w, y, w, h, [edge.right - 10, middle], [edge.right, middle], [edge.right, boxBottom]);
};
const FULL = { left: 14, right: 346 };
const LANE = { left: 50, right: 306 };
const below = (box: NodeId) => down(systemMap.phone.boxes[box]!.y) + systemMap.phone.boxes[box]!.h;
const ways = below('ways-in');
const numbers = below('numbers');
const graph = below('graph');
const text = below('text');
const gateway = below('gateway');
const database = below('database');
const top = down(systemMap.phone.boxes.trace!.y);
const end = below('loading');

const phone: Record<string, Place> = {
  cloud: pair(ways, ways + 8, 44, FULL, 'left'),
  login: pair(ways, ways + 8, 44, FULL, 'right'),
  'answer-cache': pair(ways, ways + 60, 44, FULL, 'left'),
  'follow-up': pair(ways, ways + 60, 44, FULL, 'right'),
  'missing-rows': at(8, top - 54, 160, 44, [88, top - 10], [88, top]),
  'live-monitoring': at(192, top - 54, 160, 44, [272, top - 10], [272, top]),
  'segment-figures': pair(numbers, numbers + 8, 44, LANE, 'left'),
  'share-prices': pair(numbers, numbers + 8, 44, LANE, 'right'),
  'reported-then-and-now': pair(numbers, numbers + 60, 84, LANE, 'left'),
  'press-release-figures': pair(numbers, numbers + 60, 84, LANE, 'right'),
  'larger-graph': pair(graph, graph + 8, 44, LANE, 'left'),
  streaming: pair(text, text + 8, 84, LANE, 'left'),
  'tables-and-notes': pair(text, text + 8, 84, LANE, 'right'),
  'gpu-models': pair(gateway, gateway + 8, 44, LANE, 'left'),
  'hosted-llm': pair(gateway, gateway + 8, 44, LANE, 'right'),
  'training-the-embedder': pair(gateway, gateway + 60, 44, LANE, 'left'),
  // The lines from "Loading" run on the right.
  'automatic-loading': at(24, database + 8, 176, 44, [24, database + 30], [14, database + 30], [14, database]),
  'split-index': at(24, database + 60, 176, 44, [200, database + 82], [207, database + 82], [207, database]),
  'larger-question-set': at(8, end + 22, 344, 44),
};

export const futurePlaces: Record<Shape, Record<string, Place>> = { wide, phone };

const phoneLayout: Layout = {
  ...systemMap.phone,
  height: end + 70,
  view: { ...systemMap.phone.view!, h: end + 70 - systemMap.phone.view!.y },
  boxes: Object.fromEntries(Object.entries(systemMap.phone.boxes).map(([id, box]) => [id, { ...box, y: down(box.y) }])),
  lines: Object.fromEntries(Object.entries(systemMap.phone.lines).map(([id, points]) => [id, points.map(([x, y]): Point => [x, down(y)])])),
};

export const futureMap: Scene = {
  ...systemMap,
  id: 'future-map',
  wide: { ...systemMap.wide, height: 800, view: { ...systemMap.wide.view!, h: 780 } },
  phone: phoneLayout,
};

/** Stops the build if a card of the data has no outline in one of the drawings. */
export function checkPlaces(ids: string[]): void {
  const missing = (['wide', 'phone'] as const).flatMap((shape) => ids.filter((id) => !futurePlaces[shape][id]).map((id) => `${shape}: ${id}`));
  if (missing.length) throw new Error(`src/scenes/future-map.ts has no place for these cards of future.json:\n- ${missing.join('\n- ')}`);
}
