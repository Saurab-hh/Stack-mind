from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.github_service import (
    GitHubAuthError,
    GitHubConfigError,
    build_github_authorize_url,
    exchange_code_and_link_account,
    verify_oauth_state,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new local user",
)
def register_user(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> UserResponse:
    """Create a new user account with Argon2 password hashing."""
    existing = db.scalar(
        select(User).where((User.email == payload.email) | (User.username == payload.username))
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with that email or username already exists.",
        )

    user = User(
        email=payload.email,
        username=payload.username,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return UserResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        is_active=user.is_active,
        created_at=user.created_at,
        github_connected=False,
        github_username=None,
    )


@router.post("/login", response_model=TokenResponse, summary="Authenticate and issue JWT")
def login_user(payload: UserLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Verify email and password and return a signed Bearer JWT token."""
    user = db.scalar(select(User).where(User.email == payload.email))
    if (
        user is None
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    token = create_access_token(subject=str(user.id))
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserResponse, summary="Get current authenticated user")
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile and GitHub connection status."""
    gh = current_user.github_account
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
        github_connected=gh is not None,
        github_username=gh.github_username if gh else None,
    )


@router.get("/github/login", summary="Get GitHub OAuth authorization URL (minimum scopes)")
def github_login_url(current_user: User = Depends(get_current_user)) -> dict[str, str]:
    """Return signed-state GitHub OAuth URL requesting minimum required scopes."""
    try:
        return {"authorize_url": build_github_authorize_url(current_user.id)}
    except GitHubConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=str(exc),
        ) from exc


@router.get("/github/callback", summary="Handle GitHub OAuth callback and encrypt token")
def github_oauth_callback(
    code: str = Query(..., min_length=1),
    state: str = Query(..., min_length=1),
    format_json: bool = Query(default=False, alias="json"),
    db: Session = Depends(get_db),
):
    """Exchange GitHub OAuth code for an encrypted token and link to the initiating user."""
    settings = get_settings()
    try:
        user_id = verify_oauth_state(state)
        user = db.scalar(select(User).where(User.id == user_id))
        if user is None or not user.is_active:
            raise GitHubAuthError("Initiating StackMind user account was not found.")
        account = exchange_code_and_link_account(db=db, user=user, code=code)
    except GitHubConfigError as exc:
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=str(exc)) from exc
    except GitHubAuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if format_json:
        return {
            "connected": True,
            "github_username": account.github_username,
            "token_scope": account.token_scope,
        }

    return RedirectResponse(
        url=f"{settings.FRONTEND_URL}/repositories?github=connected",
        status_code=status.HTTP_302_FOUND,
    )
