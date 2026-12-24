/** The few icons of the site, 20 by 20. They inherit the text colour. */
const PATHS = {
  back: 'M12.5 4 6.5 10l6 6',
  next: 'M7.5 4l6 6-6 6',
  replay: 'M4.2 8.2A6.3 6.3 0 1 1 3.8 11M4 3.6v4.8h4.8',
  close: 'M5 5l10 10M15 5 5 15',
};
const FILLED = {
  play: 'M6.5 3.8v12.4L16.5 10z',
  pause: 'M5.5 4h3.2v12H5.5zM11.3 4h3.2v12h-3.2z',
};

export type IconName = keyof typeof PATHS | keyof typeof FILLED;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
      {name in FILLED
        ? <path d={FILLED[name as keyof typeof FILLED]} fill="currentColor" />
        : <path d={PATHS[name as keyof typeof PATHS]} fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />}
    </svg>
  );
}
