/**
 * The types of a scene (plan 5.3) and the check that keeps a scene honest.
 *
 * The one rule: a step is a COMPLETE PICTURE, not a movement. It states which boxes are lit,
 * which lines are drawn, where each token stands and which panel is open. The player draws
 * step n; CSS moves things from the last picture to this one.
 */

import type { NodeArt } from './node-art';

export type NodeId = string;
export type LineId = string;
export type TokenId = string;
/** A named point in a layout. Both layouts of a scene must define the same names. */
export type SpotId = string;
export type Point = [number, number];

export type Lane = 'numbers' | 'text' | 'agent' | 'graph';

export type Rect = { x: number; y: number; w: number; h: number };

export type Layout = {
  width: number;
  height: number;
  /** The visible part of the drawing area, without its empty margin. Default: all of it. */
  view?: Rect;
  boxes: Record<NodeId, Rect>;
  /** Corner points of each line, from its start to its end. The drawing rounds the corners. */
  lines: Record<LineId, Point[]>;
  spots?: Record<SpotId, Point>;
  /** Fixed sizes for tokens whose size carries a meaning, such as the pieces of a bar. A key `token@spot` holds for one place only. */
  tokenSizes?: Record<string, [number, number]>;
  /** Where the as-of line may stand. It is drawn on top of the box `above`, below the boxes after it. */
  sweep?: Rect & { above: NodeId };
  /** Many small points and links drawn inside a box. */
  webs?: Record<NodeId, Web>;
  /** Small rectangles drawn inside a box, to scale: the squares of a grid, the pieces of a bar. */
  tiles?: Record<NodeId, Tile[]>;
};

/** One path of rectangles that look the same. `look` is a CSS class, `turn` the place in a row of fades. */
export type Tile = { d: string; look: string; turn?: number };

/** Points as [x, y], and links as pairs of point numbers, in groups that are drawn one after the other. */
export type Web = { points: Point[]; groups: [number, number][][] };

/** A mark on a time axis. `at` is its share of the way from the first to the last day. */
export type Tick = { at: number; label: string };

export type SceneNode = {
  id: NodeId;
  name: string;
  /** One short line below the name. It wraps to the width of the box. */
  line?: string;
  lane?: Lane;
  /** Small stages drawn inside the box, in order. */
  parts?: string[];
  /** Parts per row, for each layout. Default: all in one row. */
  partsPerRow?: { wide: number; phone: number };
  /** Short strokes between the parts, when one leads to the next. */
  partsJoined?: boolean;
  /** On the wide layout the parts stand to the right of the name. */
  partsBeside?: boolean;
  /** `box` is a normal box, `tray` an open tray for tokens, `frame` a plain area, `axis` a time line. */
  look?: 'box' | 'tray' | 'frame' | 'axis';
  /** The marks of a node with the look `axis`. */
  ticks?: Tick[];
  /** Switched off in the default configuration. Shown as the word "off". */
  off?: boolean;
  /** Notes in the typeface for filing IDs and tags. */
  mono?: boolean;
  /** Notes stand beside the name instead of below it. */
  notesBeside?: boolean;
  /** A drawing inside the box: a ranked list, a ruler, marked text. It shows the notes in its own way. */
  art?: NodeArt;
  /** A node with an act is drawn only in steps of the same act, or of one of several. */
  act?: string | string[];
  /** The cell note of the box: what it is and why it is there. 40 words at most. May contain {values.x}. */
  explain?: { title: string; text: string; link?: { href: string; label: string } };
};

export type SceneLine = {
  id: LineId;
  from: NodeId;
  to: NodeId;
  /** Arrowheads at both ends. */
  both?: boolean;
  /** Drawn only while it is active, for rare paths that would clutter the resting picture. */
  onlyActive?: boolean;
  /**
   * Drawn on top of what it meets: with a gap where it crosses another line, like a bridge (list it
   * after the lines it crosses), and above the boxes if a part of it runs inside one.
   */
  over?: boolean;
  /** Overrides the lane colour of the scene. */
  lane?: Lane;
  act?: string;
};

export type Token = {
  id: TokenId;
  /** The middle of a box, a named spot, or a point. Prefer spots: they exist in both layouts. */
  at: NodeId | SpotId | Point;
  label: string;
  /**
   * `time` is a date stamp, `lane` is the scene's lane colour, `solid` the same, filled, `faint` was
   * looked at and does not fit, `lens` is an empty frame that lies around another token.
   */
  tone?: 'plain' | 'lane' | 'solid' | 'time' | 'faint' | 'lens';
  mono?: boolean;
  /** A second, quieter text after the label. The label then stands on the left. */
  detail?: string | { wide: string; phone: string };
  /** A new token arrives from these places, one copy from each, when stepping forward. */
  from?: SpotId[];
  /** Overrides the lane colour of the scene. */
  lane?: Lane;
  /** Travel along this line instead of straight, when stepping forward. */
  via?: LineId;
};

export type PanelRef = { kind: 'table' | 'passage' | 'json' | 'formula'; ref: string };

export type Step = {
  id: string;
  title: string;
  /** At most 160 characters. May contain {values.x}; digits may only come from there. */
  text: string;
  active: NodeId[];
  lines: LineId[];
  tokens: Token[];
  /** Lines of content written inside a box in this step. May contain {values.x}. */
  notes?: Record<NodeId, string[]>;
  /** Boxes that are not in the picture in this step. */
  absent?: NodeId[];
  /** Boxes that are there but not used: a dashed outline and quiet text. */
  muted?: NodeId[];
  /** The spot at which the as-of line stands. What lies right of it is shaded. */
  asOf?: SpotId;
  /** The line about the recording under the picture, if this step has another origin than the flow. May contain {values.x}. */
  recording?: string;
  panel?: PanelRef;
  /** Key of a glossary term to explain beside this step. */
  term?: string;
  act?: string;
  /** For example "HLD 8.3". */
  source: string;
};

export type Scene = {
  id: string;
  lane?: Lane;
  wide: Layout;
  phone: Layout;
  nodes: SceneNode[];
  lines: SceneLine[];
  /** Where tokens stand before step 1. Shown for a moment when the flow is played or replayed. */
  opening?: Picture;
  steps: Step[];
  /** The picture to remember. */
  remember: string;
  /** What each step lights on the system map, "you are here". */
  onMap: NodeId[];
};

/** The content of a panel, built from story data. The kind decides how it is drawn. */
export type Panel =
  | { kind: 'table'; caption: string; rows: { label: string; value: string; mono?: boolean; time?: boolean; /** Makes the value a link. */ href?: string }[] }
  | { kind: 'passage'; caption: string; text: string; origin: string; link?: { label: string; href: string } }
  | { kind: 'json'; caption: string; json: string }
  | {
      kind: 'formula';
      caption: string;
      terms: { sign: string; value: string; label: string; origin: string }[];
      result: { value: string; label: string };
    };

/** The part of a step that the drawing needs. */
export type Picture = Pick<Step, 'active' | 'lines' | 'tokens' | 'notes' | 'act' | 'absent' | 'muted' | 'asOf'> & {
  /** Takes the place of a box's short line, for the views and failures of the map. */
  says?: Record<NodeId, string>;
  /** Boxes that have stopped: dashed outline, grey marks. */
  stopped?: NodeId[];
  /** Small stages inside a box that are struck out. */
  stoppedParts?: Record<NodeId, string[]>;
};

export const MAX_STEP_TEXT = 160;
export const MAX_NOTE_WORDS = 40;

/** The boxes of a picture that can be seen in it and have a note. */
export const explained = (scene: Scene, picture: Picture) => scene.nodes.flatMap(({ id, act, lane, explain }) =>
  (explain && (!act || [act].flat().includes(picture.act ?? '')) && !picture.absent?.includes(id) ? [{ id, lane, ...explain }] : []));

/** Throws with every problem at once, so that a broken scene stops the build. */
export function checkScene(scene: Scene, panels: Record<string, Panel>, values: Record<string, unknown>): void {
  const problems: string[] = [];
  const nodeIds = new Set(scene.nodes.map((node) => node.id));
  const lineIds = new Set(scene.lines.map((line) => line.id));
  const known = (key: string) => key in values;

  for (const [name, layout] of [['wide', scene.wide], ['phone', scene.phone]] as const) {
    for (const id of nodeIds) if (!layout.boxes[id]) problems.push(`${name}: box "${id}" has no place`);
    for (const id of lineIds) if (!layout.lines[id]) problems.push(`${name}: line "${id}" has no points`);
  }

  const pictures: [string, Picture][] = scene.steps.map((step) => [`step "${step.id}"`, step]);
  if (scene.opening) pictures.unshift(['opening', scene.opening]);
  for (const [where, picture] of pictures) {
    for (const id of picture.active) if (!nodeIds.has(id)) problems.push(`${where}: unknown box "${id}"`);
    for (const id of picture.lines) if (!lineIds.has(id)) problems.push(`${where}: unknown line "${id}"`);
    for (const id of [...(picture.absent ?? []), ...(picture.muted ?? [])]) if (!nodeIds.has(id)) problems.push(`${where}: unknown box "${id}"`);
    if (picture.asOf) {
      for (const layout of [scene.wide, scene.phone]) if (!layout.sweep || !layout.spots?.[picture.asOf]) problems.push(`${where}: the as-of line has no place "${picture.asOf}" in both layouts`);
    }
    for (const id of Object.keys(picture.notes ?? {})) if (!nodeIds.has(id)) problems.push(`${where}: notes for unknown box "${id}"`);
    for (const token of picture.tokens) {
      if (token.via && !lineIds.has(token.via)) problems.push(`${where}: token "${token.id}" travels on unknown line "${token.via}"`);
      for (const spot of token.from ?? []) {
        if (!scene.wide.spots?.[spot] || !scene.phone.spots?.[spot]) problems.push(`${where}: token "${token.id}" comes from "${spot}", which is not in both layouts`);
      }
      if (typeof token.at !== 'string' || nodeIds.has(token.at)) continue;
      if (!scene.wide.spots?.[token.at] || !scene.phone.spots?.[token.at]) {
        problems.push(`${where}: token "${token.id}" stands at "${token.at}", which is not in both layouts`);
      }
    }
  }

  for (const { id, explain } of scene.nodes) {
    if (!explain) continue;
    for (const text of [explain.title, explain.text]) {
      for (const match of text.matchAll(/\{values\.([\w-]+)\}/g)) if (!known(match[1]!)) problems.push(`note of "${id}": the story has no value "${match[1]}"`);
      if (/\d/.test(text.replace(/\{[^}]*\}/g, ''))) problems.push(`note of "${id}": a digit is typed into "${text}"; take it from the story`);
    }
    if (fill(explain.text, values, true).split(/\s+/).length > MAX_NOTE_WORDS) problems.push(`note of "${id}": more than ${MAX_NOTE_WORDS} words`);
  }

  const ids = new Set<string>();
  for (const step of scene.steps) {
    const where = `step "${step.id}"`;
    if (ids.has(step.id)) problems.push(`${where}: the id is used twice`);
    ids.add(step.id);
    if (!step.source) problems.push(`${where}: no source`);
    if (fill(step.text, values, true).length > MAX_STEP_TEXT) problems.push(`${where}: text is longer than ${MAX_STEP_TEXT} characters`);
    if (step.panel) {
      const panel = panels[step.panel.ref];
      if (!panel) problems.push(`${where}: unknown panel "${step.panel.ref}"`);
      else if (panel.kind !== step.panel.kind) problems.push(`${where}: panel "${step.panel.ref}" is a ${panel.kind}`);
    }
    const written = [
      step.title, step.text, step.recording ?? '', ...Object.values(step.notes ?? {}).flat(),
      ...step.tokens.flatMap((token) => [token.label, ...detailsOf(token)]),
    ];
    for (const text of written) {
      for (const match of text.matchAll(/\{values\.([\w-]+)\}/g)) {
        if (!known(match[1]!)) problems.push(`${where}: the story has no value "${match[1]}"`);
      }
      if (/\d/.test(text.replace(/\{[^}]*\}/g, ''))) problems.push(`${where}: a digit is typed into "${text}"; take it from the story`);
    }
  }
  if (problems.length) throw new Error(`Scene "${scene.id}" is not valid:\n- ${problems.join('\n- ')}`);
}

const detailsOf = ({ detail }: Token): string[] => (detail === undefined ? [] : typeof detail === 'string' ? [detail] : [detail.wide, detail.phone]);

/** Replaces {values.x} with the value of the story. */
export function fill(text: string, values: Record<string, unknown>, lenient = false): string {
  return text.replace(/\{values\.([\w-]+)\}/g, (_, key: string) => {
    if (key in values) return String(values[key]);
    if (lenient) return '';
    throw new Error(`The story has no value "${key}"`);
  });
}

/** The scene with every {values.x} replaced: what the browser receives. */
export function resolveScene(scene: Scene, values: Record<string, unknown>): Scene {
  const fillDetail = (detail: NonNullable<Token['detail']>) =>
    typeof detail === 'string' ? fill(detail, values) : { wide: fill(detail.wide, values), phone: fill(detail.phone, values) };
  const picture = <T extends Picture>(source: T): T => ({
    ...source,
    tokens: source.tokens.map((token) => ({ ...token, label: fill(token.label, values), ...(token.detail !== undefined && { detail: fillDetail(token.detail) }) })),
    notes: source.notes && Object.fromEntries(Object.entries(source.notes).map(([id, lines]) => [id, lines.map((line) => fill(line, values))])),
  });
  return {
    ...scene,
    nodes: scene.nodes.map((node) => (node.explain ? { ...node, explain: { ...node.explain, title: fill(node.explain.title, values), text: fill(node.explain.text, values) } } : node)),
    opening: scene.opening && picture(scene.opening),
    steps: scene.steps.map((step) => ({
      ...picture(step), title: fill(step.title, values), text: fill(step.text, values), recording: step.recording && fill(step.recording, values),
    })),
  };
}
