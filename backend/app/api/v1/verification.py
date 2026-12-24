import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.repositories import _get_owned_repository
from app.core.database import get_db
from app.models.analysis import (
    AnalysisSession,
    GeneratedTest,
    ProposedPatch,
    TestExecution,
)
from app.models.repository import Repository, RepositoryVersion
from app.models.user import User
from app.schemas.analysis import ProposedPatchResponse
from app.schemas.verification import PatchVerifyResponse, TestExecutionResponse
from app.services.verification.verifier import execute_generated_test, verify_approved_patch

router = APIRouter(tags=["Automated Verification & Sandbox"])


def _get_owned_version_by_session(
    db: Session, session_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[Repository, RepositoryVersion]:
    session_row = db.scalar(select(AnalysisSession).where(AnalysisSession.id == session_id))
    if session_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Analysis session not found."
        )
    version = db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.id == session_row.repository_version_id)
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Repository version not found."
        )
    repo = _get_owned_repository(db, version.repository_id, user_id)
    return repo, version


@router.post(
    "/tests/{test_id}/execute",
    response_model=TestExecutionResponse,
    summary="Execute generated test inside an isolated Docker sandbox",
)
def execute_test_endpoint(
    test_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TestExecutionResponse:
    generated_test = db.scalar(select(GeneratedTest).where(GeneratedTest.id == test_id))
    if generated_test is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Generated test not found."
        )
    _, version = _get_owned_version_by_session(db, generated_test.session_id, current_user.id)
    try:
        execution = execute_generated_test(
            db=db,
            user=current_user,
            generated_test=generated_test,
            version=version,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TestExecutionResponse.model_validate(execution)


@router.post(
    "/patches/{patch_id}/verify",
    response_model=PatchVerifyResponse,
    summary="Verify an approved patch inside an isolated Docker sandbox",
)
def verify_patch_endpoint(
    patch_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PatchVerifyResponse:
    patch = db.scalar(select(ProposedPatch).where(ProposedPatch.id == patch_id))
    if patch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patch not found.")
    repo, version = _get_owned_version_by_session(db, patch.session_id, current_user.id)
    try:
        updated_patch, patched_exec, baseline_exec, summary = verify_approved_patch(
            db=db,
            user=current_user,
            repo=repo,
            version=version,
            patch=patch,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return PatchVerifyResponse(
        patch=ProposedPatchResponse.model_validate(updated_patch),
        patched_execution=TestExecutionResponse.model_validate(patched_exec),
        baseline_execution=(
            TestExecutionResponse.model_validate(baseline_exec)
            if baseline_exec is not None
            else None
        ),
        verification_summary=summary,
    )


@router.get(
    "/executions/{execution_id}",
    response_model=TestExecutionResponse,
    summary="Get details of a sandbox execution",
)
def get_execution_endpoint(
    execution_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TestExecutionResponse:
    execution = db.scalar(select(TestExecution).where(TestExecution.id == execution_id))
    if execution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found.")
    version = db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.id == execution.repository_version_id)
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Repository version not found."
        )
    _get_owned_repository(db, version.repository_id, current_user.id)
    return TestExecutionResponse.model_validate(execution)


@router.get(
    "/repositories/{repo_id}/executions",
    response_model=list[TestExecutionResponse],
    summary="List sandbox test and patch executions for a repository",
)
def list_repository_executions_endpoint(
    repo_id: uuid.UUID,
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[TestExecutionResponse]:
    _get_owned_repository(db, repo_id, current_user.id)
    version_ids = list(
        db.scalars(
            select(RepositoryVersion.id).where(RepositoryVersion.repository_id == repo_id)
        ).all()
    )
    if not version_ids:
        return []
    rows = list(
        db.scalars(
            select(TestExecution)
            .where(TestExecution.repository_version_id.in_(version_ids))
            .order_by(desc(TestExecution.created_at))
            .limit(limit)
        ).all()
    )
    return [TestExecutionResponse.model_validate(r) for r in rows]
