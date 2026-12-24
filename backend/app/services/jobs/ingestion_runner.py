import uuid

from app.core.database import SessionLocal
from app.services.ingestion.ingestor import run_repository_ingestion


def execute_ingestion_job_in_background(
    repository_id: uuid.UUID,
    job_id: uuid.UUID,
    branch: str | None = None,
) -> None:
    """Create a dedicated DB session for FastAPI BackgroundTasks ingestion execution."""
    db = SessionLocal()
    try:
        run_repository_ingestion(db=db, repository_id=repository_id, job_id=job_id, branch=branch)
    finally:
        db.close()
