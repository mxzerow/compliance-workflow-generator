import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ClarificationPanel from './ClarificationPanel';
import type { ClarificationQuestion } from '../api/jobs';

vi.mock('../api/jobs', () => ({
  submitClarificationAnswers: vi.fn().mockResolvedValue(undefined),
}));

import { submitClarificationAnswers } from '../api/jobs';

beforeEach(() => { vi.clearAllMocks(); });

const FREE_Q: ClarificationQuestion = {
  parameter: 'overtime_rate',
  context_excerpt: 'The applicable rate shall apply.',
  source_identifier: 'test.pdf',
  page: 1, section: '§2',
  question_type: 'free_text', options: [], skippable: true,
};

const SINGLE_Q: ClarificationQuestion = {
  parameter: 'pay_frequency',
  context_excerpt: 'Wages paid per applicable schedule.',
  source_identifier: 'test.pdf',
  page: 2, section: '§3',
  question_type: 'single_choice', options: ['weekly', 'bi_weekly', 'monthly'], skippable: true,
};

describe('ClarificationPanel', () => {
  it('renders all question labels', () => {
    render(<ClarificationPanel jobId="j1" questions={[FREE_Q, SINGLE_Q]} onComplete={() => {}} />);
    expect(screen.getByText(/overtime rate/i)).toBeInTheDocument();
    expect(screen.getByText(/pay frequency/i)).toBeInTheDocument();
  });

  it('submits a free_text answer with status answered', async () => {
    const onComplete = vi.fn();
    render(<ClarificationPanel jobId="j1" questions={[FREE_Q]} onComplete={onComplete} />);
    await userEvent.type(screen.getByPlaceholderText('Enter answer…'), '0.5%');
    await userEvent.click(screen.getByRole('button', { name: /submit answers/i }));
    await waitFor(() => expect(onComplete).toHaveBeenCalledOnce());
    expect(submitClarificationAnswers).toHaveBeenCalledWith('j1', [
      { parameter: 'overtime_rate', answer: '0.5%', status: 'answered' },
    ]);
  });

  it('marks a skipped question with status skipped', async () => {
    const onComplete = vi.fn();
    render(<ClarificationPanel jobId="j1" questions={[FREE_Q]} onComplete={onComplete} />);
    await userEvent.click(screen.getByRole('button', { name: /skip this question/i }));
    await userEvent.click(screen.getByRole('button', { name: /submit answers/i }));
    await waitFor(() => expect(onComplete).toHaveBeenCalledOnce());
    expect(submitClarificationAnswers).toHaveBeenCalledWith('j1', [
      { parameter: 'overtime_rate', answer: null, status: 'skipped' },
    ]);
  });

  it('renders radio buttons for single_choice questions', () => {
    render(<ClarificationPanel jobId="j1" questions={[SINGLE_Q]} onComplete={() => {}} />);
    expect(screen.getByRole('radio', { name: 'weekly' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'bi_weekly' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'monthly' })).toBeInTheDocument();
  });
});
