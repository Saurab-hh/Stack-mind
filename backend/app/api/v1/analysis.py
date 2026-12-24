import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.intelligence import _get_latest_ingested_version
from app.api.v1.repositories import _get_owned_repository
from app.core.database import get_db
from app.models.analysis import (
    AnalysisSession,
    BugFinding,
    CodeReview,
    GeneratedTest,
    ProposedPatch,
)
from app.models.repository import Repository, RepositoryVersion
from app.models.user import User
from app.schemas.analysis import (
    AnalysisRunRequest,
    AnalysisSessionResponse,
    BugAnalysisRunResponse,
    BugFindingResponse,
    BugStatusUpdateRequest,
    CodeReviewResponse,
    CodeReviewRunResponse,
    GeneratedTestResponse,
    PatchApprovalRequest,
    ProposedPatchResponse,
    RepairRunResponse,
    TestGenerateRequest,
    TestGenRunResponse,
)
from app.services.agents.orchestrator import execute_agent_workflow
from app.services.llm.provider import LLMConfigError, LLMProviderError

router = APIRouter(tags=["AI Agents & Analysis"])


def _handle_workflow_error(exc: Exception) -> None:
    if isinstance(exc, LLMConfigError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    if isinstance(exc, LLMProviderError):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"Agent execution failed: {exc}",
    ) from exc


def _get_owned_bug(
    db: Session, bug_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[BugFinding, RepositoryVersion, Repository]:
    bug = db.scalar(select(BugFinding).where(BugFinding.id == bug_id))
    if bug is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bug finding not found.")
    version = db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.id == bug.repository_version_id)
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Repository version not found."
        )
    repo = _get_owned_repository(db, version.repository_id, user_id)
    return bug, version, repo


@router.post(
    "/repositories/{repo_id}/analysis/bugs",
    response_model=BugAnalysisRunResponse,
    summary="Run LangGraph Bug Detection Agent (deterministic AST + optional LLM triage)",
)
def run_bug_detection(
    repo_id: uuid.UUID,
    payload: AnalysisRunRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BugAnalysisRunResponse:
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    try:
        session, artifacts = execute_agent_workflow(
            db=db,
            user=current_user,
            repo=repo,
            version=version,
            task_type="bug_scan",
            target_files=payload.target_files if payload else None,
        )
    except Exception as exc:
        _handle_workflow_error(exc)
    return BugAnalysisRunResponse(
        session=AnalysisSessionResponse.model_validate(session),
        findings=[BugFindingResponse.model_validate(b) for b in artifacts["bugs"]],
    )


@router.post(
    "/repositories/{repo_id}/analysis/security",
    response_model=BugAnalysisRunResponse,
    summary="Run LangGraph Security Analysis Agent (static security rules + optional LLM triage)",
)
def run_security_analysis(
    repo_id: uuid.UUID,
    payload: AnalysisRunRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BugAnalysisRunResponse:
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    try:
        session, artifacts = execute_agent_workflow(
            db=db,
            user=current_user,
            repo=repo,
            version=version,
            task_type="security_scan",
            target_files=payload.target_files if payload else None,
        )
    except Exception as exc:
        _handle_workflow_error(exc)
    return BugAnalysisRunResponse(
        session=AnalysisSessionResponse.model_validate(session),
        findings=[BugFindingResponse.model_validate(b) for b in artifacts["bugs"]],
    )


@router.post(
    "/repositories/{repo_id}/analysis/review",
    response_model=CodeReviewRunResponse,
    summary="Run LangGraph Code Review Agent",
)
def run_code_review(
    repo_id: uuid.UUID,
    payload: AnalysisRunRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeReviewRunResponse:
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    try:
        session, artifacts = execute_agent_workflow(
            db=db,
            user=current_user,
            repo=repo,
            version=version,
            task_type="code_review",
            target_files=payload.target_files if payload else None,
            pr_number=payload.pr_number if payload else None,
        )
    except Exception as exc:
        _handle_workflow_error(exc)
    return CodeReviewRunResponse(
        session=AnalysisSessionResponse.model_validate(session),
        comments=[CodeReviewResponse.model_validate(r) for r in artifacts["reviews"]],
    )


@router.post(
    "/repositories/{repo_id}/tests/generate",
    response_model=TestGenRunResponse,
    summary="Run LangGraph Test Generation Agent",
)
def generate_unit_tests(
    repo_id: uuid.UUID,
    payload: TestGenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TestGenRunResponse:
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    bug_row = None
    if payload and payload.bug_finding_id:
        bug_row, _, _ = _get_owned_bug(db, payload.bug_finding_id, current_user.id)
    try:
        session, artifacts = execute_agent_workflow(
            db=db,
            user=current_user,
            repo=repo,
            version=version,
            task_type="test_gen",
            target_files=payload.target_files if payload else None,
            bug_finding=bug_row,
        )
    except Exception as exc:
        _handle_workflow_error(exc)
    if artifacts["test"] is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TestGenerationAgent did not produce a test suite.",
        )
    return TestGenRunResponse(
        session=AnalysisSessionResponse.model_validate(session),
        test=GeneratedTestResponse.model_validate(artifacts["test"]),
    )


@router.post(
    "/bugs/{bug_id}/repair",
    response_model=RepairRunResponse,
    summary="Run LangGraph Code Repair Agent to propose a minimal unified diff",
)
def propose_bug_repair(
    bug_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepairRunResponse:
    bug, version, repo = _get_owned_bug(db, bug_id, current_user.id)
    try:
        session, artifacts = execute_agent_workflow(
            db=db,
            user=current_user,
            repo=repo,
            version=version,
            task_type="repair",
            bug_finding=bug,
        )
    except Exception as exc:
        _handle_workflow_error(exc)
    if artifacts["patch"] is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="CodeRepairAgent did not produce a patch.",
        )
    return RepairRunResponse(
        session=AnalysisSessionResponse.model_validate(session),
        patch=ProposedPatchResponse.model_validate(artifacts["patch"]),
    )


@router.get(
    "/repositories/{repo_id}/analysis/sessions",
    response_model=list[AnalysisSessionResponse],
    summary="List agent analysis sessions for a repository",
)
def list_analysis_sessions(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AnalysisSessionResponse]:
    _get_owned_repository(db, repo_id, current_user.id)
    rows = db.scalars(
        select(AnalysisSession)
        .join(RepositoryVersion, AnalysisSession.repository_version_id == RepositoryVersion.id)
        .where(RepositoryVersion.repository_id == repo_id)
        .order_by(desc(AnalysisSession.created_at))
        .limit(50)
    ).all()
    return [AnalysisSessionResponse.model_validate(r) for r in rows]


@router.get(
    "/analysis/sessions/{session_id}",
    response_model=AnalysisSessionResponse,
    summary="Get analysis session details and agent execution logs",
)
def get_analysis_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisSessionResponse:
    session = db.scalar(select(AnalysisSession).where(AnalysisSession.id == session_id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    version = db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.id == session.repository_version_id)
    )
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found.")
    _get_owned_repository(db, version.repository_id, current_user.id)
    return AnalysisSessionResponse.model_validate(session)


@router.get(
    "/repositories/{repo_id}/bugs",
    response_model=list[BugFindingResponse],
    summary="List bug and security findings for a repository",
)
def list_bug_findings(
    repo_id: uuid.UUID,
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BugFindingResponse]:
    _get_owned_repository(db, repo_id, current_user.id)
    stmt = (
        select(BugFinding)
        .join(RepositoryVersion, BugFinding.repository_version_id == RepositoryVersion.id)
        .where(RepositoryVersion.repository_id == repo_id)
    )
    if severity:
        stmt = stmt.where(BugFinding.severity == severity)
    if category:
        stmt = stmt.where(BugFinding.category == category)
    if status_filter:
        stmt = stmt.where(BugFinding.status == status_filter)
    rows = db.scalars(stmt.order_by(desc(BugFinding.created_at))).all()
    return [BugFindingResponse.model_validate(r) for r in rows]


@router.patch(
    "/bugs/{bug_id}",
    response_model=BugFindingResponse,
    summary="Update bug finding status",
)
def update_bug_status(
    bug_id: uuid.UUID,
    payload: BugStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BugFindingResponse:
    bug, _, _ = _get_owned_bug(db, bug_id, current_user.id)
    bug.status = payload.status
    db.commit()
    db.refresh(bug)
    return BugFindingResponse.model_validate(bug)


@router.get(
    "/repositories/{repo_id}/reviews",
    response_model=list[CodeReviewResponse],
    summary="List code review comments for a repository",
)
def list_code_reviews(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CodeReviewResponse]:
    _get_owned_repository(db, repo_id, current_user.id)
    rows = db.scalars(
        select(CodeReview)
        .join(AnalysisSession, CodeReview.session_id == AnalysisSession.id)
        .join(RepositoryVersion, AnalysisSession.repository_version_id == RepositoryVersion.id)
        .where(RepositoryVersion.repository_id == repo_id)
        .order_by(desc(CodeReview.created_at))
    ).all()
    return [CodeReviewResponse.model_validate(r) for r in rows]


@router.get(
    "/repositories/{repo_id}/tests",
    response_model=list[GeneratedTestResponse],
    summary="List generated unit test suites for a repository",
)
def list_generated_tests(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GeneratedTestResponse]:
    _get_owned_repository(db, repo_id, current_user.id)
    rows = db.scalars(
        select(GeneratedTest)
        .join(AnalysisSession, GeneratedTest.session_id == AnalysisSession.id)
        .join(RepositoryVersion, AnalysisSession.repository_version_id == RepositoryVersion.id)
        .where(RepositoryVersion.repository_id == repo_id)
        .order_by(desc(GeneratedTest.created_at))
    ).all()
    return [GeneratedTestResponse.model_validate(r) for r in rows]


@router.get(
    "/repositories/{repo_id}/patches",
    response_model=list[ProposedPatchResponse],
    summary="List proposed code repair patches for a repository",
)
def list_proposed_patches(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProposedPatchResponse]:
    _get_owned_repository(db, repo_id, current_user.id)
    rows = db.scalars(
        select(ProposedPatch)
        .join(AnalysisSession, ProposedPatch.session_id == AnalysisSession.id)
        .join(RepositoryVersion, AnalysisSession.repository_version_id == RepositoryVersion.id)
        .where(RepositoryVersion.repository_id == repo_id)
        .order_by(desc(ProposedPatch.created_at))
    ).all()
    return [ProposedPatchResponse.model_validate(r) for r in rows]


@router.post(
    "/patches/{patch_id}/approve",
    response_model=ProposedPatchResponse,
    summary="Human approval or rejection of a proposed code patch",
)
def approve_or_reject_patch(
    patch_id: uuid.UUID,
    payload: PatchApprovalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProposedPatchResponse:
    patch = db.scalar(select(ProposedPatch).where(ProposedPatch.id == patch_id))
    if patch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patch not found.")
    _, _, _ = _get_owned_bug(db, patch.bug_finding_id, current_user.id)
    patch.approval_status = payload.decision
    patch.approved_by = current_user.id
    patch.approved_at = datetime.now(UTC)
    db.commit()
    db.refresh(patch)
    return ProposedPatchResponse.model_validate(patch)
