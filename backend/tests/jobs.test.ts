import { describe, it, expect } from 'vitest';
import request from 'supertest';

// Set env before modules load
process.env.INTERNAL_CALLBACK_SECRET = 'test-secret';
process.env.BACKEND_PORT = '3001';

const { default: app } = await import('../src/index');
const SECRET = 'test-secret';

describe('GET /health', () => {
  it('returns ok', async () => {
    const res = await request(app).get('/health');
    expect(res.status).toBe(200);
    expect(res.body.status).toBe('ok');
  });
});

describe('POST /api/jobs', () => {
  it('creates a job with status queued', async () => {
    const res = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf', outputFormats: ['canonical-json'] });
    expect(res.status).toBe(201);
    expect(res.body.id).toBeDefined();
    expect(res.body.status).toBe('queued');
    expect(res.body.sourceIdentifier).toBe('test.pdf');
  });
});

describe('GET /api/jobs/:id', () => {
  it('returns 404 for unknown job', async () => {
    const res = await request(app).get('/api/jobs/does-not-exist');
    expect(res.status).toBe(404);
  });

  it('returns job after creation', async () => {
    const create = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'poll-test.pdf', outputFormats: ['canonical-json'] });
    const res = await request(app).get(`/api/jobs/${create.body.id}`);
    expect(res.status).toBe(200);
    expect(res.body.id).toBe(create.body.id);
  });
});

describe('POST /api/jobs/:id/callback', () => {
  it('rejects missing secret with 403', async () => {
    const create = await request(app).post('/api/jobs').send({ sourceIdentifier: 'x.pdf' });
    const res = await request(app)
      .post(`/api/jobs/${create.body.id}/callback`)
      .send({ node: 'scanner', status: 'complete' });
    expect(res.status).toBe(403);
  });

  it('accepts valid secret and updates nodeStatuses', async () => {
    const create = await request(app).post('/api/jobs').send({ sourceIdentifier: 'x.pdf' });
    const res = await request(app)
      .post(`/api/jobs/${create.body.id}/callback`)
      .set('X-Callback-Secret', SECRET)
      .send({ node: 'scanner', status: 'complete', summary: 'Done' });
    expect(res.status).toBe(200);
    expect(res.body.nodeStatuses.scanner.status).toBe('complete');
  });
});
