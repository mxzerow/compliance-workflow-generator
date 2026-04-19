import { useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useJob } from '../hooks/useJob';
import NodeTimeline from '../components/NodeTimeline';
import ClarificationPanel from '../components/ClarificationPanel';

export default function ProgressView() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { job, error } = useJob(id!);
  const redirected = useRef(false);

  useEffect(() => {
    if (job?.status === 'complete' && !redirected.current) {
      redirected.current = true;
      navigate(`/jobs/${id}/results`, { replace: true });
    }
  }, [job?.status, id, navigate]);

  const page: React.CSSProperties = {
    maxWidth: 680, margin: '60px auto', padding: '0 24px',
    fontFamily: 'system-ui,sans-serif',
  };

  if (error) {
    return (
      <div style={page}>
        <p style={{ color: '#dc2626', padding: 12, border: '1px solid #fca5a5', borderRadius: 6 }}>
          Error: {error}
        </p>
      </div>
    );
  }

  if (!job) {
    return <div style={page}><p style={{ color: '#6b7280' }}>Loading…</p></div>;
  }

  return (
    <div style={page}>
      <h1 style={{ fontSize: 20, fontWeight: 600, marginBottom: 6 }}>Analysis in Progress</h1>
      <p style={{ fontSize: 13, color: '#6b7280', marginBottom: 28 }}>
        {job.sourceIdentifier} — <strong>{job.status.replace(/_/g, ' ')}</strong>
      </p>

      <NodeTimeline nodeStatuses={job.nodeStatuses} />

      {(job.status === 'queued' || job.status === 'running') && (
        <p style={{ fontSize: 13, color: '#6b7280' }}>⏳ Processing… auto-updates every 2 seconds</p>
      )}

      {job.status === 'awaiting_clarification' && (
        <ClarificationPanel
          jobId={job.id}
          questions={job.clarificationQuestions ?? []}
          onComplete={() => { /* useJob re-poll picks up the running status */ }}
        />
      )}

      {job.status === 'failed' && (
        <div style={{ color: '#dc2626', padding: 12, border: '1px solid #fca5a5', borderRadius: 6 }}>
          Pipeline failed{job.error ? `: ${job.error}` : ''}.{' '}
          <a href="/" style={{ color: '#2563eb' }}>Try again</a>
        </div>
      )}
    </div>
  );
}
