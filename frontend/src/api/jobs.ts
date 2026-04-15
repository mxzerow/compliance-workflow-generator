export interface CreateJobRequest {
  sourceIdentifier: string;
  outputFormats: string[];
}

export interface Job {
  id: string;
  status: string;
  sourceIdentifier: string;
  outputFormats: string[];
  createdAt: string;
  updatedAt: string;
  nodeStatuses: Record<string, { status: string; summary?: string }>;
  canonicalOutput?: unknown;
}

export async function createJob(data: CreateJobRequest): Promise<Job> {
  const res = await fetch('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error(`Failed to create job: ${res.status}`);
  return res.json() as Promise<Job>;
}

export async function getJob(id: string): Promise<Job> {
  const res = await fetch(`/api/jobs/${id}`);
  if (!res.ok) throw new Error(`Failed to fetch job: ${res.status}`);
  return res.json() as Promise<Job>;
}
