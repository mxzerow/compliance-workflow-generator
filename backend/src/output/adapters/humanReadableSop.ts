import type { Adapter, CanonicalOutput, FormatOutput, RiskFlag, TaskStep } from '../types.js';

function esc(s: string): string {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function severityColor(s: string): string {
  if (s === 'blocking') return '#dc2626';
  if (s === 'warning') return '#d97706';
  return '#2563eb';
}

function renderRiskFlags(flags: RiskFlag[]): string {
  if (flags.length === 0) return '<p>None identified.</p>';
  const rows = flags
    .map(
      (f) =>
        `<tr>
        <td style="color:${severityColor(f.severity)};font-weight:bold;padding:4px 8px;white-space:nowrap">${esc(f.severity.toUpperCase())}</td>
        <td style="padding:4px 8px">${esc(f.description)}</td>
      </tr>`,
    )
    .join('');
  return `<table style="border-collapse:collapse;width:100%"><tbody>${rows}</tbody></table>`;
}

function renderStep(step: TaskStep): string {
  const citations = step.citations
    .map(
      (c) =>
        `<li><em>${esc(c.source_identifier)}</em>${c.page != null ? ` p.${c.page}` : ''}${c.section ? ` §${esc(c.section)}` : ''}: "${esc(c.excerpt)}"</li>`,
    )
    .join('');

  return `<li style="margin-bottom:24px">
    <h3 style="margin:0 0 8px">${esc(String(step.step_number))}. ${esc(step.title)}</h3>
    <p><strong>Intent:</strong> ${esc(step.intent)}</p>
    <p><strong>Compliance note:</strong> ${esc(step.insight)}</p>
    <p><strong>Operation:</strong> ${esc(step.operation.type)} on ${esc(step.operation.object_class)}</p>
    <p><strong>Executed by:</strong> ${esc(step.executable_by)}</p>
    ${citations ? `<p><strong>Citations:</strong></p><ul>${citations}</ul>` : ''}
  </li>`;
}

export const humanReadableSop: Adapter = (output: CanonicalOutput, sourceIdentifier: string): FormatOutput => {
  const stem = sourceIdentifier.split('/').pop()?.replace(/\.[^.]+$/, '') ?? 'output';
  const stepsHtml = output.task_steps.map(renderStep).join('');

  const body = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Standard Operating Procedure: ${esc(sourceIdentifier)}</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 40px auto; padding: 0 24px; color: #111; }
  h1, h2 { border-bottom: 1px solid #e5e7eb; padding-bottom: 8px; }
  ol { padding-left: 0; list-style: none; }
</style>
</head>
<body>
<h1>Standard Operating Procedure</h1>
<p><strong>Source:</strong> ${esc(sourceIdentifier)}</p>
<p><strong>Generated:</strong> ${new Date().toISOString()}</p>

<h2>Risk Flags</h2>
${renderRiskFlags(output.risk_flags)}

<h2>Implementation Steps</h2>
<ol>
${stepsHtml}
</ol>
</body>
</html>`;

  return {
    contentType: 'text/html; charset=utf-8',
    filename: `${stem}-sop.html`,
    body,
  };
};
