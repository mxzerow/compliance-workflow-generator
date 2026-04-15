# Phase 2: Document Ingestion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Phase 1 stub pipeline with real document ingestion — PDF/TXT upload, URL scraping, semantic boundary chunking, ChromaDB vector storage, and Kuzu graph node creation — so the agents service receives a file path, parses it, and returns real chunk IDs in the scanner callback.

**Architecture:** The Node.js backend accepts a file upload (multipart) or URL (JSON), performs SSRF validation, writes the content to the shared Docker volume at `/data/uploads/<job_id>/source.<ext>`, then fire-and-forgets a POST to the Python agents service with the file path. The agents service reads the file, parses it, chunks it (~500 tokens, 50-token overlap on semantic boundaries), stores chunks in ChromaDB (with `all-MiniLM-L6-v2` local embeddings) and records Document+Chunk nodes in a per-job Kuzu graph database, then posts a scanner-complete callback with the list of chunk IDs.

**Tech Stack:** Node.js 20 + TypeScript — `cheerio` (HTML scraping), `multer` (already installed); Python 3.11 — `pdfplumber` (PDF parsing), `tiktoken` (token counting), `chromadb` + `sentence-transformers` (vector storage), `kuzu` (graph DB), `fpdf2` (test PDF generation); vitest (Node.js tests); pytest + pytest-asyncio (Python tests).

---

## File Map

**Backend — new files:**
- `backend/src/upload/ssrfCheck.ts` — `isPrivateIp()` + `assertPublicUrl()` (DNS-resolves and rejects RFC-1918, loopback, link-local)
- `backend/src/upload/fileWriter.ts` — `writeUploadedFile()` + `writeScrapedText()` + `cleanupUploadDir()`
- `backend/src/upload/urlScraper.ts` — fetch URL, SSRF-gated; detect PDF vs HTML; cheerio text extraction; truncate at `maxScrapeChars`
- `backend/src/dispatch/agentDispatch.ts` — `dispatchToAgents()` — POST job manifest to agents `/analyze`
- `backend/tests/ssrfCheck.test.ts`
- `backend/tests/fileWriter.test.ts`
- `backend/tests/urlScraper.test.ts`
- `backend/tests/agentDispatch.test.ts`

**Backend — modified files:**
- `backend/package.json` — add `cheerio`, `@types/node`
- `backend/src/config.ts` — add `maxScrapeChars`
- `backend/src/jobs/jobRouter.ts` — handle multipart file, URL input, and dispatch; keep legacy JSON path for test compatibility
- `backend/tests/jobs.test.ts` — add file-upload and URL-submission test cases; mock `fileWriter`, `urlScraper`, `agentDispatch`

**Agents — new files:**
- `agents/ingestion/__init__.py`
- `agents/ingestion/models.py` — `ParsedPage`, `ParsedDocument`, `Chunk` dataclasses
- `agents/ingestion/pdf_parser.py` — `parse_pdf()` using pdfplumber
- `agents/ingestion/text_parser.py` — `parse_text()` for plain-text files
- `agents/ingestion/chunker.py` — `chunk_document()` semantic boundary chunker with tiktoken
- `agents/ingestion/chromadb_store.py` — `get_chroma_client()`, `store_chunks()`, `query_chunks()`
- `agents/ingestion/kuzu_store.py` — `get_kuzu_db()`, `setup_schema()`, `store_document_kuzu()`, `store_chunks_kuzu()`
- `agents/ingestion/pipeline.py` — `ingest_document()` — orchestrates parse → chunk → store
- `agents/tests/conftest.py` — fpdf2 test PDF fixture, sample TXT fixture, temp `data_dir` fixture
- `agents/tests/test_pdf_parser.py`
- `agents/tests/test_text_parser.py`
- `agents/tests/test_chunker.py`
- `agents/tests/test_chromadb_store.py`
- `agents/tests/test_kuzu_store.py`
- `agents/tests/test_ingestion_pipeline.py`

**Agents — modified files:**
- `agents/requirements.txt` — add pdfplumber, tiktoken, chromadb, sentence-transformers, kuzu, fpdf2
- `agents/Dockerfile` — add model pre-download step
- `agents/api/routes.py` — replace stub with real ingestion call via `ingest_document()`

---

## Task 1: Git branch + directory scaffold

- [ ] Create the feature branch from main:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git checkout main && git pull
git checkout -b phase/2-document-ingestion
```

- [ ] Create new directories:

```bash
mkdir -p backend/src/upload backend/src/dispatch
mkdir -p agents/ingestion agents/tests
touch backend/src/upload/.gitkeep backend/src/dispatch/.gitkeep
touch agents/ingestion/__init__.py
```

- [ ] Verify structure:

```bash
ls backend/src/upload/ backend/src/dispatch/ agents/ingestion/
```

Expected: each directory exists (may show `.gitkeep` or empty).

- [ ] Commit:

```bash
git add backend/src/upload/ backend/src/dispatch/ agents/ingestion/
git commit -m "chore(phase-2): create upload, dispatch, and ingestion directories"
```

---

## Task 2: Backend package updates

**Files:** `backend/package.json`, `backend/src/config.ts`

- [ ] Write `backend/package.json` with new dependencies added:

```json
{
  "name": "compliance-workflow-backend",
  "version": "0.2.0",
  "type": "module",
  "scripts": {
    "dev": "tsx watch src/index.ts",
    "build": "tsc",
    "start": "node dist/index.js",
    "test": "vitest run"
  },
  "dependencies": {
    "cheerio": "1.0.0",
    "cors": "2.8.5",
    "dotenv": "16.4.5",
    "express": "4.19.2",
    "multer": "1.4.5-lts.1",
    "uuid": "10.0.0"
  },
  "devDependencies": {
    "@types/cors": "2.8.17",
    "@types/express": "4.17.21",
    "@types/multer": "1.4.11",
    "@types/node": "20.14.9",
    "@types/supertest": "6.0.2",
    "@types/uuid": "10.0.0",
    "supertest": "7.0.0",
    "tsx": "4.15.7",
    "typescript": "5.5.2",
    "vitest": "2.0.3"
  }
}
```

- [ ] Update `backend/src/config.ts` to add `maxScrapeChars`:

```typescript
import dotenv from 'dotenv';
dotenv.config();

function requireEnv(name: string, fallback?: string): string {
  const val = process.env[name] ?? fallback;
  if (val === undefined) throw new Error(`Missing required env var: ${name}`);
  return val;
}

export const config = {
  internalCallbackSecret: requireEnv('INTERNAL_CALLBACK_SECRET'),
  backendPort: parseInt(process.env.BACKEND_PORT ?? '3001', 10),
  agentsHost: process.env.AGENTS_HOST ?? 'agents',
  agentsPort: parseInt(process.env.AGENTS_PORT ?? '8000', 10),
  dataDir: process.env.DATA_DIR ?? './data',
  maxUploadSizeMb: parseInt(process.env.MAX_UPLOAD_SIZE_MB ?? '50', 10),
  maxScrapeChars: parseInt(process.env.MAX_SCRAPE_CHARS ?? '500000', 10),
  persistenceEnabled: process.env.PERSISTENCE_ENABLED === 'true',
};
```

- [ ] Install new dependencies:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/backend
npm install
```

Expected: `added N packages` with no errors.

- [ ] Verify existing tests still pass:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run
```

Expected: `6 passed` — no regressions from package or config changes.

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add backend/package.json backend/package-lock.json backend/src/config.ts
git commit -m "feat(backend): add cheerio + @types/node; add maxScrapeChars config"
```

---

## Task 3: Backend SSRF check (TDD)

**Files:** `backend/tests/ssrfCheck.test.ts`, `backend/src/upload/ssrfCheck.ts`

- [ ] Write the failing test `backend/tests/ssrfCheck.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('node:dns/promises', () => ({
  resolve4: vi.fn(),
}));

import { isPrivateIp, assertPublicUrl } from '../src/upload/ssrfCheck.js';
import { resolve4 } from 'node:dns/promises';

const mockResolve4 = resolve4 as ReturnType<typeof vi.fn>;

beforeEach(() => vi.clearAllMocks());

describe('isPrivateIp', () => {
  it('returns true for 10.x.x.x', () => expect(isPrivateIp('10.0.0.1')).toBe(true));
  it('returns true for 10.255.255.255', () => expect(isPrivateIp('10.255.255.255')).toBe(true));
  it('returns true for 172.16.0.1', () => expect(isPrivateIp('172.16.0.1')).toBe(true));
  it('returns true for 172.31.255.255', () => expect(isPrivateIp('172.31.255.255')).toBe(true));
  it('returns false for 172.15.0.1 (not in private range)', () => expect(isPrivateIp('172.15.0.1')).toBe(false));
  it('returns false for 172.32.0.1 (not in private range)', () => expect(isPrivateIp('172.32.0.1')).toBe(false));
  it('returns true for 192.168.1.1', () => expect(isPrivateIp('192.168.1.1')).toBe(true));
  it('returns true for 127.0.0.1 (loopback)', () => expect(isPrivateIp('127.0.0.1')).toBe(true));
  it('returns true for 127.0.0.254 (loopback range)', () => expect(isPrivateIp('127.0.0.254')).toBe(true));
  it('returns true for 169.254.169.254 (link-local / AWS metadata)', () => expect(isPrivateIp('169.254.169.254')).toBe(true));
  it('returns false for 8.8.8.8', () => expect(isPrivateIp('8.8.8.8')).toBe(false));
  it('returns false for 1.1.1.1', () => expect(isPrivateIp('1.1.1.1')).toBe(false));
  it('returns false for 203.0.113.1 (public)', () => expect(isPrivateIp('203.0.113.1')).toBe(false));
});

describe('assertPublicUrl', () => {
  it('throws for private IP directly in URL', async () => {
    await expect(assertPublicUrl('http://192.168.1.1/doc.pdf')).rejects.toThrow('SSRF');
  });

  it('throws for loopback IP in URL', async () => {
    await expect(assertPublicUrl('http://127.0.0.1/doc')).rejects.toThrow('SSRF');
  });

  it('throws when hostname DNS resolves to private IP', async () => {
    mockResolve4.mockResolvedValueOnce(['10.0.0.1']);
    await expect(assertPublicUrl('http://internal.corp.example/doc')).rejects.toThrow('SSRF');
  });

  it('resolves successfully for public hostname', async () => {
    mockResolve4.mockResolvedValueOnce(['104.16.0.0']);
    await expect(assertPublicUrl('https://www.dol.gov/regulation.pdf')).resolves.toBeUndefined();
  });

  it('resolves when DNS returns empty (non-existent host)', async () => {
    mockResolve4.mockResolvedValueOnce([]);
    // No resolved IPs → nothing to check → passes (fetch will fail later)
    await expect(assertPublicUrl('https://nonexistent.example.com/doc')).resolves.toBeUndefined();
  });
});
```

- [ ] Run — verify it fails:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/backend
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/ssrfCheck.test.ts
```

Expected: `Cannot find module '../src/upload/ssrfCheck.js'`

- [ ] Create `backend/src/upload/ssrfCheck.ts`:

```typescript
import dns from 'node:dns/promises';

const PRIVATE_PATTERNS = [
  /^10\./,
  /^172\.(1[6-9]|2\d|3[01])\./,
  /^192\.168\./,
  /^127\./,
  /^169\.254\./,
];

export function isPrivateIp(ip: string): boolean {
  return PRIVATE_PATTERNS.some((pattern) => pattern.test(ip));
}

export async function assertPublicUrl(rawUrl: string): Promise<void> {
  const parsed = new URL(rawUrl);
  const { hostname } = parsed;

  // Reject if the hostname is already a raw private IP
  const ipv4 = /^(\d{1,3}\.){3}\d{1,3}$/.test(hostname);
  if (ipv4 && isPrivateIp(hostname)) {
    throw new Error(`SSRF: private IP address not allowed: ${hostname}`);
  }

  // Resolve DNS and check each resolved address
  const addresses = await dns.resolve4(hostname).catch(() => [] as string[]);
  for (const addr of addresses) {
    if (isPrivateIp(addr)) {
      throw new Error(`SSRF: hostname ${hostname} resolves to private IP ${addr}`);
    }
  }
}
```

- [ ] Run — verify it passes:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/ssrfCheck.test.ts
```

Expected:
```
tests/ssrfCheck.test.ts
  ✓ isPrivateIp > returns true for 10.x.x.x
  ... (13 tests)
  ✓ assertPublicUrl > resolves when DNS returns empty
Test Files  1 passed | Tests  18 passed
```

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add backend/src/upload/ssrfCheck.ts backend/tests/ssrfCheck.test.ts
git commit -m "feat(backend): SSRF check — isPrivateIp and assertPublicUrl, all tests passing"
```

---

## Task 4: Backend file writer (TDD)

**Files:** `backend/tests/fileWriter.test.ts`, `backend/src/upload/fileWriter.ts`

- [ ] Write the failing test `backend/tests/fileWriter.test.ts`:

```typescript
import { describe, it, expect, afterEach } from 'vitest';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { writeUploadedFile, writeScrapedText, cleanupUploadDir } from '../src/upload/fileWriter.js';

let tmpDir: string;

afterEach(async () => {
  if (tmpDir) {
    await fs.rm(tmpDir, { recursive: true, force: true }).catch(() => {});
  }
});

describe('writeUploadedFile', () => {
  it('writes buffer to data/uploads/<jobId>/source.<ext>', async () => {
    tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'cwg-test-'));
    const buffer = Buffer.from('PDF content here');
    const result = await writeUploadedFile('job-001', buffer, 'regulation.pdf', tmpDir);

    expect(result.sourceIdentifier).toBe('regulation.pdf');
    expect(result.filePath).toMatch(/source\.pdf$/);

    const content = await fs.readFile(result.filePath);
    expect(content).toEqual(buffer);
  });

  it('creates the upload directory if it does not exist', async () => {
    tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'cwg-test-'));
    const buffer = Buffer.from('TXT content');
    const result = await writeUploadedFile('job-002', buffer, 'regulation.txt', tmpDir);

    const stat = await fs.stat(path.dirname(result.filePath));
    expect(stat.isDirectory()).toBe(true);
  });

  it('uses .bin extension when original filename has no extension', async () => {
    tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'cwg-test-'));
    const result = await writeUploadedFile('job-003', Buffer.from('x'), 'noext', tmpDir);
    expect(result.filePath).toMatch(/source\.bin$/);
  });
});

describe('writeScrapedText', () => {
  it('writes text to data/uploads/<jobId>/source.txt', async () => {
    tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'cwg-test-'));
    const text = 'Scraped regulation text';
    const url = 'https://example.gov/regulation';
    const result = await writeScrapedText('job-004', text, url, tmpDir);

    expect(result.sourceIdentifier).toBe(url);
    expect(result.filePath).toMatch(/source\.txt$/);

    const content = await fs.readFile(result.filePath, 'utf-8');
    expect(content).toBe(text);
  });
});

describe('cleanupUploadDir', () => {
  it('removes the upload directory and its contents', async () => {
    tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'cwg-test-'));
    await writeUploadedFile('job-005', Buffer.from('data'), 'f.pdf', tmpDir);

    await cleanupUploadDir('job-005', tmpDir);

    const uploadDir = path.join(tmpDir, 'uploads', 'job-005');
    await expect(fs.stat(uploadDir)).rejects.toThrow();
  });

  it('does not throw if directory does not exist', async () => {
    tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'cwg-test-'));
    await expect(cleanupUploadDir('no-such-job', tmpDir)).resolves.toBeUndefined();
  });
});
```

- [ ] Run — verify it fails:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/fileWriter.test.ts
```

Expected: `Cannot find module '../src/upload/fileWriter.js'`

- [ ] Create `backend/src/upload/fileWriter.ts`:

```typescript
import fs from 'node:fs/promises';
import path from 'node:path';

export interface WrittenFile {
  filePath: string;
  sourceIdentifier: string;
}

export async function writeUploadedFile(
  jobId: string,
  buffer: Buffer,
  originalName: string,
  dataDir: string,
): Promise<WrittenFile> {
  const ext = path.extname(originalName).toLowerCase() || '.bin';
  const uploadDir = path.join(dataDir, 'uploads', jobId);
  await fs.mkdir(uploadDir, { recursive: true });
  const filePath = path.join(uploadDir, `source${ext}`);
  await fs.writeFile(filePath, buffer);
  return { filePath, sourceIdentifier: originalName };
}

export async function writeScrapedText(
  jobId: string,
  text: string,
  sourceUrl: string,
  dataDir: string,
): Promise<WrittenFile> {
  const uploadDir = path.join(dataDir, 'uploads', jobId);
  await fs.mkdir(uploadDir, { recursive: true });
  const filePath = path.join(uploadDir, 'source.txt');
  await fs.writeFile(filePath, text, 'utf-8');
  return { filePath, sourceIdentifier: sourceUrl };
}

export async function cleanupUploadDir(jobId: string, dataDir: string): Promise<void> {
  const uploadDir = path.join(dataDir, 'uploads', jobId);
  await fs.rm(uploadDir, { recursive: true, force: true });
}
```

- [ ] Run — verify it passes:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/fileWriter.test.ts
```

Expected: `8 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add backend/src/upload/fileWriter.ts backend/tests/fileWriter.test.ts
git commit -m "feat(backend): file writer — writeUploadedFile, writeScrapedText, cleanupUploadDir"
```

---

## Task 5: Backend URL scraper (TDD)

**Files:** `backend/tests/urlScraper.test.ts`, `backend/src/upload/urlScraper.ts`

- [ ] Write the failing test `backend/tests/urlScraper.test.ts`:

```typescript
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
    expect(result.text).not.toContain('<');   // HTML tags stripped
    expect(result.text).not.toContain('alert'); // script stripped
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
    expect(result.buffer![0]).toBe(0x25); // % in %PDF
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
```

- [ ] Run — verify it fails:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/urlScraper.test.ts
```

Expected: `Cannot find module '../src/upload/urlScraper.js'`

- [ ] Create `backend/src/upload/urlScraper.ts`:

```typescript
import * as cheerio from 'cheerio';
import { assertPublicUrl } from './ssrfCheck.js';

export interface ScrapedContent {
  text: string;
  contentType: 'pdf' | 'text';
  buffer?: Buffer;
}

export async function scrapeUrl(url: string, maxScrapeChars: number): Promise<ScrapedContent> {
  await assertPublicUrl(url);

  const response = await fetch(url, {
    headers: { 'User-Agent': 'ComplianceWorkflowGenerator/1.0' },
    signal: AbortSignal.timeout(30_000),
  });

  if (!response.ok) {
    throw new Error(`HTTP ${response.status} fetching ${url}`);
  }

  const contentType = response.headers.get('content-type') ?? '';
  const isPdf =
    contentType.includes('application/pdf') || url.toLowerCase().endsWith('.pdf');

  if (isPdf) {
    const arrayBuffer = await response.arrayBuffer();
    return { text: '', contentType: 'pdf', buffer: Buffer.from(arrayBuffer) };
  }

  const html = await response.text();
  const $ = cheerio.load(html);

  $('script, style, nav, footer, header, noscript').remove();

  let text = $('body').text();
  text = text.replace(/[ \t]{2,}/g, ' ').replace(/\n{3,}/g, '\n\n').trim();

  if (text.length > maxScrapeChars) {
    text = text.slice(0, maxScrapeChars);
  }

  return { text, contentType: 'text' };
}
```

- [ ] Run — verify it passes:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/urlScraper.test.ts
```

Expected: `7 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add backend/src/upload/urlScraper.ts backend/tests/urlScraper.test.ts
git commit -m "feat(backend): URL scraper — SSRF-gated, HTML/PDF detection, text extraction"
```

---

## Task 6: Backend agent dispatch (TDD)

**Files:** `backend/tests/agentDispatch.test.ts`, `backend/src/dispatch/agentDispatch.ts`

- [ ] Write the failing test `backend/tests/agentDispatch.test.ts`:

```typescript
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
```

- [ ] Run — verify it fails:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/agentDispatch.test.ts
```

Expected: `Cannot find module '../src/dispatch/agentDispatch.js'`

- [ ] Create `backend/src/dispatch/agentDispatch.ts`:

```typescript
export interface JobManifest {
  job_id: string;
  file_path: string;
  source_identifier: string;
  output_formats: string[];
}

export async function dispatchToAgents(
  manifest: JobManifest,
  agentsBaseUrl: string,
  callbackSecret: string,
): Promise<void> {
  const response = await fetch(`${agentsBaseUrl}/analyze`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Callback-Secret': callbackSecret,
    },
    body: JSON.stringify(manifest),
    signal: AbortSignal.timeout(10_000),
  });

  if (!response.ok) {
    throw new Error(`Agent dispatch failed: HTTP ${response.status}`);
  }
}
```

- [ ] Run — verify it passes:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/agentDispatch.test.ts
```

Expected: `3 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add backend/src/dispatch/agentDispatch.ts backend/tests/agentDispatch.test.ts
git commit -m "feat(backend): agent dispatch — POST manifest to /analyze with auth header"
```

---

## Task 7: Backend jobRouter update (TDD)

**Files:** `backend/src/jobs/jobRouter.ts`, `backend/tests/jobs.test.ts`

The router needs to handle three input modes: file upload (multipart), URL (JSON with `url` field), and the legacy JSON `sourceIdentifier` path (preserves Phase 1 test compatibility).

- [ ] Replace `backend/tests/jobs.test.ts` with the full updated version:

```typescript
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

const { default: app } = await import('../src/index');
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

  it('does not dispatch when no file path (legacy mode)', async () => {
    const { dispatchToAgents } = await import('../src/dispatch/agentDispatch.js');
    await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf' });
    // Dispatch not called synchronously; fire-and-forget happens only when filePath exists
    // Legacy path has no filePath → no dispatch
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
    expect(res.body.sourceIdentifier).toBe('regulation.pdf'); // from mock
  });
});

describe('POST /api/jobs — URL path', () => {
  it('accepts a URL and creates a queued job', async () => {
    const res = await request(app)
      .post('/api/jobs')
      .send({ url: 'https://example.gov/regulation', outputFormats: ['canonical-json'] });
    expect(res.status).toBe(201);
    expect(res.body.status).toBe('queued');
    expect(res.body.sourceIdentifier).toBe('https://example.gov/reg'); // from scrape mock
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
```

- [ ] Run — verify failures are about missing modules, not the test structure:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run tests/jobs.test.ts
```

Expected: At least some tests fail because `jobRouter.ts` doesn't yet import `fileWriter`/`urlScraper`/`agentDispatch`.

- [ ] Replace `backend/src/jobs/jobRouter.ts`:

```typescript
import { Router } from 'express';
import multer from 'multer';
import { v4 as uuidv4 } from 'uuid';
import { jobStore, type JobStatus } from './jobStore.js';
import { callbackAuth } from '../middleware/callbackAuth.js';
import { config } from '../config.js';
import { writeUploadedFile, writeScrapedText } from '../upload/fileWriter.js';
import { scrapeUrl } from '../upload/urlScraper.js';
import { dispatchToAgents } from '../dispatch/agentDispatch.js';

const router = Router();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: config.maxUploadSizeMb * 1024 * 1024 },
});

function parseFormats(raw: unknown): string[] {
  if (Array.isArray(raw)) return raw as string[];
  if (typeof raw === 'string') return raw.split(',').map((s) => s.trim()).filter(Boolean);
  return ['canonical-json'];
}

router.post('/', upload.single('file'), async (req, res) => {
  const jobId = uuidv4();
  let sourceIdentifier: string;
  let filePath: string | undefined;

  try {
    if (req.file) {
      // Multipart file upload
      const written = await writeUploadedFile(
        jobId,
        req.file.buffer,
        req.file.originalname,
        config.dataDir,
      );
      sourceIdentifier = written.sourceIdentifier;
      filePath = written.filePath;
    } else if (typeof req.body.url === 'string' && req.body.url.trim()) {
      // URL submission
      const scraped = await scrapeUrl(req.body.url.trim(), config.maxScrapeChars);
      if (scraped.contentType === 'pdf' && scraped.buffer) {
        const written = await writeUploadedFile(
          jobId,
          scraped.buffer,
          'source.pdf',
          config.dataDir,
        );
        sourceIdentifier = req.body.url.trim();
        filePath = written.filePath;
      } else {
        const written = await writeScrapedText(
          jobId,
          scraped.text,
          req.body.url.trim(),
          config.dataDir,
        );
        sourceIdentifier = written.sourceIdentifier;
        filePath = written.filePath;
      }
    } else {
      // Legacy JSON path: sourceIdentifier only, no file written, no dispatch
      sourceIdentifier = req.body.sourceIdentifier ?? 'unknown';
    }
  } catch (err) {
    res.status(422).json({ error: err instanceof Error ? err.message : 'Input processing failed' });
    return;
  }

  const job = {
    id: jobId,
    status: 'queued' as JobStatus,
    sourceIdentifier,
    outputFormats: parseFormats(req.body.outputFormats),
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    nodeStatuses: {},
  };
  jobStore.create(job);

  if (filePath) {
    const agentsUrl = `http://${config.agentsHost}:${config.agentsPort}`;
    const capturedFilePath = filePath;
    setImmediate(() => {
      dispatchToAgents(
        {
          job_id: jobId,
          file_path: capturedFilePath,
          source_identifier: sourceIdentifier,
          output_formats: job.outputFormats,
        },
        agentsUrl,
        config.internalCallbackSecret,
      ).catch((err: Error) => {
        console.error(`[dispatch] Job ${jobId} dispatch failed: ${err.message}`);
      });
    });
  }

  res.status(201).json(job);
});

router.get('/:id', (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) {
    res.status(404).json({ error: 'Job not found' });
    return;
  }
  res.json(job);
});

router.post('/:id/callback', callbackAuth, (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) {
    res.status(404).json({ error: 'Job not found' });
    return;
  }
  const { node, status, summary, canonicalOutput } = req.body;
  const nodeStatuses = { ...job.nodeStatuses, [node]: { status, summary } };
  const updated = jobStore.update(req.params.id, {
    nodeStatuses,
    ...(canonicalOutput ? { canonicalOutput, status: 'complete' as JobStatus } : {}),
  });
  res.json(updated);
});

export { router as jobRouter };
```

- [ ] Run all backend tests:

```bash
INTERNAL_CALLBACK_SECRET=test-secret npx vitest run
```

Expected:
```
tests/agentDispatch.test.ts   3 passed
tests/fileWriter.test.ts      8 passed
tests/jobs.test.ts           11 passed
tests/ssrfCheck.test.ts      18 passed
tests/urlScraper.test.ts      7 passed
Test Files  5 passed | Tests  47 passed
```

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add backend/src/jobs/jobRouter.ts backend/tests/jobs.test.ts
git commit -m "feat(backend): jobRouter handles file upload + URL + legacy; dispatches to agents"
```

---

## Task 8: Agents requirements.txt + Dockerfile

**Files:** `agents/requirements.txt`, `agents/Dockerfile`

- [ ] Replace `agents/requirements.txt`:

```
fastapi==0.111.0
uvicorn[standard]==0.29.0
python-dotenv==1.0.1
pydantic==2.7.1
pydantic-settings==2.3.0
httpx==0.27.0
pytest==8.2.2
pytest-asyncio==0.23.7
pdfplumber==0.11.1
tiktoken==0.7.0
chromadb==0.5.3
sentence-transformers==3.0.1
kuzu==0.5.0
fpdf2==2.7.9
```

- [ ] Replace `agents/Dockerfile`:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Pre-download the embedding model so containers start without outbound network access
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
COPY . .
EXPOSE 8000
CMD ["uvicorn", "agents.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] Install into the local virtual environment:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/agents
source .venv/bin/activate   # or: .venv\Scripts\activate on Windows
pip install -r requirements.txt
```

Expected: all packages install without conflicts. `pdfplumber`, `tiktoken`, `chromadb`, `kuzu` should appear in the output.

- [ ] Verify existing health test still passes:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_health.py -v
```

Expected: `1 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/requirements.txt agents/Dockerfile
git commit -m "feat(agents): add pdfplumber, tiktoken, chromadb, sentence-transformers, kuzu to deps; pre-download model in Docker"
```

---

## Task 9: Shared models + test fixtures

**Files:** `agents/ingestion/models.py`, `agents/tests/conftest.py`

- [ ] Create `agents/ingestion/models.py`:

```python
from dataclasses import dataclass, field


@dataclass
class ParsedPage:
    page_number: int
    text: str
    section_heading: str | None = None


@dataclass
class ParsedDocument:
    source_identifier: str
    pages: list[ParsedPage]
    full_text: str


@dataclass
class Chunk:
    chunk_id: str
    source_identifier: str
    page_number: int
    section_heading: str | None
    chunk_index: int
    text: str
    token_count: int
```

- [ ] Create `agents/tests/conftest.py`:

```python
import os
import pytest
from fpdf import FPDF


@pytest.fixture
def sample_pdf(tmp_path):
    """Generate a minimal test PDF with identifiable section headings."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Section 1. Employee Classifications", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(
        0,
        8,
        "Employers shall withhold a payroll tax of 0.8% of gross wages for all "
        "full-time non-exempt employees earning more than $10,000 annually. "
        "Part-time employees working fewer than 30 hours per week are excluded.",
    )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Section 2. Effective Date", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(
        0,
        8,
        "This regulation takes effect on January 1, 2026. "
        "Employers must comply by the effective date or face penalties.",
    )
    path = str(tmp_path / "test_regulation.pdf")
    pdf.output(path)
    return path


@pytest.fixture
def sample_txt(tmp_path):
    """Generate a plain-text test document with multiple sections."""
    text = (
        "Section 1. Scope of Coverage\n\n"
        "This regulation applies to all employers with ten or more employees.\n\n"
        "Section 2. Deduction Requirements\n\n"
        "Employers shall establish a separate deduction code for the state payroll tax. "
        "The rate is 0.5 percent of gross wages. The annual wage cap is $150,000.\n\n"
        "Section 3. Reporting Obligations\n\n"
        "Employers must file quarterly reports with the Department of Revenue "
        "by the last day of the month following each quarter.\n"
    )
    path = str(tmp_path / "test_regulation.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


@pytest.fixture
def data_dir(tmp_path):
    """Temporary data directory for ingestion tests."""
    d = str(tmp_path / "data")
    os.makedirs(d, exist_ok=True)
    return d
```

- [ ] Verify fixtures work (no import errors):

```bash
cd /d/Documents/Claude/compliance-workflow-generator/agents
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test python -c "
import sys; sys.path.insert(0, '.')
from agents.ingestion.models import ParsedPage, ParsedDocument, Chunk
print('models OK')
"
```

Expected: `models OK`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/ingestion/models.py agents/tests/conftest.py
git commit -m "feat(agents): ingestion models dataclasses + fpdf2 test fixtures"
```

---

## Task 10: PDF parser (TDD)

**Files:** `agents/tests/test_pdf_parser.py`, `agents/ingestion/pdf_parser.py`

- [ ] Write the failing test `agents/tests/test_pdf_parser.py`:

```python
import pytest
from agents.ingestion.models import ParsedDocument, ParsedPage


def test_parse_pdf_returns_parsed_document(sample_pdf):
    from agents.ingestion.pdf_parser import parse_pdf
    doc = parse_pdf(sample_pdf, "test_regulation.pdf")

    assert isinstance(doc, ParsedDocument)
    assert doc.source_identifier == "test_regulation.pdf"


def test_parse_pdf_has_pages_with_text(sample_pdf):
    from agents.ingestion.pdf_parser import parse_pdf
    doc = parse_pdf(sample_pdf, "test_regulation.pdf")

    assert len(doc.pages) >= 1
    assert all(isinstance(p, ParsedPage) for p in doc.pages)
    # At least one page should contain actual text
    non_empty = [p for p in doc.pages if p.text.strip()]
    assert len(non_empty) >= 1


def test_parse_pdf_full_text_contains_content(sample_pdf):
    from agents.ingestion.pdf_parser import parse_pdf
    doc = parse_pdf(sample_pdf, "test_regulation.pdf")

    assert "payroll tax" in doc.full_text.lower() or "employer" in doc.full_text.lower()


def test_parse_pdf_pages_have_page_numbers(sample_pdf):
    from agents.ingestion.pdf_parser import parse_pdf
    doc = parse_pdf(sample_pdf, "test_regulation.pdf")

    for i, page in enumerate(doc.pages):
        assert page.page_number == i + 1


def test_parse_pdf_nonexistent_file_raises():
    from agents.ingestion.pdf_parser import parse_pdf
    with pytest.raises(Exception):
        parse_pdf("/tmp/does_not_exist.pdf", "missing.pdf")
```

- [ ] Run — verify it fails:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pdf_parser.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.ingestion.pdf_parser'`

- [ ] Create `agents/ingestion/pdf_parser.py`:

```python
import pdfplumber
from agents.ingestion.models import ParsedDocument, ParsedPage


def parse_pdf(file_path: str, source_identifier: str) -> ParsedDocument:
    """Extract pages and text from a PDF file using pdfplumber."""
    pages: list[ParsedPage] = []

    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            heading = _detect_heading(text)
            pages.append(
                ParsedPage(
                    page_number=i + 1,
                    text=text,
                    section_heading=heading,
                )
            )

    full_text = "\n\n".join(p.text for p in pages if p.text.strip())
    return ParsedDocument(
        source_identifier=source_identifier,
        pages=pages,
        full_text=full_text,
    )


def _detect_heading(text: str) -> str | None:
    """Return the first line if it looks like a section heading."""
    lines = text.strip().split("\n")
    if not lines:
        return None
    first = lines[0].strip()
    if not first:
        return None
    # Headings are short and start with a section marker or capital letter
    if len(first) <= 100 and (
        first.startswith("§")
        or first.lower().startswith("section")
        or (first[0].isupper() and len(first.split()) <= 10)
    ):
        return first
    return None
```

- [ ] Run — verify it passes:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_pdf_parser.py -v
```

Expected: `5 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/ingestion/pdf_parser.py agents/tests/test_pdf_parser.py
git commit -m "feat(agents): PDF parser — pdfplumber page extraction with heading detection"
```

---

## Task 11: Text parser (TDD)

**Files:** `agents/tests/test_text_parser.py`, `agents/ingestion/text_parser.py`

- [ ] Write the failing test `agents/tests/test_text_parser.py`:

```python
import pytest
from agents.ingestion.models import ParsedDocument, ParsedPage


def test_parse_text_returns_parsed_document(sample_txt):
    from agents.ingestion.text_parser import parse_text
    doc = parse_text(sample_txt, "test_regulation.txt")

    assert isinstance(doc, ParsedDocument)
    assert doc.source_identifier == "test_regulation.txt"


def test_parse_text_has_single_page(sample_txt):
    from agents.ingestion.text_parser import parse_text
    doc = parse_text(sample_txt, "test_regulation.txt")

    assert len(doc.pages) == 1
    assert isinstance(doc.pages[0], ParsedPage)
    assert doc.pages[0].page_number == 1


def test_parse_text_full_text_matches_file_content(sample_txt):
    from agents.ingestion.text_parser import parse_text
    import os
    doc = parse_text(sample_txt, "test_regulation.txt")
    with open(sample_txt, encoding="utf-8") as f:
        original = f.read()
    assert doc.full_text == original


def test_parse_text_nonexistent_file_raises():
    from agents.ingestion.text_parser import parse_text
    with pytest.raises(OSError):
        parse_text("/tmp/does_not_exist.txt", "missing.txt")
```

- [ ] Run — verify it fails:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_text_parser.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.ingestion.text_parser'`

- [ ] Create `agents/ingestion/text_parser.py`:

```python
from agents.ingestion.models import ParsedDocument, ParsedPage


def parse_text(file_path: str, source_identifier: str) -> ParsedDocument:
    """Read a plain-text file and wrap it in a single-page ParsedDocument."""
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    page = ParsedPage(page_number=1, text=text, section_heading=None)
    return ParsedDocument(
        source_identifier=source_identifier,
        pages=[page],
        full_text=text,
    )
```

- [ ] Run — verify it passes:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_text_parser.py -v
```

Expected: `4 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/ingestion/text_parser.py agents/tests/test_text_parser.py
git commit -m "feat(agents): plain-text parser — single-page ParsedDocument"
```

---

## Task 12: Semantic chunker (TDD)

**Files:** `agents/tests/test_chunker.py`, `agents/ingestion/chunker.py`

- [ ] Write the failing test `agents/tests/test_chunker.py`:

```python
import pytest
from agents.ingestion.models import ParsedDocument, ParsedPage, Chunk


def _make_doc(text: str, source: str = "test.txt", page: int = 1) -> ParsedDocument:
    return ParsedDocument(
        source_identifier=source,
        pages=[ParsedPage(page_number=page, text=text, section_heading=None)],
        full_text=text,
    )


def test_chunk_document_returns_chunks(sample_txt):
    from agents.ingestion.text_parser import parse_text
    from agents.ingestion.chunker import chunk_document

    doc = parse_text(sample_txt, "test_regulation.txt")
    chunks = chunk_document(doc)

    assert len(chunks) >= 1
    assert all(isinstance(c, Chunk) for c in chunks)


def test_chunks_have_required_fields(sample_txt):
    from agents.ingestion.text_parser import parse_text
    from agents.ingestion.chunker import chunk_document

    doc = parse_text(sample_txt, "test_regulation.txt")
    chunks = chunk_document(doc)

    for chunk in chunks:
        assert chunk.chunk_id  # non-empty string
        assert len(chunk.chunk_id) == 36  # UUID format
        assert chunk.source_identifier == "test_regulation.txt"
        assert chunk.page_number >= 1
        assert chunk.chunk_index >= 0
        assert chunk.text.strip()
        assert chunk.token_count > 0


def test_chunks_respect_max_token_limit():
    from agents.ingestion.chunker import chunk_document, MAX_TOKENS
    import tiktoken

    # Build a document with many short sentences to force multiple chunks
    sentences = ["This is sentence number %d about employment law." % i for i in range(200)]
    text = " ".join(sentences)
    doc = _make_doc(text)

    chunks = chunk_document(doc)
    enc = tiktoken.get_encoding("cl100k_base")

    for chunk in chunks:
        actual_tokens = len(enc.encode(chunk.text))
        assert actual_tokens <= MAX_TOKENS, (
            f"Chunk {chunk.chunk_index} has {actual_tokens} tokens (limit {MAX_TOKENS})"
        )


def test_chunks_are_indexed_sequentially():
    from agents.ingestion.chunker import chunk_document

    sentences = ["Sentence %d about compliance requirements." % i for i in range(100)]
    doc = _make_doc(" ".join(sentences))
    chunks = chunk_document(doc)

    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_chunk_overlap_exists_between_adjacent_chunks():
    """Adjacent chunks should share some words (overlap)."""
    from agents.ingestion.chunker import chunk_document

    # Long enough to produce at least 2 chunks
    sentences = ["The employer must comply with regulation number %d." % i for i in range(300)]
    doc = _make_doc(" ".join(sentences))
    chunks = chunk_document(doc)

    if len(chunks) < 2:
        pytest.skip("Document too short to produce multiple chunks")

    # Check that some words from the end of chunk N appear at the start of chunk N+1
    words_end_of_first = set(chunks[0].text.split()[-20:])
    words_start_of_second = set(chunks[1].text.split()[:20])
    overlap = words_end_of_first & words_start_of_second
    assert len(overlap) > 0, "Expected overlap words between adjacent chunks"


def test_empty_pages_produce_no_chunks():
    from agents.ingestion.chunker import chunk_document

    doc = ParsedDocument(
        source_identifier="empty.txt",
        pages=[ParsedPage(page_number=1, text="   \n  \t  ", section_heading=None)],
        full_text="",
    )
    chunks = chunk_document(doc)
    assert chunks == []


def test_chunks_carry_page_metadata(sample_pdf):
    from agents.ingestion.pdf_parser import parse_pdf
    from agents.ingestion.chunker import chunk_document

    doc = parse_pdf(sample_pdf, "test_regulation.pdf")
    chunks = chunk_document(doc)

    assert all(c.page_number >= 1 for c in chunks)
    assert all(c.source_identifier == "test_regulation.pdf" for c in chunks)
```

- [ ] Run — verify it fails:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_chunker.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.ingestion.chunker'`

- [ ] Create `agents/ingestion/chunker.py`:

```python
import re
import uuid

import tiktoken

from agents.ingestion.models import Chunk, ParsedDocument

_ENCODING_NAME = "cl100k_base"
TARGET_TOKENS = 500
MAX_TOKENS = 600
OVERLAP_TOKENS = 50

_enc = tiktoken.get_encoding(_ENCODING_NAME)


def chunk_document(doc: ParsedDocument) -> list[Chunk]:
    """
    Chunk a ParsedDocument into ~500-token segments with 50-token overlap.

    Split strategy:
    1. Split each page's text into sentences.
    2. Accumulate sentences until TARGET_TOKENS is reached.
    3. Emit the chunk and start the next one with an overlap window
       (last N tokens worth of sentences from the previous chunk).
    """
    all_chunks: list[Chunk] = []
    chunk_index = 0

    for page in doc.pages:
        if not page.text.strip():
            continue

        sentences = _split_sentences(page.text)
        current_sentences: list[str] = []
        current_token_count = 0

        for sentence in sentences:
            sent_tokens = len(_enc.encode(sentence))

            if not current_sentences or current_token_count + sent_tokens <= TARGET_TOKENS:
                current_sentences.append(sentence)
                current_token_count += sent_tokens
            else:
                # Emit the current chunk
                all_chunks.append(
                    _make_chunk(
                        " ".join(current_sentences),
                        current_token_count,
                        doc.source_identifier,
                        page.page_number,
                        page.section_heading,
                        chunk_index,
                    )
                )
                chunk_index += 1

                # Start next chunk with overlap from previous
                overlap = _overlap_sentences(current_sentences, OVERLAP_TOKENS)
                current_sentences = overlap + [sentence]
                current_token_count = len(_enc.encode(" ".join(current_sentences)))

        if current_sentences:
            all_chunks.append(
                _make_chunk(
                    " ".join(current_sentences),
                    len(_enc.encode(" ".join(current_sentences))),
                    doc.source_identifier,
                    page.page_number,
                    page.section_heading,
                    chunk_index,
                )
            )
            chunk_index += 1

    return all_chunks


def _split_sentences(text: str) -> list[str]:
    """Split text into sentence-like segments on sentence endings and paragraph breaks."""
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _overlap_sentences(sentences: list[str], overlap_tokens: int) -> list[str]:
    """Return sentences from the end of the list up to ~overlap_tokens total."""
    result: list[str] = []
    total = 0
    for sent in reversed(sentences):
        count = len(_enc.encode(sent))
        if total + count > overlap_tokens:
            break
        result.insert(0, sent)
        total += count
    return result


def _make_chunk(
    text: str,
    token_count: int,
    source_identifier: str,
    page_number: int,
    section_heading: str | None,
    chunk_index: int,
) -> Chunk:
    return Chunk(
        chunk_id=str(uuid.uuid4()),
        source_identifier=source_identifier,
        page_number=page_number,
        section_heading=section_heading,
        chunk_index=chunk_index,
        text=text,
        token_count=token_count,
    )
```

- [ ] Run — verify it passes:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_chunker.py -v
```

Expected: `8 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/ingestion/chunker.py agents/tests/test_chunker.py
git commit -m "feat(agents): semantic boundary chunker — 500-token target, 50-token overlap, sentence splitting"
```

---

## Task 13: ChromaDB store (TDD)

**Files:** `agents/tests/test_chromadb_store.py`, `agents/ingestion/chromadb_store.py`

The tests use a mock embedding function to avoid downloading the model during test runs.

- [ ] Write the failing test `agents/tests/test_chromadb_store.py`:

```python
import pytest
import chromadb
from agents.ingestion.models import Chunk


def _mock_ef():
    """A deterministic mock embedding function that returns fixed-dimension vectors."""
    from chromadb import EmbeddingFunction, Documents, Embeddings

    class MockEF(EmbeddingFunction):
        def __call__(self, input: Documents) -> Embeddings:
            return [[float(i % 10) / 10.0] * 384 for i, _ in enumerate(input)]

    return MockEF()


def _make_chunks(n: int, source: str = "test.txt") -> list[Chunk]:
    return [
        Chunk(
            chunk_id=f"chunk-{i:03d}",
            source_identifier=source,
            page_number=1,
            section_heading=None,
            chunk_index=i,
            text=f"This is chunk number {i} containing regulation text.",
            token_count=10,
        )
        for i in range(n)
    ]


def test_store_chunks_adds_documents_to_collection():
    from agents.ingestion.chromadb_store import get_chroma_client, store_chunks

    client = get_chroma_client()  # ephemeral
    chunks = _make_chunks(3)
    store_chunks(client, "job-001", chunks, embedding_function=_mock_ef())

    collection = client.get_collection("job_job-001")
    assert collection.count() == 3


def test_store_chunks_preserves_metadata():
    from agents.ingestion.chromadb_store import get_chroma_client, store_chunks

    client = get_chroma_client()
    chunks = _make_chunks(2, source="regulation.pdf")
    store_chunks(client, "job-002", chunks, embedding_function=_mock_ef())

    collection = client.get_collection("job_job-002")
    result = collection.get(ids=["chunk-000"], include=["metadatas"])
    meta = result["metadatas"][0]
    assert meta["source_identifier"] == "regulation.pdf"
    assert meta["chunk_index"] == 0
    assert meta["page_number"] == 1


def test_store_empty_chunks_does_not_error():
    from agents.ingestion.chromadb_store import get_chroma_client, store_chunks

    client = get_chroma_client()
    # Should complete without raising
    store_chunks(client, "job-003", [], embedding_function=_mock_ef())


def test_query_chunks_returns_relevant_results():
    from agents.ingestion.chromadb_store import get_chroma_client, store_chunks, query_chunks

    client = get_chroma_client()
    chunks = _make_chunks(5)
    store_chunks(client, "job-004", chunks, embedding_function=_mock_ef())

    results = query_chunks(client, "job-004", "regulation text", n_results=3,
                           embedding_function=_mock_ef())
    assert len(results) <= 3
    assert all(isinstance(r, str) for r in results)


def test_get_chroma_client_persistent(tmp_path):
    from agents.ingestion.chromadb_store import get_chroma_client, store_chunks

    persist_dir = str(tmp_path / "chromadb")
    client = get_chroma_client(persist_dir=persist_dir)
    chunks = _make_chunks(2)
    store_chunks(client, "job-005", chunks, embedding_function=_mock_ef())

    # Re-open and verify data persisted
    client2 = get_chroma_client(persist_dir=persist_dir)
    col = client2.get_collection("job_job-005")
    assert col.count() == 2
```

- [ ] Run — verify it fails:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_chromadb_store.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.ingestion.chromadb_store'`

- [ ] Create `agents/ingestion/chromadb_store.py`:

```python
from __future__ import annotations

import chromadb
from chromadb.config import Settings as ChromaSettings

from agents.ingestion.models import Chunk


def get_chroma_client(persist_dir: str | None = None) -> chromadb.Client:
    """Return an ephemeral client (for tests) or a persistent client (for production)."""
    if persist_dir is None:
        return chromadb.EphemeralClient()
    return chromadb.PersistentClient(
        path=persist_dir,
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def _default_ef():
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    return SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")


def store_chunks(
    client: chromadb.Client,
    job_id: str,
    chunks: list[Chunk],
    embedding_function=None,
) -> None:
    """Add chunks to a per-job ChromaDB collection."""
    if not chunks:
        return

    ef = embedding_function if embedding_function is not None else _default_ef()
    collection = client.get_or_create_collection(
        name=f"job_{job_id}",
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )
    collection.add(
        ids=[c.chunk_id for c in chunks],
        documents=[c.text for c in chunks],
        metadatas=[
            {
                "source_identifier": c.source_identifier,
                "page_number": c.page_number,
                "section_heading": c.section_heading or "",
                "chunk_index": c.chunk_index,
            }
            for c in chunks
        ],
    )


def query_chunks(
    client: chromadb.Client,
    job_id: str,
    query: str,
    n_results: int = 5,
    embedding_function=None,
) -> list[str]:
    """Return the top-n matching chunk texts for a natural language query."""
    ef = embedding_function if embedding_function is not None else _default_ef()
    collection = client.get_collection(f"job_{job_id}", embedding_function=ef)
    results = collection.query(query_texts=[query], n_results=n_results)
    docs = results.get("documents") or [[]]
    return docs[0]
```

- [ ] Run — verify it passes:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_chromadb_store.py -v
```

Expected: `5 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/ingestion/chromadb_store.py agents/tests/test_chromadb_store.py
git commit -m "feat(agents): ChromaDB store — ephemeral/persistent client, store + query chunks"
```

---

## Task 14: Kuzu store (TDD)

**Files:** `agents/tests/test_kuzu_store.py`, `agents/ingestion/kuzu_store.py`

- [ ] Write the failing test `agents/tests/test_kuzu_store.py`:

```python
import pytest
from agents.ingestion.models import Chunk


def _make_chunks(n: int, source: str = "test.txt") -> list[Chunk]:
    return [
        Chunk(
            chunk_id=f"chunk-k-{i:03d}",
            source_identifier=source,
            page_number=i + 1,
            section_heading=f"Section {i + 1}" if i % 2 == 0 else None,
            chunk_index=i,
            text=f"Chunk {i} text.",
            token_count=5,
        )
        for i in range(n)
    ]


def test_setup_schema_creates_tables(tmp_path):
    import kuzu
    from agents.ingestion.kuzu_store import get_kuzu_db, setup_schema

    db = get_kuzu_db(str(tmp_path / "graph"))
    conn = kuzu.Connection(db)
    setup_schema(conn)  # Should not raise

    # Verify tables exist by running a query against them
    result = conn.execute("MATCH (d:Document) RETURN d LIMIT 1")
    assert result is not None


def test_store_document_creates_node(tmp_path):
    import kuzu
    from agents.ingestion.kuzu_store import get_kuzu_db, setup_schema, store_document_kuzu

    db = get_kuzu_db(str(tmp_path / "graph"))
    conn = kuzu.Connection(db)
    setup_schema(conn)
    store_document_kuzu(conn, "doc-001", "regulation.pdf", "2026-01-01T00:00:00Z")

    result = conn.execute("MATCH (d:Document {id: 'doc-001'}) RETURN d.source_identifier")
    assert result.has_next()
    row = result.get_next()
    assert row[0] == "regulation.pdf"


def test_store_chunks_creates_nodes_and_edges(tmp_path):
    import kuzu
    from agents.ingestion.kuzu_store import get_kuzu_db, setup_schema, store_document_kuzu, store_chunks_kuzu

    db = get_kuzu_db(str(tmp_path / "graph"))
    conn = kuzu.Connection(db)
    setup_schema(conn)
    store_document_kuzu(conn, "doc-002", "reg.txt", "2026-01-01T00:00:00Z")

    chunks = _make_chunks(3)
    store_chunks_kuzu(conn, "doc-002", chunks)

    # Count chunk nodes
    result = conn.execute("MATCH (c:Chunk) RETURN count(c)")
    assert result.has_next()
    count = result.get_next()[0]
    assert count == 3


def test_store_chunks_edges_link_document_to_chunks(tmp_path):
    import kuzu
    from agents.ingestion.kuzu_store import get_kuzu_db, setup_schema, store_document_kuzu, store_chunks_kuzu

    db = get_kuzu_db(str(tmp_path / "graph"))
    conn = kuzu.Connection(db)
    setup_schema(conn)
    store_document_kuzu(conn, "doc-003", "reg.pdf", "2026-01-01T00:00:00Z")

    chunks = _make_chunks(2)
    store_chunks_kuzu(conn, "doc-003", chunks)

    result = conn.execute(
        "MATCH (d:Document {id: 'doc-003'})-[:HAS_CHUNK]->(c:Chunk) RETURN count(c)"
    )
    assert result.has_next()
    linked_count = result.get_next()[0]
    assert linked_count == 2


def test_store_empty_chunks_does_not_error(tmp_path):
    import kuzu
    from agents.ingestion.kuzu_store import get_kuzu_db, setup_schema, store_document_kuzu, store_chunks_kuzu

    db = get_kuzu_db(str(tmp_path / "graph"))
    conn = kuzu.Connection(db)
    setup_schema(conn)
    store_document_kuzu(conn, "doc-004", "empty.pdf", "2026-01-01T00:00:00Z")
    store_chunks_kuzu(conn, "doc-004", [])  # Should not raise
```

- [ ] Run — verify it fails:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_kuzu_store.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.ingestion.kuzu_store'`

- [ ] Create `agents/ingestion/kuzu_store.py`:

```python
import os
import kuzu

from agents.ingestion.models import Chunk


def get_kuzu_db(db_path: str) -> kuzu.Database:
    """Open (or create) a Kuzu database at the given path."""
    os.makedirs(db_path, exist_ok=True)
    return kuzu.Database(db_path)


def setup_schema(conn: kuzu.Connection) -> None:
    """Create node and relationship tables if they don't already exist."""
    conn.execute(
        """
        CREATE NODE TABLE IF NOT EXISTS Document(
            id STRING,
            source_identifier STRING,
            ingested_at STRING,
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        """
        CREATE NODE TABLE IF NOT EXISTS Chunk(
            id STRING,
            source_identifier STRING,
            page_number INT64,
            section_heading STRING,
            chunk_index INT64,
            token_count INT64,
            PRIMARY KEY(id)
        )
        """
    )
    conn.execute(
        "CREATE REL TABLE IF NOT EXISTS HAS_CHUNK(FROM Document TO Chunk)"
    )


def store_document_kuzu(
    conn: kuzu.Connection,
    doc_id: str,
    source_identifier: str,
    ingested_at: str,
) -> None:
    """Insert a Document node."""
    conn.execute(
        "CREATE (:Document {id: $id, source_identifier: $si, ingested_at: $ia})",
        {"id": doc_id, "si": source_identifier, "ia": ingested_at},
    )


def store_chunks_kuzu(
    conn: kuzu.Connection,
    doc_id: str,
    chunks: list[Chunk],
) -> None:
    """Insert Chunk nodes and HAS_CHUNK edges from the Document."""
    for chunk in chunks:
        conn.execute(
            """
            CREATE (:Chunk {
                id: $id,
                source_identifier: $si,
                page_number: $pn,
                section_heading: $sh,
                chunk_index: $ci,
                token_count: $tc
            })
            """,
            {
                "id": chunk.chunk_id,
                "si": chunk.source_identifier,
                "pn": chunk.page_number,
                "sh": chunk.section_heading or "",
                "ci": chunk.chunk_index,
                "tc": chunk.token_count,
            },
        )
        conn.execute(
            """
            MATCH (d:Document {id: $did}), (c:Chunk {id: $cid})
            CREATE (d)-[:HAS_CHUNK]->(c)
            """,
            {"did": doc_id, "cid": chunk.chunk_id},
        )
```

- [ ] Run — verify it passes:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_kuzu_store.py -v
```

Expected: `5 passed`

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/ingestion/kuzu_store.py agents/tests/test_kuzu_store.py
git commit -m "feat(agents): Kuzu store — Document + Chunk nodes, HAS_CHUNK edges, schema setup"
```

---

## Task 15: Ingestion pipeline (TDD)

**Files:** `agents/tests/test_ingestion_pipeline.py`, `agents/ingestion/pipeline.py`

- [ ] Write the failing test `agents/tests/test_ingestion_pipeline.py`:

```python
import os
import pytest


def _settings(data_dir: str):
    from agents.config import Settings
    return Settings(
        llm_api_key="test",
        internal_callback_secret="test",
        data_dir=data_dir,
    )


def test_ingest_pdf_returns_chunk_ids(sample_pdf, data_dir):
    from agents.ingestion.pipeline import ingest_document

    chunk_ids = ingest_document(
        job_id="pipe-001",
        file_path=sample_pdf,
        source_identifier="test_regulation.pdf",
        settings=_settings(data_dir),
    )

    assert isinstance(chunk_ids, list)
    assert len(chunk_ids) > 0
    # Each ID is a UUID (36 chars, hyphenated)
    assert all(len(cid) == 36 for cid in chunk_ids)


def test_ingest_txt_returns_chunk_ids(sample_txt, data_dir):
    from agents.ingestion.pipeline import ingest_document

    chunk_ids = ingest_document(
        job_id="pipe-002",
        file_path=sample_txt,
        source_identifier="test_regulation.txt",
        settings=_settings(data_dir),
    )

    assert len(chunk_ids) > 0


def test_ingest_creates_chromadb_directory(sample_txt, data_dir):
    from agents.ingestion.pipeline import ingest_document

    ingest_document("pipe-003", sample_txt, "reg.txt", _settings(data_dir))

    chroma_dir = os.path.join(data_dir, "chromadb", "pipe-003")
    assert os.path.isdir(chroma_dir)


def test_ingest_creates_kuzu_directory(sample_txt, data_dir):
    from agents.ingestion.pipeline import ingest_document

    ingest_document("pipe-004", sample_txt, "reg.txt", _settings(data_dir))

    kuzu_dir = os.path.join(data_dir, "graph", "pipe-004")
    assert os.path.isdir(kuzu_dir)


def test_ingest_kuzu_graph_has_document_and_chunks(sample_txt, data_dir):
    import kuzu
    from agents.ingestion.pipeline import ingest_document

    chunk_ids = ingest_document("pipe-005", sample_txt, "reg.txt", _settings(data_dir))

    db_path = os.path.join(data_dir, "graph", "pipe-005")
    db = kuzu.Database(db_path)
    conn = kuzu.Connection(db)

    # Document node exists
    result = conn.execute("MATCH (d:Document) RETURN count(d)")
    assert result.get_next()[0] == 1

    # Chunk count matches returned IDs
    result = conn.execute("MATCH (c:Chunk) RETURN count(c)")
    assert result.get_next()[0] == len(chunk_ids)


def test_ingest_unsupported_extension_raises(tmp_path, data_dir):
    from agents.ingestion.pipeline import ingest_document

    # Create a fake .docx file
    fake_file = str(tmp_path / "doc.docx")
    with open(fake_file, "wb") as f:
        f.write(b"PK fake docx content")

    with pytest.raises(ValueError, match="Unsupported file extension"):
        ingest_document("pipe-006", fake_file, "doc.docx", _settings(data_dir))
```

- [ ] Run — verify it fails:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_ingestion_pipeline.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.ingestion.pipeline'`

- [ ] Create `agents/ingestion/pipeline.py`:

```python
import os
import uuid
from datetime import datetime, timezone

import kuzu

from agents.config import Settings
from agents.ingestion.chromadb_store import get_chroma_client, store_chunks
from agents.ingestion.chunker import chunk_document
from agents.ingestion.kuzu_store import get_kuzu_db, setup_schema, store_document_kuzu, store_chunks_kuzu
from agents.ingestion.pdf_parser import parse_pdf
from agents.ingestion.text_parser import parse_text


_SUPPORTED_EXTENSIONS = {".pdf", ".txt"}


def ingest_document(
    job_id: str,
    file_path: str,
    source_identifier: str,
    settings: Settings,
) -> list[str]:
    """
    Parse, chunk, and store a document.

    Returns a list of chunk_ids (UUIDs) stored in ChromaDB and Kuzu.
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in _SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {ext!r}. Supported: {_SUPPORTED_EXTENSIONS}")

    # 1. Parse
    if ext == ".pdf":
        doc = parse_pdf(file_path, source_identifier)
    else:
        doc = parse_text(file_path, source_identifier)

    # 2. Chunk
    chunks = chunk_document(doc)

    # 3. Store in ChromaDB
    chroma_path = os.path.join(settings.data_dir, "chromadb", job_id)
    chroma_client = get_chroma_client(persist_dir=chroma_path)
    store_chunks(chroma_client, job_id, chunks)

    # 4. Store in Kuzu
    kuzu_path = os.path.join(settings.data_dir, "graph", job_id)
    db = get_kuzu_db(kuzu_path)
    conn = kuzu.Connection(db)
    setup_schema(conn)
    doc_id = str(uuid.uuid4())
    ingested_at = datetime.now(timezone.utc).isoformat()
    store_document_kuzu(conn, doc_id, source_identifier, ingested_at)
    store_chunks_kuzu(conn, doc_id, chunks)

    return [c.chunk_id for c in chunks]
```

- [ ] Run — verify it passes:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_ingestion_pipeline.py -v
```

Expected: `6 passed`

- [ ] Run all Python tests to confirm no regressions:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/ -v
```

Expected: all previously passing tests + 6 new = no failures.

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/ingestion/pipeline.py agents/tests/test_ingestion_pipeline.py
git commit -m "feat(agents): ingestion pipeline — parse → chunk → ChromaDB + Kuzu, returns chunk_ids"
```

---

## Task 16: Update /analyze endpoint

**Files:** `agents/api/routes.py`, `agents/tests/test_health.py`

Replace the stub `_stub_pipeline` with a real call to `ingest_document`. The `/health` test continues to pass unchanged.

- [ ] Replace `agents/api/routes.py`:

```python
import asyncio
import httpx
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel

from agents.config import Settings, get_settings

router = APIRouter()


class JobManifest(BaseModel):
    job_id: str
    file_path: str
    source_identifier: str
    output_formats: list[str]


@router.get("/health")
async def health():
    return {"status": "ok", "service": "agents"}


@router.post("/analyze", status_code=202)
async def analyze(
    manifest: JobManifest,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
):
    """Ingest the document at manifest.file_path and post a scanner callback."""
    background_tasks.add_task(_run_ingestion, manifest, settings)
    return {"job_id": manifest.job_id, "status": "queued"}


async def _run_ingestion(manifest: JobManifest, settings: Settings) -> None:
    """Run ingestion in a thread (CPU-bound) then POST the scanner callback."""
    callback_url = (
        f"http://backend:{settings.backend_port}/api/jobs/{manifest.job_id}/callback"
    )

    try:
        from agents.ingestion.pipeline import ingest_document

        chunk_ids: list[str] = await asyncio.to_thread(
            ingest_document,
            manifest.job_id,
            manifest.file_path,
            manifest.source_identifier,
            settings,
        )
        payload = {
            "node": "scanner",
            "status": "complete",
            "summary": f"Ingested {len(chunk_ids)} chunks from {manifest.source_identifier}",
            "chunk_ids": chunk_ids,
        }
    except Exception as exc:
        payload = {
            "node": "scanner",
            "status": "failed",
            "summary": str(exc),
        }

    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                callback_url,
                json=payload,
                headers={"X-Callback-Secret": settings.internal_callback_secret},
                timeout=10.0,
            )
        except Exception as exc:
            # Callback failure should not crash the background task
            print(f"[callback] Job {manifest.job_id} callback failed: {exc}")
```

- [ ] Verify the existing health test still passes:

```bash
cd /d/Documents/Claude/compliance-workflow-generator/agents
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_health.py -v
```

Expected: `1 passed`

- [ ] Run all Python tests:

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/ -v
```

Expected: all tests pass (the `test_health.py` test exercises `/health`; `/analyze` is not covered by unit tests since it requires a real file path, covered in Task 17's smoke test).

- [ ] Commit:

```bash
cd /d/Documents/Claude/compliance-workflow-generator
git add agents/api/routes.py
git commit -m "feat(agents): /analyze endpoint calls real ingestion pipeline and posts scanner callback"
```

---

## Task 17: Smoke test + PR

Full end-to-end verification with all three Docker services running.

- [ ] Ensure `.env` is configured (run the generator script if needed):

```bash
cd /d/Documents/Claude/compliance-workflow-generator
./scripts/generate-dev-env.sh
# Verify LLM_API_KEY is set (any non-empty value is fine for Phase 2)
grep LLM_API_KEY .env
```

- [ ] Build and start all services:

```bash
docker-compose up --build
```

Wait for:
```
backend-1  | Backend running on port 3001
agents-1   | INFO:     Application startup complete.
```

Note: The first build will download the `all-MiniLM-L6-v2` model (~80MB) — this is expected and only happens once.

- [ ] Verify health endpoints:

```bash
curl http://localhost:3001/health
# Expected: {"status":"ok","service":"backend"}

curl http://localhost:8000/health
# Expected: {"status":"ok","service":"agents"}
```

- [ ] Create a small test regulation text file and submit it:

```bash
echo "Section 1. Payroll Tax

Employers shall withhold a state payroll tax of 0.8 percent of gross wages for all
full-time non-exempt employees. The annual wage cap is two hundred thousand dollars.

Section 2. Effective Date

This regulation takes effect on July 1, 2026." > /tmp/test-reg.txt

# Submit the job
JOB=$(curl -s -X POST http://localhost:3001/api/jobs \
  -F "file=@/tmp/test-reg.txt;type=text/plain" \
  -F "outputFormats=canonical-json")
echo $JOB

ID=$(echo $JOB | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
echo "Job ID: $ID"
```

Expected: `{"id":"...","status":"queued","sourceIdentifier":"test-reg.txt",...}`

- [ ] Poll until scanner completes (up to 60 seconds):

```bash
for i in $(seq 1 12); do
  sleep 5
  RESULT=$(curl -s http://localhost:3001/api/jobs/$ID)
  STATUS=$(echo $RESULT | python3 -c "import sys,json; j=json.load(sys.stdin); print(j.get('nodeStatuses',{}).get('scanner',{}).get('status','pending'))")
  echo "Poll $i: scanner=$STATUS"
  if [ "$STATUS" = "complete" ] || [ "$STATUS" = "failed" ]; then break; fi
done
echo "Final result:"
curl -s http://localhost:3001/api/jobs/$ID | python3 -m json.tool
```

Expected final output:
```json
{
  "id": "...",
  "status": "queued",
  "nodeStatuses": {
    "scanner": {
      "status": "complete",
      "summary": "Ingested N chunks from test-reg.txt"
    }
  }
}
```

The `nodeStatuses.scanner.summary` should mention the number of chunks ingested (e.g. `"Ingested 3 chunks from test-reg.txt"`).

- [ ] Run all backend tests inside container:

```bash
docker-compose exec backend npm test
```

Expected: `47 passed`

- [ ] Run all Python tests inside container:

```bash
docker-compose exec agents pytest tests/ -v
```

Expected: all tests pass.

- [ ] Create the PR:

```bash
git push -u origin phase/2-document-ingestion

gh pr create \
  --title "Phase 2: Document ingestion (PDF/TXT/URL → chunking → ChromaDB + Kuzu)" \
  --body "$(cat <<'EOF'
## Summary

- **Backend**: SSRF-gated URL scraping (cheerio), multipart file upload handling, agent dispatch — `POST /api/jobs` now accepts files and URLs and fire-and-forgets to the agents service
- **Agents**: Real ingestion pipeline replacing Phase 1 stub — pdfplumber parsing, semantic boundary chunking (~500 tokens, 50-token overlap), ChromaDB vector storage with local `all-MiniLM-L6-v2` embeddings, Kuzu Document+Chunk graph nodes
- **Tests**: 47 backend tests (vitest) + agents unit tests (pytest) all passing; smoke-tested end-to-end with a real file upload

## Architecture changes

- `POST /api/jobs` now handles three input modes: multipart file upload, URL (JSON), and legacy JSON `sourceIdentifier` (Phase 1 compat preserved)
- Agents `/analyze` endpoint runs ingestion in an `asyncio.to_thread` worker and posts scanner callback with `chunk_ids[]`
- ChromaDB persists to `{data_dir}/chromadb/{job_id}/`, Kuzu to `{data_dir}/graph/{job_id}/`

## Test plan

- [ ] `docker-compose up --build` — all three services start; model downloads on first build
- [ ] `curl /health` on both backend and agents return `ok`
- [ ] File upload via `POST /api/jobs` with a `.txt` file returns `status: queued`
- [ ] Poll `GET /api/jobs/:id` until `nodeStatuses.scanner.status = "complete"` with a `chunk_ids` count in the summary
- [ ] `docker-compose exec backend npm test` → 47 passed
- [ ] `docker-compose exec agents pytest tests/ -v` → all passed

🤖 Generated with [Claude Code](https://claude.com/claude-code)
EOF
)"
```

- [ ] Confirm PR URL is returned and verify it opens correctly in the browser.

---

## Phase 2 Complete — Verification Checklist

Before declaring Phase 2 done:

- [ ] `docker-compose up --build` starts without errors; model download completes
- [ ] Backend: all 47 tests pass (`npm test`)
- [ ] Agents: all tests pass (`pytest tests/ -v`)
- [ ] File upload via `POST /api/jobs` creates a job with `status: queued`
- [ ] URL submission via `POST /api/jobs` creates a job with `status: queued` (mock scrape in tests)
- [ ] SSRF check rejects private IPs (`http://192.168.1.1/...` returns 422)
- [ ] Scanner callback contains `chunk_ids[]` with at least 1 ID
- [ ] ChromaDB directory exists at `data/chromadb/<job_id>/` after ingestion
- [ ] Kuzu directory exists at `data/graph/<job_id>/` after ingestion
- [ ] Git log shows clean commits, each with passing tests

**Next:** Phase 3 — LLM Adapter Layer (Anthropic / OpenAI / Google provider-agnostic wrapper + prompt templates for each agent node).
