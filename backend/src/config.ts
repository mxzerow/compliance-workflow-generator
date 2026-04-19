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
