/**
 * The system map with boxes that open a panel. The drawing is SceneView; real buttons lie
 * over its boxes, so that keyboard and screen reader work as on any page.
 */
import { useEffect, useRef, useState } from 'preact/hooks';
import type { Scene } from '../lib/scene';
import type { MapPanel } from '../scenes/map-panels';
import { Icon } from './Icon';
import { SceneView, viewOf } from './SceneView';

type Props = { scene: Scene; panels: Record<string, MapPanel> };

export default function MapExplorer({ scene, panels }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => { if (open) heading.current?.focus(); }, [open]);

  const close = () => {
    setOpen(null);
    opener.current?.focus();
  };

  const node = scene.nodes.find((entry) => entry.id === open);
  const panel = open ? panels[open] : undefined;
  // The panel stands on the side away from the pressed box, so the box stays visible.
  const box = open ? scene.wide.boxes[open]! : undefined;
  const side = box && box.x + box.w / 2 > scene.wide.width / 2 ? 'left' : 'right';
  const lit = open ? [open] : [];
  const lines = scene.lines.filter((line) => open && (line.from === open || line.to === open)).map((line) => line.id);

  return (
    <div class="map" onKeyDown={(event) => { if (event.key === 'Escape' && open) close(); }}>
      <div class="drawing moves" data-wide-from="960" data-lane={node?.lane}>
        {(['wide', 'phone'] as const).map((shape) => {
          const layout = scene[shape];
          const view = viewOf(layout);
          const share = (part: number, whole: number) => `${(part / whole) * 100}%`;
          return (
            <div key={shape} class={`for-${shape}`}>
              <SceneView scene={scene} picture={{ active: lit, lines, tokens: [] }} shape={shape} />
              <div class="js-only">
                {scene.nodes.map((entry) => {
                  const { x, y, w, h } = layout.boxes[entry.id]!;
                  return (
                    <button
                      key={entry.id}
                      type="button"
                      class="map-button"
                      style={{ left: share(x - view.x, view.w), top: share(y - view.y, view.h), width: share(w, view.w), height: share(h, view.h) }}
                      aria-expanded={open === entry.id}
                      onClick={(event) => {
                        opener.current = event.currentTarget;
                        setOpen(open === entry.id ? null : entry.id);
                      }}
                    >
                      <span class="visually-hidden">{entry.name}{entry.off ? ', off by default' : ''}</span>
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
          <p>{panel.does}</p>
          {panel.how && <><h3>How it works</h3><ul>{panel.how.map((line) => <li key={line}>{line}</li>)}</ul></>}
          {panel.choice && <><h3>The choice made</h3><p>{panel.choice}</p></>}
          {panel.code && <><h3>Code</h3><p class="mono">{panel.code.map((path) => <span key={path} class="code-path">{path}</span>)}</p></>}
          <p class="map-panel-links">
            {panel.flow && <a class="button strong" href={panel.flow.href}>{panel.flow.label}</a>}
            <a href={panel.source.href}>{panel.source.label}</a>
          </p>
        </section>
      )}
    </div>
  );
}
