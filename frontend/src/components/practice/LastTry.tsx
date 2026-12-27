/** What the reader did last time with one picture. Nothing is shown before the first try. */
import { useProgress, type Try } from '../../lib/progress';

const add = (tries: Try[]): Try => tries.reduce((sum, one) => ({ right: sum.right + one.right, of: sum.of + one.of }), { right: 0, of: 0 });

/** `pictures`: the ids under which the redrawn pictures of this flow are remembered. */
export default function LastTry({ id, pictures }: { id: string; pictures: string[] }) {
  const { redraw, next } = useProgress();
  const done = pictures.map((picture) => redraw[picture]).filter((one) => one !== undefined);
  const labels = add(done);
  const steps = next[id];
  if (!done.length && !steps) return null;
  return (
    <p class="quiet small">
      Last time:{' '}
      {[
        done.length > 0 && `${labels.right} of ${labels.of} labels right at the first check${pictures.length > 1 ? `, in ${done.length} of ${pictures.length} pictures` : ''}`,
        steps && `${steps.right} of ${steps.of} next steps known`,
      ].filter(Boolean).join('; ')}.
    </p>
  );
}
