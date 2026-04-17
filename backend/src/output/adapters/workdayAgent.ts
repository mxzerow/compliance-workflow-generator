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
