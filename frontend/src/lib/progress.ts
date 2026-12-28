/**
 * What the reader has practised. It is kept in this browser only (local storage, key "practice"),
 * and it is gone after `forget()`. If storage is blocked, the tools work and remember nothing.
 */
import { useEffect, useState } from 'preact/hooks';

export type Mark = 'knew' | 'again';
export type Try = { right: number; of: number };
export type Progress = {
  /** Question → the last mark. */
  check: Record<string, Mark>;
  /** `scene/picture` → the first check of the last try. */
  redraw: Record<string, Try>;
  /** Scene → the last run of "What happens next?". */
  next: Record<string, Try>;
  /** Pitch → seconds of the last rehearsal. */
  pitch: Record<string, number>;
};

const KEY = 'practice';
const CHANGED = 'practice-changed';
export const nothing = (): Progress => ({ check: {}, redraw: {}, next: {}, pitch: {} });

export function readProgress(): Progress {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    return { ...nothing(), ...(kept && typeof kept === 'object' ? kept : {}) };
  } catch {
    return nothing();
  }
}

export function remember<Tool extends keyof Progress>(tool: Tool, id: string, value: Progress[Tool][string]): void {
  const now = readProgress();
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...now, [tool]: { ...now[tool], [id]: value } }));
  } catch { /* storage is blocked or full: nothing is remembered */ }
  window.dispatchEvent(new Event(CHANGED));
}

export function forget(): void {
  try { localStorage.removeItem(KEY); } catch { /* storage is blocked: there is nothing to forget */ }
  window.dispatchEvent(new Event(CHANGED));
}

/** Empty while the page is built and until it has loaded, so that both draw the same. */
export function useProgress(): Progress {
  const [progress, setProgress] = useState(nothing);
  useEffect(() => {
    const update = () => setProgress(readProgress());
    update();
    window.addEventListener(CHANGED, update);
    window.addEventListener('storage', update); // another tab
    return () => {
      window.removeEventListener(CHANGED, update);
      window.removeEventListener('storage', update);
    };
  }, []);
  return progress;
}
