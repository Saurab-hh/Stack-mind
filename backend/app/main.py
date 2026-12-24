from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.api.v1.health import health_check
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.core.observability import RequestLatencyMiddleware

logger = get_logger("stackmind.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    setup_logging(settings.DEBUG)
    logger.info("Starting %s in %s mode", settings.APP_NAME, settings.APP_ENV)
    yield
    logger.info("Shutting down %s", settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        description="Autonomous Repository Intelligence and Software Repair Platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_URL, "http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestLatencyMiddleware)

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    app.add_api_route("/health", health_check, methods=["GET"], tags=["Health"])

    return app


app = create_app()
