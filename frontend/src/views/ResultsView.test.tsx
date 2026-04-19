import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import ResultsView from './ResultsView';
import type { Job } from '../api/jobs';

vi.mock('../api/jobs', () => ({
  getJob: vi.fn(),
  downloadJobOutput: vi.fn(),
}));

import { getJob, downloadJobOutput } from '../api/jobs';

const MOCK_JOB: Job = {
  id: 'job-abc',
  status: 'complete',
  sourceIdentifier: 'mn_tax.pdf',
  outputFormats: ['canonical-json', 'human-readable-sop'],
  createdAt: '2026-01-01T00:00:00Z',
  updatedAt: '2026-01-01T00:00:00Z',
  nodeStatuses: {},
  canonicalOutput: {
    task_steps: [
      {
        step_number: 1,
        executable_by: 'hcm_agent',
        title: 'Create Deduction Code',
        intent: 'Establish the code.',
        insight: 'Non-compliance risk.',
        operation: { type: 'create', object_class: 'DeductionCode', parameters: {}, constraints: {} },
        citations: [],
        evals: [],
        output_gate: { condition: 'all_evals_pass', on_failure: 'halt_and_escalate', escalation_message: '' },
        clarification_status: 'resolved',
        inferred: false,
      },
    ],
    risk_flags: [],
  },
};

function renderResultsView(id = 'job-abc') {
  return render(
    <MemoryRouter initialEntries={[`/jobs/${id}/results`]}>
      <Routes>
        <Route path="/jobs/:id/results" element={<ResultsView />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.mocked(getJob).mockResolvedValue(MOCK_JOB);
  URL.createObjectURL = vi.fn(() => 'blob:mock-url');
  URL.revokeObjectURL = vi.fn();
});

describe('ResultsView download buttons', () => {
  it('renders a download button for each requested format', async () => {
    renderResultsView();
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /canonical json/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /sop/i })).toBeInTheDocument();
    });
  });

  it('does NOT render buttons for formats not in outputFormats', async () => {
    renderResultsView();
    await waitFor(() => screen.getByRole('button', { name: /canonical json/i }));
    expect(screen.queryByRole('button', { name: /workday/i })).toBeNull();
    expect(screen.queryByRole('button', { name: /adp/i })).toBeNull();
  });

  it('calls downloadJobOutput with correct job id and format when clicked', async () => {
    vi.mocked(downloadJobOutput).mockResolvedValue(
      new Blob(['{}'], { type: 'application/json' }),
    );
    renderResultsView();
    await waitFor(() => screen.getByRole('button', { name: /canonical json/i }));
    fireEvent.click(screen.getByRole('button', { name: /canonical json/i }));
    await waitFor(() =>
      expect(downloadJobOutput).toHaveBeenCalledWith('job-abc', 'canonical-json'),
    );
  });

  it('shows an error message when getJob fails', async () => {
    vi.mocked(getJob).mockRejectedValue(new Error('Network error'));
    renderResultsView();
    await waitFor(() => expect(screen.getByText(/network error/i)).toBeInTheDocument());
  });

  it('shows step title in task steps section', async () => {
    renderResultsView();
    await waitFor(() =>
      expect(screen.getByText('Create Deduction Code')).toBeInTheDocument(),
    );
  });

  it('shows an error when download fails', async () => {
    vi.mocked(downloadJobOutput).mockRejectedValue(new Error('Network error'));
    renderResultsView();
    await waitFor(() => screen.getByRole('button', { name: /canonical json/i }));
    fireEvent.click(screen.getByRole('button', { name: /canonical json/i }));
    await waitFor(() => expect(screen.getByText(/network error/i)).toBeInTheDocument());
  });
});
