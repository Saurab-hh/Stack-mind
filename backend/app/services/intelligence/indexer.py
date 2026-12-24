import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.repository import (
    CodeChunk,
    CodeSymbol,
    DependencyEdge,
    IndexingJob,
    IndexingMetadata,
    Repository,
    RepositoryFile,
    RepositoryVersion,
)
from app.services.graph.builder import build_dependency_graph, save_graph
from app.services.intelligence.ast_parser import PARSER_VERSION, ASTParserRegistry
from app.services.intelligence.chunker import build_structural_chunks
from app.services.intelligence.models import FileParseResult, ParsedChunk
from app.services.rag.bm25_index import BM25CodeIndex
from app.services.rag.embeddings import BaseEmbeddingProvider, get_embedding_provider
from app.services.rag.vector_store import ChromaVectorStore

logger = get_logger("stackmind.indexer")


def _update_index_job(
    db: Session,
    job: IndexingJob,
    status: str,
    progress_pct: int,
    stage_detail: str | None = None,
    error_message: str | None = None,
    completed: bool = False,
) -> None:
    job.status = status
    job.progress_pct = progress_pct
    if stage_detail is not None:
        job.stage_detail = stage_detail
    if error_message is not None:
        job.error_message = error_message
    if completed:
        job.completed_at = datetime.now(UTC)
    db.commit()


def run_repository_indexing(
    db: Session,
    repository_id: uuid.UUID,
    version_id: uuid.UUID,
    job_id: uuid.UUID,
    embedding_provider: BaseEmbeddingProvider | None = None,
    vector_store: ChromaVectorStore | None = None,
) -> None:
    """Execute idempotent AST parsing, chunking, graph building, embedding, and BM25 indexing."""
    settings = get_settings()
    start_time = time.perf_counter()

    repo = db.scalar(select(Repository).where(Repository.id == repository_id))
    version = db.scalar(
        select(RepositoryVersion).where(
            RepositoryVersion.id == version_id,
            RepositoryVersion.repository_id == repository_id,
        )
    )
    job = db.scalar(select(IndexingJob).where(IndexingJob.id == job_id))
    if repo is None or version is None or job is None:
        logger.error(
            "Indexing aborted: missing repo=%s version=%s job=%s",
            repository_id,
            version_id,
            job_id,
        )
        return

    embedder = embedding_provider or get_embedding_provider(settings)
    vectors = vector_store or ChromaVectorStore(settings.CHROMA_PERSIST_DIR)

    try:
        job.started_at = datetime.now(UTC)
        version.index_status = "PARSING"
        _update_index_job(db, job, "PARSING", 15, "Loading source files and parsing ASTs...")

        files = db.scalars(
            select(RepositoryFile)
            .where(RepositoryFile.repository_version_id == version.id)
            .order_by(RepositoryFile.file_path)
        ).all()
        if not files:
            raise ValueError("No extracted source files found for this repository version.")

        parser_registry = ASTParserRegistry()
        parse_results: list[FileParseResult] = []
        all_chunks: list[ParsedChunk] = []

        for f in files:
            pr = parser_registry.parse_file(f.file_path, f.language, f.content)
            parse_results.append(pr)
            file_chunks = build_structural_chunks(
                repository_version_id=version.id,
                file_path=f.file_path,
                language=f.language,
                content=f.content,
                parse_result=pr,
            )
            all_chunks.extend(file_chunks)

        # Deduplicate across the entire version by deterministic chunk_id
        dedup_chunks_map: dict[str, ParsedChunk] = {}
        for chunk in all_chunks:
            dedup_chunks_map[chunk.chunk_id] = chunk
        chunks = list(dedup_chunks_map.values())
        if not chunks:
            raise RuntimeError(
                "AST parsing and chunking produced zero code chunks; cannot mark indexing complete."
            )

        version.index_status = "GRAPHING"
        _update_index_job(
            db,
            job,
            "GRAPHING",
            40,
            f"Constructing dependency graph across {len(parse_results)} files...",
        )

        graph, edge_records = build_dependency_graph(parse_results)
        index_dir = Path(settings.INDEX_STORAGE_DIR).resolve() / repo.id.hex / version.commit_sha
        graph_file = index_dir / "graph.json"
        save_graph(graph, graph_file)

        version.index_status = "EMBEDDING"
        _update_index_job(
            db,
            job,
            "EMBEDDING",
            65,
            f"Generating embeddings for {len(chunks)} chunks ({embedder.config.model_name})...",
        )

        texts_to_embed = [
            f"{c.file_path} | {c.qualified_name or c.chunk_type}\n{c.content}"
            for c in chunks
        ]
        embeddings = embedder.embed_documents(texts_to_embed)
        if len(embeddings) != len(chunks):
            raise RuntimeError(
                f"Embedding count mismatch: expected {len(chunks)}, got {len(embeddings)}"
            )

        embedding_count = vectors.upsert_chunks(
            repository_id=repo.id,
            repository_version_id=version.id,
            chunks=chunks,
            embeddings=embeddings,
            batch_size=settings.EMBEDDING_BATCH_SIZE,
        )

        if embedding_count <= 0 or embedding_count != len(chunks):
            raise RuntimeError(
                f"Vector store upsert mismatch: expected {len(chunks)}, stored {embedding_count}."
            )

        version.index_status = "BM25_INDEXING"
        _update_index_job(db, job, "BM25_INDEXING", 85, "Building BM25 lexical code index...")

        bm25_index = BM25CodeIndex.from_chunks(chunks)
        bm25_file = index_dir / "bm25.json"
        bm25_index.save(bm25_file)
        if not graph_file.is_file() or not bm25_file.is_file():
            raise RuntimeError("Graph or BM25 artifact file was not persisted to disk.")

        # Idempotent PostgreSQL persistence: replace previous version intelligence records
        db.execute(delete(CodeChunk).where(CodeChunk.repository_version_id == version.id))
        db.execute(delete(CodeSymbol).where(CodeSymbol.repository_version_id == version.id))
        db.execute(delete(DependencyEdge).where(DependencyEdge.repository_version_id == version.id))
        db.execute(
            delete(IndexingMetadata).where(IndexingMetadata.repository_version_id == version.id)
        )

        for chunk in chunks:
            db.add(
                CodeChunk(
                    repository_version_id=version.id,
                    file_path=chunk.file_path,
                    language=chunk.language,
                    chunk_type=chunk.chunk_type,
                    symbol_name=chunk.symbol_name,
                    qualified_name=chunk.qualified_name,
                    parent_symbol=chunk.parent_symbol,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    docstring=chunk.docstring,
                    imports=chunk.imports,
                    calls=chunk.calls,
                    chroma_id=chunk.chunk_id,
                )
            )

        symbol_count = 0
        for pr in parse_results:
            for sym in pr.symbols:
                symbol_count += 1
                db.add(
                    CodeSymbol(
                        repository_version_id=version.id,
                        file_path=pr.file_path,
                        language=pr.language,
                        symbol_name=sym.symbol_name,
                        qualified_name=sym.qualified_name,
                        symbol_type=sym.symbol_type,
                        parent_symbol=sym.parent_symbol,
                        start_line=sym.start_line,
                        end_line=sym.end_line,
                        signature=sym.signature,
                        docstring=sym.docstring,
                    )
                )

        for edge in edge_records:
            db.add(
                DependencyEdge(
                    repository_version_id=version.id,
                    source_node=edge.source_node,
                    target_node=edge.target_node,
                    source_file=edge.source_file,
                    target_file=edge.target_file,
                    relationship_type=edge.relationship_type,
                    source_line=edge.source_line,
                    metadata_json=edge.metadata_json,
                )
            )

        duration_ms = int((time.perf_counter() - start_time) * 1000)
        db.add(
            IndexingMetadata(
                repository_version_id=version.id,
                commit_sha=version.commit_sha,
                parser_version=PARSER_VERSION,
                embedding_provider=embedder.config.provider,
                embedding_model=embedder.config.model_name,
                embedding_model_version=embedder.config.model_version,
                embedding_config=embedder.config.to_dict(),
                retrieval_config={
                    "default_mode": "dependency_hybrid",
                    "top_k": settings.RETRIEVAL_TOP_K,
                    "rrf_k": settings.RETRIEVAL_RRF_K,
                    "dep_hops": settings.RETRIEVAL_DEP_HOPS,
                },
                indexing_duration_ms=duration_ms,
                chunk_count=len(chunks),
                symbol_count=symbol_count,
                graph_node_count=graph.number_of_nodes(),
                graph_edge_count=graph.number_of_edges(),
                embedding_count=embedding_count,
                indexed_at=datetime.now(UTC),
            )
        )

        version.graph_path = str(graph_file)
        version.bm25_path = str(bm25_file)
        version.total_chunks = len(chunks)
        version.index_status = "COMPLETED"

        _update_index_job(
            db,
            job,
            "COMPLETED",
            100,
            (
                f"Indexed {len(chunks)} chunks, {symbol_count} symbols, "
                f"{graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges "
                f"in {duration_ms}ms."
            ),
            completed=True,
        )
        logger.info(
            "Indexing completed for %s (%s): chunks=%d symbols=%d nodes=%d edges=%d",
            repo.full_name,
            version.commit_sha[:7],
            len(chunks),
            symbol_count,
            graph.number_of_nodes(),
            graph.number_of_edges(),
        )
    except Exception as exc:
        db.rollback()
        try:
            vectors.delete_version(repo.id, version.id)
        except Exception:
            pass
        logger.error("Indexing failed for repo=%s version=%s: %s", repository_id, version_id, exc)
        failed_version = db.scalar(
            select(RepositoryVersion).where(RepositoryVersion.id == version_id)
        )
        failed_job = db.scalar(select(IndexingJob).where(IndexingJob.id == job_id))
        if failed_version is not None:
            failed_version.index_status = "FAILED"
        if failed_job is not None:
            _update_index_job(
                db,
                failed_job,
                "FAILED",
                failed_job.progress_pct,
                stage_detail="Indexing failed.",
                error_message=str(exc),
                completed=True,
            )
