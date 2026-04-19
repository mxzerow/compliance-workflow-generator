/**
 * Tests for GET /api/jobs/:id/output/:format
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import request from 'supertest';

process.env.INTERNAL_CALLBACK_SECRET = 'test-secret';
process.env.BACKEND_PORT = '3002';
process.env.DATA_DIR = '/tmp/cwg-output-test';

vi.mock('../src/upload/fileWriter.js', () => ({
  writeUploadedFile: vi.fn().mockResolvedValue({
    filePath: '/tmp/cwg-output-test/uploads/mock/source.pdf',
    sourceIdentifier: 'mn_tax.pdf',
  }),
  writeScrapedText: vi.fn().mockResolvedValue({
    filePath: '/tmp/cwg-output-test/uploads/mock/source.txt',
    sourceIdentifier: 'https://example.gov/reg',
  }),
  cleanupUploadDir: vi.fn().mockResolvedValue(undefined),
}));

vi.mock('../src/upload/urlScraper.js', () => ({
  scrapeUrl: vi.fn().mockResolvedValue({ text: 'scraped', contentType: 'text' }),
}));

vi.mock('../src/dispatch/agentDispatch.js', () => ({
  dispatchToAgents: vi.fn().mockResolvedValue(undefined),
}));

const { default: app } = await import('../src/index.js');

const SECRET = 'test-secret';

const SAMPLE_CANONICAL = {
  task_steps: [
    {
      step_number: 1,
      executable_by: 'hcm_agent',
      title: 'Create Deduction Code',
      intent: 'Establish the code.',
      insight: 'Non-compliance risk.',
      operation: {
        type: 'create',
        object_class: 'DeductionCode',
        parameters: { code: 'MN-SIT', rate: 0.0535 },
        constraints: {},
      },
      preconditions: [],
      postconditions: [],
      citations: [],
      evals: [],
      output_gate: { condition: 'all_evals_pass', on_failure: 'halt_and_escalate', escalation_message: '' },
      clarification_status: 'resolved',
      inferred: false,
    },
  ],
  risk_flags: [{ severity: 'warning', description: 'Rate may change.', acknowledged: false }],
};

async function createCompleteJob(formats: string[] = ['canonical-json']) {
  const createRes = await request(app)
    .post('/api/jobs')
    .send({ sourceIdentifier: 'mn_tax.pdf', outputFormats: formats });
  const jobId = createRes.body.id as string;

  await request(app)
    .post(`/api/jobs/${jobId}/callback`)
    .set('X-Callback-Secret', SECRET)
    .send({ node: 'reviewer', status: 'complete', summary: 'Done', canonicalOutput: SAMPLE_CANONICAL });

  return jobId;
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe('GET /api/jobs/:id/output/:format', () => {
  it('returns 404 for unknown job', async () => {
    const res = await request(app).get('/api/jobs/nonexistent/output/canonical-json');
    expect(res.status).toBe(404);
  });

  it('returns 400 when format was not requested for the job', async () => {
    const jobId = await createCompleteJob(['canonical-json']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/workday-agent`);
    expect(res.status).toBe(400);
    expect(res.body.error).toMatch(/not requested/i);
  });

  it('returns 409 when canonicalOutput is not ready', async () => {
    const createRes = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf', outputFormats: ['canonical-json'] });
    const res = await request(app).get(`/api/jobs/${createRes.body.id}/output/canonical-json`);
    expect(res.status).toBe(409);
    expect(res.body.error).toMatch(/not ready/i);
  });

  it('serves canonical-json as application/json with task_steps', async () => {
    const jobId = await createCompleteJob(['canonical-json']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/canonical-json`);
    expect(res.status).toBe(200);
    expect(res.headers['content-type']).toContain('application/json');
    const parsed = JSON.parse(res.text) as { task_steps: unknown[] };
    expect(parsed.task_steps).toHaveLength(1);
  });

  it('serves human-readable-sop as text/html containing step title', async () => {
    const jobId = await createCompleteJob(['human-readable-sop']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/human-readable-sop`);
    expect(res.status).toBe(200);
    expect(res.headers['content-type']).toContain('text/html');
    expect(res.text).toContain('<!DOCTYPE html>');
    expect(res.text).toContain('Create Deduction Code');
  });

  it('serves workday-agent as application/json with workday_manifest', async () => {
    const jobId = await createCompleteJob(['workday-agent']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/workday-agent`);
    expect(res.status).toBe(200);
    const parsed = JSON.parse(res.text) as { workday_manifest: { version: string } };
    expect(parsed.workday_manifest.version).toBe('1.0');
  });

  it('serves adp-agent as application/json with adp_workflow', async () => {
    const jobId = await createCompleteJob(['adp-agent']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/adp-agent`);
    expect(res.status).toBe(200);
    const parsed = JSON.parse(res.text) as { adp_workflow: { version: string } };
    expect(parsed.adp_workflow.version).toBe('1.0');
  });

  it('sets Content-Disposition attachment header with filename', async () => {
    const jobId = await createCompleteJob(['canonical-json']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/canonical-json`);
    expect(res.headers['content-disposition']).toMatch(/attachment/);
    expect(res.headers['content-disposition']).toMatch(/\.json/);
  });
});
