from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.github import (
    GitHubAccountResponse,
    GitHubConnectUrlResponse,
    GitHubRepoItem,
)
from app.services.github_service import (
    GitHubAccessError,
    GitHubAuthError,
    GitHubConfigError,
    build_github_authorize_url,
    disconnect_github_account,
    get_decrypted_github_token,
    list_accessible_repositories,
)

router = APIRouter(prefix="/github", tags=["GitHub Integration"])


@router.get(
    "/connect-url",
    response_model=GitHubConnectUrlResponse,
    summary="Generate signed GitHub OAuth URL for the current user",
)
def get_github_connect_url(
    current_user: User = Depends(get_current_user),
) -> GitHubConnectUrlResponse:
    """Return GitHub OAuth authorize URL bound to the authenticated user."""
    try:
        url = build_github_authorize_url(current_user.id)
    except GitHubConfigError as exc:
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=str(exc)) from exc
    return GitHubConnectUrlResponse(authorize_url=url)


@router.get(
    "/account",
    response_model=GitHubAccountResponse,
    summary="Get linked GitHub account metadata (never exposes token)",
)
def get_github_account(current_user: User = Depends(get_current_user)) -> GitHubAccountResponse:
    """Return non-sensitive GitHub connection status for the authenticated user."""
    gh = current_user.github_account
    if gh is None:
        return GitHubAccountResponse(connected=False)
    return GitHubAccountResponse(
        connected=True,
        github_user_id=gh.github_user_id,
        github_username=gh.github_username,
        token_scope=gh.token_scope,
        connected_at=gh.created_at,
    )


@router.delete(
    "/account",
    status_code=status.HTTP_200_OK,
    summary="Disconnect linked GitHub account",
)
def unlink_github_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Delete encrypted GitHub OAuth token from the user account."""
    removed = disconnect_github_account(db=db, user_id=current_user.id)
    return {"disconnected": removed}


@router.get(
    "/repos",
    response_model=list[GitHubRepoItem],
    summary="List repositories accessible via linked GitHub account",
)
def list_github_repos(
    q: str | None = Query(default=None, max_length=100),
    visibility: str = Query(default="all"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GitHubRepoItem]:
    """List public and private GitHub repositories visible to the connected user."""
    try:
        token = get_decrypted_github_token(db=db, user_id=current_user.id)
    except GitHubAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "No GitHub account is connected. Connect GitHub OAuth or add a public "
                "repository directly by URL."
            ),
        )

    try:
        repos = list_accessible_repositories(access_token=token, query=q, visibility=visibility)
    except GitHubAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except GitHubAccessError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return [
        GitHubRepoItem(
            github_repo_id=r.github_repo_id,
            full_name=r.full_name,
            clone_url=r.clone_url,
            html_url=r.html_url,
            description=r.description,
            default_branch=r.default_branch,
            is_private=r.is_private,
            primary_language=r.primary_language,
            size_kb=r.size_kb,
        )
        for r in repos
    ]
