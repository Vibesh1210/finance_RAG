/**
 * The cell note. A box of this site carries its explanation as a cell of a spreadsheet does: a small
 * triangle in the upper right corner, and the text when you point at the box.
 *
 * There is one mechanism: a button, and the browser's own popover. So a note opens on a press and by
 * keyboard without any script. src/scripts/notes.ts adds the pointer, the place on a phone, and the
 * switch "Show notes". Pages use this component without a client directive, and islands import it.
 *
 * A note holds one short title at most, one to three sentences (40 words at most) and one link.
 */
import type { ComponentChildren } from 'preact';
import type { Lane } from '../lib/scene';

export type NoteLink = { href: string; label: string };
/** A note as data, for the boxes of a picture. */
export type NoteText = { title: string; text: string; link?: NoteLink };

type ButtonProps = {
  /** The id of the note. Two buttons may lead to one note, such as those of the wide and the phone drawing. */
  id: string;
  class?: string;
  lane?: Lane;
  /** More inline style, such as the place of a box in a picture. */
  place?: string;
  children: ComponentChildren;
};

export function NoteButton({ id, class: look = 'note-press', lane, place = '', children }: ButtonProps) {
  return <button type="button" class={look} data-note data-lane={lane} popovertarget={id} style={`anchor-name: --${id};${place}`}>{children}</button>;
}

type BodyProps = { id: string; title?: string; link?: NoteLink; lane?: Lane; class?: string; children: ComponentChildren };

/** Only spans, because a note may stand inside a paragraph. */
export function NoteBody({ id, title, link, lane, class: look, children }: BodyProps) {
  return (
    <span popover="auto" role="note" id={id} class={`cell-note${look ? ` ${look}` : ''}`} data-lane={lane} style={`position-anchor: --${id}`}>
      {title && <strong>{title}</strong>}
      <span>{children}</span>
      {link && <span class="more"> <a href={link.href}>{link.label}</a></span>}
    </span>
  );
}

type Props = {
  /** Unique on the page. */
  id: string;
  title?: string;
  /** What the note is about, for readers who hear the page. Default: the title. */
  about?: string;
  /** `box`: the whole box can be pressed. `corner`: only the corner, because the box is a link itself. */
  press?: 'box' | 'corner';
  link?: NoteLink;
  lane?: Lane;
  children: ComponentChildren;
};

/** The note of an HTML box. It stands as the last thing inside an element with the class `noted`. */
export default function Note({ id, title, about = title, press = 'box', link, lane, children }: Props) {
  const target = `note-${id}`;
  return (
    <>
      <NoteButton id={target} class={press === 'corner' ? 'note-press corner' : 'note-press'} lane={lane}><span class="visually-hidden">Note: {about}</span></NoteButton>
      <NoteBody id={target} title={title} link={link} lane={lane}>{children}</NoteBody>
    </>
  );
}
