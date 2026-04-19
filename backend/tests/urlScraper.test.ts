import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('../src/upload/ssrfCheck.js', () => ({
  assertPublicUrl: vi.fn().mockResolvedValue(undefined),
  isPrivateIp: vi.fn().mockReturnValue(false),
}));

import { scrapeUrl } from '../src/upload/urlScraper.js';
import * as ssrfCheck from '../src/upload/ssrfCheck.js';

const mockAssertPublicUrl = ssrfCheck.assertPublicUrl as ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.clearAllMocks();
  mockAssertPublicUrl.mockResolvedValue(undefined);
});

function makeFetchMock(options: {
  ok?: boolean;
  status?: number;
  contentType?: string;
  text?: string;
  arrayBuffer?: ArrayBuffer;
}) {
  const { ok = true, status = 200, contentType = 'text/html', text = '', arrayBuffer } = options;
  return vi.fn().mockResolvedValue({
    ok,
    status,
    headers: new Headers({ 'content-type': contentType }),
    text: vi.fn().mockResolvedValue(text),
    arrayBuffer: vi.fn().mockResolvedValue(arrayBuffer ?? new ArrayBuffer(0)),
  });
}

describe('scrapeUrl', () => {
  it('calls assertPublicUrl before fetching', async () => {
    vi.stubGlobal('fetch', makeFetchMock({ text: '<html><body>Hello</body></html>' }));
    await scrapeUrl('https://example.gov/reg', 500000);
    expect(mockAssertPublicUrl).toHaveBeenCalledWith('https://example.gov/reg');
    vi.unstubAllGlobals();
  });

  it('throws SSRF error when assertPublicUrl rejects', async () => {
    mockAssertPublicUrl.mockRejectedValueOnce(new Error('SSRF: private IP'));
    vi.stubGlobal('fetch', makeFetchMock({}));
    await expect(scrapeUrl('http://192.168.1.1/doc', 500000)).rejects.toThrow('SSRF');
    vi.unstubAllGlobals();
  });

  it('extracts text from HTML page body', async () => {
    vi.stubGlobal(
      'fetch',
      makeFetchMock({
        contentType: 'text/html; charset=utf-8',
        text: '<html><head><script>alert(1)</script></head><body><p>Regulation text here.</p></body></html>',
      }),
    );
    const result = await scrapeUrl('https://example.gov/reg', 500000);
    expect(result.contentType).toBe('text');
    expect(result.text).toContain('Regulation text here.');
    expect(result.text).not.toContain('<');
    expect(result.text).not.toContain('alert');
    vi.unstubAllGlobals();
  });

  it('truncates text at maxScrapeChars', async () => {
    const longText = 'A'.repeat(1000);
    vi.stubGlobal(
      'fetch',
      makeFetchMock({ contentType: 'text/html', text: `<html><body>${longText}</body></html>` }),
    );
    const result = await scrapeUrl('https://example.gov/reg', 100);
    expect(result.contentType).toBe('text');
    expect(result.text.length).toBeLessThanOrEqual(100);
    vi.unstubAllGlobals();
  });

  it('returns PDF buffer when content-type is application/pdf', async () => {
    const pdfBytes = new Uint8Array([0x25, 0x50, 0x44, 0x46]); // %PDF
    vi.stubGlobal(
      'fetch',
      makeFetchMock({ contentType: 'application/pdf', arrayBuffer: pdfBytes.buffer }),
    );
    const result = await scrapeUrl('https://example.gov/reg.pdf', 500000);
    expect(result.contentType).toBe('pdf');
    expect(result.buffer).toBeDefined();
    expect(result.buffer![0]).toBe(0x25);
    vi.unstubAllGlobals();
  });

  it('returns PDF buffer when URL ends with .pdf regardless of content-type', async () => {
    const pdfBytes = new Uint8Array([0x25, 0x50, 0x44, 0x46]);
    vi.stubGlobal(
      'fetch',
      makeFetchMock({ contentType: 'application/octet-stream', arrayBuffer: pdfBytes.buffer }),
    );
    const result = await scrapeUrl('https://example.gov/regulation.pdf', 500000);
    expect(result.contentType).toBe('pdf');
    vi.unstubAllGlobals();
  });

  it('throws on HTTP error status', async () => {
    vi.stubGlobal('fetch', makeFetchMock({ ok: false, status: 404 }));
    await expect(scrapeUrl('https://example.gov/missing', 500000)).rejects.toThrow('404');
    vi.unstubAllGlobals();
  });
});
