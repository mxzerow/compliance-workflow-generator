import { resolve4 as dnsResolve4 } from 'node:dns/promises';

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
  const addresses = await dnsResolve4(hostname).catch(() => [] as string[]);
  for (const addr of addresses) {
    if (isPrivateIp(addr)) {
      throw new Error(`SSRF: hostname ${hostname} resolves to private IP ${addr}`);
    }
  }
}
