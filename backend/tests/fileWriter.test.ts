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
