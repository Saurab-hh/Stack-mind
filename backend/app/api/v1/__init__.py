from fastapi import APIRouter

from app.api.v1 import (
    analysis,
    analytics,
    auth,
    chat,
    github,
    health,
    intelligence,
    repositories,
    verification,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(github.router)
api_router.include_router(repositories.router)
api_router.include_router(intelligence.router)
api_router.include_router(chat.router)
api_router.include_router(analysis.router)
api_router.include_router(verification.router)
api_router.include_router(analytics.router)
