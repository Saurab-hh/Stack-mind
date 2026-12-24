from datetime import datetime

from pydantic import BaseModel


class GitHubConnectUrlResponse(BaseModel):
    authorize_url: str


class GitHubAccountResponse(BaseModel):
    connected: bool
    github_user_id: int | None = None
    github_username: str | None = None
    token_scope: str | None = None
    connected_at: datetime | None = None


class GitHubRepoItem(BaseModel):
    github_repo_id: int
    full_name: str
    clone_url: str
    html_url: str
    description: str | None = None
    default_branch: str
    is_private: bool
    primary_language: str | None = None
    size_kb: int
