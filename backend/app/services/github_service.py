import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import ALGORITHM, decrypt_secret, encrypt_secret
from app.models.user import GitHubAccount, User

logger = get_logger("stackmind.github")

GITHUB_API_BASE = "https://api.github.com"
GITHUB_OAUTH_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_OAUTH_TOKEN_URL = "https://github.com/login/oauth/access_token"


class GitHubConfigError(RuntimeError):
    """Raised when GitHub OAuth credentials are not configured."""


class GitHubAuthError(RuntimeError):
    """Raised when GitHub OAuth token is missing, expired, or revoked."""


class GitHubAccessError(RuntimeError):
    """Raised when a repository cannot be found or accessed on GitHub."""


@dataclass(frozen=True)
class GitHubRepoMetadata:
    github_repo_id: int
    full_name: str
    clone_url: str
    html_url: str
    description: str | None
    default_branch: str
    is_private: bool
    primary_language: str | None
    size_kb: int


def create_oauth_state(user_id: uuid.UUID) -> str:
    """Create a short-lived signed JWT state parameter binding OAuth to a user."""
    settings = get_settings()
    payload = {
        "sub": str(user_id),
        "purpose": "github_oauth",
        "exp": datetime.now(UTC) + timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def verify_oauth_state(state: str) -> uuid.UUID:
    """Validate OAuth state JWT and return the initiating user UUID."""
    settings = get_settings()
    try:
        payload = jwt.decode(state, settings.SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("purpose") != "github_oauth":
            raise GitHubAuthError("Invalid OAuth state purpose.")
        return uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise GitHubAuthError("Invalid or expired GitHub OAuth state parameter.") from exc


def build_github_authorize_url(user_id: uuid.UUID) -> str:
    """Generate GitHub OAuth authorize URL with minimum configured scopes."""
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        raise GitHubConfigError(
            "GitHub OAuth is not configured. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET."
        )
    params = urlencode(
        {
            "client_id": settings.GITHUB_CLIENT_ID,
            "redirect_uri": settings.GITHUB_REDIRECT_URI,
            "scope": settings.GITHUB_OAUTH_SCOPES,
            "state": create_oauth_state(user_id),
        }
    )
    return f"{GITHUB_OAUTH_AUTHORIZE_URL}?{params}"


def _github_headers(access_token: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "StackMind-Platform/0.1",
    }
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    return headers


def exchange_code_and_link_account(
    db: Session,
    user: User,
    code: str,
) -> GitHubAccount:
    """Exchange GitHub OAuth code for token, encrypt it, and persist GitHubAccount."""
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        raise GitHubConfigError("GitHub OAuth client credentials are not configured.")

    with httpx.Client(timeout=15.0) as client:
        token_resp = client.post(
            GITHUB_OAUTH_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.GITHUB_REDIRECT_URI,
            },
        )
        if token_resp.status_code != 200:
            raise GitHubAuthError("Failed to exchange GitHub OAuth authorization code.")
        token_data = token_resp.json()
        access_token = token_data.get("access_token")
        if not access_token:
            error_desc = token_data.get("error_description") or token_data.get("error") or "unknown"
            raise GitHubAuthError(f"GitHub OAuth failed: {error_desc}")
        scope = token_data.get("scope", settings.GITHUB_OAUTH_SCOPES)

        user_resp = client.get(
            f"{GITHUB_API_BASE}/user",
            headers=_github_headers(access_token),
        )
        if user_resp.status_code != 200:
            raise GitHubAuthError("Unable to retrieve GitHub user profile after OAuth.")
        gh_profile = user_resp.json()

    github_user_id = int(gh_profile["id"])
    github_username = str(gh_profile["login"])
    encrypted = encrypt_secret(access_token)

    existing_for_gh = db.scalar(
        select(GitHubAccount).where(GitHubAccount.github_user_id == github_user_id)
    )
    if existing_for_gh is not None and existing_for_gh.user_id != user.id:
        raise GitHubAuthError(
            "This GitHub account is already linked to a different StackMind user."
        )

    account = db.scalar(select(GitHubAccount).where(GitHubAccount.user_id == user.id))
    if account is None:
        account = GitHubAccount(
            user_id=user.id,
            github_user_id=github_user_id,
            github_username=github_username,
            encrypted_access_token=encrypted,
            token_scope=scope,
        )
        db.add(account)
    else:
        account.github_user_id = github_user_id
        account.github_username = github_username
        account.encrypted_access_token = encrypted
        account.token_scope = scope

    db.commit()
    db.refresh(account)
    logger.info("Linked GitHub account '%s' for user %s", github_username, user.id)
    return account


def get_decrypted_github_token(db: Session, user_id: uuid.UUID) -> str | None:
    """Retrieve and decrypt a user's GitHub OAuth access token if linked."""
    account = db.scalar(select(GitHubAccount).where(GitHubAccount.user_id == user_id))
    if account is None:
        return None
    try:
        return decrypt_secret(account.encrypted_access_token)
    except ValueError as exc:
        raise GitHubAuthError(
            "Stored GitHub credentials could not be decrypted; please reconnect GitHub."
        ) from exc


def disconnect_github_account(db: Session, user_id: uuid.UUID) -> bool:
    """Remove stored GitHub credentials for a user."""
    account = db.scalar(select(GitHubAccount).where(GitHubAccount.user_id == user_id))
    if account is None:
        return False
    db.delete(account)
    db.commit()
    logger.info("Disconnected GitHub account for user %s", user_id)
    return True


def list_accessible_repositories(
    access_token: str,
    query: str | None = None,
    visibility: str = "all",
    per_page: int = 50,
) -> list[GitHubRepoMetadata]:
    """List repositories accessible to the authenticated GitHub user."""
    params: dict[str, str | int] = {
        "sort": "updated",
        "direction": "desc",
        "per_page": min(max(per_page, 1), 100),
        "visibility": visibility if visibility in {"all", "public", "private"} else "all",
    }
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(
            f"{GITHUB_API_BASE}/user/repos",
            headers=_github_headers(access_token),
            params=params,
        )

    if resp.status_code == 401:
        raise GitHubAuthError("GitHub access token expired or revoked. Please reconnect GitHub.")
    if resp.status_code == 403:
        raise GitHubAuthError("GitHub API permission denied or rate limit exceeded.")
    if resp.status_code != 200:
        raise GitHubAccessError(f"Failed to fetch GitHub repositories (status {resp.status_code}).")

    repos: list[GitHubRepoMetadata] = []
    q_lower = query.strip().lower() if query else None
    for item in resp.json():
        full_name = str(item.get("full_name", ""))
        description = item.get("description")
        if q_lower and q_lower not in full_name.lower() and q_lower not in (
            (description or "").lower()
        ):
            continue
        repos.append(
            GitHubRepoMetadata(
                github_repo_id=int(item["id"]),
                full_name=full_name,
                clone_url=str(item["clone_url"]),
                html_url=str(item["html_url"]),
                description=description,
                default_branch=str(item.get("default_branch") or "main"),
                is_private=bool(item.get("private", False)),
                primary_language=item.get("language"),
                size_kb=int(item.get("size", 0)),
            )
        )
    return repos


def fetch_repository_metadata(
    owner: str,
    name: str,
    access_token: str | None = None,
) -> GitHubRepoMetadata:
    """Validate repository existence and access permissions via GitHub REST API."""
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{name}",
            headers=_github_headers(access_token),
        )

    if resp.status_code == 401:
        raise GitHubAuthError("GitHub credentials rejected. Please reconnect your GitHub account.")
    if resp.status_code == 403:
        raise GitHubAccessError(
            "Access denied or GitHub rate limit exceeded for this repository."
        )
    if resp.status_code == 404:
        if access_token is None:
            raise GitHubAccessError(
                "Repository not found or is private. Connect GitHub OAuth to access private repos."
            )
        raise GitHubAccessError("Repository not found or you do not have permission to access it.")
    if resp.status_code != 200:
        raise GitHubAccessError(f"GitHub API error (status {resp.status_code}).")

    data = resp.json()
    return GitHubRepoMetadata(
        github_repo_id=int(data["id"]),
        full_name=str(data["full_name"]),
        clone_url=str(data["clone_url"]),
        html_url=str(data["html_url"]),
        description=data.get("description"),
        default_branch=str(data.get("default_branch") or "main"),
        is_private=bool(data.get("private", False)),
        primary_language=data.get("language"),
        size_kb=int(data.get("size", 0)),
    )
