import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.repositories import _get_owned_repository
from app.core.database import get_db
from app.models.repository import (
    CodeSymbol,
    IndexingJob,
    IndexingMetadata,
    RepositoryVersion,
)
from app.models.user import User
from app.schemas.intelligence import (
    CodeSearchRequest,
    CodeSearchResponse,
    CodeSymbolResponse,
    DependencyGraphResponse,
    DependencyPathResponse,
    FileDependenciesResponse,
    GraphMetricsResponse,
    ImpactAnalysisRequest,
    ImpactAnalysisResponse,
    IndexingSummaryResponse,
    RetrievedChunkItem,
    SymbolListResponse,
)
from app.schemas.repository import IndexingJobResponse
from app.services.graph.builder import (
    analyze_graph_metrics,
    analyze_impact,
    export_for_react_flow,
    find_dependency_path,
    get_file_dependencies,
    load_graph,
)
from app.services.jobs.indexing_runner import execute_indexing_job_in_background
from app.services.rag.retriever import HybridRetriever

router = APIRouter(prefix="/repositories/{repo_id}", tags=["Code Intelligence & Retrieval"])


def _get_latest_ingested_version(db: Session, repo_id: uuid.UUID) -> RepositoryVersion:
    version = db.scalar(
        select(RepositoryVersion)
        .where(
            RepositoryVersion.repository_id == repo_id,
            ~RepositoryVersion.commit_sha.startswith("pending-"),
        )
        .order_by(desc(RepositoryVersion.created_at))
        .limit(1)
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository has no ingested commit version yet. Run ingestion first.",
        )
    return version


def _load_version_graph(version: RepositoryVersion):
    if not version.graph_path or not Path(version.graph_path).is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dependency graph not found. Run code intelligence indexing first.",
        )
    return load_graph(Path(version.graph_path))


@router.post(
    "/index",
    response_model=IndexingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start code intelligence indexing (AST, Graph, Embeddings, BM25)",
)
def start_repository_indexing(
    repo_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndexingJobResponse:
    """Queue asynchronous AST parsing, dependency graph construction, embedding, and BM25."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)

    job = IndexingJob(
        repository_version_id=version.id,
        job_type="indexing",
        status="PENDING",
        progress_pct=5,
        stage_detail="Queued for code intelligence indexing.",
    )
    db.add(job)
    version.index_status = "PENDING"
    db.commit()
    db.refresh(job)

    background_tasks.add_task(
        execute_indexing_job_in_background,
        repository_id=repo.id,
        version_id=version.id,
        job_id=job.id,
    )
    return IndexingJobResponse.model_validate(job)


@router.get(
    "/indexing/jobs/{job_id}",
    response_model=IndexingJobResponse,
    summary="Get code intelligence indexing job status",
)
def get_indexing_job_status(
    repo_id: uuid.UUID,
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndexingJobResponse:
    """Poll indexing job progress and stage details."""
    _get_owned_repository(db, repo_id, current_user.id)
    job = db.scalar(
        select(IndexingJob)
        .join(RepositoryVersion, IndexingJob.repository_version_id == RepositoryVersion.id)
        .where(
            IndexingJob.id == job_id,
            RepositoryVersion.repository_id == repo_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Indexing job not found.")
    return IndexingJobResponse.model_validate(job)


@router.get(
    "/indexing/summary",
    response_model=IndexingSummaryResponse,
    summary="Get indexing statistics and reproducibility metadata",
)
def get_indexing_summary(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndexingSummaryResponse:
    """Return latest version indexing status, counts, and model/parser metadata."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    meta = db.scalar(
        select(IndexingMetadata).where(IndexingMetadata.repository_version_id == version.id)
    )
    if meta is None:
        effective_status = (
            "PENDING" if version.index_status == "COMPLETED" else version.index_status
        )
        return IndexingSummaryResponse(
            repository_id=repo.id,
            repository_version_id=version.id,
            commit_sha=version.commit_sha,
            index_status=effective_status,
        )
    return IndexingSummaryResponse(
        repository_id=repo.id,
        repository_version_id=version.id,
        commit_sha=meta.commit_sha,
        index_status=version.index_status,
        parser_version=meta.parser_version,
        embedding_provider=meta.embedding_provider,
        embedding_model=meta.embedding_model,
        embedding_model_version=meta.embedding_model_version,
        embedding_config=meta.embedding_config,
        retrieval_config=meta.retrieval_config,
        indexing_duration_ms=meta.indexing_duration_ms,
        chunk_count=meta.chunk_count,
        symbol_count=meta.symbol_count,
        graph_node_count=meta.graph_node_count,
        graph_edge_count=meta.graph_edge_count,
        embedding_count=meta.embedding_count,
        indexed_at=meta.indexed_at,
    )


@router.get(
    "/symbols",
    response_model=SymbolListResponse,
    summary="List and search extracted AST symbols",
)
def search_symbols(
    repo_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=200),
    symbol_type: str | None = Query(default=None, max_length=32),
    file_path: str | None = Query(default=None, max_length=300),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SymbolListResponse:
    """Search extracted functions, classes, methods, imports, and references."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)

    base = select(CodeSymbol).where(CodeSymbol.repository_version_id == version.id)
    if symbol_type:
        base = base.where(CodeSymbol.symbol_type == symbol_type)
    if file_path:
        base = base.where(CodeSymbol.file_path.ilike(f"%{file_path}%"))
    if q:
        base = base.where(
            CodeSymbol.symbol_name.ilike(f"%{q}%") | CodeSymbol.qualified_name.ilike(f"%{q}%")
        )

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(CodeSymbol.file_path, CodeSymbol.start_line).limit(limit)
    ).all()

    return SymbolListResponse(
        repository_id=repo.id,
        commit_sha=version.commit_sha,
        total=int(total),
        items=[CodeSymbolResponse.model_validate(r) for r in rows],
    )


@router.get(
    "/graph",
    response_model=DependencyGraphResponse,
    summary="Retrieve React Flow dependency graph",
)
def get_dependency_graph(
    repo_id: uuid.UUID,
    scope: str = Query(default="file", pattern="^(file|symbol)$"),
    focus: str | None = Query(default=None, max_length=300),
    depth: int = Query(default=2, ge=1, le=3),
    max_nodes: int = Query(default=100, ge=10, le=300),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DependencyGraphResponse:
    """Export NetworkX dependency graph in React Flow nodes & edges format."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    graph = _load_version_graph(version)
    exported = export_for_react_flow(
        graph=graph,
        focus_file=focus,
        scope=scope,
        depth=depth,
        max_nodes=max_nodes,
    )
    return DependencyGraphResponse(
        repository_id=repo.id,
        commit_sha=version.commit_sha,
        total_nodes=exported["total_nodes"],
        total_edges=exported["total_edges"],
        nodes=exported["nodes"],
        edges=exported["edges"],
    )


@router.get(
    "/dependencies",
    response_model=FileDependenciesResponse,
    summary="Query direct dependencies for a specific file",
)
def query_file_dependencies(
    repo_id: uuid.UUID,
    file_path: str = Query(..., min_length=1, max_length=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileDependenciesResponse:
    """Return outgoing imports, incoming dependents, and defined symbols for a file."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    graph = _load_version_graph(version)
    return FileDependenciesResponse(**get_file_dependencies(graph, file_path))


@router.post(
    "/impact",
    response_model=ImpactAnalysisResponse,
    summary="Perform dependency impact analysis for a file or symbol",
)
def run_impact_analysis(
    repo_id: uuid.UUID,
    payload: ImpactAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImpactAnalysisResponse:
    """Identify files and symbols impacted by changes to a target file or symbol."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    graph = _load_version_graph(version)
    return ImpactAnalysisResponse(
        **analyze_impact(graph, target=payload.target, max_depth=payload.max_depth)
    )


@router.get(
    "/graph/metrics",
    response_model=GraphMetricsResponse,
    summary="Compute hub centrality metrics and circular dependency detection",
)
def get_dependency_graph_metrics(
    repo_id: uuid.UUID,
    top_n: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GraphMetricsResponse:
    """Return NetworkX file centrality metrics, edge breakdown, and import cycles."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    graph = _load_version_graph(version)
    metrics = analyze_graph_metrics(graph, top_n=top_n)
    return GraphMetricsResponse(
        repository_id=repo.id,
        commit_sha=version.commit_sha,
        **metrics,
    )


@router.get(
    "/graph/path",
    response_model=DependencyPathResponse,
    summary="Find shortest directed dependency path between two files",
)
def get_dependency_path(
    repo_id: uuid.UUID,
    source_file: str = Query(..., min_length=1, max_length=500),
    target_file: str = Query(..., min_length=1, max_length=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DependencyPathResponse:
    """Return shortest directed IMPORTS path from source_file to target_file."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    graph = _load_version_graph(version)
    return DependencyPathResponse(**find_dependency_path(graph, source_file, target_file))


@router.post(
    "/search",
    response_model=CodeSearchResponse,
    summary="Search repository code via vector, BM25, or dependency-aware hybrid retrieval",
)
def search_repository_code(
    repo_id: uuid.UUID,
    payload: CodeSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeSearchResponse:
    """Execute modular retrieval across indexed chunks with strict repository isolation."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)

    if version.total_chunks == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository version has not been indexed yet. Run POST /index first.",
        )

    retriever = HybridRetriever()
    bundle = retriever.retrieve(
        db=db,
        repository_id=repo.id,
        version=version,
        query=payload.query,
        mode=payload.mode,
        top_k=payload.top_k,
        file_path_filter=payload.file_path_filter,
        language_filter=payload.language_filter,
    )

    return CodeSearchResponse(
        repository_id=repo.id,
        commit_sha=version.commit_sha,
        mode=bundle.mode,
        latency_ms=bundle.latency_ms,
        retrieval_config=bundle.retrieval_config,
        total=len(bundle.results),
        results=[
            RetrievedChunkItem(
                chunk_id=r.chunk_id,
                file_path=r.file_path,
                language=r.language,
                chunk_type=r.chunk_type,
                symbol_name=r.symbol_name,
                qualified_name=r.qualified_name,
                start_line=r.start_line,
                end_line=r.end_line,
                content=r.content,
                score=r.score,
                retrieval_method=r.retrieval_method,
                retrieval_reason=r.retrieval_reason,
            )
            for r in bundle.results
        ],
    )
