/**
 * The system map. Pointing at a box shows its cell note, and pressing it opens its panel. There are
 * four ways to look at the map, and "break something". The drawing is SceneView; real buttons lie over
 * its boxes, so that keyboard and screen reader work as on any page. Without JavaScript a press opens
 * the note.
 */
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { usePractice } from '../lib/practice-mode';
import type { Picture, Scene } from '../lib/scene';
import type { MapPanel } from '../scenes/map-panels';
import type { MapState } from '../scenes/map-views';
import { Icon } from './Icon';
import { NoteBody } from './Note';
import { SceneView, viewOf } from './SceneView';

type Props = { scene: Scene; panels: Record<string, MapPanel>; views?: MapState[]; failures?: MapState[] };

export default function MapExplorer({ scene, panels, views = [], failures = [] }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const [state, setState] = useState<MapState | null>(null);
  const [ready, setReady] = useState(false);
  /** Redraw mode, opened by "Hide labels" or by ?practice=redraw. */
  const practice = usePractice(['redraw']);
  const Redraw = practice.mode ? practice.loaded?.Redraw : undefined;
  const toggle = useRef<HTMLButtonElement>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => setReady(true), []);
  // Before the paint: a late focus would take the place of the one that a quick Escape gives back.
  useLayoutEffect(() => { if (open) heading.current?.focus(); }, [open]);

  const close = () => {
    setOpen(null);
    opener.current?.focus();
  };

  const node = scene.nodes.find((entry) => entry.id === open);
  const panel = open ? panels[open] : undefined;
  // The panel stands on the side away from the pressed box, so the box stays visible.
  const box = open ? scene.wide.boxes[open]! : undefined;
  const side = box && box.x + box.w / 2 > scene.wide.width / 2 ? 'left' : 'right';
  const linesOf = (id: string) => scene.lines.filter((line) => line.from === id || line.to === id).map((line) => line.id);
  const broken = failures.includes(state!);
  const picture: Picture = {
    ...state,
    active: open ? [open] : (state?.active ?? []),
    lines: open ? linesOf(open) : (state?.lines ?? []),
    tokens: [],
  };

  const choose = (states: MapState[]) => states.map((entry) => (
    <button key={entry.id} type="button" class="choice" aria-pressed={state === entry} onClick={() => { setOpen(null); setState(state === entry ? null : entry); }}>
      {entry.label}
    </button>
  ));

  return (
    <div class="map" onKeyDown={(event) => { if (event.key === 'Escape' && open) close(); }}>
      {(views.length > 0 || failures.length > 0) && (
        <div class="map-choices js-only">
          {!practice.mode && <div class="map-looks" role="group" aria-labelledby="map-look"><span id="map-look" class="choice-label">Look at</span>{choose(views)}</div>}
          {!practice.mode && <div role="group" aria-labelledby="map-break"><span id="map-break" class="choice-label">Break something</span>{choose(failures)}</div>}
          {!practice.mode && <p class="map-result" aria-live="polite" data-broken={broken || undefined}>
            {state
              ? <><strong>{broken ? `Without the ${state.label === 'LLM' ? 'LLM' : state.label.toLowerCase()}.` : `${state.label}.`}</strong> {state.result} {state.link && <a href={state.link.href}>{state.link.label}</a>}</>
              : <><span class="by-pointer">Point at a box for a note, or press it for the details.</span><span class="by-touch">Tap a box to see what it does.</span> Or break a part, and see what still works.</>}
          </p>}
          <div class="map-practise">
            <button type="button" class="practice-toggle" ref={toggle} aria-pressed={practice.mode === 'redraw'} onClick={() => { setOpen(null); setState(null); if (practice.mode) practice.stop(); else practice.open('redraw'); }}>Hide labels</button>
          </div>
        </div>
      )}

      {Redraw && <div class="map-redraw"><Redraw scene={scene} start={practice.linked ? 'place' : 'reveal'} wideFrom={960} onClose={() => { practice.stop(); toggle.current?.focus({ preventScroll: true }); }} /></div>}
      {!Redraw && <div class={`map-picture${practice.mode ? ' labels-off' : ''}`}>
        <div class={`drawing${ready ? ' moves' : ''}`} data-wide-from="960" data-lane={open ? node?.lane : undefined}>
          {(['wide', 'phone'] as const).map((shape) => {
            const layout = scene[shape];
            const view = viewOf(layout);
            const share = (part: number, whole: number) => `${+((part / whole) * 100).toFixed(3)}%`;
            return (
              <div key={shape} class={`for-${shape}`}>
                <SceneView scene={scene} picture={picture} shape={shape} still={!ready} />
                <div>
                  {scene.nodes.map((entry) => {
                    const { x, y, w, h } = layout.boxes[entry.id]!;
                    const says = state?.says?.[entry.id];
                    return (
                      <button
                        key={entry.id}
                        type="button"
                        class="note-press over map-button"
                        data-note={open ? undefined : 'hover'}
                        data-lane={entry.lane}
                        popovertarget={`note-map-${entry.id}`}
                        style={`anchor-name:--note-map-${entry.id};left:${share(x - view.x, view.w)};top:${share(y - view.y, view.h)};width:${share(w, view.w)};height:${share(h, view.h)}`}
                        aria-expanded={open === entry.id}
                        onClick={(event) => {
                          event.preventDefault(); // the panel opens, and not the note
                          opener.current = event.currentTarget;
                          setOpen(open === entry.id ? null : entry.id);
                        }}
                      >
                        <span class="visually-hidden">{entry.name}{entry.off ? ', off by default' : ''}{says ? `. ${says}` : ''}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>

        {node && panel && (
          <section class={`map-panel on-${side}`} data-lane={node.lane} role="dialog" aria-labelledby="map-panel-title">
            <div class="map-panel-head">
              <h2 id="map-panel-title" tabIndex={-1} ref={heading}>{node.name}</h2>
              <button type="button" class="control" onClick={close} aria-label="Close"><Icon name="close" /></button>
            </div>
            <PanelText panel={panel} />
            <p class="map-panel-links">
              {panel.flow && <a class="button strong" href={panel.flow.href}>{panel.flow.label}</a>}
              {panel.flows?.map((flow) => <a key={flow.href} class="button strong" href={flow.href}>{flow.label}</a>)}
              <a href={panel.source.href}>{panel.source.label}</a>
            </p>
          </section>
        )}
      </div>}
      {/* Not while practising: the notes would give the names away. */}
      {!practice.mode && (
        <div class="picture-notes">
          {scene.nodes.map((entry) => <NoteBody key={entry.id} id={`note-map-${entry.id}`} title={entry.name} link={panels[entry.id]!.flows?.[0]} lane={entry.lane}>{panels[entry.id]!.does}</NoteBody>)}
        </div>
      )}
    </div>
  );
}

/** The content of a panel. The map page shows the same below the picture, for readers without JavaScript. */
export function PanelText({ panel }: { panel: MapPanel }) {
  return (
    <>
      <p>{panel.does}</p>
      {(panel.in || panel.uses) && (
        <dl class="map-facts">
          {panel.in && <div><dt>Goes in</dt><dd>{panel.in}</dd></div>}
          {panel.out && <div><dt>Comes out</dt><dd>{panel.out}</dd></div>}
          {panel.uses && <div><dt>Built with</dt><dd>{panel.uses}</dd></div>}
        </dl>
      )}
      {panel.how && <><h3>How it works</h3><ul>{panel.how.map((line) => <li key={line}>{line}</li>)}</ul></>}
      {panel.tables && (
        <>
          <h3>The tables</h3>
          <dl class="map-tables">{panel.tables.map((table) => <div key={table.name}><dt class="mono">{table.name}</dt><dd>{table.holds}</dd></div>)}</dl>
        </>
      )}
      {panel.choice && <><h3>Why it is built this way</h3><p>{panel.choice}</p></>}
      {panel.code && <><h3>Code</h3><p class="mono">{panel.code.map((path) => <span key={path} class="code-path">{path}</span>)}</p></>}
    </>
  );
}
