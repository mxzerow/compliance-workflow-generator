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
