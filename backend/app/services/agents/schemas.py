from typing import Literal

from pydantic import BaseModel, Field


class LLMBugItem(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    severity: Literal["critical", "high", "medium", "low"]
    confidence: Literal["confirmed", "suspected"]
    category: str = Field(default="logic_error", max_length=64)
    file_path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    root_cause: str
    verification_evidence: str = ""
    suggested_fix: str = ""


class LLMBugReport(BaseModel):
    summary: str
    findings: list[LLMBugItem] = Field(default_factory=list)


class LLMReviewItem(BaseModel):
    file_path: str
    line_number: int | None = Field(default=None, ge=1)
    severity: Literal["major", "minor", "suggestion", "praise"]
    category: Literal["maintainability", "performance", "style", "correctness"] = "maintainability"
    comment: str
    suggestion_snippet: str | None = None


class LLMCodeReviewReport(BaseModel):
    summary: str
    comments: list[LLMReviewItem] = Field(default_factory=list)


class LLMTestSuite(BaseModel):
    test_file_path: str
    framework: str = "pytest"
    test_code: str
    edge_cases_covered: list[str] = Field(default_factory=list)
    summary: str = ""


class LLMPatchProposal(BaseModel):
    unified_diff: str
    explanation: str
    affected_files: list[str] = Field(default_factory=list)
