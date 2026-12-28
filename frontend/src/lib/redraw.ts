/**
 * What the practice tools take from a scene: the pictures to redraw, and three choices for
 * "What happens next?". Pure functions, so that tests and the build can use them too.
 */
import type { NodeId, Picture, Scene, SceneNode, Step } from './scene';

export type RedrawPicture = {
  /** The step whose boxes are shown. The map has none, and one picture. */
  id: string;
  /** What this part of a flow is about: the title of its first step. */
  about?: string;
  /** The complete picture, shown once every label is in place. */
  whole: Picture;
  /** The boxes whose label is asked. A box that an earlier picture has asked keeps its label. */
  asked: NodeId[];
};

/** Fewer boxes than this are no exercise. */
const ENOUGH = 3;

const visible = (node: SceneNode, step: Step) =>
  (!node.act || [node.act].flat().includes(step.act ?? '')) && !step.absent?.includes(node.id);

/** One picture for each act of a scene: the step in which most named boxes are visible. */
export function redrawPictures(scene: Scene): RedrawPicture[] {
  const named = scene.nodes.filter((node) => node.name);
  if (!scene.steps.length) return [{ id: 'whole', whole: { active: [], lines: [], tokens: [] }, asked: named.map((node) => node.id) }];
  const known = new Set<NodeId>();
  const pictures: RedrawPicture[] = [];
  for (const act of new Set(scene.steps.map((step) => step.act))) {
    const steps = scene.steps.filter((step) => step.act === act);
    const boxesOf = (step: Step) => named.filter((node) => visible(node, step)).map((node) => node.id);
    const best = steps.reduce((most, step) => (boxesOf(step).length >= boxesOf(most).length ? step : most));
    const asked = boxesOf(best).filter((id) => !known.has(id));
    if (asked.length < ENOUGH) continue;
    asked.forEach((id) => known.add(id));
    pictures.push({ id: best.id, about: steps[0]!.title, whole: best, asked });
  }
  return pictures;
}

/** The picture that belongs to a step, or the first one if its own is too small to be asked. */
export function pictureOfStep(scene: Scene, pictures: RedrawPicture[], index: number): number {
  const act = scene.steps[index]?.act;
  return Math.max(0, pictures.findIndex((picture) => scene.steps.find((step) => step.id === picture.id)?.act === act));
}

/** The scene as it is drawn while some labels are still open. */
export function withoutLabels(scene: Scene, { whole, asked }: RedrawPicture, shown: ReadonlySet<NodeId>): { scene: Scene; picture: Picture } {
  const nodes = scene.nodes.map((node): SceneNode => {
    if (asked.includes(node.id) && !shown.has(node.id)) {
      const { line, parts, art, off, ...rest } = node;
      return { ...rest, name: '', art: art?.kind === 'stage' ? art : undefined };
    }
    // Lists and rulers make no sense without the chips in them, so a named box shows its name only.
    return node.name && node.art?.kind !== 'stage' ? { ...node, art: undefined } : node;
  });
  const unnamed = new Set(scene.nodes.filter((node) => !node.name).map((node) => node.id));
  const notes = Object.fromEntries(Object.entries(whole.notes ?? {}).filter(([id]) => unnamed.has(id)));
  return { scene: { ...scene, nodes }, picture: { act: whole.act, absent: whole.absent, asOf: whole.asOf, notes, active: [], lines: [], tokens: [] } };
}

/** The boxes that a box is joined with. A reader who cannot see the picture gets this in words. */
export function neighbours(scene: Scene, picture: RedrawPicture, id: NodeId): { from: NodeId[]; to: NodeId[] } {
  const lines = scene.lines.filter((line) => !line.act || line.act === picture.whole.act);
  const inside = (other: NodeId) => picture.asked.includes(other);
  return {
    from: [...new Set(lines.filter((line) => line.to === id && inside(line.from)).map((line) => line.from))],
    to: [...new Set(lines.filter((line) => line.from === id && inside(line.to)).map((line) => line.to))],
  };
}

/** An order that looks random and is always the same for the same seed. */
export function mixed<T>(items: readonly T[], seed: number): T[] {
  const result = [...items];
  let state = (seed + 1) * 2654435761 % 4294967296;
  for (let i = result.length - 1; i > 0; i -= 1) {
    state = (state * 1664525 + 1013904223) % 4294967296;
    const j = Math.floor((state / 4294967296) * (i + 1));
    [result[i], result[j]] = [result[j]!, result[i]!];
  }
  return result;
}

/** The title of the next step and two others of the same flow, mixed. */
export function nextChoices(steps: Pick<Step, 'title'>[], index: number, seed: number): string[] {
  const right = steps[index + 1]!.title;
  const others = [...new Set(steps.map((step) => step.title))].filter((title) => title !== right && title !== steps[index]!.title);
  return mixed([right, ...mixed(others, seed + index).slice(0, 2)], seed + 7 * index);
}
