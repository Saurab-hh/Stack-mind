import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.analysis import (
    AgentExecutionLog,
    AnalysisSession,
    BugFinding,
    CodeReview,
    GeneratedTest,
    ProposedPatch,
)
from app.models.repository import Repository, RepositoryFile, RepositoryVersion
from app.models.user import User
from app.services.agents.workflows import TaskType, build_agent_graph
from app.services.llm.provider import BaseLLMProvider
from app.services.rag.retriever import HybridRetriever


def _load_repo_files(
    db: Session, version_id: Any, target_files: list[str] | None = None
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    rows = db.scalars(
        select(RepositoryFile)
        .where(RepositoryFile.repository_version_id == version_id)
        .order_by(RepositoryFile.file_path)
    ).all()
    file_map = {r.file_path: r.content for r in rows}
    lang_map = {r.file_path: r.language for r in rows}
    if target_files:
        resolved_targets = [fp for fp in target_files if fp in file_map]
    else:
        resolved_targets = [
            r.file_path for r in rows if r.language in {"Python", "JavaScript", "TypeScript"}
        ][:15]
    return file_map, lang_map, resolved_targets


def _persist_session_logs(
    db: Session,
    session: AnalysisSession,
    final_state: dict[str, Any],
    total_latency_ms: int,
) -> None:
    step_logs = final_state.get("step_logs") or []
    total_tokens = 0
    total_cost = 0.0
    model_used: str | None = None

    for log_item in step_logs:
        pt = int(log_item.get("prompt_tokens", 0))
        ct = int(log_item.get("completion_tokens", 0))
        cost = float(log_item.get("estimated_cost_usd", 0.0))
        total_tokens += pt + ct
        total_cost += cost
        if log_item.get("model_name"):
            model_used = log_item["model_name"]
        db.add(
            AgentExecutionLog(
                session_id=session.id,
                agent_name=log_item["agent_name"],
                step_order=log_item["step_order"],
                model_name=log_item.get("model_name"),
                input_summary=log_item.get("input_summary", {}),
                output_summary=log_item.get("output_summary", {}),
                prompt_tokens=pt,
                completion_tokens=ct,
                retrieval_latency_ms=int(log_item.get("retrieval_latency_ms", 0)),
                latency_ms=int(log_item.get("latency_ms", 0)),
                estimated_cost_usd=cost,
                status=log_item.get("status", "success"),
                error_detail=log_item.get("error_detail"),
            )
        )

    session.model_name = model_used
    session.total_tokens = total_tokens
    session.estimated_cost_usd = round(total_cost, 6)
    session.total_latency_ms = total_latency_ms
    session.summary = final_state.get("summary")
    session.experiment_metadata = {
        "llm_triage_status": final_state.get("llm_triage_status", "unknown"),
    }
    session.status = "completed"


def execute_agent_workflow(
    db: Session,
    user: User,
    repo: Repository,
    version: RepositoryVersion,
    task_type: TaskType,
    target_files: list[str] | None = None,
    pr_number: int | None = None,
    bug_finding: BugFinding | None = None,
    retriever: HybridRetriever | None = None,
    llm_provider: BaseLLMProvider | None = None,
) -> tuple[AnalysisSession, dict[str, Any]]:
    """Run a LangGraph agent workflow and persist session, findings/artifacts, and logs."""
    settings = get_settings()
    file_map, lang_map, resolved_targets = _load_repo_files(db, version.id, target_files)

    if bug_finding is not None and bug_finding.file_path in file_map and not target_files:
        resolved_targets = [bug_finding.file_path]

    session = AnalysisSession(
        repository_version_id=version.id,
        triggered_by=user.id,
        analysis_type=task_type,
        commit_sha=version.commit_sha,
        model_provider=settings.LLM_PROVIDER,
        model_name=settings.GEMINI_MODEL
        if settings.LLM_PROVIDER == "gemini"
        else settings.OPENAI_MODEL,
        retrieval_config={
            "mode": "dependency_hybrid",
            "top_k": 8,
            "dep_hops": settings.RETRIEVAL_DEP_HOPS,
        },
        target_scope={"files": resolved_targets, "pr_number": pr_number},
        status="running",
    )
    db.add(session)
    db.flush()

    query_text = (
        f"{bug_finding.title} {bug_finding.file_path} {bug_finding.root_cause}"
        if bug_finding is not None
        else f"{task_type} {' '.join(resolved_targets[:5])}"
    )

    bug_ctx = (
        {
            "id": str(bug_finding.id),
            "title": bug_finding.title,
            "severity": bug_finding.severity,
            "file_path": bug_finding.file_path,
            "start_line": bug_finding.start_line,
            "end_line": bug_finding.end_line,
            "root_cause": bug_finding.root_cause,
            "suggested_fix": bug_finding.suggested_fix,
        }
        if bug_finding is not None
        else None
    )

    graph = build_agent_graph(
        db=db,
        repo=repo,
        version=version,
        retriever=retriever,
        llm_provider=llm_provider,
    )

    start = time.perf_counter()
    try:
        final_state = graph.invoke(
            {
                "task_type": task_type,
                "repo_full_name": repo.full_name,
                "commit_sha": version.commit_sha,
                "target_files": resolved_targets,
                "file_map": file_map,
                "file_languages": lang_map,
                "pr_number": pr_number,
                "bug_context": bug_ctx,
                "query": query_text,
                "step_logs": [],
            }
        )
    except Exception as exc:
        session.status = "failed"
        session.summary = str(exc)
        session.total_latency_ms = int((time.perf_counter() - start) * 1000)
        db.add(
            AgentExecutionLog(
                session_id=session.id,
                agent_name=f"Workflow:{task_type}",
                step_order=1,
                status="error",
                error_detail=str(exc),
                latency_ms=session.total_latency_ms,
            )
        )
        db.commit()
        raise

    total_ms = int((time.perf_counter() - start) * 1000)
    _persist_session_logs(db, session, final_state, total_ms)

    artifacts: dict[str, Any] = {
        "bugs": [],
        "reviews": [],
        "test": None,
        "patch": None,
    }

    if task_type in {"bug_scan", "security_scan"}:
        for item in final_state.get("bug_findings") or []:
            row = BugFinding(
                session_id=session.id,
                repository_version_id=version.id,
                title=item["title"],
                severity=item["severity"],
                confidence=item["confidence"],
                category=item["category"],
                file_path=item["file_path"],
                start_line=item["start_line"],
                end_line=item["end_line"],
                code_snippet=item["code_snippet"],
                root_cause=item["root_cause"],
                verification_evidence=item.get("verification_evidence"),
                suggested_fix=item.get("suggested_fix"),
                status="open",
            )
            db.add(row)
            artifacts["bugs"].append(row)

    elif task_type == "code_review":
        for item in final_state.get("review_comments") or []:
            row = CodeReview(
                session_id=session.id,
                pr_number=pr_number,
                file_path=item["file_path"],
                line_number=item.get("line_number"),
                severity=item["severity"],
                category=item["category"],
                comment=item["comment"],
                suggestion_snippet=item.get("suggestion_snippet"),
            )
            db.add(row)
            artifacts["reviews"].append(row)

    elif task_type == "test_gen" and final_state.get("generated_test"):
        gt = final_state["generated_test"]
        row = GeneratedTest(
            session_id=session.id,
            bug_finding_id=bug_finding.id if bug_finding else None,
            target_file=resolved_targets[0] if resolved_targets else "repository",
            test_file_path=gt["test_file_path"],
            framework=gt.get("framework", "pytest"),
            test_code=gt["test_code"],
            edge_cases_covered=gt.get("edge_cases_covered", []),
        )
        db.add(row)
        artifacts["test"] = row

    elif task_type == "repair" and final_state.get("proposed_patch") and bug_finding is not None:
        pp = final_state["proposed_patch"]
        row = ProposedPatch(
            bug_finding_id=bug_finding.id,
            session_id=session.id,
            unified_diff=pp["unified_diff"],
            explanation=pp["explanation"],
            affected_files=pp.get("affected_files", []),
            impact_nodes=pp.get("impact_nodes", []),
            approval_status="pending_review",
            verification_status="unverified",
        )
        db.add(row)
        artifacts["patch"] = row

    db.commit()
    db.refresh(session)
    for b in artifacts["bugs"]:
        db.refresh(b)
    for r in artifacts["reviews"]:
        db.refresh(r)
    if artifacts["test"] is not None:
        db.refresh(artifacts["test"])
    if artifacts["patch"] is not None:
        db.refresh(artifacts["patch"])

    return session, artifacts
