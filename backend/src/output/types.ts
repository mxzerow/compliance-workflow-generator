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
