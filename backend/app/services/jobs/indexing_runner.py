import uuid

from app.core.database import SessionLocal
from app.services.intelligence.indexer import run_repository_indexing


def execute_indexing_job_in_background(
    repository_id: uuid.UUID,
    version_id: uuid.UUID,
    job_id: uuid.UUID,
) -> None:
    """Create a dedicated DB session for FastAPI BackgroundTasks indexing execution."""
    db = SessionLocal()
    try:
        run_repository_indexing(
            db=db,
            repository_id=repository_id,
            version_id=version_id,
            job_id=job_id,
        )
    finally:
        db.close()
