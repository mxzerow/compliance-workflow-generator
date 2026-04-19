import { Router } from 'express';
import multer from 'multer';
import { v4 as uuidv4 } from 'uuid';
import { jobStore, type Job, type JobStatus } from './jobStore.js';
import { callbackAuth } from '../middleware/callbackAuth.js';
import { config } from '../config.js';
import { writeUploadedFile, writeScrapedText } from '../upload/fileWriter.js';
import { scrapeUrl } from '../upload/urlScraper.js';
import { dispatchToAgents } from '../dispatch/agentDispatch.js';
import { adapt, SUPPORTED_FORMATS } from '../output/index.js';
import type { CanonicalOutput } from '../output/types.js';

const router = Router();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: config.maxUploadSizeMb * 1024 * 1024 },
});

function parseFormats(raw: unknown): string[] {
  let formats: string[];
  if (Array.isArray(raw)) formats = raw as string[];
  else if (typeof raw === 'string') formats = raw.split(',').map((s) => s.trim()).filter(Boolean);
  else formats = ['canonical-json'];
  return formats.filter((f) => SUPPORTED_FORMATS.includes(f));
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
      // Legacy JSON path: sourceIdentifier only — no file written, no dispatch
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
  const { node, status, summary, canonicalOutput, clarificationQuestions } = req.body;
  const nodeStatuses = { ...job.nodeStatuses, [node]: { status, summary } };

  let patch: Partial<Job> = { nodeStatuses };
  if (canonicalOutput) {
    patch = { ...patch, canonicalOutput, status: 'complete' as JobStatus };
  } else if (Array.isArray(clarificationQuestions) && clarificationQuestions.length > 0) {
    patch = {
      ...patch,
      clarificationQuestions,
      status: 'awaiting_clarification' as JobStatus,
    };
  }

  const updated = jobStore.update(req.params.id, patch);
  res.json(updated);
});

// ── Clarification pause/resume ────────────────────────────────────────────────

router.get('/:id/clarifications', (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) {
    res.status(404).json({ error: 'Job not found' });
    return;
  }
  if (job.status !== 'awaiting_clarification') {
    res.status(409).json({ error: 'Job is not awaiting clarification', status: job.status });
    return;
  }
  res.json({ clarificationQuestions: job.clarificationQuestions ?? [] });
});

router.post('/:id/clarifications', async (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) {
    res.status(404).json({ error: 'Job not found' });
    return;
  }
  if (job.status !== 'awaiting_clarification') {
    res.status(409).json({ error: 'Job is not awaiting clarification', status: job.status });
    return;
  }

  const { answers } = req.body as { answers: unknown[] };
  if (!Array.isArray(answers)) {
    res.status(400).json({ error: '`answers` must be an array' });
    return;
  }

  // Optimistically mark job as running before we hear back from agents
  jobStore.update(req.params.id, { status: 'running' as JobStatus });

  // Forward answers to agents service to resume part2
  const agentsUrl = `http://${config.agentsHost}:${config.agentsPort}`;
  try {
    const agentsRes = await fetch(`${agentsUrl}/resume/${req.params.id}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Callback-Secret': config.internalCallbackSecret,
      },
      body: JSON.stringify({ clarification_answers: answers }),
    });
    if (!agentsRes.ok) {
      const text = await agentsRes.text();
      console.error(`[clarification] agents resume failed ${agentsRes.status}: ${text}`);
      jobStore.update(req.params.id, { status: 'failed' as JobStatus, error: 'Resume failed' });
      res.status(502).json({ error: 'Failed to resume pipeline', detail: text });
      return;
    }
  } catch (err) {
    console.error(`[clarification] agents resume error: ${err}`);
    jobStore.update(req.params.id, { status: 'failed' as JobStatus, error: String(err) });
    res.status(502).json({ error: 'Failed to reach agents service' });
    return;
  }

  res.json({ job_id: req.params.id, status: 'resuming' });
});

router.get('/:id/output/:format', (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) {
    res.status(404).json({ error: 'Job not found' });
    return;
  }
  if (!job.outputFormats.includes(req.params.format)) {
    res.status(400).json({ error: 'Format not requested for this job' });
    return;
  }
  if (!job.canonicalOutput) {
    res.status(409).json({ error: 'Job output not ready' });
    return;
  }
  const result = adapt(
    req.params.format,
    job.canonicalOutput as CanonicalOutput,
    job.sourceIdentifier,
  );
  if (!result) {
    res.status(400).json({ error: 'Unknown format' });
    return;
  }
  res.setHeader('Content-Type', result.contentType);
  const safeFilename = result.filename.replace(/[^a-zA-Z0-9._\-]/g, '_');
  res.setHeader('Content-Disposition', `attachment; filename="${safeFilename}"`);
  res.send(result.body);
});

export { router as jobRouter };
