import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.analysis import (
    AnalysisSession,
    BugFinding,
    CodeReview,
    GeneratedTest,
    ProposedPatch,
    TestExecution,
)
from app.models.repository import CodeSymbol, Repository, RepositoryVersion
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    RetrievalEvalResponse,
    RetrievalSystemMetrics,
    SeverityCountItem,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Research"])

_DEFAULT_EVAL_RESULTS_PATH = (
    Path(__file__).resolve().parents[4] / "research" / "results" / "retrieval_eval_results.json"
)


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Aggregate user-scoped repository, agent, test, and repair analytics",
)
def get_analytics_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AnalyticsOverviewResponse:
    repos = list(
        db.scalars(select(Repository).where(Repository.owner_id == current_user.id)).all()
    )
    repo_ids = [r.id for r in repos]
    if not repo_ids:
        return AnalyticsOverviewResponse(
            repositories_count=0,
            indexed_repositories_count=0,
            total_chunks=0,
            total_symbols=0,
            total_bugs=0,
            bugs_by_severity=[
                SeverityCountItem(severity=s, count=0)
                for s in ("critical", "high", "medium", "low")
            ],
            total_reviews=0,
            total_tests=0,
            total_executions=0,
            test_pass_rate=0.0,
            total_patches=0,
            approved_patches=0,
            verified_patches=0,
            total_sessions=0,
            total_tokens=0,
            total_cost_usd=0.0,
            avg_latency_ms=0.0,
        )

    versions = list(
        db.scalars(
            select(RepositoryVersion).where(RepositoryVersion.repository_id.in_(repo_ids))
        ).all()
    )
    version_ids = [v.id for v in versions]
    indexed_repos = {v.repository_id for v in versions if v.index_status == "COMPLETED"}

    sessions = list(
        db.scalars(
            select(AnalysisSession).where(AnalysisSession.repository_version_id.in_(version_ids))
        ).all()
    )
    session_ids = [s.id for s in sessions]

    bugs = (
        list(db.scalars(select(BugFinding).where(BugFinding.session_id.in_(session_ids))).all())
        if session_ids
        else []
    )
    reviews = (
        list(db.scalars(select(CodeReview).where(CodeReview.session_id.in_(session_ids))).all())
        if session_ids
        else []
    )
    tests = (
        list(
            db.scalars(select(GeneratedTest).where(GeneratedTest.session_id.in_(session_ids))).all()
        )
        if session_ids
        else []
    )
    patches = (
        list(
            db.scalars(select(ProposedPatch).where(ProposedPatch.session_id.in_(session_ids))).all()
        )
        if session_ids
        else []
    )
    executions = (
        list(
            db.scalars(
                select(TestExecution).where(TestExecution.repository_version_id.in_(version_ids))
            ).all()
        )
        if version_ids
        else []
    )

    severity_counts = {sev: 0 for sev in ("critical", "high", "medium", "low")}
    for bug in bugs:
        sev = bug.severity.lower()
        severity_counts[sev] = severity_counts.get(sev, 0) + 1

    passed_execs = sum(1 for e in executions if e.status == "passed")
    pass_rate = round((passed_execs / len(executions)) * 100.0, 2) if executions else 0.0

    total_tokens = sum(s.total_tokens for s in sessions)
    total_cost = round(sum(float(s.estimated_cost_usd) for s in sessions), 6)
    avg_latency = (
        round(sum(s.total_latency_ms for s in sessions) / len(sessions), 2) if sessions else 0.0
    )

    total_symbols = (
        int(
            db.scalar(
                select(func.count(CodeSymbol.id)).where(
                    CodeSymbol.repository_version_id.in_(version_ids)
                )
            )
            or 0
        )
        if version_ids
        else 0
    )

    return AnalyticsOverviewResponse(
        repositories_count=len(repos),
        indexed_repositories_count=len(indexed_repos),
        total_chunks=sum(v.total_chunks for v in versions),
        total_symbols=total_symbols,
        total_bugs=len(bugs),
        bugs_by_severity=[
            SeverityCountItem(severity=sev, count=cnt) for sev, cnt in severity_counts.items()
        ],
        total_reviews=len(reviews),
        total_tests=len(tests),
        total_executions=len(executions),
        test_pass_rate=pass_rate,
        total_patches=len(patches),
        approved_patches=sum(1 for p in patches if p.approval_status == "approved"),
        verified_patches=sum(1 for p in patches if p.verification_status == "passed"),
        total_sessions=len(sessions),
        total_tokens=total_tokens,
        total_cost_usd=total_cost,
        avg_latency_ms=avg_latency,
    )


@router.get(
    "/retrieval-eval",
    response_model=RetrievalEvalResponse,
    summary="Return saved experimental benchmark results for Vector vs BM25+Vector vs Dep-Hybrid",
)
def get_retrieval_eval_results(
    current_user: User = Depends(get_current_user),
) -> RetrievalEvalResponse:
    _ = current_user
    if not _DEFAULT_EVAL_RESULTS_PATH.exists():
        return RetrievalEvalResponse(available=False)

    raw = json.loads(_DEFAULT_EVAL_RESULTS_PATH.read_text(encoding="utf-8"))
    systems_dict = raw.get("systems", {})
    systems = [
        RetrievalSystemMetrics(mode=mode, **metrics) for mode, metrics in systems_dict.items()
    ]
    return RetrievalEvalResponse(
        available=True,
        experiment_name=raw.get("experiment_name"),
        repository=raw.get("repository"),
        commit_sha=raw.get("commit_sha"),
        embedding_model=raw.get("embedding_model"),
        num_queries=int(raw.get("num_queries", 0)),
        generated_at=raw.get("generated_at"),
        systems=systems,
    )
