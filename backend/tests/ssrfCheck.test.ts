import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('node:dns/promises', () => ({
  resolve4: vi.fn(),
}));

import { isPrivateIp, assertPublicUrl } from '../src/upload/ssrfCheck.js';
import { resolve4 } from 'node:dns/promises';

const mockResolve4 = resolve4 as ReturnType<typeof vi.fn>;

beforeEach(() => vi.clearAllMocks());

describe('isPrivateIp', () => {
  it('returns true for 10.x.x.x', () => expect(isPrivateIp('10.0.0.1')).toBe(true));
  it('returns true for 10.255.255.255', () => expect(isPrivateIp('10.255.255.255')).toBe(true));
  it('returns true for 172.16.0.1', () => expect(isPrivateIp('172.16.0.1')).toBe(true));
  it('returns true for 172.31.255.255', () => expect(isPrivateIp('172.31.255.255')).toBe(true));
  it('returns false for 172.15.0.1 (not in private range)', () => expect(isPrivateIp('172.15.0.1')).toBe(false));
  it('returns false for 172.32.0.1 (not in private range)', () => expect(isPrivateIp('172.32.0.1')).toBe(false));
  it('returns true for 192.168.1.1', () => expect(isPrivateIp('192.168.1.1')).toBe(true));
  it('returns true for 127.0.0.1 (loopback)', () => expect(isPrivateIp('127.0.0.1')).toBe(true));
  it('returns true for 127.0.0.254 (loopback range)', () => expect(isPrivateIp('127.0.0.254')).toBe(true));
  it('returns true for 169.254.169.254 (link-local / AWS metadata)', () => expect(isPrivateIp('169.254.169.254')).toBe(true));
  it('returns false for 8.8.8.8', () => expect(isPrivateIp('8.8.8.8')).toBe(false));
  it('returns false for 1.1.1.1', () => expect(isPrivateIp('1.1.1.1')).toBe(false));
  it('returns false for 203.0.113.1 (public)', () => expect(isPrivateIp('203.0.113.1')).toBe(false));
});

describe('assertPublicUrl', () => {
  it('throws for private IP directly in URL', async () => {
    await expect(assertPublicUrl('http://192.168.1.1/doc.pdf')).rejects.toThrow('SSRF');
  });

  it('throws for loopback IP in URL', async () => {
    await expect(assertPublicUrl('http://127.0.0.1/doc')).rejects.toThrow('SSRF');
  });

  it('throws when hostname DNS resolves to private IP', async () => {
    mockResolve4.mockResolvedValueOnce(['10.0.0.1']);
    await expect(assertPublicUrl('http://internal.corp.example/doc')).rejects.toThrow('SSRF');
  });

  it('resolves successfully for public hostname', async () => {
    mockResolve4.mockResolvedValueOnce(['104.16.0.0']);
    await expect(assertPublicUrl('https://www.dol.gov/regulation.pdf')).resolves.toBeUndefined();
  });

  it('resolves when DNS returns empty (non-existent host)', async () => {
    mockResolve4.mockResolvedValueOnce([]);
    await expect(assertPublicUrl('https://nonexistent.example.com/doc')).resolves.toBeUndefined();
  });
});
