import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { createJob } from '../api/jobs';

const OUTPUT_FORMATS = [
  { id: 'human-readable-sop', label: 'Human-readable SOP  (PDF + DOCX)', on: true },
  { id: 'canonical-json', label: 'Canonical Task Specification  (JSON + Execution Log template)', on: true },
  { id: 'workday-agent', label: 'Workday Agent Format', on: false },
  { id: 'adp-agent', label: 'ADP Agent Format', on: false },
];

export default function SubmitView() {
  const navigate = useNavigate();
  const [mode, setMode] = useState<'file' | 'url'>('file');
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState('');
  const [formats, setFormats] = useState<Record<string, boolean>>(
    Object.fromEntries(OUTPUT_FORMATS.map(f => [f.id, f.on]))
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedFormats = Object.entries(formats).filter(([, v]) => v).map(([k]) => k);
  const hasDoc = mode === 'file' ? !!file : url.trim().length > 0;
  const canSubmit = hasDoc && selectedFormats.length > 0 && !submitting;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true); setError(null);
    try {
      const sourceIdentifier = mode === 'url' ? url.trim() : file!.name;
      const job = await createJob({ sourceIdentifier, outputFormats: selectedFormats });
      navigate(`/jobs/${job.id}/progress`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Submission failed');
      setSubmitting(false);
    }
  }

  const s = {
    card: { maxWidth: 640, margin: '80px auto', padding: '0 24px', fontFamily: 'system-ui,sans-serif' } as const,
    sectionTitle: { fontSize: 12, fontWeight: 600, textTransform: 'uppercase' as const, letterSpacing:'0.08em', color:'#666', marginBottom:12 },
    section: { marginBottom: 28 },
    btn: (active: boolean) => ({ padding:'6px 14px', background: active ? '#111' : 'transparent', color: active ? '#fff' : '#333', border:'1px solid #ccc', borderRadius:4, cursor:'pointer' as const }),
    input: { display:'block' as const, width:'100%', padding:'8px 12px', border:'1px solid #ccc', borderRadius:4, fontSize:14 },
    label: { display:'flex' as const, alignItems:'center', gap:10, marginBottom:8, fontSize:14, cursor:'pointer' as const },
    submit: (ok: boolean) => ({ padding:'10px 24px', background: ok?'#111':'#ccc', color:'#fff', border:'none', borderRadius:4, fontSize:14, fontWeight:600, cursor: ok?'pointer' as const:'not-allowed' as const }),
  };

  return (
    <div style={s.card}>
      <h1 style={{ fontSize:22, fontWeight:600, marginBottom:32 }}>New Compliance Analysis</h1>
      <form onSubmit={submit}>

        <section style={s.section}>
          <p style={s.sectionTitle}>1 — Regulation Document</p>
          <div style={{ display:'flex', gap:12, marginBottom:12 }}>
            <button type="button" style={s.btn(mode==='file')} onClick={() => setMode('file')}>File</button>
            <button type="button" style={s.btn(mode==='url')} onClick={() => setMode('url')}>URL</button>
          </div>
          {mode === 'file'
            ? <input type="file" accept=".pdf,.txt" onChange={e => setFile(e.target.files?.[0] ?? null)} />
            : <input type="url" placeholder="https://..." value={url} onChange={e => setUrl(e.target.value)} style={s.input} />
          }
          <p style={{ fontSize:12, color:'#999', marginTop:6 }}>Accepted: PDF, plain text (.txt), web URL</p>
        </section>

        <section style={s.section}>
          <p style={s.sectionTitle}>2 — Base Policy Document <span style={{ fontWeight:400 }}>(optional — Phase 2)</span></p>
          <p style={{ fontSize:13, color:'#888' }}>Upload your company policy to enable conflict detection against internal rules. Available in Phase 2.</p>
        </section>

        <section style={s.section}>
          <p style={s.sectionTitle}>3 — Output Formats</p>
          {OUTPUT_FORMATS.map(f => (
            <label key={f.id} style={s.label}>
              <input type="checkbox" checked={formats[f.id]} onChange={e => setFormats(p => ({ ...p, [f.id]: e.target.checked }))} />
              {f.label}
            </label>
          ))}
        </section>

        {error && <p style={{ color:'red', fontSize:13, marginBottom:16 }}>{error}</p>}

        <div style={{ display:'flex', justifyContent:'flex-end' }}>
          <button type="submit" disabled={!canSubmit} style={s.submit(canSubmit)}>
            {submitting ? 'Submitting…' : 'Run Analysis →'}
          </button>
        </div>
      </form>
    </div>
  );
}
