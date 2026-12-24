import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.repository import CodeChunk, RepositoryVersion
from app.services.graph.builder import load_graph
from app.services.rag.bm25_index import BM25CodeIndex, tokenize_code
from app.services.rag.embeddings import BaseEmbeddingProvider, get_embedding_provider
from app.services.rag.vector_store import ChromaVectorStore

RetrievalMode = Literal["vector", "bm25", "bm25_vector", "dependency_hybrid"]


@dataclass(frozen=True)
class RetrievedChunkResult:
    chunk_id: str
    file_path: str
    language: str
    chunk_type: str
    symbol_name: str | None
    qualified_name: str | None
    start_line: int
    end_line: int
    content: str
    score: float
    retrieval_method: str
    retrieval_reason: str


@dataclass(frozen=True)
class RetrievalResponseBundle:
    mode: RetrievalMode
    latency_ms: float
    results: list[RetrievedChunkResult]
    retrieval_config: dict


class HybridRetriever:
    """Modular retrieval engine supporting Vector, BM25, Hybrid RRF, and Dependency-Aware RAG."""

    def __init__(
        self,
        embedding_provider: BaseEmbeddingProvider | None = None,
        vector_store: ChromaVectorStore | None = None,
    ) -> None:
        self._settings = get_settings()
        self._embedder = embedding_provider or get_embedding_provider(self._settings)
        self._vectors = vector_store or ChromaVectorStore(self._settings.CHROMA_PERSIST_DIR)

    def retrieve(
        self,
        db: Session,
        repository_id: uuid.UUID,
        version: RepositoryVersion,
        query: str,
        mode: RetrievalMode = "dependency_hybrid",
        top_k: int | None = None,
        file_path_filter: str | None = None,
        language_filter: str | None = None,
    ) -> RetrievalResponseBundle:
        start = time.perf_counter()
        k = top_k or self._settings.RETRIEVAL_TOP_K
        rrf_k = self._settings.RETRIEVAL_RRF_K
        dep_hops = self._settings.RETRIEVAL_DEP_HOPS

        chunk_rows = db.scalars(
            select(CodeChunk).where(CodeChunk.repository_version_id == version.id)
        ).all()
        chunks_by_id: dict[str, CodeChunk] = {c.chroma_id: c for c in chunk_rows}
        chunks_by_file: dict[str, list[CodeChunk]] = {}
        chunks_by_qname: dict[str, CodeChunk] = {}
        for c in chunk_rows:
            chunks_by_file.setdefault(c.file_path, []).append(c)
            if c.qualified_name:
                chunks_by_qname[c.qualified_name] = c

        rrf_scores: dict[str, float] = {}
        reasons: dict[str, list[str]] = {}

        def _add_rank(cid: str, rank_1based: int, weight: float, reason: str) -> None:
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + weight * (1.0 / (rrf_k + rank_1based))
            reasons.setdefault(cid, [])
            if reason not in reasons[cid]:
                reasons[cid].append(reason)

        # 1. Vector retrieval
        if mode in {"vector", "bm25_vector", "dependency_hybrid"}:
            q_emb = self._embedder.embed_query(query)
            v_hits = self._vectors.search(
                repository_id=repository_id,
                repository_version_id=version.id,
                query_embedding=q_emb,
                top_k=k * 2,
                file_path_filter=file_path_filter,
                language_filter=language_filter,
            )
            for idx, hit in enumerate(v_hits, start=1):
                if mode == "vector":
                    rrf_scores[hit.chunk_id] = max(0.0, 1.0 - hit.distance)
                    reasons.setdefault(hit.chunk_id, []).append(
                        f"vector_similarity(dist={hit.distance:.3f})"
                    )
                else:
                    _add_rank(hit.chunk_id, idx, 1.0, f"vector_rank={idx}")

        # 2. BM25 lexical retrieval
        if mode in {"bm25", "bm25_vector", "dependency_hybrid"} and version.bm25_path:
            bm25_path = Path(version.bm25_path)
            if bm25_path.is_file():
                bm25_index = BM25CodeIndex.load(bm25_path)
                b_hits = bm25_index.search(
                    query=query,
                    top_k=k * 2,
                    file_path_filter=file_path_filter,
                    language_filter=language_filter,
                )
                for idx, hit in enumerate(b_hits, start=1):
                    if mode == "bm25":
                        rrf_scores[hit.chunk_id] = hit.score
                        reasons.setdefault(hit.chunk_id, []).append(f"bm25_score={hit.score:.3f}")
                    else:
                        _add_rank(hit.chunk_id, idx, 1.0, f"bm25_rank={idx}")

        # 3. Exact symbol matching boost in hybrid modes
        if mode in {"bm25_vector", "dependency_hybrid"}:
            q_tokens = set(tokenize_code(query))
            symbol_matches: list[tuple[str, int]] = []
            for cid, chunk in chunks_by_id.items():
                if file_path_filter and file_path_filter not in chunk.file_path:
                    continue
                if language_filter and chunk.language != language_filter:
                    continue
                if chunk.symbol_name and chunk.symbol_name.lower() in q_tokens:
                    symbol_matches.append((cid, 1))
                elif chunk.symbol_name and chunk.symbol_name.lower() in query.lower():
                    symbol_matches.append((cid, 2))
            for idx, (cid, _) in enumerate(symbol_matches[:k], start=1):
                _add_rank(cid, idx, 0.8, "exact_symbol_match")

        # 4. Dependency graph context expansion (only in dependency_hybrid mode)
        if mode == "dependency_hybrid" and version.graph_path and rrf_scores:
            graph_path = Path(version.graph_path)
            if graph_path.is_file():
                graph = load_graph(graph_path)
                seed_ids = [
                    cid
                    for cid, _ in sorted(rrf_scores.items(), key=lambda item: item[1], reverse=True)
                ][: max(3, k // 2)]

                for seed_cid in seed_ids:
                    seed_chunk = chunks_by_id.get(seed_cid)
                    if seed_chunk is None:
                        continue
                    seed_score = rrf_scores[seed_cid]
                    candidate_nodes: list[str] = []
                    if seed_chunk.qualified_name and f"symbol:{seed_chunk.qualified_name}" in graph:
                        candidate_nodes.append(f"symbol:{seed_chunk.qualified_name}")
                    if f"file:{seed_chunk.file_path}" in graph:
                        candidate_nodes.append(f"file:{seed_chunk.file_path}")

                    for node in candidate_nodes:
                        neighbors = set(graph.successors(node)) | set(graph.predecessors(node))
                        if dep_hops > 1:
                            second_hop = set()
                            for nbr in neighbors:
                                second_hop |= set(graph.successors(nbr)) | set(
                                    graph.predecessors(nbr)
                                )
                            neighbors |= second_hop

                        for nbr in neighbors:
                            attrs = graph.nodes[nbr]
                            qname = attrs.get("qualified_name")
                            target_chunk = chunks_by_qname.get(qname) if qname else None
                            if target_chunk is None and attrs.get("node_type") == "file":
                                fp = attrs.get("file_path")
                                file_chunks = chunks_by_file.get(fp or "", [])
                                target_chunk = file_chunks[0] if file_chunks else None
                            if target_chunk is None or target_chunk.chroma_id == seed_cid:
                                continue
                            if (
                                file_path_filter
                                and file_path_filter not in target_chunk.file_path
                            ):
                                continue
                            if language_filter and target_chunk.language != language_filter:
                                continue

                            # Attenuated expansion bonus so seed hits stay prioritized
                            bonus = seed_score * 0.35
                            exp_cid = target_chunk.chroma_id
                            if exp_cid not in rrf_scores:
                                rrf_scores[exp_cid] = bonus
                            else:
                                rrf_scores[exp_cid] += bonus * 0.25
                            seed_label = seed_chunk.symbol_name or seed_chunk.file_path
                            reason_str = f"dep_graph_neighbor_of:{seed_label}"
                            reasons.setdefault(exp_cid, [])
                            if reason_str not in reasons[exp_cid]:
                                reasons[exp_cid].append(reason_str)

        ranked_ids = sorted(rrf_scores.items(), key=lambda item: item[1], reverse=True)[:k]
        results: list[RetrievedChunkResult] = []
        for cid, score in ranked_ids:
            chunk = chunks_by_id.get(cid)
            if chunk is None:
                continue
            results.append(
                RetrievedChunkResult(
                    chunk_id=chunk.chroma_id,
                    file_path=chunk.file_path,
                    language=chunk.language,
                    chunk_type=chunk.chunk_type,
                    symbol_name=chunk.symbol_name,
                    qualified_name=chunk.qualified_name,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    content=chunk.content,
                    score=round(score, 6),
                    retrieval_method=mode,
                    retrieval_reason=" + ".join(reasons.get(cid, [mode])),
                )
            )

        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return RetrievalResponseBundle(
            mode=mode,
            latency_ms=elapsed_ms,
            results=results,
            retrieval_config={
                "mode": mode,
                "top_k": k,
                "rrf_k": rrf_k,
                "dep_hops": dep_hops if mode == "dependency_hybrid" else 0,
                "embedding_model": self._embedder.config.model_name,
            },
        )
