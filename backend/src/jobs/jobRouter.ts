import { Router } from 'express';
import { v4 as uuidv4 } from 'uuid';
import { jobStore, type JobStatus } from './jobStore.js';
import { callbackAuth } from '../middleware/callbackAuth.js';

const router = Router();

router.post('/', (req, res) => {
  const job = {
    id: uuidv4(),
    status: 'queued' as JobStatus,
    sourceIdentifier: req.body.sourceIdentifier ?? 'unknown',
    outputFormats: req.body.outputFormats ?? ['canonical-json'],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    nodeStatuses: {},
  };
  jobStore.create(job);
  res.status(201).json(job);
});

router.get('/:id', (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) { res.status(404).json({ error: 'Job not found' }); return; }
  res.json(job);
});

router.post('/:id/callback', callbackAuth, (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) { res.status(404).json({ error: 'Job not found' }); return; }
  const { node, status, summary, canonicalOutput } = req.body;
  const nodeStatuses = { ...job.nodeStatuses, [node]: { status, summary } };
  const updated = jobStore.update(req.params.id, {
    nodeStatuses,
    ...(canonicalOutput ? { canonicalOutput, status: 'complete' as JobStatus } : {}),
  });
  res.json(updated);
});

export { router as jobRouter };
