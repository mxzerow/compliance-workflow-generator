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
