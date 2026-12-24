import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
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
from app.models.user import User
from app.services.intelligence.indexer import run_repository_indexing
from app.services.rag.embeddings import (
    BaseEmbeddingProvider,
    DeterministicHashEmbeddingProvider,
    EmbeddingProviderError,
)
from app.services.rag.vector_store import ChromaVectorStore


def _register_and_login(client: TestClient, email: str, username: str) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    return reg.json()["id"], login.json()["access_token"]


def _seed_ingested_repo(
    db: Session,
    owner_email: str,
    full_name: str,
    files: list[tuple[str, str, str]],
) -> tuple[Repository, RepositoryVersion]:
    user = db.scalar(select(User).where(User.email == owner_email))
    assert user is not None
    repo = Repository(
        owner_id=user.id,
        github_repo_id=abs(hash(full_name)) % 1000000,
        full_name=full_name,
        html_url=f"https://github.com/{full_name}",
        clone_url=f"https://github.com/{full_name}.git",
        default_branch="main",
        is_private=True,
        primary_language="Python",
        ingestion_status="COMPLETED",
    )
    db.add(repo)
    db.flush()

    version = RepositoryVersion(
        repository_id=repo.id,
        commit_sha="a" * 40,
        branch="main",
        local_path="managed-db-snapshot",
        index_status="PENDING",
        total_files=len(files),
        supported_files=len(files),
    )
    db.add(version)
    db.flush()

    for fp, lang, content in files:
        db.add(
            RepositoryFile(
                repository_version_id=version.id,
                file_path=fp,
                language=lang,
                size_bytes=len(content.encode("utf-8")),
                line_count=len(content.splitlines()),
                content=content,
            )
        )
    db.commit()
    return repo, version


def test_end_to_end_indexing_idempotency_hybrid_search_and_isolation(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hash_test")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("INDEX_STORAGE_DIR", str(tmp_path / "indexes"))
    get_settings.cache_clear()

    _, token_a = _register_and_login(client, "alice@stackmind.dev", "alice")
    _, token_b = _register_and_login(client, "bob@stackmind.dev", "bob")

    repo_a, ver_a = _seed_ingested_repo(
        db_session,
        "alice@stackmind.dev",
        "alice/secret-core",
        [
            (
                "src/core/crypto.py",
                "Python",
                "def derive_secret_key(seed: str) -> str:\n"
                "    '''Derives cryptographic token key.'''\n"
                "    return seed[::-1]\n",
            ),
            (
                "src/core/auth.py",
                "Python",
                "from src.core.crypto import derive_secret_key\n\n"
                "class TokenValidator:\n"
                "    def validate_session(self, raw_seed: str) -> str:\n"
                "        return derive_secret_key(raw_seed)\n",
            ),
        ],
    )
    repo_b, ver_b = _seed_ingested_repo(
        db_session,
        "bob@stackmind.dev",
        "bob/other-repo",
        [("main.py", "Python", "def hello_bob():\n    return 'hi'\n")],
    )

    queued: list[tuple] = []
    monkeypatch.setattr(
        "app.api.v1.intelligence.execute_indexing_job_in_background",
        lambda repository_id, version_id, job_id: queued.append(
            (repository_id, version_id, job_id)
        ),
    )

    # Start indexing via API
    start_res = client.post(
        f"/api/v1/repositories/{repo_a.id}/index",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert start_res.status_code == 202
    job_id = start_res.json()["id"]
    assert len(queued) == 1

    # Cross-user authorization enforced
    assert (
        client.post(
            f"/api/v1/repositories/{repo_a.id}/index",
            headers={"Authorization": f"Bearer {token_b}"},
        ).status_code
        == 403
    )

    embedder = DeterministicHashEmbeddingProvider()
    vectors = ChromaVectorStore(str(tmp_path / "chroma"))

    # Run indexing twice on same version -> must remain idempotent (no duplicates)
    run_repository_indexing(
        db=db_session,
        repository_id=repo_a.id,
        version_id=ver_a.id,
        job_id=uuid.UUID(job_id),
        embedding_provider=embedder,
        vector_store=vectors,
    )
    first_chunks = db_session.scalars(
        select(CodeChunk).where(CodeChunk.repository_version_id == ver_a.id)
    ).all()
    first_symbols = db_session.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_version_id == ver_a.id)
    ).all()
    first_edges = db_session.scalars(
        select(DependencyEdge).where(DependencyEdge.repository_version_id == ver_a.id)
    ).all()

    run_repository_indexing(
        db=db_session,
        repository_id=repo_a.id,
        version_id=ver_a.id,
        job_id=uuid.UUID(job_id),
        embedding_provider=embedder,
        vector_store=vectors,
    )
    second_chunks = db_session.scalars(
        select(CodeChunk).where(CodeChunk.repository_version_id == ver_a.id)
    ).all()
    second_symbols = db_session.scalars(
        select(CodeSymbol).where(CodeSymbol.repository_version_id == ver_a.id)
    ).all()
    second_edges = db_session.scalars(
        select(DependencyEdge).where(DependencyEdge.repository_version_id == ver_a.id)
    ).all()

    assert len(first_chunks) == len(second_chunks) > 0
    assert len(first_symbols) == len(second_symbols) > 0
    assert len(first_edges) == len(second_edges) > 0

    meta = db_session.scalar(
        select(IndexingMetadata).where(IndexingMetadata.repository_version_id == ver_a.id)
    )
    assert meta is not None
    assert meta.commit_sha == "a" * 40
    assert meta.embedding_count == len(second_chunks)

    # Check summary, symbols, graph, dependencies, and impact endpoints
    summary_res = client.get(
        f"/api/v1/repositories/{repo_a.id}/indexing/summary",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert summary_res.status_code == 200
    assert summary_res.json()["index_status"] == "COMPLETED"

    sym_res = client.get(
        f"/api/v1/repositories/{repo_a.id}/symbols?q=validate_session",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert sym_res.status_code == 200
    assert sym_res.json()["total"] == 1
    assert sym_res.json()["items"][0]["symbol_name"] == "validate_session"

    graph_res = client.get(
        f"/api/v1/repositories/{repo_a.id}/graph?scope=file",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert graph_res.status_code == 200
    assert len(graph_res.json()["nodes"]) == 2
    assert len(graph_res.json()["edges"]) == 1

    deps_res = client.get(
        f"/api/v1/repositories/{repo_a.id}/dependencies?file_path=src/core/auth.py",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert deps_res.status_code == 200
    assert deps_res.json()["imports"] == ["src/core/crypto.py"]

    impact_res = client.post(
        f"/api/v1/repositories/{repo_a.id}/impact",
        json={"target": "src/core/crypto.py", "max_depth": 2},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert impact_res.status_code == 200
    assert impact_res.json()["affected_files"][0]["file_path"] == "src/core/auth.py"

    # Search modes: vector, bm25, bm25_vector, dependency_hybrid
    for mode in ("vector", "bm25", "bm25_vector", "dependency_hybrid"):
        search_res = client.post(
            f"/api/v1/repositories/{repo_a.id}/search",
            json={"query": "derive_secret_key token", "mode": mode, "top_k": 5},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert search_res.status_code == 200
        body = search_res.json()
        assert body["total"] >= 1
        assert all(item["file_path"] != "main.py" for item in body["results"])

    # Index Bob's repo and verify Alice and Bob remain isolated
    job_b = IndexingJob(repository_version_id=ver_b.id, job_type="indexing", status="PENDING")
    db_session.add(job_b)
    db_session.commit()
    run_repository_indexing(
        db=db_session,
        repository_id=repo_b.id,
        version_id=ver_b.id,
        job_id=job_b.id,
        embedding_provider=embedder,
        vector_store=vectors,
    )
    assert (
        client.post(
            f"/api/v1/repositories/{repo_a.id}/search",
            json={"query": "secret", "mode": "dependency_hybrid"},
            headers={"Authorization": f"Bearer {token_b}"},
        ).status_code
        == 403
    )


def test_failed_indexing_cleans_up_and_allows_retry(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("INDEX_STORAGE_DIR", str(tmp_path / "indexes"))
    get_settings.cache_clear()

    _register_and_login(client, "retry@stackmind.dev", "retryuser")
    repo, version = _seed_ingested_repo(
        db_session,
        "retry@stackmind.dev",
        "retry/demo",
        [("app.py", "Python", "def ping():\n    return 'pong'\n")],
    )
    job = IndexingJob(repository_version_id=version.id, job_type="indexing", status="PENDING")
    db_session.add(job)
    db_session.commit()

    class _BrokenEmbedder(BaseEmbeddingProvider):
        config = DeterministicHashEmbeddingProvider().config

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            raise EmbeddingProviderError("Simulated embedding API timeout")

    vectors = ChromaVectorStore(str(tmp_path / "chroma"))
    run_repository_indexing(
        db=db_session,
        repository_id=repo.id,
        version_id=version.id,
        job_id=job.id,
        embedding_provider=_BrokenEmbedder(),
        vector_store=vectors,
    )

    db_session.refresh(job)
    db_session.refresh(version)
    assert job.status == "FAILED"
    assert "Simulated embedding API timeout" in (job.error_message or "")
    assert version.index_status == "FAILED"

    # Retry succeeds with working embedder
    retry_job = IndexingJob(repository_version_id=version.id, job_type="indexing", status="PENDING")
    db_session.add(retry_job)
    db_session.commit()
    run_repository_indexing(
        db=db_session,
        repository_id=repo.id,
        version_id=version.id,
        job_id=retry_job.id,
        embedding_provider=DeterministicHashEmbeddingProvider(),
        vector_store=vectors,
    )
    db_session.refresh(retry_job)
    db_session.refresh(version)
    assert retry_job.status == "COMPLETED"
    assert version.index_status == "COMPLETED"
