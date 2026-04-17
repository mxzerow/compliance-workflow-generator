import type { Adapter, FormatOutput } from '../types.js';

export const canonicalJson: Adapter = (output, sourceIdentifier): FormatOutput => {
  const stem = sourceIdentifier.split('/').pop()?.replace(/\.[^.]+$/, '') ?? 'output';
  return {
    contentType: 'application/json',
    filename: `${stem}-canonical.json`,
    body: JSON.stringify(output, null, 2),
  };
};
