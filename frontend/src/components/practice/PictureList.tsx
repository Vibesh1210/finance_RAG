/** Every picture with its two exercises, and what the reader did last time. */
import { useProgress, type Try } from '../../lib/progress';

export type PictureEntry = { id: string; title: string; href: string; redraw: string; next?: string; pictures: string[] };

const add = (tries: Try[]): Try => tries.reduce((sum, one) => ({ right: sum.right + one.right, of: sum.of + one.of }), { right: 0, of: 0 });

export default function PictureList({ entries }: { entries: PictureEntry[] }) {
  const { redraw, next } = useProgress();
  return (
    <ul class="practice-list">
      {entries.map((entry) => {
        const done = entry.pictures.map((id) => redraw[id]).filter((one) => one !== undefined);
        const labels = add(done);
        const steps = next[entry.id];
        return (
          <li key={entry.id}>
            <div>
              <h3><a href={entry.href}>{entry.title}</a></h3>
              {(done.length > 0 || steps) && (
                <p class="quiet small">
                  Last time:{' '}
                  {[
                    done.length > 0 && `${labels.right} of ${labels.of} labels right at the first check${entry.pictures.length > 1 ? `, in ${done.length} of ${entry.pictures.length} pictures` : ''}`,
                    steps && `${steps.right} of ${steps.of} next steps known`,
                  ].filter(Boolean).join('; ')}.
                </p>
              )}
            </div>
            <p class="practice-doors js-only">
              <a class="button" href={entry.redraw}>Redraw<span class="visually-hidden">: {entry.title}</span></a>
              {entry.next && <a class="button" href={entry.next}>What happens next?<span class="visually-hidden"> {entry.title}</span></a>}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
