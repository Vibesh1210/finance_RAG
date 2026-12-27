/**
 * Tabs with addresses. The page is written as a row of links to its parts, and stays that way without
 * JavaScript and in print. This script makes tabs of them: one part at a time, an address for each,
 * and the usual keys (arrows, Home, End). A link to anything inside a part opens that part first.
 */
const bar = document.querySelector<HTMLElement>('[data-tabs]');
const tabs = [...(bar?.querySelectorAll('a') ?? [])];
const panels = tabs.map((tab) => document.getElementById(tab.hash.slice(1))!);

const target = (hash: string) => (hash.length > 1 ? document.getElementById(decodeURIComponent(hash.slice(1))) : null);
const partOf = (element: Element | null) => panels.findIndex((panel) => element && panel.contains(element));

function show(at: number) {
  panels.forEach((panel, i) => panel.toggleAttribute('data-open', i === at));
  tabs.forEach((tab, i) => { tab.setAttribute('aria-selected', String(i === at)); tab.tabIndex = i === at ? 0 : -1; });
}

/** Opens the part that holds the element, and every fold around it. */
function reveal(element: Element | null) {
  const at = partOf(element);
  if (at < 0) return;
  show(at);
  for (let fold = element!.closest('details'); fold; fold = fold.parentElement!.closest('details')) fold.open = true;
}

if (bar && tabs.length) {
  bar.setAttribute('role', 'tablist');
  tabs.forEach((tab, i) => {
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panels[i]!.id);
    panels[i]!.setAttribute('role', 'tabpanel');
    panels[i]!.setAttribute('aria-labelledby', tab.id);
    tab.addEventListener('click', (event) => {
      event.preventDefault(); // the bar stays where it is, and only the part below it changes
      if (tab.getAttribute('aria-selected') === 'true') return;
      show(i);
      history.pushState(null, '', tab.hash);
    });
  });
  bar.addEventListener('keydown', (event) => {
    const at = tabs.indexOf(document.activeElement as HTMLAnchorElement);
    const last = tabs.length - 1;
    const next = { ArrowRight: at === last ? 0 : at + 1, ArrowLeft: at === 0 ? last : at - 1, Home: 0, End: last }[event.key];
    if (at < 0 || next === undefined) {
      if (at >= 0 && event.key === ' ') { event.preventDefault(); tabs[at]!.click(); }
      return;
    }
    event.preventDefault();
    show(next);
    tabs[next]!.focus();
    history.replaceState(null, '', tabs[next]!.hash);
  });
  // A link inside the page: the part must be open before the browser scrolls to the place.
  document.addEventListener('click', (event) => {
    const link = (event.target as Element).closest<HTMLAnchorElement>('a[href^="#"]');
    if (link && !tabs.includes(link)) reveal(target(link.hash));
  }, true);
  window.addEventListener('popstate', () => { if (partOf(target(location.hash)) >= 0) reveal(target(location.hash)); else if (!location.hash) show(0); });

  const arrived = target(location.hash);
  show(Math.max(0, partOf(arrived)));
  if (partOf(arrived) >= 0) {
    reveal(arrived);
    arrived!.scrollIntoView({ block: 'start', behavior: 'instant' });
  }
}
