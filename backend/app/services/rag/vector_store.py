import uuid
from dataclasses import dataclass
from pathlib import Path

import chromadb

from app.core.config import get_settings
from app.services.intelligence.models import ParsedChunk


@dataclass(frozen=True)
class VectorSearchHit:
    chunk_id: str
    file_path: str
    symbol_name: str | None
    language: str
    start_line: int
    end_line: int
    distance: float


class ChromaVectorStore:
    """Repository-isolated vector storage wrapper over ChromaDB."""

    def __init__(self, persist_dir: str | None = None, client=None) -> None:
        if client is not None:
            self._client = client
        else:
            path = Path(persist_dir or get_settings().CHROMA_PERSIST_DIR).resolve()
            path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(path))

    @staticmethod
    def _collection_name(repository_id: uuid.UUID) -> str:
        # Chroma collection names: 3-63 chars [a-zA-Z0-9_-]
        return f"repo_{repository_id.hex}"

    def _get_collection(self, repository_id: uuid.UUID):
        return self._client.get_or_create_collection(
            name=self._collection_name(repository_id),
            metadata={"hnsw:space": "cosine"},
        )

    def delete_version(
        self, repository_id: uuid.UUID, repository_version_id: uuid.UUID
    ) -> None:
        """Delete all vectors belonging to a specific repository version (idempotent cleanup)."""
        collection = self._get_collection(repository_id)
        existing = collection.get(
            where={"repository_version_id": str(repository_version_id)},
            include=[],
        )
        ids = existing.get("ids", [])
        if ids:
            collection.delete(ids=ids)

    def delete_repository(self, repository_id: uuid.UUID) -> None:
        """Delete the entire Chroma collection for a repository."""
        try:
            self._client.delete_collection(name=self._collection_name(repository_id))
        except Exception:
            pass

    def upsert_chunks(
        self,
        repository_id: uuid.UUID,
        repository_version_id: uuid.UUID,
        chunks: list[ParsedChunk],
        embeddings: list[list[float]],
        batch_size: int = 100,
    ) -> int:
        """Replace version vectors cleanly and store chunk embeddings + metadata."""
        self.delete_version(repository_id, repository_version_id)
        if not chunks:
            return 0

        collection = self._get_collection(repository_id)
        for i in range(0, len(chunks), batch_size):
            batch_chunks = chunks[i : i + batch_size]
            batch_embs = embeddings[i : i + batch_size]
            collection.upsert(
                ids=[c.chunk_id for c in batch_chunks],
                embeddings=batch_embs,
                documents=[c.content for c in batch_chunks],
                metadatas=[
                    {
                        "repository_id": str(repository_id),
                        "repository_version_id": str(repository_version_id),
                        "file_path": c.file_path,
                        "symbol_name": c.symbol_name or "",
                        "chunk_type": c.chunk_type,
                        "language": c.language,
                        "start_line": c.start_line,
                        "end_line": c.end_line,
                        "content_hash": c.content_hash,
                    }
                    for c in batch_chunks
                ],
            )
        return len(chunks)

    def search(
        self,
        repository_id: uuid.UUID,
        repository_version_id: uuid.UUID,
        query_embedding: list[float],
        top_k: int = 10,
        file_path_filter: str | None = None,
        language_filter: str | None = None,
    ) -> list[VectorSearchHit]:
        """Perform metadata-isolated cosine similarity search within a repository version."""
        collection = self._get_collection(repository_id)
        clauses: list[dict] = [
            {"repository_id": str(repository_id)},
            {"repository_version_id": str(repository_version_id)},
        ]
        if file_path_filter:
            clauses.append({"file_path": file_path_filter})
        if language_filter:
            clauses.append({"language": language_filter})

        where = {"$and": clauses}
        count = collection.count()
        if count == 0:
            return []

        res = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, count),
            where=where,
            include=["metadatas", "distances"],
        )
        ids = res.get("ids", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0]

        hits: list[VectorSearchHit] = []
        for cid, meta, dist in zip(ids, metas, dists, strict=False):
            hits.append(
                VectorSearchHit(
                    chunk_id=cid,
                    file_path=str(meta.get("file_path", "")),
                    symbol_name=meta.get("symbol_name") or None,
                    language=str(meta.get("language", "")),
                    start_line=int(meta.get("start_line", 0)),
                    end_line=int(meta.get("end_line", 0)),
                    distance=float(dist),
                )
            )
        return hits
