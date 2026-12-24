import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AnalysisRunRequest(BaseModel):
    target_files: list[str] | None = None
    pr_number: int | None = Field(default=None, ge=1)


class TestGenerateRequest(BaseModel):
    target_files: list[str] | None = None
    bug_finding_id: uuid.UUID | None = None


class BugStatusUpdateRequest(BaseModel):
    status: Literal["open", "patched", "dismissed"]


class PatchApprovalRequest(BaseModel):
    decision: Literal["approved", "rejected"]


class AgentExecutionLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_name: str
    step_order: int
    model_name: str | None = None
    input_summary: dict
    output_summary: dict
    prompt_tokens: int
    completion_tokens: int
    retrieval_latency_ms: int
    latency_ms: int
    estimated_cost_usd: float
    status: str
    error_detail: str | None = None
    created_at: datetime


class AnalysisSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repository_version_id: uuid.UUID
    analysis_type: str
    commit_sha: str
    model_provider: str | None = None
    model_name: str | None = None
    retrieval_config: dict
    experiment_metadata: dict
    target_scope: dict
    status: str
    total_tokens: int
    estimated_cost_usd: float
    total_latency_ms: int
    summary: str | None = None
    created_at: datetime
    agent_logs: list[AgentExecutionLogResponse] = Field(default_factory=list)


class BugFindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    repository_version_id: uuid.UUID
    title: str
    severity: str
    confidence: str
    category: str
    file_path: str
    start_line: int
    end_line: int
    code_snippet: str
    root_cause: str
    verification_evidence: str | None = None
    suggested_fix: str | None = None
    status: str
    created_at: datetime


class CodeReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    pr_number: int | None = None
    file_path: str
    line_number: int | None = None
    severity: str
    category: str
    comment: str
    suggestion_snippet: str | None = None
    created_at: datetime


class GeneratedTestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    bug_finding_id: uuid.UUID | None = None
    target_file: str
    test_file_path: str
    framework: str
    test_code: str
    edge_cases_covered: list[str]
    created_at: datetime


class ProposedPatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bug_finding_id: uuid.UUID
    session_id: uuid.UUID
    unified_diff: str
    explanation: str
    affected_files: list[str]
    impact_nodes: list[dict]
    approval_status: str
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None
    verification_status: str
    created_at: datetime


class BugAnalysisRunResponse(BaseModel):
    session: AnalysisSessionResponse
    findings: list[BugFindingResponse]


class CodeReviewRunResponse(BaseModel):
    session: AnalysisSessionResponse
    comments: list[CodeReviewResponse]


class TestGenRunResponse(BaseModel):
    session: AnalysisSessionResponse
    test: GeneratedTestResponse


class RepairRunResponse(BaseModel):
    session: AnalysisSessionResponse
    patch: ProposedPatchResponse
