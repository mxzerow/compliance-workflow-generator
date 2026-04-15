import express from 'express';
import cors from 'cors';
import { config } from './config.js';
import { jobRouter } from './jobs/jobRouter.js';

const app = express();
app.use(cors());
app.use(express.json());
app.get('/health', (_req, res) => res.json({ status: 'ok', service: 'backend' }));
app.use('/api/jobs', jobRouter);

if (process.env.NODE_ENV !== 'test') {
  app.listen(config.backendPort, () =>
    console.log(`Backend running on port ${config.backendPort}`)
  );
}

export default app;
