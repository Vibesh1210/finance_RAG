/** The data panel beside a step. Four kinds, one quiet look: no box, only thin lines. */
import type { Panel } from '../lib/scene';

export function PanelView({ panel }: { panel: Panel }) {
  return (
    <div class={`panel panel-${panel.kind}`} key={panel.caption}>
      <p class="panel-caption quiet small">{panel.caption}</p>
      <PanelBody panel={panel} />
    </div>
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
