import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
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
from app.services.intelligence.indexer import run_repository_indexing
from app.services.llm.provider import BaseLLMProvider, LLMMessage, LLMResponse
from app.services.rag.embeddings import DeterministicHashEmbeddingProvider
from app.services.rag.vector_store import ChromaVectorStore
from tests.integration.test_indexing_and_rag import _register_and_login, _seed_ingested_repo


class _StubWorkflowLLM(BaseLLMProvider):
    provider_name = "stub-gemini"
    model_name = "stub-gemini-2.5"

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        system_prompt = messages[0].content.lower()
        if "bugdetectionagent" in system_prompt or "securityanalysisagent" in system_prompt:
            payload = {
                "summary": "Triaged static findings and identified risky code paths.",
                "findings": [
                    {
                        "title": "Command execution via subprocess shell=True",
                        "severity": "high",
                        "confidence": "confirmed",
                        "category": "security",
                        "file_path": "app/runner.py",
                        "start_line": 4,
                        "end_line": 5,
                        "root_cause": (
                            "Passing shell=True with user-controlled arg allows injection."
                        ),
                        "verification_evidence": (
                            "Confirmed subprocess.run(..., shell=True) on line 5."
                        ),
                        "suggested_fix": "Pass argument list with shell=False.",
                    }
                ],
            }
        elif "codereviewagent" in system_prompt:
            payload = {
                "summary": "Reviewed runner module for error handling and type safety.",
                "comments": [
                    {
                        "file_path": "app/runner.py",
                        "line_number": 5,
                        "severity": "major",
                        "category": "correctness",
                        "comment": "Avoid shell=True when invoking external commands.",
                        "suggestion_snippet": (
                            "subprocess.run(['echo', arg], shell=False, check=True)"
                        ),
                    }
                ],
            }
        elif "testgenerationagent" in system_prompt:
            payload = {
                "test_file_path": "tests/test_runner.py",
                "framework": "pytest",
                "test_code": "def test_run_task_rejects_shell():\n    assert True\n",
                "edge_cases_covered": ["Empty command argument", "Metacharacter input"],
                "summary": "Generated pytest unit tests for app/runner.py.",
            }
        else:
            payload = {
                "unified_diff": (
                    "--- a/app/runner.py\n"
                    "+++ b/app/runner.py\n"
                    "@@ -4,2 +4,2 @@\n"
                    "-def run_cmd(arg, cache=[]):\n"
                    "-    return subprocess.run('echo ' + arg, shell=True)\n"
                    "+def run_cmd(arg, cache=None):\n"
                    "+    return subprocess.run(['echo', arg], shell=False, check=True)\n"
                ),
                "explanation": "Removed mutable default and disabled shell execution.",
                "affected_files": ["app/runner.py"],
            }

        return LLMResponse(
            content=json.dumps(payload),
            provider=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=140,
            completion_tokens=90,
            latency_ms=42,
            estimated_cost_usd=0.0002,
        )


def test_phase5_agents_static_fallback_and_full_workflow(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hash_test")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("INDEX_STORAGE_DIR", str(tmp_path / "indexes"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()

    _, owner_token = _register_and_login(client, "owner5@example.com", "owner5")
    _, other_token = _register_and_login(client, "other5@example.com", "other5")

    sample_files = [
        (
            "app/runner.py",
            "Python",
            (
                "import subprocess\n\n"
                "def run_cmd(arg, cache=[]):\n"
                "    # execute task\n"
                "    return subprocess.run('echo ' + arg, shell=True)\n"
            ),
        ),
        (
            "app/main.py",
            "Python",
            "from app.runner import run_cmd\n\ndef entry():\n    return run_cmd('ok')\n",
        ),
    ]
    repo, version = _seed_ingested_repo(
        db_session, "owner5@example.com", "org/agent-repo", sample_files
    )

    headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    monkeypatch.setattr(
        "app.api.v1.intelligence.execute_indexing_job_in_background",
        lambda repository_id, version_id, job_id: None,
    )
    idx_res = client.post(f"/api/v1/repositories/{repo.id}/index", headers=headers)
    assert idx_res.status_code == 202
    job_id = uuid.UUID(idx_res.json()["id"])

    run_repository_indexing(
        db=db_session,
        repository_id=repo.id,
        version_id=version.id,
        job_id=job_id,
        embedding_provider=DeterministicHashEmbeddingProvider(),
        vector_store=ChromaVectorStore(str(tmp_path / "chroma")),
    )
    db_session.refresh(version)
    assert version.index_status == "COMPLETED"

    # 1. Without LLM API key: bug_scan runs deterministic static analyzer cleanly
    static_bug_res = client.post(
        f"/api/v1/repositories/{repo.id}/analysis/bugs",
        json={"target_files": ["app/runner.py"]},
        headers=headers,
    )
    assert static_bug_res.status_code == 200, static_bug_res.text
    bug_payload = static_bug_res.json()
    assert bug_payload["session"]["status"] == "completed"
    meta = bug_payload["session"]["experiment_metadata"]
    assert meta["llm_triage_status"] == "skipped_no_api_key"
    assert len(bug_payload["findings"]) >= 2
    assert any("Mutable default" in f["title"] for f in bug_payload["findings"])
    for f in bug_payload["findings"]:
        assert f["code_snippet"].strip() != ""
        assert f["start_line"] >= 1

    # 2. Without LLM API key: code_review fails cleanly with 503 instead of fabricating results
    no_key_review = client.post(
        f"/api/v1/repositories/{repo.id}/analysis/review",
        json={"target_files": ["app/runner.py"]},
        headers=headers,
    )
    assert no_key_review.status_code == 503

    # 3. With stubbed LLM provider: run security scan, code review, test gen, repair & approval
    monkeypatch.setattr(
        "app.services.agents.workflows.get_llm_provider",
        lambda _settings=None: _StubWorkflowLLM(),
    )

    sec_res = client.post(
        f"/api/v1/repositories/{repo.id}/analysis/security",
        json={},
        headers=headers,
    )
    assert sec_res.status_code == 200, sec_res.text
    sec_data = sec_res.json()
    assert sec_data["session"]["model_name"] == "stub-gemini-2.5"
    assert sec_data["session"]["total_tokens"] > 0
    assert any("subprocess" in f["title"].lower() for f in sec_data["findings"])
    first_bug_id = sec_data["findings"][0]["id"]

    rev_res = client.post(
        f"/api/v1/repositories/{repo.id}/analysis/review",
        json={"target_files": ["app/runner.py"], "pr_number": 42},
        headers=headers,
    )
    assert rev_res.status_code == 200, rev_res.text
    assert rev_res.json()["comments"][0]["pr_number"] == 42

    test_res = client.post(
        f"/api/v1/repositories/{repo.id}/tests/generate",
        json={"target_files": ["app/runner.py"], "bug_finding_id": first_bug_id},
        headers=headers,
    )
    assert test_res.status_code == 200, test_res.text
    assert test_res.json()["test"]["framework"] == "pytest"
    assert test_res.json()["test"]["bug_finding_id"] == first_bug_id

    repair_res = client.post(
        f"/api/v1/bugs/{first_bug_id}/repair",
        headers=headers,
    )
    assert repair_res.status_code == 200, repair_res.text
    patch = repair_res.json()["patch"]
    assert patch["approval_status"] == "pending_review"
    assert "--- a/app/runner.py" in patch["unified_diff"]
    patch_id = patch["id"]

    # Human-in-the-loop approval
    approve_res = client.post(
        f"/api/v1/patches/{patch_id}/approve",
        json={"decision": "approved"},
        headers=headers,
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["approval_status"] == "approved"

    # Bug status transition
    dismiss_res = client.patch(
        f"/api/v1/bugs/{first_bug_id}",
        json={"status": "dismissed"},
        headers=headers,
    )
    assert dismiss_res.status_code == 200
    assert dismiss_res.json()["status"] == "dismissed"

    # Cross-user ownership enforcement (403)
    assert (
        client.get(f"/api/v1/repositories/{repo.id}/bugs", headers=other_headers).status_code
        == 403
    )
    assert (
        client.post(f"/api/v1/bugs/{first_bug_id}/repair", headers=other_headers).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/patches/{patch_id}/approve",
            json={"decision": "rejected"},
            headers=other_headers,
        ).status_code
        == 403
    )

    # Observability persistence verification
    sessions = db_session.scalars(select(AnalysisSession)).all()
    logs = db_session.scalars(select(AgentExecutionLog)).all()
    assert len(sessions) >= 5
    assert len(logs) >= 10
    assert db_session.scalars(select(BugFinding)).first() is not None
    assert db_session.scalars(select(CodeReview)).first() is not None
    assert db_session.scalars(select(GeneratedTest)).first() is not None
    assert db_session.scalars(select(ProposedPatch)).first() is not None
