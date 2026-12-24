import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.repository import IndexingJob, Repository, RepositoryFile, RepositoryVersion
from app.models.user import User
from app.schemas.repository import (
    IndexingJobResponse,
    IngestTriggerRequest,
    RepositoryConnectRequest,
    RepositoryFileContentResponse,
    RepositoryFileListResponse,
    RepositoryFileSummary,
    RepositoryResponse,
    RepositoryVersionResponse,
)
from app.services.github_service import (
    GitHubAccessError,
    GitHubAuthError,
    fetch_repository_metadata,
    get_decrypted_github_token,
)
from app.services.ingestion.url_validator import InvalidGitHubRepoError, parse_github_repo_input
from app.services.jobs.ingestion_runner import execute_ingestion_job_in_background

router = APIRouter(prefix="/repositories", tags=["Repositories & Ingestion"])


def _get_owned_repository(db: Session, repo_id: uuid.UUID, user_id: uuid.UUID) -> Repository:
    repo = db.scalar(select(Repository).where(Repository.id == repo_id))
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    if repo.owner_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this repository.",
        )
    return repo


def _get_latest_version_and_job(
    db: Session, repository_id: uuid.UUID
) -> tuple[RepositoryVersion | None, IndexingJob | None]:
    latest_version = db.scalar(
        select(RepositoryVersion)
        .where(
            RepositoryVersion.repository_id == repository_id,
            ~RepositoryVersion.commit_sha.startswith("pending-"),
        )
        .order_by(desc(RepositoryVersion.created_at))
        .limit(1)
    )
    latest_job = db.scalar(
        select(IndexingJob)
        .join(RepositoryVersion, IndexingJob.repository_version_id == RepositoryVersion.id)
        .where(RepositoryVersion.repository_id == repository_id)
        .order_by(desc(IndexingJob.created_at))
        .limit(1)
    )
    return latest_version, latest_job


def _to_repository_response(db: Session, repo: Repository) -> RepositoryResponse:
    latest_version, latest_job = _get_latest_version_and_job(db, repo.id)
    return RepositoryResponse(
        id=repo.id,
        github_repo_id=repo.github_repo_id,
        full_name=repo.full_name,
        html_url=repo.html_url,
        clone_url=repo.clone_url,
        description=repo.description,
        default_branch=repo.default_branch,
        is_private=repo.is_private,
        size_kb=repo.size_kb,
        primary_language=repo.primary_language,
        language_stats=repo.language_stats,
        ingestion_status=repo.ingestion_status,
        last_ingested_at=repo.last_ingested_at,
        created_at=repo.created_at,
        latest_version=(
            RepositoryVersionResponse.model_validate(latest_version) if latest_version else None
        ),
        latest_job=IndexingJobResponse.model_validate(latest_job) if latest_job else None,
    )


def _create_pending_job(
    db: Session, repo: Repository, branch: str | None = None
) -> IndexingJob:
    placeholder = RepositoryVersion(
        repository_id=repo.id,
        commit_sha=f"pending-{uuid.uuid4().hex[:32]}",
        branch=branch or repo.default_branch,
        local_path="managed-db-snapshot",
        index_status="PENDING",
    )
    db.add(placeholder)
    db.flush()

    job = IndexingJob(
        repository_version_id=placeholder.id,
        status="PENDING",
        progress_pct=5,
        stage_detail="Queued for repository ingestion.",
    )
    db.add(job)
    repo.ingestion_status = "PENDING"
    db.commit()
    db.refresh(job)
    return job


@router.post(
    "",
    response_model=RepositoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Connect a GitHub repository and optionally queue ingestion",
)
def connect_repository(
    payload: RepositoryConnectRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Validate GitHub repository URL/access, persist metadata, and optionally start ingestion."""
    settings = get_settings()
    try:
        parsed = parse_github_repo_input(payload.repository)
    except InvalidGitHubRepoError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    existing = db.scalar(
        select(Repository).where(
            Repository.owner_id == current_user.id,
            Repository.full_name == parsed.full_name,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Repository '{parsed.full_name}' is already connected.",
        )

    try:
        token = get_decrypted_github_token(db=db, user_id=current_user.id)
        metadata = fetch_repository_metadata(
            owner=parsed.owner, name=parsed.name, access_token=token
        )
    except GitHubAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except GitHubAccessError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if metadata.size_kb > settings.MAX_REPO_SIZE_MB * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=(
                f"Repository size ({metadata.size_kb} KB) exceeds limit of "
                f"{settings.MAX_REPO_SIZE_MB} MB."
            ),
        )

    repo = Repository(
        owner_id=current_user.id,
        github_repo_id=metadata.github_repo_id,
        full_name=metadata.full_name,
        html_url=metadata.html_url,
        clone_url=metadata.clone_url,
        description=metadata.description,
        default_branch=metadata.default_branch,
        is_private=metadata.is_private,
        size_kb=metadata.size_kb,
        primary_language=metadata.primary_language,
        language_stats={},
        ingestion_status="PENDING",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    if payload.auto_ingest:
        job = _create_pending_job(db=db, repo=repo)
        background_tasks.add_task(
            execute_ingestion_job_in_background,
            repository_id=repo.id,
            job_id=job.id,
            branch=repo.default_branch,
        )

    return _to_repository_response(db, repo)


@router.get("", response_model=list[RepositoryResponse], summary="List connected repositories")
def list_repositories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RepositoryResponse]:
    """Return all repositories connected by the authenticated user."""
    repos = db.scalars(
        select(Repository)
        .where(Repository.owner_id == current_user.id)
        .order_by(desc(Repository.created_at))
    ).all()
    return [_to_repository_response(db, r) for r in repos]


@router.get("/{repo_id}", response_model=RepositoryResponse, summary="Get repository metadata")
def get_repository(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Return detailed metadata, language distribution, and latest ingestion job status."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    return _to_repository_response(db, repo)


@router.delete(
    "/{repo_id}",
    status_code=status.HTTP_200_OK,
    summary="Disconnect and delete a repository",
)
def delete_repository(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Remove connected repository and associated versions, files, and jobs."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    db.delete(repo)
    db.commit()
    return {"deleted": True}


@router.post(
    "/{repo_id}/ingest",
    response_model=IndexingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Initiate or retry background repository ingestion",
)
def trigger_ingestion(
    repo_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    payload: IngestTriggerRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndexingJobResponse:
    """Queue asynchronous repository cloning, filtering, language detection, and extraction."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    branch = payload.branch if payload and payload.branch else repo.default_branch
    job = _create_pending_job(db=db, repo=repo, branch=branch)
    background_tasks.add_task(
        execute_ingestion_job_in_background,
        repository_id=repo.id,
        job_id=job.id,
        branch=branch,
    )
    return IndexingJobResponse.model_validate(job)


@router.get(
    "/{repo_id}/jobs/{job_id}",
    response_model=IndexingJobResponse,
    summary="Get ingestion job status and progress",
)
def get_ingestion_job_status(
    repo_id: uuid.UUID,
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndexingJobResponse:
    """Poll background ingestion progress and stage details."""
    _get_owned_repository(db, repo_id, current_user.id)
    job = db.scalar(
        select(IndexingJob)
        .join(RepositoryVersion, IndexingJob.repository_version_id == RepositoryVersion.id)
        .where(
            IndexingJob.id == job_id,
            RepositoryVersion.repository_id == repo_id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found."
        )
    return IndexingJobResponse.model_validate(job)


@router.get(
    "/{repo_id}/files",
    response_model=RepositoryFileListResponse,
    summary="List extracted source files for the latest ingested version",
)
def list_repository_files(
    repo_id: uuid.UUID,
    search: str | None = Query(default=None, max_length=200),
    language: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryFileListResponse:
    """List filtered source files extracted during the latest completed ingestion."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    latest_version, _ = _get_latest_version_and_job(db, repo.id)
    if latest_version is None:
        return RepositoryFileListResponse(
            repository_id=repo.id,
            commit_sha=None,
            total=0,
            items=[],
        )

    stmt = select(RepositoryFile).where(RepositoryFile.repository_version_id == latest_version.id)
    if language:
        stmt = stmt.where(RepositoryFile.language == language)
    if search:
        stmt = stmt.where(RepositoryFile.file_path.ilike(f"%{search}%"))
    stmt = stmt.order_by(RepositoryFile.file_path).limit(limit)

    files = db.scalars(stmt).all()
    return RepositoryFileListResponse(
        repository_id=repo.id,
        commit_sha=latest_version.commit_sha,
        total=latest_version.supported_files,
        items=[RepositoryFileSummary.model_validate(f) for f in files],
    )


@router.get(
    "/{repo_id}/files/content",
    response_model=RepositoryFileContentResponse,
    summary="Read extracted file content safely by relative path",
)
def get_repository_file_content(
    repo_id: uuid.UUID,
    path: str = Query(..., min_length=1, max_length=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryFileContentResponse:
    """Retrieve extracted source code for a specific file in the latest ingested version."""
    if ".." in path.split("/") or path.startswith("/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
    repo = _get_owned_repository(db, repo_id, current_user.id)
    latest_version, _ = _get_latest_version_and_job(db, repo.id)
    if latest_version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository has no ingested commit snapshot yet.",
        )

    file_row = db.scalar(
        select(RepositoryFile).where(
            RepositoryFile.repository_version_id == latest_version.id,
            RepositoryFile.file_path == path,
        )
    )
    if file_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")

    return RepositoryFileContentResponse(
        file_path=file_row.file_path,
        language=file_row.language,
        size_bytes=file_row.size_bytes,
        line_count=file_row.line_count,
        content=file_row.content,
    )
