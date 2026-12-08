// GENERATED from strict Pydantic contracts; run python -m src.rl_agent.experiments.export_agent_contracts.
export interface TaskSchema {
  task_summary: string;
  intent: "analyze" | "compare" | "quality" | "report";
  requested_tools?: ("RUN_CNN" | "RUN_RF" | "RUN_LR" | "ANALYZE_RR" | "RUN_FUSION" | "CHECK_QUALITY" | "ANALYZE_MORPHOLOGY")[];
  requested_budget?: number | null;
}
export interface ActionSchema {
  action: "RUN_CNN" | "RUN_RF" | "RUN_LR" | "ANALYZE_RR" | "RUN_FUSION" | "CHECK_QUALITY" | "ANALYZE_MORPHOLOGY" | "ACCEPT" | "ABSTAIN";
}
export interface ClaimSchema {
  evidence_id: string;
  value: number;
  fact_id: string;
  unit: string;
  numeric_format?: "raw" | "percent";
}
export interface ReportSchema {
  summary: string;
  claims: (ClaimSchema)[];
}
export interface FactSchema {
  fact_id: string;
  evidence_id: string;
  task_id: string;
  source_tool: string;
  field: string;
  value: number;
  unit: string;
}
export interface EvidenceSchema {
  task_id: string;
  facts: (FactSchema)[];
}
export interface ToolResultSchema {
  task_id: string;
  evidence_id: string;
  source_tool: "RUN_CNN" | "RUN_RF" | "RUN_LR" | "ANALYZE_RR" | "RUN_FUSION" | "CHECK_QUALITY" | "ANALYZE_MORPHOLOGY";
  status: "Completed" | "Failed";
  values: (number | null)[];
  elapsed_ms: number;
}
export interface SessionSchema {
  session_id: string;
  title: string;
  task_ids?: (string)[];
}
export interface TaskCompletion {
  workflow_completed: boolean;
  task_requirement_met: boolean;
  tools_completed: boolean;
  classification_completed: boolean;
  report_completed: boolean;
  schema_valid: boolean;
  evidence_valid: boolean;
  numeric_consistent: boolean;
}
