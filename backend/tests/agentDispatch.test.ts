import { describe, it, expect, vi, beforeEach } from 'vitest';
import { dispatchToAgents, type JobManifest } from '../src/dispatch/agentDispatch.js';

const MANIFEST: JobManifest = {
  job_id: 'job-abc',
  file_path: '/data/uploads/job-abc/source.pdf',
  source_identifier: 'regulation.pdf',
  output_formats: ['canonical-json'],
};

beforeEach(() => vi.clearAllMocks());

describe('dispatchToAgents', () => {
  it('POSTs manifest to /analyze with correct headers', async () => {
    const mockFetch = vi.fn().mockResolvedValue({ ok: true, status: 202 });
    vi.stubGlobal('fetch', mockFetch);

    await dispatchToAgents(MANIFEST, 'http://agents:8000', 'secret-xyz');

    expect(mockFetch).toHaveBeenCalledWith(
      'http://agents:8000/analyze',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({
          'Content-Type': 'application/json',
          'X-Callback-Secret': 'secret-xyz',
        }),
        body: JSON.stringify(MANIFEST),
      }),
    );
    vi.unstubAllGlobals();
  });

  it('throws when agents service returns a non-2xx status', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503 }));
    await expect(
      dispatchToAgents(MANIFEST, 'http://agents:8000', 'secret'),
    ).rejects.toThrow('503');
    vi.unstubAllGlobals();
  });

  it('throws when fetch rejects (network error)', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('ECONNREFUSED')));
    await expect(
      dispatchToAgents(MANIFEST, 'http://agents:8000', 'secret'),
    ).rejects.toThrow('ECONNREFUSED');
    vi.unstubAllGlobals();
  });
});
