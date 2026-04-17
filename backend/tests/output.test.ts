import { describe, it, expect } from 'vitest';
import { canonicalJson } from '../src/output/adapters/canonicalJson.js';
import type { CanonicalOutput } from '../src/output/types.js';

const SAMPLE: CanonicalOutput = {
  task_steps: [
    {
      step_number: 1,
      executable_by: 'hcm_agent',
      title: 'Create Deduction Code',
      intent: 'Establish the Minnesota state income tax deduction code.',
      insight: 'Missing code causes payroll non-compliance.',
      operation: {
        type: 'create',
        object_class: 'DeductionCode',
        parameters: { code: 'MN-SIT', rate: 0.0535 },
        constraints: {},
      },
      preconditions: ['Tax year active'],
      postconditions: ['DeductionCode MN-SIT exists'],
      citations: [
        { source_identifier: 'mn_tax.pdf', page: 3, section: '2.1', excerpt: 'Minnesota rate is 5.35%.' },
      ],
      evals: [
        { eval_id: 'step_1_eval_1', check: 'DeductionCode exists', on_failure: { action: 'halt_and_escalate' } },
      ],
      output_gate: { condition: 'all_evals_pass', on_failure: 'halt_and_escalate', escalation_message: 'Deduction code missing.' },
      clarification_status: 'resolved',
      inferred: false,
    },
  ],
  risk_flags: [
    { severity: 'warning', description: 'Rate may change annually.', acknowledged: false },
  ],
};

describe('canonicalJson adapter', () => {
  it('returns application/json content type', () => {
    expect(canonicalJson(SAMPLE, 'mn_tax.pdf').contentType).toBe('application/json');
  });

  it('filename has .json extension', () => {
    expect(canonicalJson(SAMPLE, 'mn_tax.pdf').filename).toMatch(/\.json$/);
  });

  it('body round-trips through JSON.parse', () => {
    const parsed = JSON.parse(canonicalJson(SAMPLE, 'mn_tax.pdf').body) as CanonicalOutput;
    expect(parsed.task_steps).toHaveLength(1);
    expect(parsed.task_steps[0].title).toBe('Create Deduction Code');
    expect(parsed.risk_flags).toHaveLength(1);
  });

  it('uses source identifier stem in filename', () => {
    expect(canonicalJson(SAMPLE, 'mn_tax.pdf').filename).toContain('mn_tax');
  });
});
