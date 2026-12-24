import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import analysis as analysis_models
from app.services.intelligence.indexer import run_repository_indexing
from app.services.llm.provider import BaseLLMProvider, LLMMessage, LLMResponse
from app.services.rag.embeddings import DeterministicHashEmbeddingProvider
from app.services.rag.vector_store import ChromaVectorStore
from app.services.verification.sandbox_runner import BaseSandboxRunner, SandboxExecutionResult
from tests.integration.test_indexing_and_rag import _register_and_login, _seed_ingested_repo


class _StubVerifyLLM(BaseLLMProvider):
    provider_name = "stub-gemini"
    model_name = "stub-gemini-2.5"

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        sys_msg = messages[0].content.lower()
        if "bugdetectionagent" in sys_msg:
            payload = {
                "summary": "Detected incorrect subtraction operator in add().",
                "findings": [
                    {
                        "title": "Incorrect arithmetic operator in add()",
                        "severity": "high",
                        "confidence": "confirmed",
                        "category": "logic_error",
                        "file_path": "app/calc.py",
                        "start_line": 1,
                        "end_line": 2,
                        "root_cause": "Subtracts instead of adding.",
                        "verification_evidence": "Line 2 returns `a - b` in function `add`.",
                        "suggested_fix": "Return `a + b`.",
                    }
                ],
            }
        elif "testgenerationagent" in sys_msg:
            payload = {
                "test_file_path": "tests/test_calc.py",
                "framework": "pytest",
                "test_code": (
                    "from app.calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"
                ),
                "edge_cases_covered": ["Positive addition"],
                "summary": "Generated regression test for add().",
            }
        else:
            payload = {
                "unified_diff": (
                    "--- a/app/calc.py\n"
                    "+++ b/app/calc.py\n"
                    "@@ -1,2 +1,2 @@\n"
                    " def add(a, b):\n"
                    "-    return a - b\n"
                    "+    return a + b\n"
                ),
                "explanation": "Fixed subtraction typo in add().",
                "affected_files": ["app/calc.py"],
            }
        return LLMResponse(
            content=json.dumps(payload),
            provider=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=80,
            completion_tokens=60,
            latency_ms=20,
            estimated_cost_usd=0.0001,
        )


class _WorkspaceInspectingSandboxRunner(BaseSandboxRunner):
    """Simulates isolated pytest execution by inspecting staged files in the temp workspace."""

    def run_pytest(
        self,
        workspace_dir: Path,
        pytest_targets: list[str],
        timeout_seconds: int | None = None,
    ) -> SandboxExecutionResult:
        calc_text = (workspace_dir / "app" / "calc.py").read_text(encoding="utf-8")
        # Baseline existing test passes, generated test only passes after patch fixes `+`
        if "tests/test_calc.py" in pytest_targets and "return a + b" not in calc_text:
            return SandboxExecutionResult(
                status="failed",
                exit_code=1,
                stdout="1 failed in 0.02s\nAssertionError: assert -1 == 5",
                stderr="",
                duration_ms=25,
                command=["docker", "run", "--rm", "mock"],
            )
        return SandboxExecutionResult(
            status="passed",
            exit_code=0,
            stdout=f"2 passed in 0.03s ({', '.join(pytest_targets)})",
            stderr="",
            duration_ms=30,
            command=["docker", "run", "--rm", "mock"],
        )


class _RegressionSandboxRunner(BaseSandboxRunner):
    """Simulates a patch that introduces a regression (baseline passes, patched fails)."""

    def run_pytest(
        self,
        workspace_dir: Path,
        pytest_targets: list[str],
        timeout_seconds: int | None = None,
    ) -> SandboxExecutionResult:
        calc_text = (workspace_dir / "app" / "calc.py").read_text(encoding="utf-8")
        if "return a + b" in calc_text:
            return SandboxExecutionResult(
                status="failed",
                exit_code=1,
                stdout="1 failed in 0.02s (regression after patch)",
                stderr="",
                duration_ms=22,
                command=["docker", "run", "--rm", "mock"],
            )
        return SandboxExecutionResult(
            status="passed",
            exit_code=0,
            stdout="1 passed in 0.02s (baseline)",
            stderr="",
            duration_ms=19,
            command=["docker", "run", "--rm", "mock"],
        )


def test_phase6_test_execution_patch_verification_regression_and_isolation(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hash_test")
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("INDEX_STORAGE_DIR", str(tmp_path / "indexes"))
    get_settings.cache_clear()

    _, owner_token = _register_and_login(client, "owner6@example.com", "owner6")
    _, other_token = _register_and_login(client, "other6@example.com", "other6")
    headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    repo, version = _seed_ingested_repo(
        db_session,
        "owner6@example.com",
        "org/calc-repo",
        [
            ("app/calc.py", "Python", "def add(a, b):\n    return a - b\n"),
            ("tests/test_smoke.py", "Python", "def test_ok():\n    assert True\n"),
        ],
    )

    monkeypatch.setattr(
        "app.api.v1.intelligence.execute_indexing_job_in_background",
        lambda repository_id, version_id, job_id: None,
    )
    idx_res = client.post(f"/api/v1/repositories/{repo.id}/index", headers=headers)
    assert idx_res.status_code == 202
    run_repository_indexing(
        db=db_session,
        repository_id=repo.id,
        version_id=version.id,
        job_id=uuid.UUID(idx_res.json()["id"]),
        embedding_provider=DeterministicHashEmbeddingProvider(),
        vector_store=ChromaVectorStore(str(tmp_path / "chroma")),
    )

    monkeypatch.setattr(
        "app.services.agents.workflows.get_llm_provider",
        lambda _settings=None: _StubVerifyLLM(),
    )
    monkeypatch.setattr(
        "app.services.verification.verifier.DockerSandboxRunner",
        lambda: _WorkspaceInspectingSandboxRunner(),
    )

    # 1. Run BugDetectionAgent to produce a real grounded BugFinding
    bug_res = client.post(
        f"/api/v1/repositories/{repo.id}/analysis/bugs",
        json={"target_files": ["app/calc.py"]},
        headers=headers,
    )
    assert bug_res.status_code == 200, bug_res.text
    bug_id = bug_res.json()["findings"][0]["id"]

    # 2. Generate regression test & execute it in sandbox before repair -> fails cleanly
    gen_res = client.post(
        f"/api/v1/repositories/{repo.id}/tests/generate",
        json={"target_files": ["app/calc.py"], "bug_finding_id": bug_id},
        headers=headers,
    )
    assert gen_res.status_code == 200
    test_id = gen_res.json()["test"]["id"]

    exec_res = client.post(f"/api/v1/tests/{test_id}/execute", headers=headers)
    assert exec_res.status_code == 200, exec_res.text
    assert exec_res.json()["status"] == "failed"
    assert exec_res.json()["exit_code"] == 1
    exec_id = exec_res.json()["id"]

    # Cross-user access blocked (403)
    assert client.post(f"/api/v1/tests/{test_id}/execute", headers=other_headers).status_code == 403
    assert client.get(f"/api/v1/executions/{exec_id}", headers=other_headers).status_code == 403

    # 3. Propose patch; unapproved patch cannot be verified (400)
    repair_res = client.post(f"/api/v1/bugs/{bug_id}/repair", headers=headers)
    assert repair_res.status_code == 200
    patch_id = repair_res.json()["patch"]["id"]

    unapproved_verify = client.post(f"/api/v1/patches/{patch_id}/verify", headers=headers)
    assert unapproved_verify.status_code == 400
    assert "Human approval is required" in unapproved_verify.json()["detail"]

    # 4. Approve patch, then verify -> baseline failed, patched passed!
    approve_res = client.post(
        f"/api/v1/patches/{patch_id}/approve",
        json={"decision": "approved"},
        headers=headers,
    )
    assert approve_res.status_code == 200

    verify_res = client.post(f"/api/v1/patches/{patch_id}/verify", headers=headers)
    assert verify_res.status_code == 200, verify_res.text
    vdata = verify_res.json()
    assert vdata["patch"]["verification_status"] == "passed"
    assert vdata["baseline_execution"]["status"] == "failed"
    assert vdata["baseline_execution"]["is_baseline"] is True
    assert vdata["patched_execution"]["status"] == "passed"
    assert vdata["patched_execution"]["regression_detected"] is False

    # 5. Simulate regression when baseline passed and patched fails
    monkeypatch.setattr(
        "app.services.verification.verifier.DockerSandboxRunner",
        lambda: _RegressionSandboxRunner(),
    )
    reg_res = client.post(f"/api/v1/patches/{patch_id}/verify", headers=headers)
    assert reg_res.status_code == 200
    rdata = reg_res.json()
    assert rdata["patch"]["verification_status"] == "failed"
    assert rdata["patched_execution"]["regression_detected"] is True
    assert "Regression detected" in rdata["verification_summary"]

    # 6. Executions listing and VerificationAgent session logs persisted
    list_execs = client.get(f"/api/v1/repositories/{repo.id}/executions", headers=headers)
    assert list_execs.status_code == 200
    assert len(list_execs.json()) >= 5
    assert (
        client.post(f"/api/v1/patches/{patch_id}/verify", headers=other_headers).status_code == 403
    )

    verify_sessions = db_session.scalars(
        select(analysis_models.AnalysisSession).where(
            analysis_models.AnalysisSession.analysis_type == "verification"
        )
    ).all()
    assert len(verify_sessions) == 2
    assert db_session.scalars(select(analysis_models.TestExecution)).first() is not None
