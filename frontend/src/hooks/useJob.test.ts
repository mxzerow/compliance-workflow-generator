import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useJob } from './useJob';
import { getJob } from '../api/jobs';
import type { Job, JobStatus } from '../api/jobs';

vi.mock('../api/jobs', () => ({ getJob: vi.fn() }));

const makeJob = (status: JobStatus = 'running'): Job => ({
  id: 'job-1', status, sourceIdentifier: 'test.pdf',
  outputFormats: ['canonical-json'], createdAt: '', updatedAt: '',
  nodeStatuses: {},
});

// Flush the microtask queue so that immediately-started async calls resolve
// and trigger React state updates, without advancing fake timers.
const flushPromises = () =>
  act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });

describe('useJob', () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); vi.clearAllMocks(); });

  it('returns job data after initial fetch', async () => {
    vi.mocked(getJob).mockResolvedValue(makeJob('running'));
    const { result } = renderHook(() => useJob('job-1'));
    await flushPromises();
    expect(result.current.job?.status).toBe('running');
    expect(result.current.error).toBeNull();
  });

  it('stops polling once status reaches a terminal state', async () => {
    vi.mocked(getJob)
      .mockResolvedValueOnce(makeJob('running'))
      .mockResolvedValueOnce(makeJob('complete'));
    const { result } = renderHook(() => useJob('job-1'));
    // First poll
    await flushPromises();
    expect(result.current.job?.status).toBe('running');
    // Second poll (2-second timer fires)
    await act(async () => {
      vi.advanceTimersByTime(2000);
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(result.current.job?.status).toBe('complete');
    // No further polls despite time advancing
    await act(async () => {
      vi.advanceTimersByTime(10000);
      await Promise.resolve();
    });
    expect(vi.mocked(getJob)).toHaveBeenCalledTimes(2);
  });

  it('sets error when getJob throws', async () => {
    vi.mocked(getJob).mockRejectedValue(new Error('Network failure'));
    const { result } = renderHook(() => useJob('job-1'));
    await flushPromises();
    expect(result.current.error).toBe('Network failure');
    expect(result.current.job).toBeNull();
  });
});
