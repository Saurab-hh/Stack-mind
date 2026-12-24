import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RepositoryConnectRequest(BaseModel):
    repository: str = Field(
        min_length=3,
        max_length=300,
        description="GitHub URL (https://github.com/owner/repo) or owner/repo slug.",
    )
    auto_ingest: bool = True


class IngestTriggerRequest(BaseModel):
    branch: str | None = Field(default=None, max_length=100)


class IndexingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repository_version_id: uuid.UUID
    status: str
    progress_pct: int
    stage_detail: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class RepositoryVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    commit_sha: str
    branch: str
    index_status: str
    total_files: int
    supported_files: int
    created_at: datetime


class RepositoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    github_repo_id: int | None = None
    full_name: str
    html_url: str | None = None
    clone_url: str
    description: str | None = None
    default_branch: str
    is_private: bool
    size_kb: int | None = None
    primary_language: str | None = None
    language_stats: dict
    ingestion_status: str
    last_ingested_at: datetime | None = None
    created_at: datetime
    latest_version: RepositoryVersionResponse | None = None
    latest_job: IndexingJobResponse | None = None


class RepositoryFileSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_path: str
    language: str
    size_bytes: int
    line_count: int


class RepositoryFileListResponse(BaseModel):
    repository_id: uuid.UUID
    commit_sha: str | None = None
    total: int
    items: list[RepositoryFileSummary]


class RepositoryFileContentResponse(BaseModel):
    file_path: str
    language: str
    size_bytes: int
    line_count: int
    content: str
