"""Versioned, strict contracts shared by API, prompts, validation and generated frontend types."""
from enum import Enum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Tool = Literal['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY']
Action = Literal['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY','ACCEPT','ABSTAIN']

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Stage(str, Enum):
    TASK_PARSING='TASK_PARSING'
    ACTION_SELECTION='ACTION_SELECTION'
    EVIDENCE_SUMMARIZATION='EVIDENCE_SUMMARIZATION'
    REPORT_GENERATION='REPORT_GENERATION'
    MULTI_TURN_UPDATE='MULTI_TURN_UPDATE'

class TaskSchema(StrictModel):
    task_summary: str = Field(min_length=1,max_length=400)
    intent: Literal['analyze','compare','quality','report']
    requested_tools: list[Tool] = Field(default_factory=list,max_length=7)
    requested_budget: float | None = Field(default=None,gt=0,le=2,allow_inf_nan=False)

class ClaimSchema(StrictModel):
    evidence_id: str
    value: float = Field(allow_inf_nan=False)
    fact_id: str
    unit: str
    numeric_format: Literal['raw','percent'] = 'raw'

class ReportSchema(StrictModel):
    summary: str = Field(min_length=1,max_length=1500)
    claims: list[ClaimSchema] = Field(max_length=20)

class ActionSchema(StrictModel):
    action: Action

class FactSchema(StrictModel):
    fact_id: str
    evidence_id: str
    task_id: str
    source_tool: str
    field: str
    value: float = Field(allow_inf_nan=False)
    unit: str

class EvidenceSchema(StrictModel):
    task_id: str
    facts: list[FactSchema]

class ToolResultSchema(StrictModel):
    task_id: str
    evidence_id: str
    source_tool: Tool
    status: Literal['Completed','Failed']
    values: list[float | None]
    elapsed_ms: float = Field(ge=0,allow_inf_nan=False)

class SessionSchema(StrictModel):
    session_id: str
    title: str = Field(max_length=100)
    task_ids: list[str] = Field(default_factory=list)

STAGE_SCHEMAS = {
    Stage.TASK_PARSING: TaskSchema, Stage.MULTI_TURN_UPDATE: TaskSchema,
    Stage.ACTION_SELECTION: ActionSchema, Stage.EVIDENCE_SUMMARIZATION: ReportSchema,
    Stage.REPORT_GENERATION: ReportSchema,
}
SCHEMAS = {c.__name__: c for c in (TaskSchema,ActionSchema,ReportSchema,EvidenceSchema,ToolResultSchema,SessionSchema)}


def allowed_action_schema(allowed):
    """Narrow the actual ActionSchema to the current mask; never widen legal actions."""
    from pydantic import create_model
    choices=tuple(allowed)
    if not choices:raise ValueError('No legal action available')
    if len(set(choices))!=len(choices):raise ValueError('Duplicate legal actions')
    global_actions=ActionSchema.model_json_schema()['properties']['action']['enum']
    if not set(choices)<=set(global_actions):raise ValueError('Unknown action in mask')
    literal=Literal.__getitem__(choices)
    return create_model('ActionSchema',__base__=ActionSchema,action=(literal,...))
