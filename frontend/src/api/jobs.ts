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

export async function downloadJobOutput(id: string, format: string): Promise<Blob> {
  const res = await fetch(`/api/jobs/${id}/output/${format}`);
  if (!res.ok) throw new Error(`Failed to download output: ${res.status}`);
  return res.blob();
}
