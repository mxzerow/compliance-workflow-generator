import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getJob, downloadJobOutput } from '../api/jobs';
import type { Job, CanonicalOutput, TaskStep } from '../api/jobs';

const FORMAT_LABELS: Record<string, string> = {
  'canonical-json': 'Canonical JSON',
  'human-readable-sop': 'SOP (HTML)',
  'workday-agent': 'Workday Agent',
  'adp-agent': 'ADP Agent',
};

const FORMAT_EXTS: Record<string, string> = {
  'canonical-json': 'json',
  'human-readable-sop': 'html',
  'workday-agent': 'json',
  'adp-agent': 'json',
};

export default function ResultsView() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    getJob(id)
      .then((j) => { if (!cancelled) setJob(j); })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load results');
      });
    return () => { cancelled = true; };
  }, [id]);

  async function handleDownload(format: string) {
    if (!id) return;
    setDownloading(format);
    try {
      const blob = await downloadJobOutput(id, format);
      const ext = FORMAT_EXTS[format] ?? 'bin';
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${id}-${format}.${ext}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Download failed');
    } finally {
      setDownloading(null);
    }
  }

  const page: React.CSSProperties = {
    maxWidth: 820,
    margin: '60px auto',
    padding: '0 24px',
    fontFamily: 'system-ui,sans-serif',
  };
  const card: React.CSSProperties = {
    border: '1px solid #e5e7eb',
    borderRadius: 8,
    padding: 20,
    marginBottom: 16,
  };

  function severityStyle(sev: string): React.CSSProperties {
    const map: Record<string, React.CSSProperties> = {
      blocking: { background: '#fee2e2', color: '#991b1b' },
      warning: { background: '#fef9c3', color: '#854d0e' },
      informational: { background: '#f0fdf4', color: '#166534' },
    };
    return {
      display: 'inline-block',
      padding: '2px 8px',
      borderRadius: 12,
      fontSize: 11,
      fontWeight: 600,
      ...(map[sev] ?? map.informational),
    };
  }

  if (error) {
    return (
      <div style={page}>
        <p style={{ color: '#dc2626' }}>{error}</p>
        <button
          onClick={() => navigate(-1)}
          style={{
            marginTop: 12,
            padding: '8px 16px',
            background: '#6b7280',
            color: '#fff',
            border: 'none',
            borderRadius: 4,
            cursor: 'pointer',
          }}
        >
          ← Back
        </button>
      </div>
    );
  }

  if (!job) {
    return (
      <div style={page}>
        <p style={{ color: '#6b7280' }}>Loading results…</p>
      </div>
    );
  }

  const output = job.canonicalOutput;

  return (
    <div style={page}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          marginBottom: 28,
          gap: 16,
        }}
      >
        <div>
          <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>Analysis Complete</h1>
          <p style={{ fontSize: 13, color: '#6b7280', margin: '4px 0 0' }}>{job.sourceIdentifier}</p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          {job.outputFormats.map((format) => (
            <button
              key={format}
              onClick={() => void handleDownload(format)}
              disabled={downloading === format || !output}
              style={{
                padding: '8px 16px',
                background: '#111',
                color: '#fff',
                border: 'none',
                borderRadius: 4,
                fontSize: 13,
                fontWeight: 600,
                cursor: 'pointer',
                opacity: downloading === format ? 0.7 : 1,
              }}
            >
              {downloading === format
                ? 'Downloading…'
                : `↓ ${FORMAT_LABELS[format] ?? format}`}
            </button>
          ))}
        </div>
      </div>

      {output && output.risk_flags.length > 0 && (
        <section style={{ marginBottom: 28 }}>
          <h2 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Risk Flags</h2>
          {output.risk_flags.map((flag, i) => (
            <div
              key={i}
              style={{ ...card, borderColor: flag.severity === 'blocking' ? '#fca5a5' : '#e5e7eb' }}
            >
              <span style={severityStyle(flag.severity)}>{flag.severity}</span>
              <p style={{ margin: '8px 0 0', fontSize: 13, color: '#374151' }}>{flag.description}</p>
            </div>
          ))}
        </section>
      )}

      {output && (
        <section>
          <h2 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>
            Task Steps ({output.task_steps.length})
          </h2>
          {output.task_steps.map((step: TaskStep) => (
            <div key={step.step_number} style={card}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start',
                  marginBottom: 8,
                }}
              >
                <div>
                  <span style={{ fontSize: 11, color: '#9ca3af', fontWeight: 600 }}>
                    Step {step.step_number}
                  </span>
                  <h3 style={{ fontSize: 15, fontWeight: 600, margin: '2px 0 0' }}>{step.title}</h3>
                </div>
                <span
                  style={{
                    fontSize: 11,
                    color: '#6b7280',
                    textTransform: 'uppercase',
                    letterSpacing: '0.05em',
                    flexShrink: 0,
                    paddingLeft: 16,
                  }}
                >
                  {step.executable_by}
                </span>
              </div>
              <p style={{ fontSize: 13, color: '#374151', margin: '0 0 6px' }}>{step.intent}</p>
              {step.insight && (
                <p
                  style={{
                    fontSize: 12,
                    color: '#6b7280',
                    margin: 0,
                    paddingLeft: 10,
                    borderLeft: '3px solid #e5e7eb',
                  }}
                >
                  {step.insight}
                </p>
              )}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
