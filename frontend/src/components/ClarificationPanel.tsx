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
