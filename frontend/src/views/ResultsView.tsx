import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getJob } from '../api/jobs';
import type { CanonicalOutput, TaskStep } from '../api/jobs';

export default function ResultsView() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [output, setOutput] = useState<CanonicalOutput | null>(null);
  const [sourceId, setSourceId] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    getJob(id)
      .then(job => {
        if (job.canonicalOutput) {
          setOutput(job.canonicalOutput);
          setSourceId(job.sourceIdentifier);
        } else {
          setError('No output yet — job may still be running.');
        }
      })
      .catch(err => setError(err instanceof Error ? err.message : 'Failed to load results'));
  }, [id]);

  function download() {
    if (!output) return;
    const blob = new Blob([JSON.stringify(output, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${id ?? 'output'}-canonical.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const page: React.CSSProperties = { maxWidth: 820, margin: '60px auto', padding: '0 24px', fontFamily: 'system-ui,sans-serif' };
  const card: React.CSSProperties = { border: '1px solid #e5e7eb', borderRadius: 8, padding: 20, marginBottom: 16 };

  function severityStyle(sev: string): React.CSSProperties {
    const map: Record<string, React.CSSProperties> = {
      blocking: { background: '#fee2e2', color: '#991b1b' },
      warning: { background: '#fef9c3', color: '#854d0e' },
      informational: { background: '#f0fdf4', color: '#166534' },
    };
    return { display: 'inline-block', padding: '2px 8px', borderRadius: 12, fontSize: 11, fontWeight: 600, ...(map[sev] ?? map.informational) };
  }

  if (error) {
    return (
      <div style={page}>
        <p style={{ color: '#dc2626' }}>{error}</p>
        <button onClick={() => navigate(-1)} style={{ marginTop: 12, padding: '8px 16px', background: '#6b7280', color: '#fff', border: 'none', borderRadius: 4, cursor: 'pointer' }}>
          ← Back
        </button>
      </div>
    );
  }

  if (!output) return <div style={page}><p style={{ color: '#6b7280' }}>Loading results…</p></div>;

  return (
    <div style={page}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 28 }}>
        <div>
          <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>Analysis Complete</h1>
          <p style={{ fontSize: 13, color: '#6b7280', margin: '4px 0 0' }}>{sourceId}</p>
        </div>
        <button onClick={download} style={{ padding: '8px 18px', background: '#111', color: '#fff', border: 'none', borderRadius: 4, fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>
          Download JSON
        </button>
      </div>

      {output.risk_flags.length > 0 && (
        <section style={{ marginBottom: 28 }}>
          <h2 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Risk Flags</h2>
          {output.risk_flags.map((flag, i) => (
            <div key={i} style={{ ...card, borderColor: flag.severity === 'blocking' ? '#fca5a5' : '#e5e7eb' }}>
              <span style={severityStyle(flag.severity)}>{flag.severity}</span>
              <p style={{ margin: '8px 0 0', fontSize: 13, color: '#374151' }}>{flag.description}</p>
            </div>
          ))}
        </section>
      )}

      <section>
        <h2 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>
          Task Steps ({output.task_steps.length})
        </h2>
        {output.task_steps.map((step: TaskStep) => (
          <div key={step.step_number} style={card}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 8 }}>
              <div>
                <span style={{ fontSize: 11, color: '#9ca3af', fontWeight: 600 }}>Step {step.step_number}</span>
                <h3 style={{ fontSize: 15, fontWeight: 600, margin: '2px 0 0' }}>{step.title}</h3>
              </div>
              <span style={{ fontSize: 11, color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.05em', flexShrink: 0, paddingLeft: 16 }}>
                {step.executable_by}
              </span>
            </div>
            <p style={{ fontSize: 13, color: '#374151', margin: '0 0 6px' }}>{step.intent}</p>
            {step.insight && (
              <p style={{ fontSize: 12, color: '#6b7280', margin: 0, paddingLeft: 10, borderLeft: '3px solid #e5e7eb' }}>
                {step.insight}
              </p>
            )}
          </div>
        ))}
      </section>
    </div>
  );
}
