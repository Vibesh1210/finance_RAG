/**
 * The cell notes of the boxes inside a drawing. The drawing itself is hidden from readers who hear
 * the page, so real buttons lie over its boxes, as on the map. Each drawing has its own buttons;
 * the text of a note exists once.
 */
import type { Layout, Rect } from '../lib/scene';
import { NoteBody, NoteButton, type NoteText } from './Note';

export type NotedBox = NoteText & { id: string; lane?: 'numbers' | 'text' | 'agent' | 'graph' };

type ButtonsProps = { picture: string; notes: NotedBox[]; boxes: Layout['boxes']; view: Rect };

const idOf = (picture: string, box: string) => `note-${picture}-${box}`;

/** Stands inside `.for-wide` or `.for-phone`, on top of the drawing. */
export function PictureNoteButtons({ picture, notes, boxes, view }: ButtonsProps) {
  const share = (part: number, whole: number) => `${+((part / whole) * 100).toFixed(3)}%`;
  return (
    <>
      {notes.map(({ id, title, lane }) => {
        const { x, y, w, h } = boxes[id]!;
        const place = `left:${share(x - view.x, view.w)};top:${share(y - view.y, view.h)};width:${share(w, view.w)};height:${share(h, view.h)}`;
        return <NoteButton key={id} id={idOf(picture, id)} class="note-press over" lane={lane} place={place}><span class="visually-hidden">Note: {title}</span></NoteButton>;
      })}
    </>
  );
}

/** Stands once, right below the drawing. With "Show notes" it becomes a list there. */
export function PictureNoteTexts({ picture, notes }: Pick<ButtonsProps, 'picture' | 'notes'>) {
  if (!notes.length) return null;
  return (
    <div class="picture-notes">
      {notes.map(({ id, title, text, link, lane }) => <NoteBody key={id} id={idOf(picture, id)} title={title} link={link} lane={lane}>{text}</NoteBody>)}
    </div>
  );
}
