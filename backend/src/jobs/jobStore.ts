export type JobStatus =
  | 'queued' | 'running' | 'awaiting_clarification'
  | 'complete' | 'cancelled' | 'timed_out' | 'failed';

export interface Job {
  id: string;
  status: JobStatus;
  sourceIdentifier: string;
  outputFormats: string[];
  createdAt: string;
  updatedAt: string;
  nodeStatuses: Record<string, { status: string; summary?: string }>;
  canonicalOutput?: unknown;
  clarificationQuestions?: unknown[];
  error?: string;
}

const store = new Map<string, Job>();

export const jobStore = {
  create(job: Job): void { store.set(job.id, job); },
  get(id: string): Job | undefined { return store.get(id); },
  list(): Job[] { return Array.from(store.values()); },
  update(id: string, patch: Partial<Job>): Job | undefined {
    const job = store.get(id);
    if (!job) return undefined;
    const updated = { ...job, ...patch, updatedAt: new Date().toISOString() };
    store.set(id, updated);
    return updated;
  },
};
