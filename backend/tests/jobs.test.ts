import { describe, it, expect, vi, beforeEach } from 'vitest';
import request from 'supertest';

process.env.INTERNAL_CALLBACK_SECRET = 'test-secret';
process.env.BACKEND_PORT = '3001';
process.env.DATA_DIR = '/tmp/cwg-test';

// Mock file/URL processing and dispatch so tests don't touch disk or network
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

const { default: app } = await import('../src/index.js');
const SECRET = 'test-secret';

beforeEach(() => vi.clearAllMocks());

describe('GET /health', () => {
  it('returns ok', async () => {
    const res = await request(app).get('/health');
    expect(res.status).toBe(200);
    expect(res.body.status).toBe('ok');
  });
});

describe('POST /api/jobs — legacy JSON path (Phase 1 compat)', () => {
  it('creates a job with status queued when sourceIdentifier is provided', async () => {
    const res = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf', outputFormats: ['canonical-json'] });
    expect(res.status).toBe(201);
    expect(res.body.id).toBeDefined();
    expect(res.body.status).toBe('queued');
    expect(res.body.sourceIdentifier).toBe('test.pdf');
  });

  it('does not call dispatchToAgents in legacy mode (no file path)', async () => {
    const { dispatchToAgents } = await import('../src/dispatch/agentDispatch.js');
    await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf' });
    await new Promise((r) => setImmediate(r));
    expect(dispatchToAgents).not.toHaveBeenCalled();
  });
});

describe('POST /api/jobs — file upload path', () => {
  it('accepts a PDF file upload and creates a queued job', async () => {
    const res = await request(app)
      .post('/api/jobs')
      .attach('file', Buffer.from('%PDF-1.4 fake pdf content'), 'regulation.pdf')
      .field('outputFormats', 'canonical-json');
    expect(res.status).toBe(201);
    expect(res.body.status).toBe('queued');
    expect(res.body.sourceIdentifier).toBe('regulation.pdf');
  });

  it('accepts a TXT file upload', async () => {
    const res = await request(app)
      .post('/api/jobs')
      .attach('file', Buffer.from('§1. Employment provisions'), 'law.txt')
      .field('outputFormats', 'canonical-json');
    expect(res.status).toBe(201);
    expect(res.body.status).toBe('queued');
  });
});

describe('POST /api/jobs — URL path', () => {
  it('accepts a URL and creates a queued job', async () => {
    const res = await request(app)
      .post('/api/jobs')
      .send({ url: 'https://example.gov/regulation', outputFormats: ['canonical-json'] });
    expect(res.status).toBe(201);
    expect(res.body.status).toBe('queued');
    expect(res.body.sourceIdentifier).toBe('https://example.gov/reg');
  });

  it('returns 422 when URL scraping fails (SSRF, HTTP error)', async () => {
    const { scrapeUrl } = await import('../src/upload/urlScraper.js');
    (scrapeUrl as ReturnType<typeof vi.fn>).mockRejectedValueOnce(
      new Error('SSRF: private IP address not allowed'),
    );
    const res = await request(app)
      .post('/api/jobs')
      .send({ url: 'http://192.168.1.1/doc' });
    expect(res.status).toBe(422);
    expect(res.body.error).toContain('SSRF');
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
