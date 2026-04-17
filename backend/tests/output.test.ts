import { describe, it, expect } from 'vitest';
import { canonicalJson } from '../src/output/adapters/canonicalJson.js';
import { humanReadableSop } from '../src/output/adapters/humanReadableSop.js';
import { workdayAgent } from '../src/output/adapters/workdayAgent.js';
import { adpAgent } from '../src/output/adapters/adpAgent.js';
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

describe('humanReadableSop adapter', () => {
  it('returns text/html content type', () => {
    expect(humanReadableSop(SAMPLE, 'mn_tax.pdf').contentType).toBe('text/html; charset=utf-8');
  });

  it('filename has .html extension', () => {
    expect(humanReadableSop(SAMPLE, 'mn_tax.pdf').filename).toMatch(/\.html$/);
  });

  it('body is a complete HTML document', () => {
    const { body } = humanReadableSop(SAMPLE, 'mn_tax.pdf');
    expect(body).toContain('<!DOCTYPE html>');
    expect(body).toContain('</html>');
  });

  it('body contains the step title', () => {
    expect(humanReadableSop(SAMPLE, 'mn_tax.pdf').body).toContain('Create Deduction Code');
  });

  it('body contains risk flag description', () => {
    expect(humanReadableSop(SAMPLE, 'mn_tax.pdf').body).toContain('Rate may change annually.');
  });

  it('body contains citation excerpt', () => {
    expect(humanReadableSop(SAMPLE, 'mn_tax.pdf').body).toContain('Minnesota rate is 5.35%.');
  });

  it('HTML-escapes < and > in content', () => {
    const output: CanonicalOutput = {
      ...SAMPLE,
      task_steps: [{ ...SAMPLE.task_steps[0], title: '<script>alert(1)</script>' }],
    };
    const { body } = humanReadableSop(output, 'test.pdf');
    expect(body).not.toContain('<script>');
    expect(body).toContain('&lt;script&gt;');
  });
});

describe('workdayAgent adapter', () => {
  it('returns application/json content type', () => {
    expect(workdayAgent(SAMPLE, 'mn_tax.pdf').contentType).toBe('application/json');
  });

  it('filename has -workday.json suffix', () => {
    expect(workdayAgent(SAMPLE, 'mn_tax.pdf').filename).toMatch(/-workday\.json$/);
  });

  it('body has workday_manifest with version 1.0', () => {
    const parsed = JSON.parse(workdayAgent(SAMPLE, 'mn_tax.pdf').body) as {
      workday_manifest: { version: string };
    };
    expect(parsed.workday_manifest.version).toBe('1.0');
  });

  it('maps task_steps to business_process_steps with correct fields', () => {
    const parsed = JSON.parse(workdayAgent(SAMPLE, 'mn_tax.pdf').body) as {
      workday_manifest: {
        business_process_steps: Array<{
          step_id: string;
          action_type: string;
          workday_object_type: string;
          parameters: Record<string, unknown>;
        }>;
      };
    };
    const steps = parsed.workday_manifest.business_process_steps;
    expect(steps).toHaveLength(1);
    expect(steps[0].step_id).toBe('step_1');
    expect(steps[0].action_type).toBe('create');
    expect(steps[0].workday_object_type).toBe('DeductionCode');
    expect(steps[0].parameters).toEqual({ code: 'MN-SIT', rate: 0.0535 });
  });

  it('includes source and generated_at in manifest', () => {
    const parsed = JSON.parse(workdayAgent(SAMPLE, 'mn_tax.pdf').body) as {
      workday_manifest: { source: string; generated_at: string };
    };
    expect(parsed.workday_manifest.source).toBe('mn_tax.pdf');
    expect(parsed.workday_manifest.generated_at).toMatch(/^\d{4}-/);
  });
});

describe('adpAgent adapter', () => {
  it('returns application/json content type', () => {
    expect(adpAgent(SAMPLE, 'mn_tax.pdf').contentType).toBe('application/json');
  });

  it('filename has -adp.json suffix', () => {
    expect(adpAgent(SAMPLE, 'mn_tax.pdf').filename).toMatch(/-adp\.json$/);
  });

  it('body has adp_workflow with version 1.0', () => {
    const parsed = JSON.parse(adpAgent(SAMPLE, 'mn_tax.pdf').body) as {
      adp_workflow: { version: string };
    };
    expect(parsed.adp_workflow.version).toBe('1.0');
  });

  it('maps task_steps to workflow_tasks with correct fields', () => {
    const parsed = JSON.parse(adpAgent(SAMPLE, 'mn_tax.pdf').body) as {
      adp_workflow: {
        workflow_tasks: Array<{
          task_id: string;
          action_type: string;
          domain_object: string;
          payload: Record<string, unknown>;
        }>;
      };
    };
    const tasks = parsed.adp_workflow.workflow_tasks;
    expect(tasks).toHaveLength(1);
    expect(tasks[0].task_id).toBe('task_001');
    expect(tasks[0].action_type).toBe('create');
    expect(tasks[0].domain_object).toBe('DeductionCode');
    expect(tasks[0].payload).toEqual({ code: 'MN-SIT', rate: 0.0535 });
  });

  it('includes source and generated_at in workflow', () => {
    const parsed = JSON.parse(adpAgent(SAMPLE, 'payroll.pdf').body) as {
      adp_workflow: { source: string; generated_at: string };
    };
    expect(parsed.adp_workflow.source).toBe('payroll.pdf');
    expect(parsed.adp_workflow.generated_at).toMatch(/^\d{4}-/);
  });
});

