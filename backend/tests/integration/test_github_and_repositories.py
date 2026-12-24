import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret
from app.models.repository import IndexingJob, Repository, RepositoryFile
from app.models.user import GitHubAccount, User
from app.services.github_service import (
    GitHubAccessError,
    GitHubAuthError,
    GitHubRepoMetadata,
    create_oauth_state,
)
from app.services.ingestion.git_runner import ClonedRepoInfo
from app.services.ingestion.ingestor import run_repository_ingestion


def _register_and_login(client: TestClient, email: str, username: str) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    return user_id, login.json()["access_token"]


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_github_oauth_callback_encrypts_token_and_lists_repos(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "test-client-secret")
    get_settings.cache_clear()

    user_id, token = _register_and_login(client, "ghuser@stackmind.dev", "ghuser")

    # Connect URL uses signed state
    url_res = client.get("/api/v1/github/connect-url", headers=_auth_headers(token))
    assert url_res.status_code == 200
    assert "client_id=test-client-id" in url_res.json()["authorize_url"]

    # Mock OAuth exchange & GitHub profile fetch
    class _FakeResponse:
        def __init__(self, status_code: int, payload: object) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> object:
            return self._payload

    class _FakeHttpxClient:
        def __init__(self, **_kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

        def post(self, _url: str, **_kwargs):
            return _FakeResponse(
                200,
                {"access_token": "gho_super_secret_token", "scope": "read:user public_repo"},
            )

        def get(self, url: str, **_kwargs):
            if url.endswith("/user"):
                return _FakeResponse(200, {"id": 99001, "login": "octocat-dev"})
            if url.endswith("/user/repos"):
                return _FakeResponse(
                    200,
                    [
                        {
                            "id": 1001,
                            "full_name": "octocat-dev/private-api",
                            "clone_url": "https://github.com/octocat-dev/private-api.git",
                            "html_url": "https://github.com/octocat-dev/private-api",
                            "description": "Private Python API",
                            "default_branch": "main",
                            "private": True,
                            "language": "Python",
                            "size": 120,
                        }
                    ],
                )
            return _FakeResponse(404, {})

    monkeypatch.setattr("app.services.github_service.httpx.Client", _FakeHttpxClient)

    import uuid

    state = create_oauth_state(uuid.UUID(user_id))
    cb_res = client.get(f"/api/v1/auth/github/callback?code=abc123&state={state}&json=true")
    assert cb_res.status_code == 200
    assert cb_res.json()["github_username"] == "octocat-dev"

    # Verify token encrypted in DB and never returned in /github/account
    account = db_session.scalar(select(GitHubAccount))
    assert account is not None
    assert account.encrypted_access_token != "gho_super_secret_token"
    assert decrypt_secret(account.encrypted_access_token) == "gho_super_secret_token"

    acct_res = client.get("/api/v1/github/account", headers=_auth_headers(token))
    assert acct_res.status_code == 200
    assert acct_res.json()["connected"] is True
    assert "encrypted_access_token" not in acct_res.json()

    repos_res = client.get("/api/v1/github/repos", headers=_auth_headers(token))
    assert repos_res.status_code == 200
    assert len(repos_res.json()) == 1
    assert repos_res.json()[0]["is_private"] is True

    # Disconnect GitHub
    del_res = client.delete("/api/v1/github/account", headers=_auth_headers(token))
    assert del_res.status_code == 200
    assert del_res.json()["disconnected"] is True


def test_revoked_github_token_returns_401(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, token = _register_and_login(client, "revoked@stackmind.dev", "revokeduser")
    user = db_session.scalar(select(User).where(User.email == "revoked@stackmind.dev"))
    assert user is not None
    db_session.add(
        GitHubAccount(
            user_id=user.id,
            github_user_id=77711,
            github_username="revokeduser",
            encrypted_access_token=encrypt_secret("gho_revoked_token"),
            token_scope="repo",
        )
    )
    db_session.commit()

    def _raise_revoked(*_args, **_kwargs):
        raise GitHubAuthError("GitHub access token expired or revoked.")

    monkeypatch.setattr("app.api.v1.github.list_accessible_repositories", _raise_revoked)
    res = client.get("/api/v1/github/repos", headers=_auth_headers(token))
    assert res.status_code == 401


def test_repository_connect_duplicate_access_control_and_ingestion_lifecycle(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_REPOS_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    _, token_a = _register_and_login(client, "usera@stackmind.dev", "usera")
    _, token_b = _register_and_login(client, "userb@stackmind.dev", "userb")

    # Create a local sample git repository to simulate cloning cleanly without network dependency
    sample_repo = tmp_path / "sample_origin"
    sample_repo.mkdir()
    (sample_repo / "app").mkdir()
    (sample_repo / "app" / "main.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a + b\n"
    )
    (sample_repo / "app" / "helper.ts").write_text("export const ok = true;\n")
    (sample_repo / ".env").write_text("API_KEY=do_not_index\n")
    (sample_repo / "node_modules").mkdir()
    (sample_repo / "node_modules" / "pkg.js").write_text("module.exports = 1;\n")
    subprocess.run(
        ["git", "init", "-b", "main"], cwd=sample_repo, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.email", "dev@stackmind.dev"], cwd=sample_repo, check=True
    )
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=sample_repo, check=True)
    subprocess.run(["git", "add", "."], cwd=sample_repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"], cwd=sample_repo, check=True, capture_output=True
    )

    monkeypatch.setattr(
        "app.api.v1.repositories.fetch_repository_metadata",
        lambda owner, name, access_token=None: GitHubRepoMetadata(
            github_repo_id=4242,
            full_name=f"{owner}/{name}",
            clone_url=f"https://github.com/{owner}/{name}.git",
            html_url=f"https://github.com/{owner}/{name}",
            description="Sample repo",
            default_branch="main",
            is_private=False,
            primary_language="Python",
            size_kb=10,
        ),
    )

    # Prevent background thread from hitting real network before we invoke run_repository_ingestion
    queued_calls: list[tuple] = []
    monkeypatch.setattr(
        "app.api.v1.repositories.execute_ingestion_job_in_background",
        lambda repository_id, job_id, branch=None: queued_calls.append(
            (repository_id, job_id, branch)
        ),
    )

    # Invalid URL rejected
    bad_res = client.post(
        "/api/v1/repositories",
        json={"repository": "http://evil.com/owner/repo"},
        headers=_auth_headers(token_a),
    )
    assert bad_res.status_code == 400

    # Valid connect
    conn_res = client.post(
        "/api/v1/repositories",
        json={"repository": "https://github.com/octocat/sample-repo"},
        headers=_auth_headers(token_a),
    )
    assert conn_res.status_code == 201
    repo_id = conn_res.json()["id"]
    job_id = conn_res.json()["latest_job"]["id"]
    assert len(queued_calls) == 1

    # Duplicate connection blocked with 409
    dup_res = client.post(
        "/api/v1/repositories",
        json={"repository": "octocat/sample-repo"},
        headers=_auth_headers(token_a),
    )
    assert dup_res.status_code == 409

    # User B cannot access User A's repository
    forbidden_res = client.get(f"/api/v1/repositories/{repo_id}", headers=_auth_headers(token_b))
    assert forbidden_res.status_code == 403

    # Run ingestion service synchronously using local sample_repo copy
    def _clone_local(clone_url: str, dest_dir: Path, **_kwargs) -> ClonedRepoInfo:
        assert clone_url.startswith("https://github.com/")
        subprocess.run(
            ["git", "clone", "--depth", "1", sample_repo.as_uri(), str(dest_dir)],
            check=True,
            capture_output=True,
        )
        sha = subprocess.check_output(
            ["git", "-C", str(dest_dir), "rev-parse", "HEAD"], text=True
        ).strip()
        return ClonedRepoInfo(commit_sha=sha, branch="main")

    monkeypatch.setattr("app.services.ingestion.ingestor.shallow_clone_repository", _clone_local)

    import uuid

    run_repository_ingestion(
        db=db_session, repository_id=uuid.UUID(repo_id), job_id=uuid.UUID(job_id)
    )

    # Verify job completed and temp dirs cleaned up
    job_res = client.get(
        f"/api/v1/repositories/{repo_id}/jobs/{job_id}",
        headers=_auth_headers(token_a),
    )
    assert job_res.status_code == 200
    assert job_res.json()["status"] == "COMPLETED"
    assert job_res.json()["progress_pct"] == 100

    # Verify ingestion does NOT falsely mark code intelligence index_status as COMPLETED
    repo_detail_res = client.get(
        f"/api/v1/repositories/{repo_id}",
        headers=_auth_headers(token_a),
    )
    assert repo_detail_res.status_code == 200
    assert repo_detail_res.json()["latest_version"]["index_status"] == "PENDING"

    tmp_root = tmp_path / "storage" / "tmp"
    assert list(tmp_root.iterdir()) == []

    # Verify extracted files exclude .env and node_modules
    files_res = client.get(f"/api/v1/repositories/{repo_id}/files", headers=_auth_headers(token_a))
    assert files_res.status_code == 200
    paths = {item["file_path"] for item in files_res.json()["items"]}
    assert paths == {"app/main.py", "app/helper.ts"}

    # Verify content viewer & path traversal protection
    content_res = client.get(
        f"/api/v1/repositories/{repo_id}/files/content?path=app/main.py",
        headers=_auth_headers(token_a),
    )
    assert content_res.status_code == 200
    assert "def add" in content_res.json()["content"]

    trav_res = client.get(
        f"/api/v1/repositories/{repo_id}/files/content?path=../../etc/passwd",
        headers=_auth_headers(token_a),
    )
    assert trav_res.status_code == 400


def test_private_repo_without_oauth_rejected_and_failed_clone_recorded(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_REPOS_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    _, token = _register_and_login(client, "priv@stackmind.dev", "privuser")

    def _not_found(owner: str, name: str, access_token: str | None = None):
        assert owner and name and access_token is None
        raise GitHubAccessError(
            "Repository not found or is private. Connect GitHub OAuth to access private repos."
        )

    monkeypatch.setattr("app.api.v1.repositories.fetch_repository_metadata", _not_found)
    res = client.post(
        "/api/v1/repositories",
        json={"repository": "org/private-secret-repo"},
        headers=_auth_headers(token),
    )
    assert res.status_code == 404
    assert "Connect GitHub OAuth" in res.json()["detail"]

    # Now test FAILED clone status transition
    monkeypatch.setattr(
        "app.api.v1.repositories.fetch_repository_metadata",
        lambda owner, name, access_token=None: GitHubRepoMetadata(
            github_repo_id=5555,
            full_name=f"{owner}/{name}",
            clone_url=f"https://github.com/{owner}/{name}.git",
            html_url=f"https://github.com/{owner}/{name}",
            description="Failing repo",
            default_branch="main",
            is_private=False,
            primary_language="Python",
            size_kb=5,
        ),
    )
    monkeypatch.setattr(
        "app.api.v1.repositories.execute_ingestion_job_in_background",
        lambda **_kwargs: None,
    )
    ok_res = client.post(
        "/api/v1/repositories",
        json={"repository": "octocat/will-fail"},
        headers=_auth_headers(token),
    )
    assert ok_res.status_code == 201
    repo_id = ok_res.json()["id"]
    job_id = ok_res.json()["latest_job"]["id"]

    from app.services.ingestion.git_runner import GitCloneError

    def _fail_clone(*_args, **_kwargs):
        raise GitCloneError("Simulated network failure during clone.")

    monkeypatch.setattr("app.services.ingestion.ingestor.shallow_clone_repository", _fail_clone)

    import uuid

    run_repository_ingestion(
        db=db_session, repository_id=uuid.UUID(repo_id), job_id=uuid.UUID(job_id)
    )

    job_row = db_session.scalar(select(IndexingJob).where(IndexingJob.id == uuid.UUID(job_id)))
    repo_row = db_session.scalar(select(Repository).where(Repository.id == uuid.UUID(repo_id)))
    assert job_row is not None and job_row.status == "FAILED"
    assert "Simulated network failure" in (job_row.error_message or "")
    assert repo_row is not None and repo_row.ingestion_status == "FAILED"
    assert db_session.scalar(select(RepositoryFile)) is None
