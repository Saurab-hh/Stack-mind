import sys
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.core.database import check_database_connection
from app.core.logging import get_logger
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])
logger = get_logger("stackmind.health")


@router.get("/health", response_model=HealthResponse, summary="Service and database health check")
def health_check() -> HealthResponse:
    """Verify API readiness and PostgreSQL connectivity."""
    settings = get_settings()
    try:
        check_database_connection()
        db_status = "connected"
    except Exception as exc:
        logger.error("Database health check failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection failed: {exc}",
        ) from exc

    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        database=db_status,
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        timestamp=datetime.now(UTC),
    )
