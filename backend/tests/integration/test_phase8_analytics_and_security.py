from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.test_indexing_and_rag import _register_and_login, _seed_ingested_repo


def test_analytics_overview_and_retrieval_eval_endpoints(
    client: TestClient, db_session: Session
) -> None:
    _, owner_token = _register_and_login(client, "owner8@example.com", "owner8")
    _, empty_token = _register_and_login(client, "empty8@example.com", "empty8")

    _seed_ingested_repo(
        db_session,
        "owner8@example.com",
        "org/analytics-repo",
        [("app/a.py", "Python", "def f():\n    return 1\n")],
    )

    owner_ov = client.get(
        "/api/v1/analytics/overview", headers={"Authorization": f"Bearer {owner_token}"}
    )
    assert owner_ov.status_code == 200, owner_ov.text
    assert owner_ov.json()["repositories_count"] == 1

    # User isolation: empty user sees 0 repositories
    empty_ov = client.get(
        "/api/v1/analytics/overview", headers={"Authorization": f"Bearer {empty_token}"}
    )
    assert empty_ov.status_code == 200
    assert empty_ov.json()["repositories_count"] == 0

    # Retrieval evaluation endpoint returns saved results cleanly
    eval_res = client.get(
        "/api/v1/analytics/retrieval-eval", headers={"Authorization": f"Bearer {owner_token}"}
    )
    assert eval_res.status_code == 200
    assert "available" in eval_res.json()


def test_security_protected_endpoints_reject_unauthenticated_requests(
    client: TestClient,
) -> None:
    protected_gets = [
        "/api/v1/auth/me",
        "/api/v1/repositories",
        "/api/v1/analytics/overview",
        "/api/v1/analytics/retrieval-eval",
    ]
    for path in protected_gets:
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 on {path}, got {res.status_code}"
