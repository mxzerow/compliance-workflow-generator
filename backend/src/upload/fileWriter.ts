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
