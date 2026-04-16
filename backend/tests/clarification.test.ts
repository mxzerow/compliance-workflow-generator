/**
 * Tests for the clarification pause/resume flow:
 *   POST /api/jobs/:id/callback  (with clarificationQuestions)
 *   GET  /api/jobs/:id/clarifications
 *   POST /api/jobs/:id/clarifications
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import request from 'supertest';

process.env.INTERNAL_CALLBACK_SECRET = 'test-secret';
process.env.BACKEND_PORT = '3001';
process.env.DATA_DIR = '/tmp/cwg-test';

// Mock file / URL / dispatch so tests don't touch disk or network
vi.mock('../src/upload/fileWriter.js', () => ({
  writeUploadedFile: vi.fn().mockResolvedValue({
    filePath: '/tmp/cwg-test/uploads/mock-job/source.pdf',
    sourceIdentifier: 'regulation.pdf',
  }),
  writeScrapedText: vi.fn().mockResolvedValue({
    filePath: '/tmp/cwg-test/uploads/mock-job/source.txt',
    sourceIdentifier: 'https://example.gov/reg',
  }),
  cleanupUploadDir: vi.fn().mockResolvedValue(undefined),
}));

vi.mock('../src/upload/urlScraper.js', () => ({
  scrapeUrl: vi.fn().mockResolvedValue({ text: 'scraped content', contentType: 'text' }),
}));

vi.mock('../src/dispatch/agentDispatch.js', () => ({
  dispatchToAgents: vi.fn().mockResolvedValue(undefined),
}));

// We need global fetch available in Node 18+ (it is), but we mock it to avoid
// network calls to the agents service.
const mockFetch = vi.fn();
vi.stubGlobal('fetch', mockFetch);

const { default: app } = await import('../src/index.js');
const SECRET = 'test-secret';

const SAMPLE_QUESTIONS = [
  {
    parameter: 'rate',
    context_excerpt: '§2.1 references "applicable rate" without specifying a value.',
    question_type: 'free_text',
    options: [],
    skippable: true,
  },
];

const SAMPLE_ANSWERS = [
  { parameter: 'rate', answer: '0.008', status: 'answered' },
];

beforeEach(() => {
  vi.clearAllMocks();
  // Default: agents service responds OK to resume
  mockFetch.mockResolvedValue({ ok: true, status: 202, text: async () => '' });
});

// ── Helper: create a job then drive it to awaiting_clarification via callback ──

async function createPausedJob() {
  const createRes = await request(app)
    .post('/api/jobs')
    .send({ sourceIdentifier: 'test.pdf', outputFormats: ['canonical-json'] });
  const jobId: string = createRes.body.id as string;

  // Simulate the clarification agent posting its callback
  await request(app)
    .post(`/api/jobs/${jobId}/callback`)
    .set('X-Callback-Secret', SECRET)
    .send({
      node: 'clarification',
      status: 'awaiting_clarification',
      summary: '1 clarification question(s) pending.',
      clarificationQuestions: SAMPLE_QUESTIONS,
    });

  return jobId;
}

// ── Callback handler — clarificationQuestions ─────────────────────────────────

describe('POST /api/jobs/:id/callback — clarification questions', () => {
  it('stores clarificationQuestions and sets status to awaiting_clarification', async () => {
    const jobId = await createPausedJob();
    const poll = await request(app).get(`/api/jobs/${jobId}`);
    expect(poll.body.status).toBe('awaiting_clarification');
    expect(poll.body.clarificationQuestions).toHaveLength(1);
    expect(poll.body.clarificationQuestions[0].parameter).toBe('rate');
  });

  it('does NOT set awaiting_clarification when clarificationQuestions is empty array', async () => {
    const createRes = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf' });
    const jobId: string = createRes.body.id as string;

    await request(app)
      .post(`/api/jobs/${jobId}/callback`)
      .set('X-Callback-Secret', SECRET)
      .send({
        node: 'clarification',
        status: 'complete',
        summary: 'No gaps found.',
        clarificationQuestions: [],
      });

    const poll = await request(app).get(`/api/jobs/${jobId}`);
    // status stays as created (queued) — not overridden to awaiting_clarification
    expect(poll.body.status).not.toBe('awaiting_clarification');
  });
});

// ── GET /api/jobs/:id/clarifications ─────────────────────────────────────────

describe('GET /api/jobs/:id/clarifications', () => {
  it('returns questions for a paused job', async () => {
    const jobId = await createPausedJob();
    const res = await request(app).get(`/api/jobs/${jobId}/clarifications`);
    expect(res.status).toBe(200);
    expect(res.body.clarificationQuestions).toHaveLength(1);
    expect(res.body.clarificationQuestions[0].parameter).toBe('rate');
  });

  it('returns 404 for unknown job', async () => {
    const res = await request(app).get('/api/jobs/nonexistent/clarifications');
    expect(res.status).toBe(404);
  });

  it('returns 409 when job is not awaiting clarification', async () => {
    const createRes = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf' });
    const res = await request(app).get(`/api/jobs/${createRes.body.id}/clarifications`);
    expect(res.status).toBe(409);
    expect(res.body.error).toMatch(/not awaiting clarification/i);
  });
});

// ── POST /api/jobs/:id/clarifications ────────────────────────────────────────

describe('POST /api/jobs/:id/clarifications', () => {
  it('submits answers, calls agents /resume, and returns resuming', async () => {
    const jobId = await createPausedJob();

    const res = await request(app)
      .post(`/api/jobs/${jobId}/clarifications`)
      .send({ answers: SAMPLE_ANSWERS });

    expect(res.status).toBe(200);
    expect(res.body.status).toBe('resuming');

    // Verify fetch was called to agents /resume/{job_id}
    expect(mockFetch).toHaveBeenCalledOnce();
    const [url, opts] = mockFetch.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/resume\//);
    expect(url).toContain(jobId);
    const body = JSON.parse(opts.body as string) as { clarification_answers: unknown[] };
    expect(body.clarification_answers).toEqual(SAMPLE_ANSWERS);
  });

  it('sets job status to running after submitting answers', async () => {
    const jobId = await createPausedJob();
    await request(app)
      .post(`/api/jobs/${jobId}/clarifications`)
      .send({ answers: SAMPLE_ANSWERS });
    const poll = await request(app).get(`/api/jobs/${jobId}`);
    expect(poll.body.status).toBe('running');
  });

  it('returns 400 when answers is not an array', async () => {
    const jobId = await createPausedJob();
    const res = await request(app)
      .post(`/api/jobs/${jobId}/clarifications`)
      .send({ answers: 'not an array' });
    expect(res.status).toBe(400);
  });

  it('returns 409 when job is not awaiting clarification', async () => {
    const createRes = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf' });
    const res = await request(app)
      .post(`/api/jobs/${createRes.body.id}/clarifications`)
      .send({ answers: [] });
    expect(res.status).toBe(409);
  });

  it('returns 502 when agents service returns an error', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 404,
      text: async () => 'No paused pipeline',
    });

    const jobId = await createPausedJob();
    const res = await request(app)
      .post(`/api/jobs/${jobId}/clarifications`)
      .send({ answers: SAMPLE_ANSWERS });

    expect(res.status).toBe(502);
    expect(res.body.error).toMatch(/resume/i);
  });
});
