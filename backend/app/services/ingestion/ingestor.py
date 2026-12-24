import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.repository import IndexingJob, Repository, RepositoryFile, RepositoryVersion
from app.services.github_service import get_decrypted_github_token
from app.services.ingestion.file_filter import scan_and_filter_repository
from app.services.ingestion.git_runner import shallow_clone_repository
from app.services.ingestion.language_detector import compute_language_stats

logger = get_logger("stackmind.ingestion")


def _update_job(
    db: Session,
    job: IndexingJob,
    status: str,
    progress_pct: int,
    stage_detail: str | None = None,
    error_message: str | None = None,
    completed: bool = False,
) -> None:
    job.status = status
    job.progress_pct = progress_pct
    if stage_detail is not None:
        job.stage_detail = stage_detail
    if error_message is not None:
        job.error_message = error_message
    if completed:
        job.completed_at = datetime.now(UTC)
    db.commit()


def run_repository_ingestion(
    db: Session,
    repository_id: uuid.UUID,
    job_id: uuid.UUID,
    branch: str | None = None,
) -> None:
    """Execute the full repository ingestion workflow in a controlled temporary directory."""
    settings = get_settings()
    repo = db.scalar(select(Repository).where(Repository.id == repository_id))
    job = db.scalar(select(IndexingJob).where(IndexingJob.id == job_id))
    if repo is None or job is None:
        logger.error("Ingestion aborted: missing repository=%s or job=%s", repository_id, job_id)
        return

    base_tmp_root = Path(settings.STORAGE_REPOS_DIR).resolve() / "tmp"
    base_tmp_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="ingest_", dir=str(base_tmp_root)))

    try:
        job.started_at = datetime.now(UTC)
        repo.ingestion_status = "CLONING"
        _update_job(db, job, "CLONING", 15, f"Cloning {repo.full_name}...")

        access_token = get_decrypted_github_token(db, repo.owner_id)
        target_branch = branch or repo.default_branch
        clone_dest = tmp_dir / "repo"

        cloned = shallow_clone_repository(
            clone_url=repo.clone_url,
            dest_dir=clone_dest,
            branch=target_branch,
            access_token=access_token,
            timeout_seconds=settings.INGESTION_TIMEOUT_SECONDS,
        )

        # Ensure RepositoryVersion exists for the real cloned commit SHA
        version = db.scalar(
            select(RepositoryVersion).where(
                RepositoryVersion.repository_id == repo.id,
                RepositoryVersion.commit_sha == cloned.commit_sha,
            )
        )
        placeholder_version = db.scalar(
            select(RepositoryVersion).where(RepositoryVersion.id == job.repository_version_id)
        )

        if version is None:
            if placeholder_version is not None and placeholder_version.commit_sha.startswith(
                "pending-"
            ):
                placeholder_version.commit_sha = cloned.commit_sha
                placeholder_version.branch = cloned.branch
                version = placeholder_version
            else:
                version = RepositoryVersion(
                    repository_id=repo.id,
                    commit_sha=cloned.commit_sha,
                    branch=cloned.branch,
                    local_path="managed-db-snapshot",
                    index_status="PENDING",
                )
                db.add(version)
                db.flush()
                job.repository_version_id = version.id
        else:
            job.repository_version_id = version.id
            db.flush()
            if (
                placeholder_version is not None
                and placeholder_version.id != version.id
                and placeholder_version.commit_sha.startswith("pending-")
            ):
                db.delete(placeholder_version)
                db.flush()

        repo.ingestion_status = "SCANNING"
        _update_job(
            db,
            job,
            "SCANNING",
            40,
            f"Scanning repository at commit {cloned.commit_sha[:7]}...",
        )

        repo.ingestion_status = "FILTERING"
        _update_job(db, job, "FILTERING", 60, "Applying .gitignore and security filters...")

        filter_result = scan_and_filter_repository(
            repo_root=clone_dest,
            max_file_size_kb=settings.MAX_FILE_SIZE_KB,
            max_repo_size_mb=settings.MAX_REPO_SIZE_MB,
        )

        repo.ingestion_status = "EXTRACTING"
        _update_job(
            db,
            job,
            "EXTRACTING",
            80,
            f"Extracting {len(filter_result.retained_files)} source files...",
        )

        primary_lang, lang_stats = compute_language_stats(
            [(f.language, f.size_bytes) for f in filter_result.retained_files]
        )

        # Replace existing extracted files for this version atomically
        db.execute(
            delete(RepositoryFile).where(RepositoryFile.repository_version_id == version.id)
        )
        for item in filter_result.retained_files:
            db.add(
                RepositoryFile(
                    repository_version_id=version.id,
                    file_path=item.relative_path,
                    language=item.language,
                    size_bytes=item.size_bytes,
                    line_count=item.line_count,
                    content=item.content,
                )
            )

        version.total_files = filter_result.total_scanned
        version.supported_files = len(filter_result.retained_files)
        # Code intelligence indexing has not run yet for this ingested snapshot.
        version.index_status = "PENDING"

        repo.primary_language = primary_lang or repo.primary_language
        repo.language_stats = lang_stats
        repo.last_ingested_at = datetime.now(UTC)
        repo.ingestion_status = "COMPLETED"

        _update_job(
            db,
            job,
            "COMPLETED",
            100,
            (
                f"Ingested {len(filter_result.retained_files)} files "
                f"({filter_result.ignored_count} filtered) at {cloned.commit_sha[:7]}."
            ),
            completed=True,
        )
        logger.info(
            "Ingestion completed for %s (%s): %d/%d files retained",
            repo.full_name,
            cloned.commit_sha[:7],
            len(filter_result.retained_files),
            filter_result.total_scanned,
        )
    except Exception as exc:
        db.rollback()
        logger.error("Ingestion failed for repository %s: %s", repository_id, exc)
        failed_repo = db.scalar(select(Repository).where(Repository.id == repository_id))
        failed_job = db.scalar(select(IndexingJob).where(IndexingJob.id == job_id))
        if failed_repo is not None:
            failed_repo.ingestion_status = "FAILED"
        if failed_job is not None:
            _update_job(
                db,
                failed_job,
                "FAILED",
                failed_job.progress_pct,
                stage_detail="Ingestion failed.",
                error_message=str(exc),
                completed=True,
            )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
