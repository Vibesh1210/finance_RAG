/**
 * Which practice tool is open in a player or on the map, and the loading of the tools. They are
 * fetched when they are first needed, so a reader who never practises never loads them.
 * `?practice=redraw` and `?practice=next` open them from a link.
 */
import { useEffect, useState } from 'preact/hooks';

export type PracticeMode = 'redraw' | 'next';
type Tools = { Redraw: typeof import('../components/practice/Redraw').default; NextStep: typeof import('../components/practice/NextStep').default };

export function usePractice(tools: PracticeMode[]) {
  const [mode, setMode] = useState<PracticeMode | null>(null);
  const [linked, setLinked] = useState(false);
  const [loaded, setLoaded] = useState<Tools | null>(null);

  useEffect(() => {
    const wanted = new URLSearchParams(window.location.search).get('practice') as PracticeMode;
    if (!tools.includes(wanted)) return;
    setLinked(true);
    setMode(wanted);
  }, []);

  useEffect(() => {
    if (!mode || loaded) return;
    // Without a connection the labels are still hidden, and nothing else changes.
    Promise.all([import('../components/practice/Redraw'), import('../components/practice/NextStep')])
      .then(([redraw, next]) => setLoaded({ Redraw: redraw.default, NextStep: next.default }), () => {});
  }, [mode]);

  const stop = () => {
    setMode(null);
    setLinked(false);
    const address = new URL(window.location.href);
    if (!address.searchParams.has('practice')) return;
    address.searchParams.delete('practice');
    window.history.replaceState(null, '', address);
  };
  return { mode, linked, loaded, open: setMode, stop };
}
