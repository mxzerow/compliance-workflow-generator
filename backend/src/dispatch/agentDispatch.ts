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
