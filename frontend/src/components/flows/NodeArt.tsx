/** Draws what a box holds besides plain notes. The kinds are explained in src/lib/node-art.ts. */
import { textWidth } from '../../lib/geometry';
import { rowSpot, rulerChip, rulerPoint, type NodeArt, type RowGrid } from '../../lib/node-art';
import type { Rect } from '../../lib/scene';
import '../../styles/node-art.css';

type Shape = 'wide' | 'phone';
type Props<Kind extends NodeArt['kind'] = NodeArt['kind']> = {
  art: Extract<NodeArt, { kind: Kind }>;
  name: string;
  rect: Rect;
  notes: string[];
  shape: Shape;
};

export function NodeArtView({ art, ...rest }: Props) {
  switch (art.kind) {
    case 'stage': return <Stage art={art} {...rest} />;
    case 'rows': return <Rows art={art} {...rest} />;
    case 'ruler': return <Ruler art={art} {...rest} />;
    case 'budget': return <Budget art={art} {...rest} />;
    case 'prose': return <Prose art={art} {...rest} />;
  }
}

/** One of the six stages: its name over a rule, with the version in use where there is room. */
function Stage({ name, rect: { x, y, w, h }, notes, shape }: Props<'stage'>) {
  const version = shape === 'wide' ? notes[0] : undefined;
  return (
    <g class="stage">
      <text class="stage-name label" x={x + w / 2} y={y + (shape === 'wide' ? 18 : h / 2 + 4)}>{name}</text>
      {version && <text class="stage-version" key={version} x={x + w / 2} y={y + 37}>{version}</text>}
      <path class="stage-rule" d={`M${x} ${y + h - 1.5}h${w}`} />
    </g>
  );
}

function Rows({ art, rect, notes, shape }: Props<'rows'>) {
  const grid: RowGrid = art.grid[shape];
  const [below, ...rows] = notes;
  return (
    <g>
      {below && <text class="art-line" key={below} x={rect.x + 14} y={rect.y + 46}>{below}</text>}
      {rows.map((row, i) => {
        const [left, middle] = rowSpot(rect, grid, i, 0);
        const [place, remark] = row.split('|');
        if (remark === undefined) return <text class="art-line" key={row} x={rect.x + 14} y={middle + 5}>{row}</text>;
        const right = grid.columnWidth ? left - grid.chipLeft + grid.columnWidth : rect.x + rect.w;
        return (
          <g key={row}>
            {place && <text class="place" text-anchor="end" x={left - 4} y={middle + 5}>{place}</text>}
            {grid.remarks && remark && <text class="remark" text-anchor="end" x={right - 9} y={middle + 5}>{remark}</text>}
          </g>
        );
      })}
    </g>
  );
}

function Ruler({ art, rect, notes, shape }: Props<'ruler'>) {
  const wide = shape === 'wide';
  const [start, end] = [rulerPoint(rect, shape, 0), rulerPoint(rect, shape, 1)];
  const lead = wide ? 42 : 14;
  return (
    <g>
      <path class="axis" d={`M${start[0] - (wide ? 24 : 0)} ${start[1] - (wide ? 0 : lead)}L${end[0]} ${end[1]}`} />
      {/* The way from the question is cut short: the ruler does not start at zero. */}
      {wide && <path class="axis cut" d={`M${start[0] - 42} ${start[1]}h12M${start[0] - 33} ${start[1] + 7}l6 -14M${start[0] - 27} ${start[1] + 7}l6 -14`} />}
      {art.marks.map((mark, i) => {
        const [x, y] = rulerPoint(rect, shape, mark);
        const named = art.named.includes(i);
        const size = named ? 11 : 6;
        return <path key={i} class={`tick${named ? ' named' : ''}`} d={wide ? `M${x} ${y - size}V${y + size}` : `M${x - size} ${y}H${x + size}`} />;
      })}
      {art.named.map((mark, i) => {
        const [x, y] = rulerPoint(rect, shape, art.marks[mark]!);
        const [chipX, chipY] = rulerChip(rect, shape, i, art.named.length);
        return <path key={mark} class="leader" d={wide ? `M${chipX} ${chipY + 14}L${x} ${y - 13}` : `M${x + 13} ${y}L${chipX - 25} ${chipY}`} />;
      })}
      {wide
        ? notes.slice(0, 2).map((note, i) => <text class="art-line" key={note} text-anchor={i ? 'end' : 'start'} x={i ? end[0] : start[0]} y={start[1] + 34}>{note}</text>)
        : art.named.map((mark, i) => {
          const [x, y] = rulerChip(rect, shape, i, art.named.length);
          return <text class="remark" key={mark} x={x + 32} y={y + 5}>{notes[2 + i]}</text>;
        })}
    </g>
  );
}

function Budget({ art, rect: { x, y, w, h }, notes }: Props<'budget'>) {
  const [left, top, width] = [x + 14, y + 12, w - 28];
  let at = left;
  return (
    <g>
      <rect class="bar" x={left} y={top} width={width} height={20} rx={2} />
      {art.parts.map((part, i) => {
        const piece = <rect key={i} class={`bar-part${i === art.followed ? ' followed' : ''}`} x={at + 0.75} y={top + 1} width={part * width - 1.5} height={18} rx={1} />;
        at += part * width;
        return notes.length ? piece : null;
      })}
      {notes[0] && <text class="art-line" key={notes[0]} x={left} y={y + h - 11}>{notes[0]}</text>}
    </g>
  );
}

type Word = { text: string; mark: '' | 'good' | 'bad'; glued: boolean };

/** Cuts a paragraph into words and remembers which of them are marked. */
function wordsOf(paragraph: string): Word[] {
  let glued = true;
  return paragraph.split(/(\[\[.+?\]\](?!\]))/).flatMap((part) => {
    const marked = /^\[\[(!?)(.+)\]\]$/.exec(part);
    const mark: Word['mark'] = marked ? (marked[1] ? 'bad' : 'good') : '';
    return (marked ? marked[2]! : part).split(/( )/).flatMap((text) => {
      if (text === ' ' || text === '') { if (text) glued = false; return []; }
      const word = { text, mark, glued };
      glued = true;
      return [word];
    });
  });
}

function Prose({ art, rect: { x, y, w }, notes, shape }: Props<'prose'>) {
  const size = art.size ?? 16;
  const lineHeight = size * 1.45;
  let baseline = y + art.first[shape];
  return (
    <g style={{ fontSize: `${size}px` }}>
      {notes.slice(0, art.limit?.[shape]).map((note) => {
        const lines: Word[][] = [[]];
        let used = 0;
        const words = wordsOf(note);
        const widthOf = (word: Word) => textWidth(word.text, size) * (word.mark ? 1.04 : 1);
        for (const [i, word] of words.entries()) {
          const width = widthOf(word) + (word.glued ? 0 : size * 0.27);
          // What is written without a space after a word, such as a full stop, stays on its line.
          let tail = 0;
          for (let next = i + 1; words[next]?.glued; next += 1) tail += widthOf(words[next]!);
          if (!word.glued && used + width + tail > w - 28 && lines.at(-1)!.length) { lines.push([]); used = 0; }
          lines.at(-1)!.push(word);
          used += width;
        }
        const first = baseline;
        baseline += lines.length * lineHeight + 6;
        return lines.map((line, i) => (
          <text class="prose-line" key={`${note} ${i}`} x={x + 14} y={first + i * lineHeight}>
            {runsOf(line).map((run) => (run.mark ? <tspan class={`marked ${run.mark}`}>{run.text}</tspan> : run.text))}
          </text>
        ));
      })}
    </g>
  );
}

/** Neighbouring words with the same mark become one run, so that a mark has no gaps. */
function runsOf(line: Word[]): { text: string; mark: Word['mark'] }[] {
  const runs: { text: string; mark: Word['mark'] }[] = [];
  line.forEach((word, i) => {
    const space = i > 0 && !word.glued ? ' ' : '';
    const last = runs.at(-1);
    if (last && last.mark === word.mark) last.text += space + word.text;
    else if (last && space && word.mark) { last.text += space; runs.push({ text: word.text, mark: word.mark }); }
    else runs.push({ text: space + word.text, mark: word.mark });
  });
  return runs;
}
