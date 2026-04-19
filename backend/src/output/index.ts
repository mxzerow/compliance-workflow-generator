import { canonicalJson } from './adapters/canonicalJson.js';
import { humanReadableSop } from './adapters/humanReadableSop.js';
import { workdayAgent } from './adapters/workdayAgent.js';
import { adpAgent } from './adapters/adpAgent.js';
import type { Adapter, CanonicalOutput, FormatOutput } from './types.js';

const ADAPTERS: Record<string, Adapter> = {
  'canonical-json': canonicalJson,
  'human-readable-sop': humanReadableSop,
  'workday-agent': workdayAgent,
  'adp-agent': adpAgent,
};

export function adapt(
  format: string,
  output: CanonicalOutput,
  sourceIdentifier: string,
): FormatOutput | null {
  if (!Object.hasOwn(ADAPTERS, format)) return null;
  return ADAPTERS[format]!(output, sourceIdentifier);
}

export const SUPPORTED_FORMATS = Object.keys(ADAPTERS);
