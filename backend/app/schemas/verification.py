import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.analysis import ProposedPatchResponse


class TestExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repository_version_id: uuid.UUID
    generated_test_id: uuid.UUID | None = None
    proposed_patch_id: uuid.UUID | None = None
    is_baseline: bool
    status: str
    exit_code: int | None = None
    stdout: str
    stderr: str
    duration_ms: int | None = None
    regression_detected: bool
    created_at: datetime


class PatchVerifyResponse(BaseModel):
    patch: ProposedPatchResponse
    patched_execution: TestExecutionResponse
    baseline_execution: TestExecutionResponse | None = None
    verification_summary: str
