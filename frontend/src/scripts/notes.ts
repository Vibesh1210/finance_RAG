/**
 * The cell notes in use. The browser opens and closes a note on a press, by keyboard and with Escape,
 * without this script. It adds three things: a note opens when the pointer rests on its box, on a
 * phone the note never covers its box, and "Show notes" lays all notes open on the page.
 */
const OPEN_AFTER = 120;
/** Long enough to move the pointer from the box to its note. */
const CLOSE_AFTER = 220;
const GAP = 12;

const root = document.documentElement;
const narrow = window.matchMedia('(max-width: 759px)');
const movesLess = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
export const notesShown = () => root.dataset.notes === 'shown';

type Open = { trigger: HTMLElement; note: HTMLElement; how: 'hover' | 'press' };
let open: Open | null = null;
let hovered: HTMLElement | null = null;
let timer = 0;

const noteOf = (trigger: HTMLElement) => document.getElementById(trigger.getAttribute('popovertarget') ?? '');
function triggerAt(target: Element): HTMLElement | null {
  const box = target.closest('.noted');
  // A box whose fold is open says already what its note says.
  return target.closest<HTMLElement>('[data-note]') ?? (box?.querySelector(':scope > details[open]') ? null : box?.querySelector<HTMLElement>('[data-note]')) ?? null;
}

function show(trigger: HTMLElement) {
  const note = noteOf(trigger);
  if (!note || !trigger.isConnected || note.matches(':popover-open')) return;
  open = { trigger, note, how: 'hover' };
  (note as { showPopover(options?: { source?: HTMLElement }): void }).showPopover({ source: trigger });
}

export function closeNote() {
  window.clearTimeout(timer);
  if (open?.note.matches(':popover-open')) open.note.hidePopover();
  open = null;
}

/** With all notes on the page, a box points to its note instead of opening it. */
function mark(trigger: HTMLElement | null, scroll = false) {
  document.querySelectorAll('.cell-note[data-marked]').forEach((note) => note.removeAttribute('data-marked'));
  const note = trigger && noteOf(trigger);
  if (!note) return;
  note.dataset.marked = '';
  if (scroll) note.scrollIntoView({ block: 'nearest', behavior: movesLess() ? 'instant' : 'smooth' });
}

function point(target: Element | null) {
  const onNote = target && open?.note.contains(target);
  const trigger = onNote ? open!.trigger : target && triggerAt(target);
  if (trigger === hovered) return;
  hovered = trigger;
  window.clearTimeout(timer);
  if (notesShown()) return mark(trigger);
  if (trigger && trigger === open?.trigger) return; // back on the box, or on its note
  if (trigger) timer = window.setTimeout(() => show(trigger), OPEN_AFTER);
  else if (open?.how === 'hover') timer = window.setTimeout(closeNote, CLOSE_AFTER);
}

let rests = '';
document.addEventListener('pointermove', (event) => {
  const place = `${event.clientX} ${event.clientY}`;
  if (event.pointerType !== 'mouse' || place === rests) return; // the page has moved below a pointer that rests
  rests = place;
  point(event.target as Element);
});
root.addEventListener('pointerleave', () => point(null));

document.addEventListener('click', (event) => {
  const trigger = (event.target as Element).closest<HTMLElement>('[data-note]');
  const note = trigger && noteOf(trigger);
  if (!trigger || !note) return;
  // On the map a press opens the panel of the box. The note is only for pointing, and gives way.
  if (trigger.dataset.note === 'hover') return closeNote();
  if (notesShown()) {
    event.preventDefault();
    mark(trigger, true);
  } else if (open?.trigger === trigger && open.how === 'hover' && note.matches(':popover-open')) {
    event.preventDefault(); // pointing has opened it already; the press keeps it open
    open.how = 'press';
  } else {
    window.clearTimeout(timer);
    open = { trigger, note, how: 'press' };
  }
}, true);

document.addEventListener('focusin', (event) => {
  const target = event.target as Node;
  if (open?.how === 'press' && !open.trigger.contains(target) && !open.note.contains(target)) closeNote();
});

/** On a phone the note lies at the lower edge, above the bar of a player. */
document.addEventListener('beforetoggle', (event) => {
  const note = event.target as HTMLElement;
  if (!note.classList?.contains('cell-note') || (event as ToggleEvent).newState !== 'open' || !narrow.matches) return;
  const bars = [...document.querySelectorAll<HTMLElement>('.player-step, .player-controls')]
    .filter((bar) => getComputedStyle(bar).position === 'sticky')
    .map((bar) => bar.getBoundingClientRect())
    .filter((bar) => bar.height > 0 && bar.top < window.innerHeight && bar.bottom > window.innerHeight - 90);
  note.style.setProperty('--bar', `${Math.max(0, ...bars.map((bar) => window.innerHeight - bar.top))}px`);
  delete note.dataset.edge;
}, true);

document.addEventListener('toggle', (event) => {
  const note = event.target as HTMLElement;
  if (!note.classList?.contains('cell-note')) return;
  if ((event as ToggleEvent).newState === 'closed') {
    if (open?.note === note && !note.matches(':popover-open')) open = null;
    return;
  }
  if (!narrow.matches || !open || open.note !== note) return;
  // The box moves up until it stands above the note. At the end of a page the note goes to the top.
  const box = open.trigger.getBoundingClientRect();
  const hidden = box.bottom + GAP - note.getBoundingClientRect().top;
  if (hidden <= 0) return;
  const canScroll = root.scrollHeight - window.innerHeight - window.scrollY;
  if (canScroll < hidden) note.dataset.edge = 'top';
  else window.scrollBy({ top: Math.min(hidden, Math.max(0, box.top - GAP)), behavior: movesLess() ? 'instant' : 'smooth' });
}, true);

/** The switch in the header. The head script has already set the attribute if it was chosen before. */
const button = document.querySelector<HTMLButtonElement>('.notes-switch');
function paint() {
  button?.setAttribute('aria-pressed', String(notesShown()));
  // Folded explanations belong to the notes. The answers of "Check yourself" do not.
  document.querySelectorAll<HTMLDetailsElement>('details[data-explains]').forEach((details) => { details.open = notesShown(); });
}
button?.addEventListener('click', () => {
  closeNote();
  hovered = null;
  if (notesShown()) delete root.dataset.notes;
  else root.dataset.notes = 'shown';
  try {
    if (notesShown()) localStorage.setItem('notes', 'shown');
    else localStorage.removeItem('notes');
  } catch { /* storage is blocked: the choice lasts for this page */ }
  paint();
});
if (notesShown()) paint();
else button?.setAttribute('aria-pressed', 'false');
