import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.repository import IndexingJob
from app.services.intelligence.indexer import run_repository_indexing
from app.services.llm.provider import BaseLLMProvider, LLMMessage, LLMResponse
from app.services.rag.embeddings import DeterministicHashEmbeddingProvider
from app.services.rag.vector_store import ChromaVectorStore
from tests.integration.test_indexing_and_rag import _register_and_login, _seed_ingested_repo


class _StubLLMProvider(BaseLLMProvider):
    provider_name = "mock"
    model_name = "gemini-2.5-flash"

    def __init__(self) -> None:
        self.last_messages: list[LLMMessage] = []

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        self.last_messages = messages
        return LLMResponse(
            content=(
                "The `validate_session` method in `src/core/auth.py:4-5` "
                "delegates to `derive_secret_key`."
            ),
            provider=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=200,
            completion_tokens=45,
            latency_ms=12,
            estimated_cost_usd=0.000057,
        )


def test_conversational_rag_graph_metrics_path_and_isolation(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hash_test")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("INDEX_STORAGE_DIR", str(tmp_path / "indexes"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    _, token_a = _register_and_login(client, "chat_a@stackmind.dev", "chata")
    _, token_b = _register_and_login(client, "chat_b@stackmind.dev", "chatb")

    repo, version = _seed_ingested_repo(
        db_session,
        "chat_a@stackmind.dev",
        "chata/service-repo",
        [
            (
                "src/core/crypto.py",
                "Python",
                "def derive_secret_key(seed: str) -> str:\n    return seed[::-1]\n",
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

    job = IndexingJob(repository_version_id=version.id, job_type="indexing", status="PENDING")
    db_session.add(job)
    db_session.commit()

    run_repository_indexing(
        db=db_session,
        repository_id=repo.id,
        version_id=version.id,
        job_id=job.id,
        embedding_provider=DeterministicHashEmbeddingProvider(),
        vector_store=ChromaVectorStore(str(tmp_path / "chroma")),
    )

    # Graph metrics & shortest path endpoints
    metrics_res = client.get(
        f"/api/v1/repositories/{repo.id}/graph/metrics",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert metrics_res.status_code == 200
    assert metrics_res.json()["file_count"] == 2
    assert metrics_res.json()["circular_dependencies"] == []

    path_res = client.get(
        f"/api/v1/repositories/{repo.id}/graph/path?source_file=src/core/auth.py&target_file=src/core/crypto.py",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert path_res.status_code == 200
    assert path_res.json()["connected"] is True
    assert path_res.json()["steps"][0]["to_file"] == "src/core/crypto.py"

    # Create conversation
    conv_res = client.post(
        f"/api/v1/repositories/{repo.id}/conversations",
        json={"title": "Auth architecture"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["id"]

    # Without LLM API key, chat returns 503 clearly (never fake answer)
    unconfigured_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "How does validate_session work?"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert unconfigured_res.status_code == 503

    # With stub LLM provider, verify grounded citations, XML delimiters, and observability
    stub_llm = _StubLLMProvider()
    monkeypatch.setattr(
        "app.services.rag.chat_service.get_llm_provider", lambda _cfg=None: stub_llm
    )

    turn_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "content": "How does validate_session work?",
            "mode": "dependency_hybrid",
            "top_k": 5,
        },
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert turn_res.status_code == 200
    turn = turn_res.json()
    assert turn["assistant_message"]["prompt_tokens"] == 200
    assert turn["assistant_message"]["completion_tokens"] == 45
    assert turn["assistant_message"]["model_name"] == "gemini-2.5-flash"
    assert len(turn["assistant_message"]["citations"]) >= 1
    assert "<code_context>" in stub_llm.last_messages[-1].content

    # List messages
    msgs_res = client.get(
        f"/api/v1/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert msgs_res.status_code == 200
    assert len(msgs_res.json()) == 2

    # Cross-user isolation on conversation
    assert (
        client.get(
            f"/api/v1/conversations/{conv_id}/messages",
            headers={"Authorization": f"Bearer {token_b}"},
        ).status_code
        == 403
    )

    # Delete conversation
    del_res = client.delete(
        f"/api/v1/conversations/{conv_id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert del_res.status_code == 200
    assert uuid.UUID(conv_id)
