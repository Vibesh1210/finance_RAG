/**
 * The map of the Future page, and the pitch. The cards are plain HTML below it. Their links carry
 * `data-show-part` or `data-pitch` with the id of a card, and this island listens for them. So the
 * texts of the cards need no script.
 */
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { placeOf, type FutureCard } from '../../lib/future';
import type { Scene } from '../../lib/scene';
import type { Place } from '../../scenes/future-map';
import { SceneView, viewOf } from '../SceneView';
import { FutureParts } from './FutureParts';
import { PitchMode } from './PitchMode';

type Props = { scene: Scene; places: Record<'wide' | 'phone', Record<string, Place>>; cards: FutureCard[] };

const addressOf = (id: string | null) => {
  const address = new URL(window.location.href);
  if (id) address.searchParams.set('card', id);
  else address.searchParams.delete('card');
  return address;
};

export default function FutureExplorer({ scene, places, cards }: Props) {
  const [chosen, setChosen] = useState<string | null>(null);
  const [pitch, setPitch] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  /** Counts how often a card below asked for its place. Each time the page goes up to the map. */
  const [asked, setAsked] = useState(0);

  useEffect(() => {
    setReady(true);
    const known = (id?: string | null) => (cards.some((card) => card.id === id) ? id! : null);
    setPitch(known(new URLSearchParams(window.location.search).get('card')));
    const onClick = (event: MouseEvent) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return; // a new tab, as usual
      const link = (event.target as Element).closest<HTMLElement>('[data-pitch], [data-show-part]');
      const toPitch = known(link?.dataset.pitch);
      const toShow = known(link?.dataset.showPart);
      if (!toPitch && !toShow) return;
      event.preventDefault();
      if (toPitch) openPitch(toPitch);
      if (toShow) {
        setChosen(toShow);
        setAsked((times) => times + 1);
      }
    };
    document.addEventListener('click', onClick);
    return () => document.removeEventListener('click', onClick);
  }, []);

  const openPitch = (id: string) => {
    window.history.replaceState(null, '', addressOf(id));
    setPitch(id);
  };

  const closePitch = () => {
    window.history.replaceState(null, '', addressOf(null));
    setPitch(null);
  };

  useLayoutEffect(() => {
    if (!asked) return;
    const button = [...root.current!.querySelectorAll<HTMLElement>('.future-button[aria-pressed="true"]')].find((entry) => entry.getClientRects().length);
    if (!button) return;
    button.focus({ preventScroll: true });
    // Most of the map fits on a wide screen. On a phone the chosen part goes to the middle.
    const isWide = button.closest('.for-wide') !== null;
    if (isWide) root.current!.scrollIntoView({ block: 'start' });
    button.scrollIntoView({ block: isWide ? 'nearest' : 'center' });
  }, [asked]);

  const card = cards.find((entry) => entry.id === chosen);
  const field = (key: string) => card?.fields.find((entry) => entry.key === key)?.text;

  return (
    <div class="future-map" ref={root} data-story>
      <div class={`future-chosen${card ? ' filled' : ''}`} aria-live="polite">
        {card ? (
          <>
            <div>
              <p class="future-chosen-name"><strong>{card.title}</strong> <span class="unbuilt">Not built</span></p>
              <p class="future-chosen-breath">{field('one_breath')}</p>
              <p class="quiet"><strong>{placeOf(card)}.</strong> {!card.noRoom && <span class="future-chosen-room">{field('room_left')}</span>}</p>
            </div>
            <p class="future-chosen-links">
              <a class="button" href={`#${card.id}`}>Read the card</a>
              <a class="button strong" href={`?card=${card.id}`} data-pitch={card.id}>Pitch it</a>
            </p>
          </>
        ) : (
          <div>
            <ul class="future-legend">
              <li><svg width="34" height="20" aria-hidden="true"><rect x="1" y="1" width="32" height="18" rx="3" /></svg>In the system today</li>
              <li><svg class="dashed" width="34" height="20" aria-hidden="true"><rect x="1" y="1" width="32" height="18" rx="3" /></svg>Not built</li>
              <li><svg class="crossed" width="20" height="20" aria-hidden="true"><path d="M5 5l10 10M15 5L5 15" /></svg>No room in today's design</li>
            </ul>
            <p class="js-only">Choose a dashed outline. The map then shows the box it plugs into.</p>
          </div>
        )}
      </div>

      <div class={`drawing${ready ? ' moves' : ''}`} data-wide-from="960">
        {(['wide', 'phone'] as const).map((shape) => {
          const view = viewOf(scene[shape]);
          const share = (part: number, whole: number) => `${(part / whole) * 100}%`;
          return (
            <div key={shape} class={`for-${shape}`}>
              <SceneView scene={scene} picture={{ active: card?.box ? [card.box.id] : [], lines: [], tokens: [] }} shape={shape} still={!ready} />
              <FutureParts cards={cards} places={places[shape]} view={view} shape={shape} chosen={chosen} />
              <div class="js-only" role="group" aria-label="Parts that are not built">
                {cards.map((entry) => {
                  const { x, y, w, h } = places[shape][entry.id]!;
                  return (
                    <button
                      key={entry.id}
                      type="button"
                      class="future-button"
                      style={{ left: share(x - view.x, view.w), top: share(y - view.y, view.h), width: share(w, view.w), height: share(h, view.h) }}
                      aria-pressed={chosen === entry.id}
                      onClick={() => setChosen(chosen === entry.id ? null : entry.id)}
                    >
                      <span class="visually-hidden">{entry.title}. {placeOf(entry)}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {pitch && <PitchMode cards={cards} scene={scene} id={pitch} onCard={openPitch} onClose={closePitch} />}
    </div>
  );
}
