/**
 * One card at a time, large. The sentence for one breath stands there first; the other five fields
 * come one by one. Their names are visible from the start, so the speaker can try to recall each
 * one before it appears. The browser's own dialog keeps the focus inside and closes on Escape.
 */
import { useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { TargetedKeyboardEvent } from 'preact';
import { placeOf, type FutureCard } from '../../lib/future';
import type { Scene } from '../../lib/scene';
import { Icon } from '../Icon';
import { SceneView } from '../SceneView';

type Props = { cards: FutureCard[]; scene: Scene; id: string; onCard: (id: string) => void; onClose: () => void };

export function PitchMode({ cards, scene, id, onCard, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const main = useRef<HTMLButtonElement>(null);
  const firstId = useRef(id);
  const [shown, setShown] = useState(0);

  const index = cards.findIndex((card) => card.id === id);
  const card = cards[index]!;
  const [breath, ...rest] = card.fields;
  const allShown = shown === rest.length;
  const following = cards[index + 1];

  const opener = useRef<Element | null>(null);
  useLayoutEffect(() => {
    opener.current = document.activeElement;
    dialog.current!.showModal();
    main.current!.focus();
  }, []);

  // The newest field stays in view on a small screen, and a new card starts at its top.
  useLayoutEffect(() => {
    const body = dialog.current!.querySelector('.pitch-body')!;
    if (shown === 0) body.scrollTop = 0;
    else if (allShown) body.scrollTop = body.scrollHeight; // the small map stands below the last field
    else body.querySelector(`[data-field="${rest[shown - 1]!.key}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [id, shown]);

  const goTo = (next: number) => {
    const target = cards[next];
    if (!target) return;
    setShown(0);
    onCard(target.id);
  };
  const forward = () => (allShown ? goTo(index + 1) : setShown(shown + 1));
  const backward = () => setShown(Math.max(0, shown - 1));

  const closed = () => {
    onClose();
    // Back to where the pitch began, or to the card at which it ended.
    const came = opener.current instanceof HTMLElement && opener.current !== document.body && id === firstId.current;
    const target = came ? opener.current as HTMLElement : document.querySelector<HTMLElement>(`.future-card [data-pitch="${id}"]`);
    target?.focus();
  };

  const onKeyDown = (event: TargetedKeyboardEvent<HTMLDialogElement>) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const actions: Record<string, () => void> = {
      ArrowRight: () => goTo(index + 1),
      ArrowLeft: () => goTo(index - 1),
      ArrowDown: () => { if (!allShown) forward(); },
      ArrowUp: backward,
      // The two keys of a presenter's remote control
      PageDown: forward,
      PageUp: backward,
    };
    if (!(event.target as Element).closest('button, a')) actions[' '] = forward; // on a button, space presses the button
    const action = actions[event.key];
    if (!action) return;
    event.preventDefault();
    action();
  };

  const box = card.box;
  const lit = allShown && box ? [box.id] : [];
  return (
    <dialog class="pitch" ref={dialog} aria-labelledby="pitch-title" onKeyDown={onKeyDown} onClose={closed}>
      <div class="pitch-bar">
        <p class="quiet small">{card.groupTitle}, card {index + 1} of {cards.length}</p>
        <button type="button" class="control" onClick={() => dialog.current!.close()} aria-label="Close the pitch"><Icon name="close" /></button>
      </div>

      <div class="pitch-body" data-lane={box?.lane}>
        <div class="pitch-main" aria-live="polite">
          <h2 id="pitch-title">{card.title} <span class="unbuilt">Not built</span></h2>
          <p class="pitch-breath">{breath!.text}</p>
          <dl>
            {rest.map((field, i) => (
              <div key={field.key} data-field={field.key} class={i < shown ? 'shown' : undefined}>
                <dt>{field.label}</dt>
                <dd>
                  {i < shown
                    ? <>{field.text} {field.source && <a class="future-source" href={field.source.href}>{field.source.label}</a>}</>
                    : <span class="visually-hidden">Not shown yet</span>}
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <figure class={`pitch-map${allShown ? ' shown' : ''}`}>
          <SceneView scene={scene} picture={{ active: lit, lines: [], tokens: [] }} shape="wide" mini />
          <figcaption class="small">{allShown ? placeOf(card) : 'Which box does it touch?'}</figcaption>
        </figure>
      </div>

      <div class="pitch-controls" role="group" aria-label="Controls">
        <button type="button" class="button" onClick={() => goTo(index - 1)} aria-disabled={index === 0}><Icon name="back" /><span>Previous<span class="pitch-long"> card</span></span></button>
        <button type="button" class="button strong" ref={main} onClick={forward} aria-disabled={allShown && !following}>
          {allShown ? (following ? 'Go to the next card' : 'That was the last card') : `Show: ${rest[shown]!.label}`}
        </button>
        <button type="button" class="button" onClick={() => goTo(index + 1)} aria-disabled={!following}><span>Next<span class="pitch-long"> card</span></span><Icon name="next" /></button>
      </div>
      <p class="pitch-keys quiet small"><kbd>space</kbd> <kbd>↓</kbd> show the next field, <kbd>↑</kbd> hide it, <kbd>←</kbd> <kbd>→</kbd> change the card, <kbd>Esc</kbd> close</p>
    </dialog>
  );
}
