/** The data behind a step. Four kinds, one quiet look. It is folded: its caption says what is inside. */
import type { Panel } from '../lib/scene';

type Props = { panel: Panel; open: boolean; onToggle: (open: boolean) => void };

export function PanelView({ panel, open, onToggle }: Props) {
  return (
    <details class={`panel panel-${panel.kind}`} key={panel.caption} open={open} onToggle={(event) => onToggle(event.currentTarget.open)} data-explains>
      <summary class="panel-caption">{panel.caption}</summary>
      <PanelBody panel={panel} />
    </details>
  );
}

function PanelBody({ panel }: { panel: Panel }) {
  switch (panel.kind) {
    case 'table':
      return (
        <dl>
          {panel.rows.map((row) => (
            <div key={row.label}>
              <dt>{row.label}</dt>
              <dd class={row.mono ? 'mono' : undefined}>{row.time ? <span class="stamp">{row.value}</span> : row.href ? <a href={row.href}>{row.value}</a> : row.value}</dd>
            </div>
          ))}
        </dl>
      );
    case 'passage':
      return (
        <>
          <blockquote>{panel.text}</blockquote>
          <p class="quiet small">{panel.origin}</p>
          {panel.link && <p class="small"><a href={panel.link.href}>{panel.link.label}</a></p>}
        </>
      );
    case 'json':
      return <pre class="mono" tabIndex={0}>{panel.json}</pre>;
    case 'formula':
      return (
        <table>
          <tbody>
            {panel.terms.map((term) => (
              <tr key={term.origin}>
                <td class="mono sum">{term.sign} {term.value}</td>
                <td>{term.label}</td>
                <td class="mono quiet">{term.origin}</td>
              </tr>
            ))}
            <tr class="result">
              <td class="mono sum">{panel.result.value}</td>
              <td colSpan={2}>{panel.result.label}, calculated</td>
            </tr>
          </tbody>
        </table>
      );
  }
}
