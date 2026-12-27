/**
 * The map of the Future page, and the pitch. Each dashed outline is a box with a cell note. While its
 * note is open, the outline is drawn into place and the box that it plugs into is lit. The cards are
 * plain HTML below. Their links carry `data-show-part` or `data-pitch` with the id of a card, and this
 * island listens for them. So the texts of the cards need no script.
 */
import { useEffect, useRef, useState } from 'preact/hooks';
import { NO_ROOM, noteOf, placeOf, WHY, type FutureCard } from '../../lib/future';
import type { Scene } from '../../lib/scene';
import type { Place } from '../../scenes/future-map';
import { NoteBody, NoteButton } from '../Note';
import { SceneView, viewOf } from '../SceneView';
import { FutureParts } from './FutureParts';
import { PitchMode } from './PitchMode';

type Props = { scene: Scene; places: Record<'wide' | 'phone', Record<string, Place>>; cards: FutureCard[] };

const NOTE = 'note-future-';
const notesShown = () => document.documentElement.dataset.notes === 'shown';
const addressOf = (id: string | null) => {
  const address = new URL(window.location.href);
  if (id) address.searchParams.set('card', id);
  else address.searchParams.delete('card');
  return address;
};
/** The way does not lie below the note: the note opens above a part that plugs in downwards, else below it. */
const sideOf = ({ y, h, plug }: Place) => (plug && plug.at(-1)![1] > y + h ? 'opens-above' : 'opens-below');

/** Opens the folds around the place that an address in this page leads to. */
function unfold(hash: string) {
  const place = hash.length > 1 ? document.getElementById(hash.slice(1)) : null;
  for (let fold = place?.closest('details'); fold; fold = fold.parentElement!.closest('details')) fold.open = true;
  return place;
}

export default function FutureExplorer({ scene, places, cards }: Props) {
  const [chosen, setChosen] = useState<string | null>(null);
  const [pitch, setPitch] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const known = (id?: string | null) => (cards.some((card) => card.id === id) ? id! : null);

  const openPitch = (id: string) => {
    window.history.replaceState(null, '', addressOf(id));
    setPitch(id);
  };

  const closePitch = () => {
    window.history.replaceState(null, '', addressOf(null));
    setPitch(null);
  };

  /** From a card up to its outline on the map. */
  const showPart = (id: string) => {
    const button = [...root.current!.querySelectorAll<HTMLElement>(`[popovertarget="${NOTE}${id}"]`)].find((entry) => entry.getClientRects().length)!;
    // Most of the map fits on a wide screen. On a phone the chosen part goes to the middle.
    const isWide = button.closest('.for-wide') !== null;
    if (isWide) root.current!.scrollIntoView({ block: 'start' });
    button.scrollIntoView({ block: isWide ? 'nearest' : 'center' });
    button.focus({ preventScroll: true });
    if (notesShown()) setChosen(id);
    else button.click();
  };

  useEffect(() => {
    setReady(true);
    setPitch(known(new URLSearchParams(window.location.search).get('card')));
    unfold(window.location.hash)?.scrollIntoView({ block: 'start' });

    const onClick = (event: MouseEvent) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return; // a new tab, as usual
      const pressed = (event.target as Element).closest<HTMLElement>('[data-pitch], [data-show-part], a[href^="#"], [data-note]');
      if (!pressed) return;
      const toPitch = known(pressed.dataset.pitch);
      const toShow = known(pressed.dataset.showPart);
      if (toPitch || toShow) event.preventDefault();
      if (toPitch) openPitch(toPitch);
      else if (toShow) showPart(toShow);
      else if (pressed instanceof HTMLAnchorElement) unfold(pressed.hash);
      else if (notesShown()) setChosen(known(pressed.getAttribute('popovertarget')?.replace(NOTE, '')));
    };
    /** The picture follows the note, however it was opened. */
    const onToggle = (event: Event) => {
      const id = known((event.target as HTMLElement).id.replace(NOTE, ''));
      if (!id) return;
      if ((event as ToggleEvent).newState === 'open') setChosen(id);
      else setChosen((current) => (current === id ? null : current));
    };
    const map = root.current!;
    document.addEventListener('click', onClick);
    map.addEventListener('toggle', onToggle, true);
    return () => {
      document.removeEventListener('click', onClick);
      map.removeEventListener('toggle', onToggle, true);
    };
  }, []);

  const card = cards.find((entry) => entry.id === chosen);

  return (
    <div class="future-map" ref={root} data-story>
      <div class={`drawing${ready ? ' moves' : ''}`} data-wide-from="960">
        {(['wide', 'phone'] as const).map((shape) => {
          const view = viewOf(scene[shape]);
          const share = (part: number, whole: number) => `${+((part / whole) * 100).toFixed(3)}%`;
          return (
            <div key={shape} class={`for-${shape}`}>
              <SceneView scene={scene} picture={{ active: card?.box ? [card.box.id] : [], lines: [], tokens: [] }} shape={shape} still={!ready} />
              <FutureParts cards={cards} places={places[shape]} view={view} shape={shape} chosen={chosen} />
              <div role="group" aria-label="Parts that are not built">
                {cards.map((entry) => {
                  const { x, y, w, h } = places[shape][entry.id]!;
                  const place = `left:${share(x - view.x, view.w)};top:${share(y - view.y, view.h)};width:${share(w, view.w)};height:${share(h, view.h)}`;
                  return (
                    <NoteButton key={entry.id} id={`${NOTE}${entry.id}`} class="note-press over future-button" lane={entry.box?.lane} place={place}>
                      <span class="visually-hidden">{entry.title}. Not built. {placeOf(entry)}</span>
                    </NoteButton>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      <div class="picture-notes">
        {cards.map((entry) => {
          const { what, why } = noteOf(entry);
          return (
            <NoteBody key={entry.id} id={`${NOTE}${entry.id}`} title={entry.title} lane={entry.box?.lane} class={sideOf(places.wide[entry.id]!)} link={{ href: `#${entry.id}`, label: 'Read the card' }}>
              {what} <span class="note-why"><b>{WHY}</b> {why}{entry.noRoom && ` ${NO_ROOM}`}</span>
            </NoteBody>
          );
        })}
      </div>

      {pitch && <PitchMode cards={cards} scene={scene} id={pitch} onCard={openPitch} onClose={closePitch} />}
    </div>
  );
}
