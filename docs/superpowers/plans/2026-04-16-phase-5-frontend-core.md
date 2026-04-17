# Phase 5: Frontend Core Views Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build Progress polling view, Clarification Q&A panel, and Results display; fix SubmitView to send real FormData/URL payloads; add frontend test harness.

**Architecture:** No component library — inline styles only, matching existing SubmitView pattern. `useJob` hook polls `GET /api/jobs/:id` every 2 s and stops on terminal states. `ProgressView` renders a 5-node timeline and conditionally shows `ClarificationPanel` when status is `awaiting_clarification`; auto-navigates to `ResultsView` on `complete`. `ResultsView` displays task steps and risk flags with a JSON download button.

**Tech Stack:** React 18, Vite 5, TypeScript 5.5, React Router 6.24, vitest 2.0.3, @testing-library/react 14, jsdom 24, @testing-library/user-event 14.

---

## File Map

```
frontend/
  package.json                  MODIFIED — add "test" script + vitest/testing-library devDeps
  vitest.config.ts              NEW — jsdom environment, react plugin, setupFiles
  src/
    setupTests.ts               NEW — imports @testing-library/jest-dom
    api/
      jobs.ts                   MODIFIED — new types + createJobFromFile/Url + clarification fns
    hooks/
      useJob.ts                 NEW — 2-second polling, stops on terminal states
      useJob.test.ts            NEW — 3 tests: initial fetch, polling stops, error
    components/
      NodeTimeline.tsx          NEW — 5-step horizontal pipeline indicator (no test, pure presentational)
      ClarificationPanel.tsx    NEW — free_text / single_choice / multi_choice Q&A form
      ClarificationPanel.test.tsx  NEW — 4 tests: renders, free_text submit, skip, single_choice
    views/
      SubmitView.tsx            MODIFIED — use createJobFromFile / createJobFromUrl
      ProgressView.tsx          NEW — useJob + NodeTimeline + inline ClarificationPanel
      ResultsView.tsx           NEW — canonical output display + JSON download
    App.tsx                     MODIFIED — wire ProgressView and ResultsView routes
```

---

### Task 1: Create branch and install test dependencies

**Files:**
- Modify: `frontend/package.json`
- Create: `frontend/vitest.config.ts`
- Create: `frontend/src/setupTests.ts`

- [ ] Create branch from phase/4:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git checkout phase/4-agent-pipeline
git checkout -b phase/5-frontend-core
```

- [ ] Install test deps (run from `frontend/` directory):

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend
npm install --save-dev vitest@2.0.3 @testing-library/react@14.3.1 "@testing-library/jest-dom@6.4.6" "@testing-library/user-event@14.5.2" jsdom@24.1.0
```

- [ ] Add `"test"` script to `frontend/package.json` scripts block:

```json
"test": "vitest run"
```

The full scripts block becomes:
```json
"scripts": {
  "dev": "vite",
  "build": "tsc && vite build",
  "preview": "vite preview",
  "test": "vitest run"
}
```

- [ ] Create `frontend/vitest.config.ts`:

```typescript
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: ['src/setupTests.ts'],
  },
});
```

- [ ] Create `frontend/src/setupTests.ts`:

```typescript
import '@testing-library/jest-dom';
```

- [ ] Write a smoke test to verify the harness works — create `frontend/src/App.test.tsx`:

```tsx
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from './App';

describe('App', () => {
  it('renders SubmitView at /', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>
    );
    expect(screen.getByText('New Compliance Analysis')).toBeInTheDocument();
  });
});
```

- [ ] Run smoke test and verify it passes:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend && npm test
```

Expected: `1 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/package.json frontend/package-lock.json frontend/vitest.config.ts frontend/src/setupTests.ts frontend/src/App.test.tsx
git commit -m "test(frontend): add vitest + @testing-library harness with jsdom"
```

---

### Task 2: Expand the API client

**Files:**
- Modify: `frontend/src/api/jobs.ts`

- [ ] Replace the full contents of `frontend/src/api/jobs.ts` with:

```typescript
export type JobStatus =
  | 'queued' | 'running' | 'awaiting_clarification'
  | 'complete' | 'cancelled' | 'timed_out' | 'failed';

export interface ClarificationQuestion {
  parameter: string;
  context_excerpt: string;
  source_identifier: string;
  page: number | null;
  section: string | null;
  question_type: 'single_choice' | 'multi_choice' | 'free_text';
  options: string[];
  skippable: boolean;
}

export interface ClarificationAnswer {
  parameter: string;
  answer: string | string[] | null;
  status: 'answered' | 'skipped';
}

export interface TaskStep {
  step_number: number;
  executable_by: string;
  title: string;
  intent: string;
  insight: string;
  operation: {
    type: string;
    object_class: string;
    parameters: Record<string, unknown>;
    constraints: Record<string, unknown>;
  };
  citations: Array<{
    source_identifier: string;
    page: number | null;
    section: string | null;
    excerpt: string;
  }>;
  evals: Array<{
    eval_id: string;
    check: string;
    on_failure: Record<string, unknown>;
  }>;
  output_gate: { condition: string; on_failure: string; escalation_message: string };
  clarification_status: string;
  inferred: boolean;
}

export interface CanonicalOutput {
  task_steps: TaskStep[];
  risk_flags: Array<{ severity: string; description: string; acknowledged: boolean }>;
}

export interface Job {
  id: string;
  status: JobStatus;
  sourceIdentifier: string;
  outputFormats: string[];
  createdAt: string;
  updatedAt: string;
  nodeStatuses: Record<string, { status: string; summary?: string }>;
  canonicalOutput?: CanonicalOutput;
  clarificationQuestions?: ClarificationQuestion[];
  error?: string;
}

export async function createJobFromFile(file: File, outputFormats: string[]): Promise<Job> {
  const fd = new FormData();
  fd.append('file', file);
  fd.append('outputFormats', outputFormats.join(','));
  const res = await fetch('/api/jobs', { method: 'POST', body: fd });
  if (!res.ok) throw new Error(`Failed to create job: ${res.status}`);
  return res.json() as Promise<Job>;
}

export async function createJobFromUrl(url: string, outputFormats: string[]): Promise<Job> {
  const res = await fetch('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, outputFormats }),
  });
  if (!res.ok) throw new Error(`Failed to create job: ${res.status}`);
  return res.json() as Promise<Job>;
}

export async function getJob(id: string): Promise<Job> {
  const res = await fetch(`/api/jobs/${id}`);
  if (!res.ok) throw new Error(`Failed to fetch job: ${res.status}`);
  return res.json() as Promise<Job>;
}

export async function submitClarificationAnswers(
  id: string,
  answers: ClarificationAnswer[],
): Promise<void> {
  const res = await fetch(`/api/jobs/${id}/clarifications`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ answers }),
  });
  if (!res.ok) throw new Error(`Failed to submit clarifications: ${res.status}`);
}
```

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/api/jobs.ts
git commit -m "feat(frontend): expand API client with new types and file/url/clarification fns"
```

---

### Task 3: useJob polling hook

**Files:**
- Create: `frontend/src/hooks/useJob.ts`
- Create: `frontend/src/hooks/useJob.test.ts`

- [ ] Write the failing tests first — create `frontend/src/hooks/useJob.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useJob } from './useJob';
import { getJob } from '../api/jobs';

vi.mock('../api/jobs', () => ({ getJob: vi.fn() }));

const makeJob = (status = 'running') => ({
  id: 'job-1', status, sourceIdentifier: 'test.pdf',
  outputFormats: ['canonical-json'], createdAt: '', updatedAt: '',
  nodeStatuses: {},
});

describe('useJob', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => { vi.useRealTimers(); vi.clearAllMocks(); });

  it('returns job data after initial fetch', async () => {
    vi.mocked(getJob).mockResolvedValue(makeJob('running'));
    const { result } = renderHook(() => useJob('job-1'));
    await act(async () => { await vi.runAllTimersAsync(); });
    expect(result.current.job?.status).toBe('running');
    expect(result.current.error).toBeNull();
  });

  it('stops polling once status reaches a terminal state', async () => {
    vi.mocked(getJob)
      .mockResolvedValueOnce(makeJob('running'))
      .mockResolvedValueOnce(makeJob('complete'));
    const { result } = renderHook(() => useJob('job-1'));
    // First poll
    await act(async () => { await vi.runAllTimersAsync(); });
    expect(result.current.job?.status).toBe('running');
    // Second poll (2-second timer fires)
    await act(async () => { await vi.runAllTimersAsync(); });
    expect(result.current.job?.status).toBe('complete');
    // No further polls despite time advancing
    await act(async () => { await vi.runAllTimersAsync(); });
    expect(vi.mocked(getJob)).toHaveBeenCalledTimes(2);
  });

  it('sets error when getJob throws', async () => {
    vi.mocked(getJob).mockRejectedValue(new Error('Network failure'));
    const { result } = renderHook(() => useJob('job-1'));
    await act(async () => { await vi.runAllTimersAsync(); });
    expect(result.current.error).toBe('Network failure');
    expect(result.current.job).toBeNull();
  });
});
```

- [ ] Run tests and verify they FAIL (useJob not yet created):

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend && npm test -- useJob
```

Expected: `Cannot find module './useJob'`

- [ ] Create `frontend/src/hooks/useJob.ts`:

```typescript
import { useEffect, useState } from 'react';
import { getJob, type Job } from '../api/jobs';

const TERMINAL = new Set(['complete', 'failed', 'cancelled', 'timed_out']);
const POLL_MS = 2000;

export function useJob(id: string) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    async function poll() {
      try {
        const j = await getJob(id);
        if (cancelled) return;
        setJob(j);
        if (!TERMINAL.has(j.status)) {
          timer = setTimeout(poll, POLL_MS);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Poll failed');
        }
      }
    }

    void poll();
    return () => {
      cancelled = true;
      if (timer !== null) clearTimeout(timer);
    };
  }, [id]);

  return { job, error };
}
```

- [ ] Run tests and verify all 3 pass:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend && npm test -- useJob
```

Expected: `3 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/hooks/useJob.ts frontend/src/hooks/useJob.test.ts
git commit -m "feat(frontend): useJob polling hook with 2-second interval and terminal-state stop"
```

---

### Task 4: Fix SubmitView to send real file/URL payloads

**Files:**
- Modify: `frontend/src/views/SubmitView.tsx`

- [ ] Replace the full contents of `frontend/src/views/SubmitView.tsx`:

```tsx
import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { createJobFromFile, createJobFromUrl } from '../api/jobs';

const OUTPUT_FORMATS = [
  { id: 'canonical-json', label: 'Canonical Task Specification  (JSON + Execution Log template)', on: true },
  { id: 'human-readable-sop', label: 'Human-readable SOP  (PDF + DOCX)', on: true },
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
      const job = mode === 'file'
        ? await createJobFromFile(file!, selectedFormats)
        : await createJobFromUrl(url.trim(), selectedFormats);
      navigate(`/jobs/${job.id}/progress`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Submission failed');
      setSubmitting(false);
    }
  }

  const s = {
    card: { maxWidth: 640, margin: '80px auto', padding: '0 24px', fontFamily: 'system-ui,sans-serif' } as const,
    sectionTitle: { fontSize: 12, fontWeight: 600, textTransform: 'uppercase' as const, letterSpacing: '0.08em', color: '#666', marginBottom: 12 },
    section: { marginBottom: 28 },
    btn: (active: boolean) => ({ padding: '6px 14px', background: active ? '#111' : 'transparent', color: active ? '#fff' : '#333', border: '1px solid #ccc', borderRadius: 4, cursor: 'pointer' as const }),
    input: { display: 'block' as const, width: '100%', padding: '8px 12px', border: '1px solid #ccc', borderRadius: 4, fontSize: 14 },
    label: { display: 'flex' as const, alignItems: 'center', gap: 10, marginBottom: 8, fontSize: 14, cursor: 'pointer' as const },
    submit: (ok: boolean) => ({ padding: '10px 24px', background: ok ? '#111' : '#ccc', color: '#fff', border: 'none', borderRadius: 4, fontSize: 14, fontWeight: 600, cursor: ok ? 'pointer' as const : 'not-allowed' as const }),
  };

  return (
    <div style={s.card}>
      <h1 style={{ fontSize: 22, fontWeight: 600, marginBottom: 32 }}>New Compliance Analysis</h1>
      <form onSubmit={submit}>

        <section style={s.section}>
          <p style={s.sectionTitle}>1 — Regulation Document</p>
          <div style={{ display: 'flex', gap: 12, marginBottom: 12 }}>
            <button type="button" style={s.btn(mode === 'file')} onClick={() => setMode('file')}>File</button>
            <button type="button" style={s.btn(mode === 'url')} onClick={() => setMode('url')}>URL</button>
          </div>
          {mode === 'file'
            ? <input type="file" accept=".pdf,.txt" onChange={e => setFile(e.target.files?.[0] ?? null)} />
            : <input type="url" placeholder="https://…" value={url} onChange={e => setUrl(e.target.value)} style={s.input} />
          }
          <p style={{ fontSize: 12, color: '#999', marginTop: 6 }}>Accepted: PDF, plain text (.txt), web URL</p>
        </section>

        <section style={s.section}>
          <p style={s.sectionTitle}>2 — Output Formats</p>
          {OUTPUT_FORMATS.map(f => (
            <label key={f.id} style={s.label}>
              <input type="checkbox" checked={formats[f.id]} onChange={e => setFormats(p => ({ ...p, [f.id]: e.target.checked }))} />
              {f.label}
            </label>
          ))}
        </section>

        {error && <p style={{ color: 'red', fontSize: 13, marginBottom: 16 }}>{error}</p>}

        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <button type="submit" disabled={!canSubmit} style={s.submit(canSubmit)}>
            {submitting ? 'Submitting…' : 'Run Analysis →'}
          </button>
        </div>
      </form>
    </div>
  );
}
```

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/views/SubmitView.tsx
git commit -m "fix(frontend): SubmitView sends real FormData for file upload and JSON for URL"
```

---

### Task 5: NodeTimeline component

**Files:**
- Create: `frontend/src/components/NodeTimeline.tsx`

- [ ] Create `frontend/src/components/NodeTimeline.tsx`:

```tsx
interface Props {
  nodeStatuses: Record<string, { status: string; summary?: string }>;
}

const NODES: Array<{ key: string; label: string }> = [
  { key: 'scanner', label: 'Scan' },
  { key: 'interpreter', label: 'Interpret' },
  { key: 'clarification', label: 'Clarify' },
  { key: 'risk', label: 'Risk' },
  { key: 'reviewer', label: 'Review' },
];

function dotColor(status: string | undefined): string {
  if (status === 'complete') return '#16a34a';
  if (status === 'awaiting_clarification') return '#d97706';
  if (status === 'failed' || status === 'error') return '#dc2626';
  if (status === 'running') return '#2563eb';
  return '#d1d5db';
}

export default function NodeTimeline({ nodeStatuses }: Props) {
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', marginBottom: 32 }}>
      {NODES.map((node, i) => {
        const ns = nodeStatuses[node.key];
        const color = dotColor(ns?.status);
        const done = ns?.status === 'complete';
        return (
          <div key={node.key} style={{ display: 'flex', alignItems: 'flex-start', flex: 1 }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1 }}>
              <div style={{
                width: 32, height: 32, borderRadius: '50%',
                background: color, color: '#fff',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: 13, fontWeight: 700, flexShrink: 0,
              }}>
                {done ? '✓' : i + 1}
              </div>
              <span style={{ fontSize: 11, color: '#6b7280', marginTop: 6, textAlign: 'center' as const }}>
                {node.label}
              </span>
            </div>
            {i < NODES.length - 1 && (
              <div style={{ height: 2, flex: 1, background: '#e5e7eb', marginTop: 15, flexShrink: 0 }} />
            )}
          </div>
        );
      })}
    </div>
  );
}
```

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/components/NodeTimeline.tsx
git commit -m "feat(frontend): NodeTimeline 5-step horizontal pipeline indicator"
```

---

### Task 6: ClarificationPanel component

**Files:**
- Create: `frontend/src/components/ClarificationPanel.tsx`
- Create: `frontend/src/components/ClarificationPanel.test.tsx`

- [ ] Write the failing tests first — create `frontend/src/components/ClarificationPanel.test.tsx`:

```tsx
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ClarificationPanel from './ClarificationPanel';
import type { ClarificationQuestion } from '../api/jobs';

vi.mock('../api/jobs', () => ({
  submitClarificationAnswers: vi.fn().mockResolvedValue(undefined),
}));

import { submitClarificationAnswers } from '../api/jobs';

beforeEach(() => vi.clearAllMocks());

const FREE_Q: ClarificationQuestion = {
  parameter: 'overtime_rate',
  context_excerpt: 'The applicable rate shall apply.',
  source_identifier: 'test.pdf',
  page: 1, section: '§2',
  question_type: 'free_text', options: [], skippable: true,
};

const SINGLE_Q: ClarificationQuestion = {
  parameter: 'pay_frequency',
  context_excerpt: 'Wages paid per applicable schedule.',
  source_identifier: 'test.pdf',
  page: 2, section: '§3',
  question_type: 'single_choice', options: ['weekly', 'bi_weekly', 'monthly'], skippable: true,
};

describe('ClarificationPanel', () => {
  it('renders all question labels', () => {
    render(<ClarificationPanel jobId="j1" questions={[FREE_Q, SINGLE_Q]} onComplete={() => {}} />);
    expect(screen.getByText(/overtime rate/i)).toBeInTheDocument();
    expect(screen.getByText(/pay frequency/i)).toBeInTheDocument();
  });

  it('submits a free_text answer with status answered', async () => {
    const onComplete = vi.fn();
    render(<ClarificationPanel jobId="j1" questions={[FREE_Q]} onComplete={onComplete} />);
    await userEvent.type(screen.getByPlaceholderText('Enter answer…'), '0.5%');
    await userEvent.click(screen.getByRole('button', { name: /submit answers/i }));
    await waitFor(() => expect(onComplete).toHaveBeenCalledOnce());
    expect(submitClarificationAnswers).toHaveBeenCalledWith('j1', [
      { parameter: 'overtime_rate', answer: '0.5%', status: 'answered' },
    ]);
  });

  it('marks a skipped question with status skipped', async () => {
    const onComplete = vi.fn();
    render(<ClarificationPanel jobId="j1" questions={[FREE_Q]} onComplete={onComplete} />);
    await userEvent.click(screen.getByRole('button', { name: /skip this question/i }));
    await userEvent.click(screen.getByRole('button', { name: /submit answers/i }));
    await waitFor(() => expect(onComplete).toHaveBeenCalledOnce());
    expect(submitClarificationAnswers).toHaveBeenCalledWith('j1', [
      { parameter: 'overtime_rate', answer: null, status: 'skipped' },
    ]);
  });

  it('renders radio buttons for single_choice questions', () => {
    render(<ClarificationPanel jobId="j1" questions={[SINGLE_Q]} onComplete={() => {}} />);
    expect(screen.getByRole('radio', { name: 'weekly' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'bi_weekly' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'monthly' })).toBeInTheDocument();
  });
});
```

- [ ] Run tests to verify they FAIL:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend && npm test -- ClarificationPanel
```

Expected: `Cannot find module './ClarificationPanel'`

- [ ] Create `frontend/src/components/ClarificationPanel.tsx`:

```tsx
import { useState } from 'react';
import type { ClarificationQuestion, ClarificationAnswer } from '../api/jobs';
import { submitClarificationAnswers } from '../api/jobs';

interface Props {
  jobId: string;
  questions: ClarificationQuestion[];
  onComplete: () => void;
}

type AnswerMap = Record<string, { value: string | string[]; skipped: boolean }>;

export default function ClarificationPanel({ jobId, questions, onComplete }: Props) {
  const [answers, setAnswers] = useState<AnswerMap>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setTextAnswer(param: string, value: string) {
    setAnswers(a => ({ ...a, [param]: { value, skipped: false } }));
  }

  function setChoiceAnswer(param: string, value: string) {
    setAnswers(a => ({ ...a, [param]: { value, skipped: false } }));
  }

  function toggleMultiAnswer(param: string, option: string) {
    setAnswers(a => {
      const current: string[] = Array.isArray(a[param]?.value) ? (a[param].value as string[]) : [];
      const next = current.includes(option)
        ? current.filter(v => v !== option)
        : [...current, option];
      return { ...a, [param]: { value: next, skipped: false } };
    });
  }

  function skip(param: string) {
    setAnswers(a => ({ ...a, [param]: { value: '', skipped: true } }));
  }

  function undoSkip(param: string) {
    setAnswers(a => { const next = { ...a }; delete next[param]; return next; });
  }

  async function handleSubmit() {
    setSubmitting(true); setError(null);
    const payload: ClarificationAnswer[] = questions.map(q => {
      const a = answers[q.parameter];
      if (!a || a.skipped) return { parameter: q.parameter, answer: null, status: 'skipped' };
      return { parameter: q.parameter, answer: a.value, status: 'answered' };
    });
    try {
      await submitClarificationAnswers(jobId, payload);
      onComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Submit failed');
      setSubmitting(false);
    }
  }

  const s = {
    box: (skipped: boolean): React.CSSProperties => ({
      border: '1px solid #e5e7eb', borderRadius: 8, padding: 20, marginBottom: 16,
      opacity: skipped ? 0.5 : 1,
    }),
    paramLabel: { fontSize: 13, fontWeight: 600, marginBottom: 6, display: 'block', textTransform: 'capitalize' } as const,
    excerpt: { fontSize: 12, color: '#6b7280', fontStyle: 'italic', marginBottom: 12 } as const,
    textInput: { display: 'block', width: '100%', padding: '6px 10px', border: '1px solid #d1d5db', borderRadius: 4, fontSize: 13, boxSizing: 'border-box' } as const,
    optionLabel: { display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4, fontSize: 13, cursor: 'pointer' } as const,
    skipBtn: { fontSize: 12, color: '#6b7280', background: 'none', border: 'none', cursor: 'pointer', padding: '6px 0', textDecoration: 'underline' } as const,
  };

  return (
    <div>
      <h3 style={{ fontSize: 16, fontWeight: 600, marginBottom: 8 }}>Clarification Needed</h3>
      <p style={{ fontSize: 13, color: '#6b7280', marginBottom: 20 }}>
        {questions.length} ambiguous value{questions.length !== 1 ? 's' : ''} found. All questions are skippable.
      </p>

      {questions.map(q => {
        const a = answers[q.parameter];
        const skipped = a?.skipped ?? false;
        return (
          <div key={q.parameter} style={s.box(skipped)}>
            <label style={s.paramLabel}>{q.parameter.replace(/_/g, ' ')}</label>
            <p style={s.excerpt}>"{q.context_excerpt}"</p>

            {q.question_type === 'free_text' && (
              <input
                type="text"
                style={s.textInput}
                placeholder="Enter answer…"
                value={typeof a?.value === 'string' ? a.value : ''}
                onChange={e => setTextAnswer(q.parameter, e.target.value)}
                disabled={skipped}
              />
            )}

            {q.question_type === 'single_choice' && q.options.map(opt => (
              <label key={opt} style={s.optionLabel}>
                <input
                  type="radio"
                  name={q.parameter}
                  value={opt}
                  checked={a?.value === opt}
                  onChange={() => setChoiceAnswer(q.parameter, opt)}
                  disabled={skipped}
                />
                {opt}
              </label>
            ))}

            {q.question_type === 'multi_choice' && q.options.map(opt => (
              <label key={opt} style={s.optionLabel}>
                <input
                  type="checkbox"
                  value={opt}
                  checked={Array.isArray(a?.value) && (a.value as string[]).includes(opt)}
                  onChange={() => toggleMultiAnswer(q.parameter, opt)}
                  disabled={skipped}
                />
                {opt}
              </label>
            ))}

            {q.skippable && !skipped && (
              <button style={s.skipBtn} onClick={() => skip(q.parameter)}>Skip this question</button>
            )}
            {skipped && (
              <button style={s.skipBtn} onClick={() => undoSkip(q.parameter)}>Undo skip</button>
            )}
          </div>
        );
      })}

      {error && <p style={{ color: '#dc2626', fontSize: 13, marginBottom: 12 }}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={submitting}
        style={{
          padding: '10px 24px', background: submitting ? '#9ca3af' : '#111',
          color: '#fff', border: 'none', borderRadius: 4,
          fontSize: 14, fontWeight: 600,
          cursor: submitting ? 'not-allowed' : 'pointer',
        }}
      >
        {submitting ? 'Submitting…' : 'Submit Answers'}
      </button>
    </div>
  );
}
```

- [ ] Run tests and verify all 4 pass:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend && npm test -- ClarificationPanel
```

Expected: `4 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/components/ClarificationPanel.tsx frontend/src/components/ClarificationPanel.test.tsx
git commit -m "feat(frontend): ClarificationPanel with free_text/single_choice/multi_choice + skip"
```

---

### Task 7: ProgressView

**Files:**
- Create: `frontend/src/views/ProgressView.tsx`

- [ ] Create `frontend/src/views/ProgressView.tsx`:

```tsx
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
```

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/views/ProgressView.tsx
git commit -m "feat(frontend): ProgressView with node timeline, clarification panel, and auto-redirect"
```

---

### Task 8: ResultsView

**Files:**
- Create: `frontend/src/views/ResultsView.tsx`

- [ ] Create `frontend/src/views/ResultsView.tsx`:

```tsx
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
```

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/views/ResultsView.tsx
git commit -m "feat(frontend): ResultsView with task steps, risk flags, and JSON download"
```

---

### Task 9: Wire App.tsx routes

**Files:**
- Modify: `frontend/src/App.tsx`

- [ ] Replace `frontend/src/App.tsx` with:

```tsx
import { Routes, Route } from 'react-router-dom';
import SubmitView from './views/SubmitView';
import ProgressView from './views/ProgressView';
import ResultsView from './views/ResultsView';

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<SubmitView />} />
      <Route path="/jobs/:id/progress" element={<ProgressView />} />
      <Route path="/jobs/:id/results" element={<ResultsView />} />
    </Routes>
  );
}
```

- [ ] Run full frontend test suite and verify all pass:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend && npm test
```

Expected: `8 passed` (1 App smoke + 3 useJob + 4 ClarificationPanel)

- [ ] Verify TypeScript compiles clean:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/frontend && npx tsc --noEmit
```

Expected: no errors

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add frontend/src/App.tsx
git commit -m "feat(frontend): wire ProgressView and ResultsView routes in App"
```

---

### Task 10: Push branch and create PR

- [ ] Push branch:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git push -u origin phase/5-frontend-core
```

- [ ] Create PR targeting `phase/4-agent-pipeline`:

```bash
gh pr create \
  --title "Phase 5: Frontend core views — Progress, Clarification, Results" \
  --base phase/4-agent-pipeline \
  --body "..."
```

(Fill body with summary of what was built: SubmitView real upload, useJob hook, NodeTimeline, ClarificationPanel, ProgressView, ResultsView, 8 frontend tests passing.)
