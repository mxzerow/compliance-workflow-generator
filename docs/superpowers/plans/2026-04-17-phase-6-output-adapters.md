# Phase 6: Output Adapters Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add four backend output format adapters, a `GET /api/jobs/:id/output/:format` download endpoint, and update `ResultsView` to show per-format download buttons.

**Architecture:** A new `backend/src/output/` module contains one adapter per format and a static registry that maps format IDs to adapter functions. The `GET /:id/output/:format` endpoint checks that the format was requested for the job, that `canonicalOutput` is ready, then calls the registry and streams the transformed content with appropriate headers. The frontend `ResultsView` replaces the single hardcoded download button with per-format buttons, each fetching from the new endpoint.

**Tech Stack:** TypeScript/Express (backend), Vitest + Supertest (backend tests), React/TypeScript (frontend), Vitest + RTL (frontend tests)

---

## File Map

**Create:**
- `backend/src/output/types.ts` — `CanonicalOutput`, `TaskStep`, `RiskFlag`, `FormatOutput`, `Adapter` types
- `backend/src/output/adapters/canonicalJson.ts` — passthrough canonical JSON adapter
- `backend/src/output/adapters/humanReadableSop.ts` — HTML SOP generator adapter
- `backend/src/output/adapters/workdayAgent.ts` — Workday Business Process JSON adapter
- `backend/src/output/adapters/adpAgent.ts` — ADP workflow JSON adapter
- `backend/src/output/index.ts` — static adapter registry with `adapt()` dispatcher
- `backend/tests/output.test.ts` — adapter unit tests (Tasks 2–5, built up incrementally)
- `backend/tests/output-endpoint.test.ts` — endpoint integration tests (Task 6)
- `frontend/src/views/ResultsView.test.tsx` — frontend component tests (Task 7)

**Modify:**
- `backend/src/jobs/jobRouter.ts` — add `GET /:id/output/:format` endpoint (Task 6)
- `frontend/src/api/jobs.ts` — add `downloadJobOutput(id, format)` function (Task 7)
- `frontend/src/views/ResultsView.tsx` — replace single download button with per-format buttons (Task 7)

**Context on existing code:**
- `backend/src/jobs/jobStore.ts` — `Job` interface has `outputFormats: string[]` and `canonicalOutput?: unknown`
- `backend/src/jobs/jobRouter.ts` — existing routes: POST /, GET /:id, POST /:id/callback, GET /:id/clarifications, POST /:id/clarifications. The callback handler sets `status: 'complete'` and stores `canonicalOutput` when the reviewer posts its result.
- `frontend/src/api/jobs.ts` — exports `Job`, `CanonicalOutput`, `TaskStep`, `getJob`, etc. The `Job` interface already has `outputFormats: string[]` and `canonicalOutput?: CanonicalOutput`.
- Backend tests use `supertest` + `vi.mock()` following the pattern in `backend/tests/clarification.test.ts`. Tests import the express app via `await import('../src/index.js')` after setting up mocks.
- Frontend tests are co-located with source files (e.g., `useJob.test.ts` lives next to `useJob.ts`).

---

### Task 1: Output module types

**Files:**
- Create: `backend/src/output/types.ts`

- [ ] **Step 1: Create `backend/src/output/types.ts`**

```typescript
export interface RiskFlag {
  severity: string;
  description: string;
  acknowledged: boolean;
}

export interface TaskStepOperation {
  type: string;
  object_class: string;
  parameters: Record<string, unknown>;
  constraints: Record<string, unknown>;
}

export interface TaskStep {
  step_number: number;
  executable_by: string;
  title: string;
  intent: string;
  insight: string;
  operation: TaskStepOperation;
  preconditions: string[];
  postconditions: string[];
  citations: Array<{
    source_identifier: string;
    page: number | null;
    section: string | null;
    excerpt: string;
  }>;
  evals: Array<{
    eval_id: string;
    check: string;
    on_failure: Record<string, unknown>;
  }>;
  output_gate: { condition: string; on_failure: string; escalation_message: string };
  clarification_status: string;
  inferred: boolean;
}

export interface CanonicalOutput {
  task_steps: TaskStep[];
  risk_flags: RiskFlag[];
}

export interface FormatOutput {
  contentType: string;
  filename: string;
  body: string;
}

export type Adapter = (output: CanonicalOutput, sourceIdentifier: string) => FormatOutput;
```

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx tsc --noEmit
```
Expected: no errors

- [ ] **Step 3: Commit**

```bash
cd D:/Documents/Claude/compliance-workflow-generator
git add backend/src/output/types.ts
git commit -m "feat(backend): add output adapter types"
```

---

### Task 2: canonical-json adapter

**Files:**
- Create: `backend/src/output/adapters/canonicalJson.ts`
- Create: `backend/tests/output.test.ts`

The test file uses direct adapter imports (no HTTP, no mocking needed).

- [ ] **Step 1: Create `backend/tests/output.test.ts` with failing tests**

```typescript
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
```

- [ ] **Step 2: Run to verify it fails**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: FAIL — "Cannot find module '../src/output/adapters/canonicalJson.js'"

- [ ] **Step 3: Create `backend/src/output/adapters/canonicalJson.ts`**

```typescript
import type { Adapter, FormatOutput } from '../types.js';

export const canonicalJson: Adapter = (output, sourceIdentifier): FormatOutput => {
  const stem = sourceIdentifier.split('/').pop()?.replace(/\.[^.]+$/, '') ?? 'output';
  return {
    contentType: 'application/json',
    filename: `${stem}-canonical.json`,
    body: JSON.stringify(output, null, 2),
  };
};
```

- [ ] **Step 4: Run to verify tests pass**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: 4 tests pass

- [ ] **Step 5: Commit**

```bash
cd D:/Documents/Claude/compliance-workflow-generator
git add backend/src/output/adapters/canonicalJson.ts backend/tests/output.test.ts
git commit -m "feat(backend): add canonical-json output adapter"
```

---

### Task 3: human-readable-sop adapter

**Files:**
- Create: `backend/src/output/adapters/humanReadableSop.ts`
- Modify: `backend/tests/output.test.ts` (add new describe block + import)

- [ ] **Step 1: Add failing tests to `backend/tests/output.test.ts`**

Add this import at the top of the file alongside the existing imports:
```typescript
import { humanReadableSop } from '../src/output/adapters/humanReadableSop.js';
```

Add this describe block after the existing `canonicalJson` describe block:
```typescript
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
```

- [ ] **Step 2: Run to verify new tests fail**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: 4 pass, 7 fail — "Cannot find module '../src/output/adapters/humanReadableSop.js'"

- [ ] **Step 3: Create `backend/src/output/adapters/humanReadableSop.ts`**

```typescript
import type { Adapter, CanonicalOutput, FormatOutput, RiskFlag, TaskStep } from '../types.js';

function esc(s: string): string {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function severityColor(s: string): string {
  if (s === 'blocking') return '#dc2626';
  if (s === 'warning') return '#d97706';
  return '#2563eb';
}

function renderRiskFlags(flags: RiskFlag[]): string {
  if (flags.length === 0) return '<p>None identified.</p>';
  const rows = flags
    .map(
      (f) =>
        `<tr>
        <td style="color:${severityColor(f.severity)};font-weight:bold;padding:4px 8px;white-space:nowrap">${esc(f.severity.toUpperCase())}</td>
        <td style="padding:4px 8px">${esc(f.description)}</td>
      </tr>`,
    )
    .join('');
  return `<table style="border-collapse:collapse;width:100%"><tbody>${rows}</tbody></table>`;
}

function renderStep(step: TaskStep): string {
  const citations = step.citations
    .map(
      (c) =>
        `<li><em>${esc(c.source_identifier)}</em>${c.page != null ? ` p.${c.page}` : ''}${c.section ? ` §${esc(c.section)}` : ''}: "${esc(c.excerpt)}"</li>`,
    )
    .join('');

  return `<li style="margin-bottom:24px">
    <h3 style="margin:0 0 8px">${esc(String(step.step_number))}. ${esc(step.title)}</h3>
    <p><strong>Intent:</strong> ${esc(step.intent)}</p>
    <p><strong>Compliance note:</strong> ${esc(step.insight)}</p>
    <p><strong>Operation:</strong> ${esc(step.operation.type)} on ${esc(step.operation.object_class)}</p>
    <p><strong>Executed by:</strong> ${esc(step.executable_by)}</p>
    ${citations ? `<p><strong>Citations:</strong></p><ul>${citations}</ul>` : ''}
  </li>`;
}

export const humanReadableSop: Adapter = (output: CanonicalOutput, sourceIdentifier: string): FormatOutput => {
  const stem = sourceIdentifier.split('/').pop()?.replace(/\.[^.]+$/, '') ?? 'output';
  const stepsHtml = output.task_steps.map(renderStep).join('');

  const body = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Standard Operating Procedure: ${esc(sourceIdentifier)}</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 40px auto; padding: 0 24px; color: #111; }
  h1, h2 { border-bottom: 1px solid #e5e7eb; padding-bottom: 8px; }
  ol { padding-left: 0; list-style: none; }
</style>
</head>
<body>
<h1>Standard Operating Procedure</h1>
<p><strong>Source:</strong> ${esc(sourceIdentifier)}</p>
<p><strong>Generated:</strong> ${new Date().toISOString()}</p>

<h2>Risk Flags</h2>
${renderRiskFlags(output.risk_flags)}

<h2>Implementation Steps</h2>
<ol>
${stepsHtml}
</ol>
</body>
</html>`;

  return {
    contentType: 'text/html; charset=utf-8',
    filename: `${stem}-sop.html`,
    body,
  };
};
```

- [ ] **Step 4: Run to verify all 11 tests pass**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: 11 tests pass

- [ ] **Step 5: Commit**

```bash
cd D:/Documents/Claude/compliance-workflow-generator
git add backend/src/output/adapters/humanReadableSop.ts backend/tests/output.test.ts
git commit -m "feat(backend): add human-readable-sop HTML output adapter"
```

---

### Task 4: workday-agent adapter

**Files:**
- Create: `backend/src/output/adapters/workdayAgent.ts`
- Modify: `backend/tests/output.test.ts`

- [ ] **Step 1: Add failing tests to `backend/tests/output.test.ts`**

Add this import at the top alongside the existing imports:
```typescript
import { workdayAgent } from '../src/output/adapters/workdayAgent.js';
```

Add this describe block after the `humanReadableSop` describe block:
```typescript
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
```

- [ ] **Step 2: Run to verify new tests fail**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: 11 pass, 5 fail

- [ ] **Step 3: Create `backend/src/output/adapters/workdayAgent.ts`**

```typescript
import type { Adapter, CanonicalOutput, FormatOutput, TaskStep } from '../types.js';

interface WorkdayStep {
  step_id: string;
  sequence: number;
  action_type: string;
  workday_object_type: string;
  parameters: Record<string, unknown>;
  execution_owner: string;
  preconditions: string[];
  postconditions: string[];
  validation_checks: Array<{ check_id: string; description: string }>;
}

function toWorkdayStep(step: TaskStep): WorkdayStep {
  return {
    step_id: `step_${step.step_number}`,
    sequence: step.step_number,
    action_type: step.operation.type,
    workday_object_type: step.operation.object_class,
    parameters: step.operation.parameters,
    execution_owner: step.executable_by,
    preconditions: step.preconditions,
    postconditions: step.postconditions,
    validation_checks: step.evals.map((e) => ({ check_id: e.eval_id, description: e.check })),
  };
}

export const workdayAgent: Adapter = (output: CanonicalOutput, sourceIdentifier: string): FormatOutput => {
  const stem = sourceIdentifier.split('/').pop()?.replace(/\.[^.]+$/, '') ?? 'output';
  const manifest = {
    workday_manifest: {
      version: '1.0',
      source: sourceIdentifier,
      generated_at: new Date().toISOString(),
      business_process_steps: output.task_steps.map(toWorkdayStep),
    },
  };
  return {
    contentType: 'application/json',
    filename: `${stem}-workday.json`,
    body: JSON.stringify(manifest, null, 2),
  };
};
```

- [ ] **Step 4: Run to verify all 16 tests pass**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: 16 tests pass

- [ ] **Step 5: Commit**

```bash
cd D:/Documents/Claude/compliance-workflow-generator
git add backend/src/output/adapters/workdayAgent.ts backend/tests/output.test.ts
git commit -m "feat(backend): add workday-agent output adapter"
```

---

### Task 5: adp-agent adapter

**Files:**
- Create: `backend/src/output/adapters/adpAgent.ts`
- Modify: `backend/tests/output.test.ts`

- [ ] **Step 1: Add failing tests to `backend/tests/output.test.ts`**

Add this import at the top alongside the existing imports:
```typescript
import { adpAgent } from '../src/output/adapters/adpAgent.js';
```

Add this describe block after the `workdayAgent` describe block:
```typescript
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
```

- [ ] **Step 2: Run to verify new tests fail**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: 16 pass, 5 fail

- [ ] **Step 3: Create `backend/src/output/adapters/adpAgent.ts`**

```typescript
import type { Adapter, CanonicalOutput, FormatOutput, TaskStep } from '../types.js';

interface AdpTask {
  task_id: string;
  sequence_number: number;
  action_type: string;
  domain_object: string;
  payload: Record<string, unknown>;
  assigned_to: string;
  quality_checks: Array<{ check_id: string; description: string }>;
}

function toAdpTask(step: TaskStep): AdpTask {
  return {
    task_id: `task_${String(step.step_number).padStart(3, '0')}`,
    sequence_number: step.step_number,
    action_type: step.operation.type,
    domain_object: step.operation.object_class,
    payload: { ...step.operation.parameters, ...step.operation.constraints },
    assigned_to: step.executable_by,
    quality_checks: step.evals.map((e) => ({ check_id: e.eval_id, description: e.check })),
  };
}

export const adpAgent: Adapter = (output: CanonicalOutput, sourceIdentifier: string): FormatOutput => {
  const stem = sourceIdentifier.split('/').pop()?.replace(/\.[^.]+$/, '') ?? 'output';
  const workflow = {
    adp_workflow: {
      version: '1.0',
      source: sourceIdentifier,
      generated_at: new Date().toISOString(),
      workflow_tasks: output.task_steps.map(toAdpTask),
    },
  };
  return {
    contentType: 'application/json',
    filename: `${stem}-adp.json`,
    body: JSON.stringify(workflow, null, 2),
  };
};
```

- [ ] **Step 4: Run to verify all 21 tests pass**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output.test.ts
```
Expected: 21 tests pass

- [ ] **Step 5: Commit**

```bash
cd D:/Documents/Claude/compliance-workflow-generator
git add backend/src/output/adapters/adpAgent.ts backend/tests/output.test.ts
git commit -m "feat(backend): add adp-agent output adapter"
```

---

### Task 6: Output registry + download endpoint

**Files:**
- Create: `backend/src/output/index.ts`
- Modify: `backend/src/jobs/jobRouter.ts`
- Create: `backend/tests/output-endpoint.test.ts`

This task wires all adapters into a static registry and exposes `GET /api/jobs/:id/output/:format`.

- [ ] **Step 1: Create `backend/src/output/index.ts`**

```typescript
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
  const fn = ADAPTERS[format];
  return fn ? fn(output, sourceIdentifier) : null;
}

export const SUPPORTED_FORMATS = Object.keys(ADAPTERS);
```

- [ ] **Step 2: Add two imports to `backend/src/jobs/jobRouter.ts`**

Add these lines after the existing import block (after the `dispatchToAgents` import):
```typescript
import { adapt } from '../output/index.js';
import type { CanonicalOutput } from '../output/types.js';
```

- [ ] **Step 3: Add route handler to `backend/src/jobs/jobRouter.ts`**

Add this route handler **immediately before** the `export { router as jobRouter };` line at the bottom of the file:
```typescript
router.get('/:id/output/:format', (req, res) => {
  const job = jobStore.get(req.params.id);
  if (!job) {
    res.status(404).json({ error: 'Job not found' });
    return;
  }
  if (!job.outputFormats.includes(req.params.format)) {
    res.status(400).json({ error: 'Format not requested for this job' });
    return;
  }
  if (!job.canonicalOutput) {
    res.status(409).json({ error: 'Job output not ready' });
    return;
  }
  const result = adapt(
    req.params.format,
    job.canonicalOutput as CanonicalOutput,
    job.sourceIdentifier,
  );
  if (!result) {
    res.status(400).json({ error: 'Unknown format' });
    return;
  }
  res.setHeader('Content-Type', result.contentType);
  res.setHeader('Content-Disposition', `attachment; filename="${result.filename}"`);
  res.send(result.body);
});
```

- [ ] **Step 4: Create `backend/tests/output-endpoint.test.ts`**

```typescript
/**
 * Tests for GET /api/jobs/:id/output/:format
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import request from 'supertest';

process.env.INTERNAL_CALLBACK_SECRET = 'test-secret';
process.env.BACKEND_PORT = '3002';
process.env.DATA_DIR = '/tmp/cwg-output-test';

vi.mock('../src/upload/fileWriter.js', () => ({
  writeUploadedFile: vi.fn().mockResolvedValue({
    filePath: '/tmp/cwg-output-test/uploads/mock/source.pdf',
    sourceIdentifier: 'mn_tax.pdf',
  }),
  writeScrapedText: vi.fn().mockResolvedValue({
    filePath: '/tmp/cwg-output-test/uploads/mock/source.txt',
    sourceIdentifier: 'https://example.gov/reg',
  }),
  cleanupUploadDir: vi.fn().mockResolvedValue(undefined),
}));

vi.mock('../src/upload/urlScraper.js', () => ({
  scrapeUrl: vi.fn().mockResolvedValue({ text: 'scraped', contentType: 'text' }),
}));

vi.mock('../src/dispatch/agentDispatch.js', () => ({
  dispatchToAgents: vi.fn().mockResolvedValue(undefined),
}));

const { default: app } = await import('../src/index.js');

const SECRET = 'test-secret';

const SAMPLE_CANONICAL = {
  task_steps: [
    {
      step_number: 1,
      executable_by: 'hcm_agent',
      title: 'Create Deduction Code',
      intent: 'Establish the code.',
      insight: 'Non-compliance risk.',
      operation: {
        type: 'create',
        object_class: 'DeductionCode',
        parameters: { code: 'MN-SIT', rate: 0.0535 },
        constraints: {},
      },
      preconditions: [],
      postconditions: [],
      citations: [],
      evals: [],
      output_gate: { condition: 'all_evals_pass', on_failure: 'halt_and_escalate', escalation_message: '' },
      clarification_status: 'resolved',
      inferred: false,
    },
  ],
  risk_flags: [{ severity: 'warning', description: 'Rate may change.', acknowledged: false }],
};

async function createCompleteJob(formats: string[] = ['canonical-json']) {
  const createRes = await request(app)
    .post('/api/jobs')
    .send({ sourceIdentifier: 'mn_tax.pdf', outputFormats: formats });
  const jobId = createRes.body.id as string;

  await request(app)
    .post(`/api/jobs/${jobId}/callback`)
    .set('X-Callback-Secret', SECRET)
    .send({ node: 'reviewer', status: 'complete', summary: 'Done', canonicalOutput: SAMPLE_CANONICAL });

  return jobId;
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe('GET /api/jobs/:id/output/:format', () => {
  it('returns 404 for unknown job', async () => {
    const res = await request(app).get('/api/jobs/nonexistent/output/canonical-json');
    expect(res.status).toBe(404);
  });

  it('returns 400 when format was not requested for the job', async () => {
    const jobId = await createCompleteJob(['canonical-json']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/workday-agent`);
    expect(res.status).toBe(400);
    expect(res.body.error).toMatch(/not requested/i);
  });

  it('returns 409 when canonicalOutput is not ready', async () => {
    const createRes = await request(app)
      .post('/api/jobs')
      .send({ sourceIdentifier: 'test.pdf', outputFormats: ['canonical-json'] });
    const res = await request(app).get(`/api/jobs/${createRes.body.id}/output/canonical-json`);
    expect(res.status).toBe(409);
    expect(res.body.error).toMatch(/not ready/i);
  });

  it('serves canonical-json as application/json with task_steps', async () => {
    const jobId = await createCompleteJob(['canonical-json']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/canonical-json`);
    expect(res.status).toBe(200);
    expect(res.headers['content-type']).toContain('application/json');
    const parsed = JSON.parse(res.text) as { task_steps: unknown[] };
    expect(parsed.task_steps).toHaveLength(1);
  });

  it('serves human-readable-sop as text/html containing step title', async () => {
    const jobId = await createCompleteJob(['human-readable-sop']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/human-readable-sop`);
    expect(res.status).toBe(200);
    expect(res.headers['content-type']).toContain('text/html');
    expect(res.text).toContain('<!DOCTYPE html>');
    expect(res.text).toContain('Create Deduction Code');
  });

  it('serves workday-agent as application/json with workday_manifest', async () => {
    const jobId = await createCompleteJob(['workday-agent']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/workday-agent`);
    expect(res.status).toBe(200);
    const parsed = JSON.parse(res.text) as { workday_manifest: { version: string } };
    expect(parsed.workday_manifest.version).toBe('1.0');
  });

  it('serves adp-agent as application/json with adp_workflow', async () => {
    const jobId = await createCompleteJob(['adp-agent']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/adp-agent`);
    expect(res.status).toBe(200);
    const parsed = JSON.parse(res.text) as { adp_workflow: { version: string } };
    expect(parsed.adp_workflow.version).toBe('1.0');
  });

  it('sets Content-Disposition attachment header with filename', async () => {
    const jobId = await createCompleteJob(['canonical-json']);
    const res = await request(app).get(`/api/jobs/${jobId}/output/canonical-json`);
    expect(res.headers['content-disposition']).toMatch(/attachment/);
    expect(res.headers['content-disposition']).toMatch(/\.json/);
  });
});
```

- [ ] **Step 5: Run endpoint tests**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run tests/output-endpoint.test.ts
```
Expected: All 8 tests pass

- [ ] **Step 6: Run all backend tests to ensure no regressions**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/backend && npx vitest run
```
Expected: All tests pass (output.test.ts 21 + output-endpoint.test.ts 8 + clarification.test.ts 10)

- [ ] **Step 7: Commit**

```bash
cd D:/Documents/Claude/compliance-workflow-generator
git add backend/src/output/index.ts backend/src/jobs/jobRouter.ts backend/tests/output-endpoint.test.ts
git commit -m "feat(backend): add output registry and GET /output/:format download endpoint"
```

---

### Task 7: Frontend per-format download buttons

**Files:**
- Modify: `frontend/src/api/jobs.ts`
- Modify: `frontend/src/views/ResultsView.tsx`
- Create: `frontend/src/views/ResultsView.test.tsx`

**Context:** `frontend/src/api/jobs.ts` exports `Job`, `CanonicalOutput`, `TaskStep`, `getJob`, etc. The `Job` interface already has `outputFormats: string[]` and `canonicalOutput?: CanonicalOutput`. `ResultsView.tsx` currently loads `job.canonicalOutput` and has a single "Download JSON" button that creates a local blob. Frontend tests are co-located (e.g., `useJob.test.ts` lives next to `useJob.ts`). The setup file at `frontend/src/setupTests.ts` imports `@testing-library/jest-dom/vitest` and calls `afterEach(() => cleanup())`.

- [ ] **Step 1: Add `downloadJobOutput` to `frontend/src/api/jobs.ts`**

Add this function at the end of `frontend/src/api/jobs.ts`:
```typescript
export async function downloadJobOutput(id: string, format: string): Promise<Blob> {
  const res = await fetch(`/api/jobs/${id}/output/${format}`);
  if (!res.ok) throw new Error(`Failed to download output: ${res.status}`);
  return res.blob();
}
```

- [ ] **Step 2: Create `frontend/src/views/ResultsView.test.tsx` with failing tests**

```tsx
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { cleanup } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import ResultsView from './ResultsView';
import type { Job } from '../api/jobs';

vi.mock('../api/jobs', () => ({
  getJob: vi.fn(),
  downloadJobOutput: vi.fn(),
}));

import { getJob, downloadJobOutput } from '../api/jobs';

afterEach(() => cleanup());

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
});
```

- [ ] **Step 3: Run to verify tests fail**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/frontend && npm test -- ResultsView.test.tsx
```
Expected: FAIL — current ResultsView has a single download button, not per-format buttons

- [ ] **Step 4: Replace `frontend/src/views/ResultsView.tsx`**

Replace the entire file with:

```tsx
import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getJob, downloadJobOutput } from '../api/jobs';
import type { Job, CanonicalOutput, TaskStep } from '../api/jobs';

const FORMAT_LABELS: Record<string, string> = {
  'canonical-json': 'Canonical JSON',
  'human-readable-sop': 'SOP (HTML)',
  'workday-agent': 'Workday Agent',
  'adp-agent': 'ADP Agent',
};

const FORMAT_EXTS: Record<string, string> = {
  'canonical-json': 'json',
  'human-readable-sop': 'html',
  'workday-agent': 'json',
  'adp-agent': 'json',
};

export default function ResultsView() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    getJob(id)
      .then(setJob)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : 'Failed to load results'),
      );
  }, [id]);

  async function handleDownload(format: string) {
    if (!id) return;
    setDownloading(format);
    try {
      const blob = await downloadJobOutput(id, format);
      const ext = FORMAT_EXTS[format] ?? 'bin';
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${id}-${format}.${ext}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Download failed:', err);
    } finally {
      setDownloading(null);
    }
  }

  const page: React.CSSProperties = {
    maxWidth: 820,
    margin: '60px auto',
    padding: '0 24px',
    fontFamily: 'system-ui,sans-serif',
  };
  const card: React.CSSProperties = {
    border: '1px solid #e5e7eb',
    borderRadius: 8,
    padding: 20,
    marginBottom: 16,
  };

  function severityStyle(sev: string): React.CSSProperties {
    const map: Record<string, React.CSSProperties> = {
      blocking: { background: '#fee2e2', color: '#991b1b' },
      warning: { background: '#fef9c3', color: '#854d0e' },
      informational: { background: '#f0fdf4', color: '#166534' },
    };
    return {
      display: 'inline-block',
      padding: '2px 8px',
      borderRadius: 12,
      fontSize: 11,
      fontWeight: 600,
      ...(map[sev] ?? map.informational),
    };
  }

  if (error) {
    return (
      <div style={page}>
        <p style={{ color: '#dc2626' }}>{error}</p>
        <button
          onClick={() => navigate(-1)}
          style={{
            marginTop: 12,
            padding: '8px 16px',
            background: '#6b7280',
            color: '#fff',
            border: 'none',
            borderRadius: 4,
            cursor: 'pointer',
          }}
        >
          ← Back
        </button>
      </div>
    );
  }

  if (!job) {
    return (
      <div style={page}>
        <p style={{ color: '#6b7280' }}>Loading results…</p>
      </div>
    );
  }

  const output = job.canonicalOutput as CanonicalOutput | undefined;

  return (
    <div style={page}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          marginBottom: 28,
          gap: 16,
        }}
      >
        <div>
          <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>Analysis Complete</h1>
          <p style={{ fontSize: 13, color: '#6b7280', margin: '4px 0 0' }}>{job.sourceIdentifier}</p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          {job.outputFormats.map((format) => (
            <button
              key={format}
              onClick={() => void handleDownload(format)}
              disabled={downloading === format || !output}
              style={{
                padding: '8px 16px',
                background: '#111',
                color: '#fff',
                border: 'none',
                borderRadius: 4,
                fontSize: 13,
                fontWeight: 600,
                cursor: 'pointer',
                opacity: downloading === format ? 0.7 : 1,
              }}
            >
              {downloading === format
                ? 'Downloading…'
                : `↓ ${FORMAT_LABELS[format] ?? format}`}
            </button>
          ))}
        </div>
      </div>

      {output && output.risk_flags.length > 0 && (
        <section style={{ marginBottom: 28 }}>
          <h2 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Risk Flags</h2>
          {output.risk_flags.map((flag, i) => (
            <div
              key={i}
              style={{ ...card, borderColor: flag.severity === 'blocking' ? '#fca5a5' : '#e5e7eb' }}
            >
              <span style={severityStyle(flag.severity)}>{flag.severity}</span>
              <p style={{ margin: '8px 0 0', fontSize: 13, color: '#374151' }}>{flag.description}</p>
            </div>
          ))}
        </section>
      )}

      {output && (
        <section>
          <h2 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>
            Task Steps ({output.task_steps.length})
          </h2>
          {output.task_steps.map((step: TaskStep) => (
            <div key={step.step_number} style={card}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start',
                  marginBottom: 8,
                }}
              >
                <div>
                  <span style={{ fontSize: 11, color: '#9ca3af', fontWeight: 600 }}>
                    Step {step.step_number}
                  </span>
                  <h3 style={{ fontSize: 15, fontWeight: 600, margin: '2px 0 0' }}>{step.title}</h3>
                </div>
                <span
                  style={{
                    fontSize: 11,
                    color: '#6b7280',
                    textTransform: 'uppercase',
                    letterSpacing: '0.05em',
                    flexShrink: 0,
                    paddingLeft: 16,
                  }}
                >
                  {step.executable_by}
                </span>
              </div>
              <p style={{ fontSize: 13, color: '#374151', margin: '0 0 6px' }}>{step.intent}</p>
              {step.insight && (
                <p
                  style={{
                    fontSize: 12,
                    color: '#6b7280',
                    margin: 0,
                    paddingLeft: 10,
                    borderLeft: '3px solid #e5e7eb',
                  }}
                >
                  {step.insight}
                </p>
              )}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
```

- [ ] **Step 5: Run to verify tests pass**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/frontend && npm test -- ResultsView.test.tsx
```
Expected: All 5 tests pass

- [ ] **Step 6: Run all frontend tests to check for regressions**

```bash
cd D:/Documents/Claude/compliance-workflow-generator/frontend && npm test
```
Expected: All frontend tests pass

- [ ] **Step 7: Commit**

```bash
cd D:/Documents/Claude/compliance-workflow-generator
git add frontend/src/api/jobs.ts frontend/src/views/ResultsView.tsx frontend/src/views/ResultsView.test.tsx
git commit -m "feat(frontend): add per-format download buttons to ResultsView"
```

---

## Self-Review

### Spec coverage

| Requirement | Task |
|---|---|
| `canonicalJson` adapter (passthrough JSON) | Task 2 |
| `humanReadableSop` adapter (HTML document) | Task 3 |
| `workdayAgent` adapter (Workday BP JSON) | Task 4 |
| `adpAgent` adapter (ADP workflow JSON) | Task 5 |
| `GET /api/jobs/:id/output/:format` endpoint | Task 6 |
| 404 for unknown job | Task 6 |
| 400 for format not requested by job | Task 6 |
| 409 for output not ready | Task 6 |
| Content-Disposition attachment header | Task 6 |
| `downloadJobOutput(id, format)` API function | Task 7 |
| Per-format download buttons in ResultsView | Task 7 |
| Frontend tests for ResultsView | Task 7 |
| Backend adapter unit tests | Tasks 2–5 |
| Backend endpoint integration tests | Task 6 |

All requirements covered. ✅

### Placeholder scan

No TBDs, TODOs, or vague steps found. All steps contain complete code. ✅

### Type consistency

- `Adapter` in `types.ts`: `(output: CanonicalOutput, sourceIdentifier: string) => FormatOutput` — all four adapter exports match this signature ✅
- `adapt()` in `index.ts` calls `fn(output, sourceIdentifier)` — matches `Adapter` ✅
- Endpoint casts `job.canonicalOutput as CanonicalOutput` before passing to `adapt()` — consistent with `jobStore.ts` typing `canonicalOutput` as `unknown` ✅
- `downloadJobOutput(id, format)` returns `Promise<Blob>` — `handleDownload` receives the `Blob` and passes to `URL.createObjectURL` ✅
- `FORMAT_LABELS` and `FORMAT_EXTS` in ResultsView keyed by the same strings as `ADAPTERS` in `index.ts` ✅
- `MOCK_JOB` in test matches the `Job` interface (has `outputFormats`, `canonicalOutput` with `task_steps` and `risk_flags`) ✅
