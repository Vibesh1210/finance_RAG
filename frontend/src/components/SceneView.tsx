/**
 * Draws one picture of a scene as SVG. The map, the small map and every flow use this one
 * component, so a box looks the same everywhere. It holds no state: same input, same picture.
 */
import { bridges, headPath, linePath, runsInside, textWidth, wrap } from '../lib/geometry';
import type { Layout, Picture, Point, Rect, Scene, SceneLine, SceneNode, Token } from '../lib/scene';
import { AsOfLine } from './flows/as-of/AsOfLine';
import { TimeAxis } from './flows/as-of/TimeAxis';
import { CompanyWeb } from './flows/graph/CompanyWeb';
import { NodeArtView } from './flows/NodeArt';
import { Tiles } from './flows/chunking/Tiles';

const NAME_SIZE = 16;
const SMALL_SIZE = 15;
const NOTE_LINE = 23;
const CORNERS: Record<string, number> = { numbers: 0, text: 4, agent: 4, graph: 18 };

type Shape = 'wide' | 'phone';

type Props = {
  scene: Scene;
  picture: Picture;
  shape: Shape;
  /** Shapes only, for "you are here". */
  mini?: boolean;
  /** A picture that does not change, or not yet: what cannot be seen is left out. That halves its weight. */
  still?: boolean;
};

export const viewOf = (layout: Layout): Rect => layout.view ?? { x: 0, y: 0, w: layout.width, h: layout.height };

export function SceneView({ scene, picture, shape, mini = false, still = false }: Props) {
  const layout = scene[shape];
  const view = viewOf(layout);
  const away = (act?: string | string[], id?: string) =>
    ((act && ![act].flat().includes(picture.act ?? '')) || (id && picture.absent?.includes(id)) ? ' away' : '');
  const unseen = (line: SceneLine, layer: 'rest' | 'drawn') => still
    && (mini || Boolean(away(line.act)) || (layer === 'drawn' ? !picture.lines.includes(line.id) : Boolean(line.onlyActive)));
  const boxes = Object.values(layout.boxes);
  const isInside = (line: SceneLine) => Boolean(line.over) && runsInside(layout.lines[line.id]!, boxes);
  /** The lines that a line lies over: those before it in the list, if they can be seen together with it. */
  const under = (line: SceneLine, i: number) => scene.lines.slice(0, i)
    .filter((other) => !other.onlyActive && (!other.act || !line.act || other.act === line.act))
    .map((other) => layout.lines[other.id]!);
  // Two layers, so that a resting line never covers the lit part of a shared way.
  const linesOf = (inside: boolean) => (['rest', 'drawn'] as const).map((layer) => scene.lines.map((line, i) => isInside(line) === inside && !unseen(line, layer) && (
    <g key={`${layer} ${line.id}`} class={`act${away(line.act)}`}>
      <Link line={line} points={layout.lines[line.id]!} active={picture.lines.includes(line.id)} mini={mini} layer={layer} inside={inside} under={line.over ? under(line, i) : undefined} />
    </g>
  )));
  return (
    <svg class={`scene ${mini ? 'mini' : ''}`} viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`} aria-hidden="true" data-shape={shape} data-scene={scene.id}>
      {linesOf(false)}
      {scene.nodes.map((node) => (
        <>
          {!(still && away(node.act, node.id)) && <g key={node.id} class={`act${away(node.act, node.id)}${picture.muted?.includes(node.id) ? ' muted' : ''}`}>
            {node.look === 'axis'
              ? <TimeAxis node={node} rect={layout.boxes[node.id]!} />
              : <Box node={node} rect={layout.boxes[node.id]!} active={picture.active.includes(node.id)} notes={picture.notes?.[node.id]} says={picture.says?.[node.id]} stopped={picture.stopped?.includes(node.id)} stoppedParts={picture.stoppedParts?.[node.id]} shape={shape} mini={mini} still={still} />}
            {layout.webs?.[node.id] && <CompanyWeb web={layout.webs[node.id]!} active={picture.active.includes(node.id)} />}
            {layout.tiles?.[node.id] && <Tiles tiles={layout.tiles[node.id]!} />}
          </g>}
          {layout.sweep?.above === node.id && picture.asOf && (
            <AsOfLine id={`${scene.id}-${shape}`} frame={layout.sweep} x={layout.spots![picture.asOf]![0]} />
          )}
        </>
      ))}
      {linesOf(true)}
      {picture.tokens.map((token) => (
        <Chip key={token.id} token={token} layout={layout} shape={shape} />
      ))}
      {/* Further copies of a token that arrives from several places. They are seen only on the way. */}
      {!still && picture.tokens.flatMap((token) => (token.from ?? []).slice(1).map((_, i) => (
        <Chip key={`${token.id}+${i + 1}`} token={token} layout={layout} shape={shape} copy={i + 1} />
      )))}
    </svg>
  );
}

type LinkProps = { line: SceneLine; points: Point[]; active: boolean; mini: boolean; layer: 'rest' | 'drawn'; inside: boolean; under?: Point[][] };

function Link({ line, points, active, mini, layer, inside, under = [] }: LinkProps) {
  if (mini) return null;
  const path = linePath(points, line.both);
  const heads = [headPath(points.at(-2)!, points.at(-1)!)];
  if (line.both) heads.push(headPath(points[1]!, points[0]!));
  return (
    <g class={`link${active ? ' active' : ''}${line.onlyActive ? ' only-active' : ''}${inside ? ' inside' : ''}`} data-line={line.id} data-lane={line.lane}>
      {layer === 'rest'
        ? <>
          {under.length > 0 && <path class="bridge" d={bridges(points, under)} />}
          <path class="rest" d={path} />
          {heads.map((head) => <path class="rest-head" d={head} />)}
        </>
        : <>
          <path class="drawn" d={path} pathLength={1} />
          {heads.map((head) => <path class="drawn-head" d={head} />)}
        </>}
    </g>
  );
}

/** The second sign of a lane beside its colour: a ruled edge for text, a double edge for the agent. */
function LaneMark({ node, rect: { x, y, w, h } }: { node: SceneNode; rect: Rect }) {
  if (node.lane === 'agent') return <rect class="mark" x={x + 4} y={y + 4} width={w - 8} height={h - 8} rx={2} />;
  if (node.lane !== 'text') return null;
  const rules = Array.from({ length: Math.floor((h - 10) / 10) }, (_, i) => y + 10 + i * 10);
  return <path class="mark" d={rules.map((at) => `M${x} ${at}h7`).join('')} />;
}

type BoxProps = { node: SceneNode; rect: Rect; active: boolean; notes?: string[]; says?: string; stopped?: boolean; stoppedParts?: string[]; shape: Shape; mini: boolean; still: boolean };

function Box({ node, rect, active, notes, says, stopped, stoppedParts, shape, mini, still }: BoxProps) {
  const { x, y, w, h } = rect;
  const outline = { x, y, width: w, height: h, rx: node.lane ? CORNERS[node.lane] : 4 };
  return (
    <g class={`node ${node.look ?? 'box'}${active ? ' active' : ''}${stopped ? ' stopped' : ''}`} data-lane={node.lane} data-node={node.id}>
      <rect class="shape" {...outline} />
      <LaneMark node={node} rect={rect} />
      {(active || !still) && (
        <g class="lit">
          <rect class="wash" {...outline} />
          <rect class="outline" {...outline} />
          <LaneMark node={node} rect={rect} />
        </g>
      )}
      {mini
        ? node.lane && <text class="letter" x={x + w / 2} y={y + h / 2 + 25}>{node.lane[0]!.toUpperCase()}</text>
        : (
          <>
            {node.art?.kind !== 'stage' && <BoxText node={says ? { ...node, line: says } : node} rect={rect} notes={node.art ? undefined : notes} stoppedParts={stoppedParts} shape={shape} />}
            {node.art && <NodeArtView art={node.art} name={node.name} rect={rect} notes={notes ?? []} shape={shape} />}
          </>
        )}
    </g>
  );
}

function BoxText({ node, rect: { x, y, w, h }, notes, stoppedParts, shape }: { node: SceneNode; rect: Rect; notes?: string[]; stoppedParts?: string[]; shape: Shape }) {
  const pad = node.lane === 'text' || node.lane === 'agent' ? 17 : 14;
  const left = x + pad;
  const nameX = node.lane ? left + 30 : left;
  const beside = Boolean(node.parts && node.partsBeside && shape === 'wide');
  const alone = !node.line && !node.parts && !(notes?.length && !node.notesBeside) && !node.look && !node.art;
  // Notes beside a name stand in the middle of a flat box, and at the top of a tall one.
  const nameY = alone || (node.notesBeside && h < 72) ? y + h / 2 + 6 : y + (node.look === 'tray' ? 21 : 26);
  const nameWidth = textWidth(node.name, NAME_SIZE) * 1.05;
  const about = node.line ? wrap(node.line, (beside ? 230 : w) - 2 * pad, SMALL_SIZE) : [];
  const noteX = node.notesBeside ? nameX + (node.name ? nameWidth + 14 : 0) : left;
  const noteY = node.notesBeside ? nameY : nameY + (node.name ? 24 : 0) + about.length * 20;
  const noteLines = notes?.flatMap((note) => (node.mono ? [note] : wrap(note, x + w - pad - noteX, NAME_SIZE)));
  const offFits = nameX + nameWidth + 12 + 24 < x + w - pad;
  return (
    <>
      {node.lane && node.name && (
        <g>
          <rect class="letter-box" x={left} y={nameY - 17} width={22} height={22} rx={Math.min(CORNERS[node.lane]!, 11)} />
          <text class="letter label" x={left + 11} y={nameY - 1}>{node.lane[0]!.toUpperCase()}</text>
        </g>
      )}
      {node.name && <text class="name label" x={nameX} y={nameY}>{node.name}</text>}
      {node.off && <text class="off label" text-anchor="end" x={x + w - pad} y={offFits ? nameY : y + h - 12}>off</text>}
      {about.map((line, i) => <text class="about label" x={left} y={nameY + 22 + i * 20}>{line}</text>)}
      {noteLines?.map((note, i) => (
        <text key={note} class={`note${node.mono ? ' mono' : ''}`} x={noteX} y={noteY + i * NOTE_LINE}>{note}</text>
      ))}
      {node.parts && (
        <Parts node={node} shape={shape} stopped={stoppedParts} area={beside ? { x: x + 250, y: y + 11, w: w - 264, h: h - 22 } : partsArea(node, shape, { x: left, y, w: w - 2 * pad, h })} even={beside} />
      )}
    </>
  );
}

const PART_HEIGHT = 30;
const PART_SIZE = 14;
const rowsOf = (node: SceneNode, shape: Shape) => Math.ceil(node.parts!.length / (node.partsPerRow?.[shape] ?? node.parts!.length));

function partsArea(node: SceneNode, shape: Shape, box: Rect): Rect {
  const height = rowsOf(node, shape) * (PART_HEIGHT + 6) - 6;
  return { x: box.x, y: box.y + box.h - height - 11, w: box.w, h: height };
}

/** Small stages in a row. Each is as wide as its word needs, and the row fills the area. */
function Parts({ node, shape, area, even, stopped = [] }: { node: SceneNode; shape: Shape; area: Rect; even: boolean; stopped?: string[] }) {
  const parts = node.parts!;
  const perRow = node.partsPerRow?.[shape] ?? parts.length;
  const gap = even ? 24 : 6;
  const height = even ? area.h : PART_HEIGHT;
  const rows = Array.from({ length: rowsOf(node, shape) }, (_, i) => parts.slice(i * perRow, (i + 1) * perRow));
  return (
    <>
      {rows.map((row, r) => {
        const widths = row.map((part) => (even ? 1 : textWidth(part, PART_SIZE) + 10));
        const share = (area.w - gap * (row.length - 1)) / widths.reduce((sum, width) => sum + width, 0);
        let at = area.x;
        return row.map((part, i) => {
          const [partX, width] = [at, widths[i]! * share];
          at += width + gap;
          const top = area.y + r * (PART_HEIGHT + 6);
          return (
            <g class={stopped.includes(part) ? 'part-stopped' : undefined}>
              {i > 0 && node.partsJoined && <path class="part-join" d={`M${partX - gap} ${top + height / 2}h${gap}`} />}
              <rect class="part" x={partX} y={top} width={width} height={height} rx={2} />
              <text class="part-name label" x={partX + width / 2} y={top + height / 2 + 5}>{part}</text>
              {stopped.includes(part) && <path class="strike" d={`M${partX + 3} ${top + height / 2}h${width - 6}`} />}
            </g>
          );
        });
      })}
    </>
  );
}

export function tokenPoint(token: Token, layout: Layout): Point {
  if (typeof token.at !== 'string') return token.at;
  const spot = layout.spots?.[token.at];
  if (spot) return spot;
  const box = layout.boxes[token.at]!;
  return [box.x + box.w / 2, box.y + box.h / 2];
}

export const CHIP_HEIGHT = 30;

function Chip({ token, layout, shape, copy }: { token: Token; layout: Layout; shape: Shape; copy?: number }) {
  const [x, y] = tokenPoint(token, layout);
  const fixed = layout.tokenSizes?.[`${token.id}@${token.at}`] ?? layout.tokenSizes?.[token.id];
  const detail = typeof token.detail === 'object' ? token.detail[shape] : token.detail;
  const [w, h] = fixed ?? [textWidth(token.label, token.mono ? 14 : 15, token.mono) * 1.02 + 16, CHIP_HEIGHT];
  return (
    <g class={`token ${token.tone ?? 'plain'}${copy ? ' copy' : ''}`} data-token={copy ? `${token.id}+${copy}` : token.id} data-lane={token.lane} style={{ transform: `translate(${x}px, ${y}px)` }}>
      <rect class="chip" x={-w / 2} y={-h / 2} width={w} height={h} rx={detail !== undefined ? 4 : fixed ? 2 : 6} />
      {token.tone === 'lens' && <path class="handle" d={`M${w / 2 - 3} ${h / 2 - 3}l11 11`} />}
      {detail !== undefined && (
        <text key={`${token.label} ${detail}`} class="in-row" x={-w / 2 + 7} y={5}>
          <tspan class="mono">{token.label}</tspan>{detail && <tspan class="detail" dx={6}>{detail}</tspan>}
        </text>
      )}
      {detail === undefined && token.label && <text key={token.label} class={token.mono ? 'mono' : undefined} y={5}>{token.label}</text>}
    </g>
  );
}
